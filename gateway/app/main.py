from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import dev_token, gdpr, llm_proxy, streaming

app = FastAPI(title="msante-gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(streaming.router)
app.include_router(llm_proxy.router)
app.include_router(gdpr.router)
app.include_router(dev_token.router)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/copilotkit")
def copilotkit_stub():
    """Bootstrap stub only: the <CopilotKit> React provider needs a
    reachable runtimeUrl to initialize, but this prototype does not use
    CopilotKit's own runtime/chat-completion loop (see frontend/src/App.tsx
    and the README's CopilotKit integration note) — the frontend drives
    messages itself from /agent/stream."""
    return {}


@app.get("/copilotkit/info")
def copilotkit_info_stub():
    """The <CopilotKit> provider always probes GET {runtimeUrl}/info at
    startup and does `Object.entries(response.agents)` on the result — an
    empty `{}` body (rather than a proper `agents` map) makes it throw
    "Cannot convert undefined or null to object". `agents: {}` is the
    correct, honest answer here: no agents are registered with CopilotKit's
    own runtime, since this prototype never wires the model-driven runtime
    loop (see the README's CopilotKit integration note)."""
    return {"agents": {}}
