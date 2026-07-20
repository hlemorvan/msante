# Conventions — frontend/ (React + TypeScript + CopilotKit + Tailwind)

Apply these rules whenever you touch `frontend/src/`.

## Structure

- `src/components/` — presentational components (e.g. `DynamicForm.tsx`).
- `src/lib/` — pure logic with no JSX (e.g. `useAgentStream.ts`, the SSE
  parser). Anything unit-testable in isolation lives here, not in
  `App.tsx`.
- `App.tsx` stays the single orchestration point (session state, calls to
  `streamAgent`). Do not split this state across multiple components
  without a reason — this is a single-screen prototype.

## Adding an agent-driven (A2UI) component

An "A2UI" component interprets a JSON schema sent by the agent instead of
having its fields hardcoded — see `DynamicForm.tsx`: it knows nothing
about "decision" or "triage", only a generic shape
`{title, fields:[{name, label, type, options?}], submit_label}`. If you add
a second component of this kind, keep the same generic contract; do not add
a special case for a specific `event.type` or field name inside the
component itself.

## `data-testid`

Every interactive element or anything checked by a Playwright test must
carry a stable `data-testid` (`tenant-select`, `login-button`,
`message-input`, `form-field-<name>`, etc. — see
`frontend/e2e/triage.spec.ts`). Never select by text or Tailwind class in
an E2E test: the text comes from the LLM and changes between runs.

## CopilotKit

The `<CopilotKit runtimeUrl=...>` provider is an extension point, not the
chat engine (see the note in `App.tsx` and the README). Do not wire up the
official CopilotKit runtime here without revisiting the documented decision
in the README ("Assumed simplifications") — chat logic stays hand-driven
via `streamAgent`.
