"""Internal FastAPI service that hosts the LangGraph nurse-triage agent.

Not exposed to the browser or to any Ingress: only the AI gateway calls
`/invoke` and `/resume` (see gateway/app/streaming.py). This is the
"single agent registered behind the gateway" piece of the AI Gateway
routing brief.
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import FastAPI
from langgraph.types import Command
from pydantic import BaseModel

from msante_storage import TenantStorage

from .checkpoint import TenantCheckpointers
from .graph import build_graph
from .llm_client import GatewayLLM

DATA_DIR = os.environ.get("MSANTE_DATA_DIR", "data")

app = FastAPI(title="msante-agents")
checkpointers = TenantCheckpointers(DATA_DIR)
llm = GatewayLLM()
graph_builder = build_graph(llm)


class InvokeRequest(BaseModel):
    tenant_id: str
    thread_id: str
    sub: str
    message: str
    token: str


class ResumeRequest(BaseModel):
    tenant_id: str
    thread_id: str
    sub: str
    resume: dict[str, Any]


def _storage_for(tenant_id: str) -> TenantStorage:
    return TenantStorage(tenant_id, data_dir=DATA_DIR)


def _compiled_graph(tenant_id: str):
    return graph_builder.compile(checkpointer=checkpointers.get(tenant_id))


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _invoke_events(result: dict, thread_id: str, sub: str, storage: TenantStorage) -> list[dict]:
    events: list[dict] = []

    patient_summary = result.get("patient_summary")
    if patient_summary:
        storage.append_event(thread_id, "tool_call", sub, patient_summary)
        events.append({"type": "tool_call", "name": "get_patient_summary", "content": patient_summary})

    analysis = result.get("analysis")
    if analysis:
        storage.append_event(thread_id, "message", sub, analysis)
        events.append({"type": "message", "role": "assistant", "label": "analysis", "content": analysis})

    proposal = result.get("proposed_action")
    if proposal:
        storage.append_event(thread_id, "tool_call", sub, proposal)
        events.append({"type": "tool_call", "name": "propose_action", "content": proposal})

    interrupts = result.get("__interrupt__")
    if interrupts:
        form_schema = interrupts[0].value
        storage.append_event(thread_id, "interrupt", sub, json.dumps(form_schema))
        events.append({"type": "interrupt", "form_schema": form_schema})

    events.append({"type": "done", "interrupted": bool(interrupts)})
    return events


def _resume_events(result: dict, thread_id: str, sub: str, storage: TenantStorage) -> list[dict]:
    events: list[dict] = []

    conclusion = result.get("conclusion")
    if conclusion:
        storage.append_event(thread_id, "message", sub, conclusion)
        events.append({"type": "message", "role": "assistant", "label": "conclusion", "content": conclusion})

    events.append({"type": "done", "interrupted": False})
    return events


@app.post("/invoke")
def invoke(req: InvokeRequest):
    storage = _storage_for(req.tenant_id)
    storage.append_event(req.thread_id, "message", req.sub, req.message)

    graph = _compiled_graph(req.tenant_id)
    result = graph.invoke(
        {
            "tenant_id": req.tenant_id,
            "thread_id": req.thread_id,
            "sub": req.sub,
            "patient_message": req.message,
            "token": req.token,
        },
        config=_config(req.thread_id),
    )
    return {"events": _invoke_events(result, req.thread_id, req.sub, storage)}


@app.post("/resume")
def resume(req: ResumeRequest):
    storage = _storage_for(req.tenant_id)
    storage.append_event(req.thread_id, "validation", req.sub, json.dumps(req.resume))

    graph = _compiled_graph(req.tenant_id)
    result = graph.invoke(Command(resume=req.resume), config=_config(req.thread_id))
    return {"events": _resume_events(result, req.thread_id, req.sub, storage)}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}
