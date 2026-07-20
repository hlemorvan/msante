from typing import TypedDict


class TriageState(TypedDict, total=False):
    """Shared state threaded through the nurse-triage LangGraph.

    `total=False` because each node only contributes its own slice; LangGraph
    merges partial dict updates returned by nodes into this state.
    """

    tenant_id: str
    thread_id: str
    sub: str
    # The caller's own session JWT, propagated to the analyze node so it can
    # call the legacy patient-record-service on the nurse's behalf. Note:
    # this means the token is checkpointed to disk alongside the rest of
    # the state (see agents/app/checkpoint.py) -- fine for a short-lived
    # demo token, but production would mint a short-lived, scoped
    # service-to-service credential instead of persisting the user's own
    # session token.
    token: str
    patient_message: str
    patient_id: str
    patient_summary: str
    analysis: str
    proposed_action: str
    form_schema: dict
    human_decision: dict
    conclusion: str
