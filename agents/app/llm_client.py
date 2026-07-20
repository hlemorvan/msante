"""The agent never calls a model provider directly.

Every completion is requested from the AI gateway's internal endpoint
(`/internal/llm/invoke`), which is the only component in the system that
holds provider credentials. This is what "multi-model access behind a
centralized AI gateway" means in code: swapping providers or adding a
second model only touches the gateway, never this file.
"""

from __future__ import annotations

import os

import httpx

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:8000")
INTERNAL_SHARED_SECRET = os.environ.get("INTERNAL_SHARED_SECRET", "dev-internal-secret")


class GatewayLLM:
    def __init__(self, gateway_url: str | None = None, timeout: float = 30.0):
        self.gateway_url = gateway_url or GATEWAY_URL
        self.timeout = timeout

    def invoke(self, system: str, messages: list[dict]) -> str:
        response = httpx.post(
            f"{self.gateway_url}/internal/llm/invoke",
            json={"system": system, "messages": messages},
            headers={"X-Internal-Key": INTERNAL_SHARED_SECRET},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()["content"]
