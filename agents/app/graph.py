"""3+1-node LangGraph for the nurse-triage assistant.

analyze -> propose_action -> human_validation (real LangGraph `interrupt`) -> conclude

`human_validation` is not an `if`: it calls `interrupt(form_schema)`, which
raises a `GraphInterrupt` under the hood and suspends execution. LangGraph
persists the full state via the compiled graph's checkpointer. Resuming
(`Command(resume=...)`) replays the graph from the checkpoint and feeds the
resume value back as `interrupt()`'s return value — see
agents/tests/test_graph_interrupt.py for proof this survives a brand new
process (new graph object, new checkpointer instance, same sqlite file).
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .llm_client import GatewayLLM
from .state import TriageState
from .tools.patient_record import extract_patient_id, make_get_patient_summary_tool

ANALYSIS_SYSTEM_PROMPT = (
    "You are a nurse triage assistant. You are given the patient's clinical "
    "record (allergies, current treatments, latest vitals) along with the "
    "nurse's message. Summarize in 2-3 sentences max the reported symptoms, "
    "a perceived urgency level (low/moderate/high), and explicitly mention "
    "any relevant allergy or current treatment. You never make a diagnosis, "
    "you help prioritize."
)

PROPOSAL_SYSTEM_PROMPT = (
    "You are a nurse triage assistant. Based on the analysis provided (which "
    "includes the patient's record), propose ONE concrete, short (one "
    "sentence) orientation action for a nurse (e.g. 'refer to the emergency "
    "room', 'home monitoring with advice', 'schedule a consultation within "
    "48h'). You must take into account the patient's known allergies and "
    "current treatments: never propose an action or treatment that would "
    "conflict with a known allergy. This action must always be validated by "
    "a human before being carried out."
)

CONCLUSION_SYSTEM_PROMPT = (
    "You write the short conclusion (2-3 sentences) of a nurse triage record, "
    "taking into account the human validation decision (approved, modified, "
    "or rejected, with an optional comment)."
)


def build_graph(llm: GatewayLLM) -> StateGraph:
    """Returns an *uncompiled* graph builder. The caller compiles it with a
    tenant-specific checkpointer (see agents/app/checkpoint.py) — the graph
    definition itself is tenant-agnostic."""

    def analyze(state: TriageState) -> dict:
        patient_id = extract_patient_id(state["patient_message"])
        patient_summary_tool = make_get_patient_summary_tool(state["token"])
        patient_summary = patient_summary_tool.invoke({"patient_id": patient_id})

        analysis = llm.invoke(
            ANALYSIS_SYSTEM_PROMPT,
            [
                {
                    "role": "user",
                    "content": (
                        f"Patient record ({patient_id}): {patient_summary}\n\n"
                        f"Nurse message: {state['patient_message']}"
                    ),
                }
            ],
        )
        return {"analysis": analysis, "patient_id": patient_id, "patient_summary": patient_summary}

    def propose_action(state: TriageState) -> dict:
        proposal = llm.invoke(
            PROPOSAL_SYSTEM_PROMPT,
            [
                {
                    "role": "user",
                    "content": (
                        f"Analysis: {state['analysis']}\n\n"
                        f"Patient record: {state['patient_summary']}"
                    ),
                }
            ],
        )
        form_schema = {
            "title": "Nurse validation required",
            "description": proposal,
            "fields": [
                {
                    "name": "decision",
                    "label": "Decision",
                    "type": "select",
                    "options": ["approve", "modify", "reject"],
                },
                {
                    "name": "comment",
                    "label": "Comment (optional)",
                    "type": "text",
                },
            ],
            "submit_label": "Submit",
        }
        return {"proposed_action": proposal, "form_schema": form_schema}

    def human_validation(state: TriageState) -> dict:
        answer = interrupt(state["form_schema"])
        return {"human_decision": answer}

    def conclude(state: TriageState) -> dict:
        decision = state["human_decision"]
        conclusion = llm.invoke(
            CONCLUSION_SYSTEM_PROMPT,
            [
                {
                    "role": "user",
                    "content": (
                        f"Proposed action: {state['proposed_action']}. "
                        f"Human decision: {decision}."
                    ),
                }
            ],
        )
        return {"conclusion": conclusion}

    builder = StateGraph(TriageState)
    builder.add_node("analyze", analyze)
    builder.add_node("propose_action", propose_action)
    builder.add_node("human_validation", human_validation)
    builder.add_node("conclude", conclude)
    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "propose_action")
    builder.add_edge("propose_action", "human_validation")
    builder.add_edge("human_validation", "conclude")
    builder.add_edge("conclude", END)
    return builder
