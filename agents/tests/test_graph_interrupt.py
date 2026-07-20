"""Proves the human_validation node uses LangGraph's real interrupt +
checkpointer mechanism, not an in-process `if`: the run is resumed from a
brand new graph object built on a brand new checkpointer, backed only by
the sqlite file on disk. If state were kept in Python process memory
instead, this test would fail because `graph_a`/`checkpointers_a` are
explicitly deleted before resuming.
"""

import pytest
from langgraph.types import Command

from app import graph as graph_module
from app.checkpoint import TenantCheckpointers
from app.graph import build_graph


class FakeLLM:
    """STUB LLM for unit tests: returns canned text based on call order
    (1st call = analyze, 2nd = propose_action, 3rd = conclude), so the test
    doesn't depend on a network call or an API key."""

    def __init__(self):
        self.calls = 0

    def invoke(self, system: str, messages: list[dict]) -> str:
        self.calls += 1
        if self.calls % 3 == 1:
            return "chest pain, moderate urgency"
        if self.calls % 3 == 2:
            return "refer to the emergency room"
        return "record concluded after validation"


class FakePatientTool:
    """STUB for the legacy patient-record-service tool: these tests target
    the interrupt/checkpoint mechanism, not the HTTP call to the Java
    service (see test_patient_record_tool.py for that)."""

    def invoke(self, args: dict) -> str:
        return '{"patientId": "p1", "allergies": ["No known allergies"]}'


@pytest.fixture(autouse=True)
def stub_patient_tool(monkeypatch):
    monkeypatch.setattr(graph_module, "make_get_patient_summary_tool", lambda token: FakePatientTool())


def test_interrupt_and_resume_reloads_from_sqlite_not_memory(tmp_path):
    builder = build_graph(FakeLLM())
    thread_id = "thread-interrupt-test"
    config = {"configurable": {"thread_id": thread_id}}

    # --- "process A": run until the human_validation interrupt ---
    checkpointers_a = TenantCheckpointers(data_dir=tmp_path)
    graph_a = builder.compile(checkpointer=checkpointers_a.get("tenant-a"))
    result = graph_a.invoke(
        {
            "tenant_id": "tenant-a",
            "thread_id": thread_id,
            "sub": "nurse-1",
            "token": "fake-token",
            "patient_message": "chest pain since this morning",
        },
        config=config,
    )
    assert "__interrupt__" in result
    form_schema = result["__interrupt__"][0].value
    assert form_schema["fields"][0]["name"] == "decision"

    # Simulate a fresh process: drop every in-memory reference to process A.
    checkpointers_a.close()
    del graph_a
    del checkpointers_a

    # --- "process B": brand new checkpointer + compiled graph, same sqlite file ---
    checkpointers_b = TenantCheckpointers(data_dir=tmp_path)
    graph_b = builder.compile(checkpointer=checkpointers_b.get("tenant-a"))
    final = graph_b.invoke(
        Command(resume={"decision": "approve", "comment": "ok"}),
        config=config,
    )

    assert "__interrupt__" not in final
    assert final["human_decision"] == {"decision": "approve", "comment": "ok"}
    assert final["conclusion"] == "record concluded after validation"
    checkpointers_b.close()


def test_resume_without_a_prior_checkpoint_raises(tmp_path):
    """A resume against a thread_id that never reached an interrupt has
    nothing to resume from — guards against silently resuming garbage."""
    builder = build_graph(FakeLLM())
    checkpointers = TenantCheckpointers(data_dir=tmp_path)
    graph = builder.compile(checkpointer=checkpointers.get("tenant-a"))

    with pytest.raises(Exception):
        graph.invoke(
            Command(resume={"decision": "approve"}),
            config={"configurable": {"thread_id": "never-started"}},
        )
    checkpointers.close()


def test_two_tenants_with_the_same_thread_id_do_not_share_state(tmp_path):
    builder = build_graph(FakeLLM())
    checkpointers = TenantCheckpointers(data_dir=tmp_path)

    graph_a = builder.compile(checkpointer=checkpointers.get("tenant-a"))
    graph_b = builder.compile(checkpointer=checkpointers.get("tenant-b"))
    same_thread_config = {"configurable": {"thread_id": "t1"}}

    graph_a.invoke(
        {"tenant_id": "tenant-a", "thread_id": "t1", "sub": "n1", "token": "fake-token", "patient_message": "x"},
        config=same_thread_config,
    )
    # tenant-b has its own sqlite file: this must start a fresh run (its own
    # interrupt), never resume tenant-a's in-flight thread.
    result_b = graph_b.invoke(
        {"tenant_id": "tenant-b", "thread_id": "t1", "sub": "n2", "token": "fake-token", "patient_message": "y"},
        config=same_thread_config,
    )
    assert "__interrupt__" in result_b

    checkpointers_a_path = checkpointers.data_dir / "tenant-a.db"
    checkpointers_b_path = checkpointers.data_dir / "tenant-b.db"
    assert checkpointers_a_path != checkpointers_b_path
    checkpointers.close()
