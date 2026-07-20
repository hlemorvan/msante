"""POST /agent/stream — the single AG-UI-style SSE entry point.

The gateway calls the agents service synchronously (POST /invoke or
POST /resume — a LangGraph run to the next interrupt is fast) and then
replays the returned events one by one over a real SSE stream to the
browser. This keeps the outward-facing contract (typed SSE events) while
avoiding a second internal SSE hop for a single-agent prototype.
"""

from __future__ import annotations

import uuid
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .agui import sse_format
from .auth import Principal, get_principal
from .router import resolve_agent

router = APIRouter()


class StreamRequest(BaseModel):
    use_case: str = "nurse-triage"
    thread_id: Optional[str] = None
    message: Optional[str] = None
    resume: Optional[dict[str, Any]] = None


@router.post("/agent/stream")
def agent_stream(req: StreamRequest, principal: Principal = Depends(get_principal)):
    target = resolve_agent(principal.tenant_id, req.use_case)
    thread_id = req.thread_id or str(uuid.uuid4())

    def event_source():
        yield sse_format(
            {
                "type": "state_update",
                "thread_id": thread_id,
                "tenant_id": principal.tenant_id,
                "use_case": req.use_case,
            }
        )
        with httpx.Client(timeout=60.0) as client:
            if req.resume is not None:
                resp = client.post(
                    f"{target.base_url}/resume",
                    json={
                        "tenant_id": principal.tenant_id,
                        "thread_id": thread_id,
                        "sub": principal.sub,
                        "resume": req.resume,
                    },
                )
            else:
                resp = client.post(
                    f"{target.base_url}/invoke",
                    json={
                        "tenant_id": principal.tenant_id,
                        "thread_id": thread_id,
                        "sub": principal.sub,
                        "message": req.message or "",
                        "token": principal.token,
                    },
                )
            resp.raise_for_status()
            events = resp.json()["events"]

        for event in events:
            yield sse_format(event)

    return StreamingResponse(event_source(), media_type="text/event-stream")
