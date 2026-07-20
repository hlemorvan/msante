# Conventions — agents/ (FastAPI + LangGraph)

Apply these rules whenever you touch `agents/app/`.

## Graph structure

The graph (`agents/app/graph.py`) has exactly 4 nodes:
`analyze -> propose_action -> human_validation -> conclude`. Do not merge
them and do not add a node without a real business reason — this structure
exists to make the mandatory interrupt tangible, not to be generic.

## Adding a new tool

- Use a **factory**, not a bare `@tool`, whenever the tool needs a
  per-request secret (JWT, API key): see
  `agents/app/tools/patient_record.py::make_get_patient_summary_tool`. The
  secret is bound in the closure, never exposed as a visible parameter the
  LLM could see or tamper with.
- Call the tool directly inside the relevant node (no `bind_tools`/LLM
  tool-calling loop here — `gateway/app/llm_proxy.py` returns plain text,
  not `tool_use` blocks).
- Log the call in `agents/app/main.py::_invoke_events`, using the same
  `storage.append_event(thread_id, "tool_call", sub, ...)` call as the
  existing tools. Do not create a second logging path.

## Testing an interrupt node

Reproduce the pattern in `agents/tests/test_graph_interrupt.py`: compile a
first graph with a first `TenantCheckpointers`, run it up to the interrupt,
**destroy those objects** (`del`), then recompile a second graph with a
second `TenantCheckpointers` pointing at the same SQLite file and resume
with `Command(resume=...)`. If the test still passes without that
intermediate destruction, it proves nothing.

## LLM calls

Never import a provider SDK here. Every completion goes through
`agents/app/llm_client.py::GatewayLLM`, which POSTs to
`{GATEWAY_URL}/internal/llm/invoke`. Mock `httpx.post` in tests (see
`test_llm_client.py`), never mock `GatewayLLM.invoke` itself.
