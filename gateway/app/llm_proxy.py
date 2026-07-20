"""Internal-only endpoint: the single place in the system that holds
model-provider credentials. The agents service never imports an LLM SDK —
it calls this endpoint over HTTP (see agents/app/llm_client.py). This is
what "multi-model access behind a centralized AI gateway" means in code.

Not exposed to the browser: protected by a shared-secret header, and in
Kubernetes it would additionally have no Ingress route (ClusterIP-only).
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

router = APIRouter()

INTERNAL_SHARED_SECRET = os.environ.get("INTERNAL_SHARED_SECRET", "dev-internal-secret")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8")

# Fallback real model: a local OpenAI-compatible endpoint (vLLM, Qwen, ...),
# e.g. http://192.168.1.21:8000/v1 — see ping_llm.py at the repo root for a
# standalone connectivity check. Tried when no ANTHROPIC_API_KEY is set,
# before falling back to the STUB.
LLM_BASE_URL = os.environ.get("LLM_BASE_URL")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen-32b-coder")

_anthropic_client = None
if ANTHROPIC_API_KEY:
    import anthropic

    _anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

_openai_compatible_client = None
if LLM_BASE_URL:
    from openai import OpenAI

    _openai_compatible_client = OpenAI(base_url=LLM_BASE_URL, api_key="EMPTY")


class LLMMessage(BaseModel):
    role: str
    content: str


class LLMRequest(BaseModel):
    system: str
    messages: list[LLMMessage]


def require_internal_caller(x_internal_key: str = Header(...)) -> None:
    if x_internal_key != INTERNAL_SHARED_SECRET:
        raise HTTPException(status_code=403, detail="forbidden: internal endpoint")


@router.post("/internal/llm/invoke", dependencies=[Depends(require_internal_caller)])
def llm_invoke(req: LLMRequest):
    if _anthropic_client is not None:
        response = _anthropic_client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=300,
            system=req.system,
            messages=[{"role": m.role, "content": m.content} for m in req.messages],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        return {"content": text, "model": ANTHROPIC_MODEL}

    if _openai_compatible_client is not None:
        response = _openai_compatible_client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "system", "content": req.system}]
            + [{"role": m.role, "content": m.content} for m in req.messages],
            max_tokens=300,
            temperature=0,
        )
        return {"content": response.choices[0].message.content.strip(), "model": LLM_MODEL}

    # STUB — remplacer par un vrai modele : ni ANTHROPIC_API_KEY ni LLM_BASE_URL configures.
    last_user = next((m.content for m in reversed(req.messages) if m.role == "user"), "")
    return {
        "content": f"STUB — remplacer par un vrai modele. echo[{req.system[:30]}...]: {last_user}",
        "model": "stub",
    }
