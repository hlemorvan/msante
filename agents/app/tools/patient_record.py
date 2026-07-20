"""LangChain tool wrapping the legacy Java patient-record-service.

Called deterministically from the `analyze` node (agents/app/graph.py),
before the proposal LLM call — not through a model-driven tool-calling
loop, since the LLM proxy (gateway/app/llm_proxy.py) exposes plain text
completions, not tool_use blocks. It's still a real `langchain_core`
`Tool`, just invoked directly rather than picked by the model.
"""

from __future__ import annotations

import os
import re

import httpx
from langchain_core.tools import tool

PATIENT_RECORD_SERVICE_URL = os.environ.get(
    "PATIENT_RECORD_SERVICE_URL", "http://patient-record-service:8200"
)

_PATIENT_ID_PATTERN = re.compile(r"patient\s*[:#]?\s*(p\d+)", re.IGNORECASE)


def extract_patient_id(message: str, default: str = "p1") -> str:
    """Naive demo-grade extraction: looks for "patient p2" style mentions
    in the free-text message a nurse already types. No NLU, no new
    frontend field — a deliberate simplification, documented in the README."""
    match = _PATIENT_ID_PATTERN.search(message)
    return match.group(1).lower() if match else default


def make_get_patient_summary_tool(token: str):
    """Factory rather than a bare `@tool` function: the caller's own
    session JWT must be bound per-request (whichever nurse is logged in),
    not exposed as a model-controllable argument the LLM could tamper with."""

    @tool
    def get_patient_summary(patient_id: str) -> str:
        """Retrieves a patient's clinical summary (allergies, current
        treatments, latest vitals) from the legacy patient-record-service,
        for a given patient_id (e.g. p1)."""
        response = httpx.get(
            f"{PATIENT_RECORD_SERVICE_URL}/patients/{patient_id}/summary",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10.0,
        )
        response.raise_for_status()
        return response.text

    return get_patient_summary
