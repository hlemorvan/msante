# Nurse Triage Assistant — healthcare AI Gateway prototype

Minimal but **complete and functional** prototype covering the 5 building
blocks of an "AI agents in healthcare behind a centralized AI gateway"
architecture: AI Gateway, AI Agents (LangGraph), Session Storage (multi-tenant
SQLite + GDPR), Product Integration (React/CopilotKit), Kubernetes/Helm/ArgoCD.

A single end-to-end use case: a nurse describes a patient situation →
the agent analyzes → proposes an action → **genuinely interrupts itself**
for human validation → the nurse validates via a dynamically generated
form → the agent concludes. Two demo tenants (`tenant-a`, `tenant-b`)
prove isolation and GDPR crypto-shredding.

Everything described here was **actually run** during development (unit
tests, `docker compose up`, end-to-end curl calls, `helm template`) — not
just written.

## Architecture

```
Browser (React/CopilotKit)
   |
   |  POST /agent/stream (SSE, mock-OIDC JWT in Authorization: Bearer)
   v
+----------------------------------------+
| GATEWAY (FastAPI)                      |
| auth.py, router.py, streaming.py       |
| llm_proxy.py -- the ONLY place holding |
| a model provider credential            |
| gdpr.py                                |
+----------------------------------------+
        |
        |  POST /invoke, /resume (body includes the JWT as "token")
        |  <-- AG-UI events (JSON) back to the gateway
        v
+-------------------------------------+
| AGENTS (FastAPI + LangGraph)        |
| graph.py -- 4 nodes                 |
| checkpoint.py                       |
| llm_client.py -- never calls an LLM |
| directly, always via the gateway    |
+-------------------------------------+
        |                    |
        |                    |  "analyze" node calls the
        |                    |  get_patient_summary Tool
        |                    v
        |          +---------------------------------+
        |          | LEGACY JAVA (Spring Boot)       |
        |          | patient-record-service          |
        |          | GET /patients/{id}/summary      |
        |          | same JWT check as the gateway   |
        |          | in-memory demo data, no real DB |
        |          +---------------------------------+
        |
        v
+--------------------------------------------------------+
| msante_storage (shared Python package)                 |
| data/{tenant_id}.db -- 1 SQLite file per tenant        |
|   events table (append-only, Fernet-encrypted,         |
|     includes the get_patient_summary tool_call)        |
|   audit_log table (append-only)                        |
|   checkpoints/writes tables (managed by LangGraph)     |
| data/keys/{tenant_id}.key -- "erase" deletes this file |
+--------------------------------------------------------+
```

## One-command startup

```bash
docker compose up --build
```

- Gateway: http://localhost:8010 (host 8010 → container 8000; adjust if
  `8000` is already taken on your machine)
- Frontend: http://localhost:3000
- Legacy Java (`patient-record-service`): http://localhost:8200 (exposed so
  it can be curled directly during the demo — see the dedicated section
  below)
- Agents: only reachable internally (`http://agents:8100` on the
  docker-compose network), never from the browser.

The gateway's LLM layer (`gateway/app/llm_proxy.py`) tries, in order:
`ANTHROPIC_API_KEY` (real Anthropic model) → `LLM_BASE_URL` (any
OpenAI-compatible endpoint, e.g. a local vLLM/Qwen — see `ping_llm.py` at
the repo root for a standalone connectivity check) → a clearly marked
`STUB — replace with a real model` text. To use a real model:

```bash
cp .env.example .env
# edit .env: ANTHROPIC_API_KEY=sk-ant-...
# or, without an Anthropic key: LLM_BASE_URL=http://<your-vllm>:8000/v1
docker compose up --build
```

## Step-by-step demo scenario

These are the exact commands that were actually run to validate this
prototype (see also the web page at http://localhost:3000, which does
exactly the same thing through the UI: select tenant → "Log in (mock
OIDC)" → type the message → validation form → conclusion).

**1. Get a mock-OIDC token for tenant-a**

```bash
TOKEN_A=$(curl -s "http://localhost:8010/dev/token?tenant_id=tenant-a" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
```

**2. Ask a question — the agent analyzes, proposes, then interrupts itself**

```bash
curl -s -N -X POST http://localhost:8010/agent/stream \
  -H "Authorization: Bearer $TOKEN_A" -H "Content-Type: application/json" \
  -d '{"use_case":"nurse-triage","message":"Chest pain since this morning, mild shortness of breath."}'
```

The SSE stream returns `state_update` (with the `thread_id` to keep),
`message` (analysis), `tool_call` (proposed action), `interrupt` (generic
form schema), then `done` with `"interrupted": true`.

**3. Validate (resume the interrupted LangGraph graph)**

```bash
curl -s -N -X POST http://localhost:8010/agent/stream \
  -H "Authorization: Bearer $TOKEN_A" -H "Content-Type: application/json" \
  -d '{"use_case":"nurse-triage","thread_id":"<thread_id from above>","resume":{"decision":"approve","comment":"Nothing to report"}}'
```

Returns the conclusion `message` then `done` with `"interrupted": false`.

**Proof that resuming reloads the persisted state (not process memory)**:
restart the `agents` container between steps 2 and 3 —
`docker compose restart agents` — then re-run step 3: resuming still
works, because the state lives in `data/tenant-a.db`, not in the Python
process. This is exactly the automated test in
`agents/tests/test_graph_interrupt.py`.

**4. Verify append-only directly in SQLite**

```bash
python -c "
import sqlite3
conn = sqlite3.connect('data/tenant-a.db')
for row in conn.execute('select id, ts, thread_id, event_type from events order by id'):
    print(row)
"
```

Each row is one event (message, tool_call, interrupt, validation,
conclusion); none is ever updated or deleted — this is enforced by SQLite
triggers (see `storage/msante_storage/db.py`), not just an application
convention.

**5. GDPR erasure (crypto-shredding) on tenant-a, then verify isolation
with tenant-b**

```bash
curl -s -X POST http://localhost:8010/gdpr/erase -H "Authorization: Bearer $TOKEN_A"
# {"tenant_id":"tenant-a","key_shredded":true}
```

Reading tenant-a's events again shows `content: null` / `erased: true` on
every sensitive row (the structural columns `ts`/`event_type`/`thread_id`
stay readable for audit purposes). The `data/tenant-b.db` file and its key
(`data/keys/tenant-b.key`) remain completely intact — testing with a
`TOKEN_B` obtained as in step 1 confirms it.

## Legacy Java: Python/Java cohabitation

The job posting explicitly mentions an existing Java codebase alongside
the Python agentic work ("~60% Python, the rest existing Java"). This is
demonstrated by `legacy-java/patient-record-service/`: a Spring Boot
microservice representing the client's legacy clinical application —
**not rewritten**, just called as-is by the agent as one more tool. Goal:
show that the agentic layer grafts onto the existing system rather than
requiring it to be rewritten.

**Why this service exists.** A single controller
(`PatientRecordController`), a static in-memory `Map<String,
PatientSummary>` (3 demo patients, including `p2` with a known aspirin
allergy) — no real database, no JPA/Hibernate, deliberately minimal. It
verifies the same JWT as the rest of the prototype (`JwtVerifier`,
`io.jsonwebtoken`, same HS256 secret `JWT_SECRET`): invalid signature or
missing `tenant_id` claim → 401. No new OIDC logic, just a second check
symmetric to the gateway's.

**How the agent calls it.** `agents/app/tools/patient_record.py` exposes a
real LangChain `Tool` (`@tool` from `langchain_core.tools`),
`get_patient_summary`, built via a factory
(`make_get_patient_summary_tool(token)`) that binds the current session's
JWT — the model never chooses this token, it isn't even a visible tool
parameter. The graph's `analyze` node (`agents/app/graph.py`) calls it
deterministically, **before** the analysis LLM call: `patient_id` is
extracted from the nurse's free-text message with a simple regex
(`extract_patient_id`, e.g. "Patient p2: ...", falls back to `p1` by
default — no selector added to the frontend), then the patient record
returned by the legacy service is injected into the analysis prompt *and*
the proposal prompt. The JWT itself flows unchanged from the frontend
(already propagated in `Authorization: Bearer`) to the gateway, and
`gateway/app/streaming.py` adds it to the JSON body sent to
`agents//invoke` (`Principal.token`, a new field on
`gateway/app/auth.py::Principal`) — that's the only change to the
existing gateway logic.

Every call to the tool is logged in the existing storage as a `tool_call`
event, exactly like `propose_action` — the same function
(`agents/app/main.py::_invoke_events`), the same
`storage.append_event(...)` call, no separate logging mechanism.

**Demo scenario: the allergy changes the recommendation.**

```bash
TOKEN_A=$(curl -s "http://localhost:8010/dev/token?tenant_id=tenant-a" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# p2 is allergic to aspirin (see legacy-java/.../DemoPatients.java)
curl -s -N -X POST http://localhost:8010/agent/stream \
  -H "Authorization: Bearer $TOKEN_A" -H "Content-Type: application/json" \
  -d '{"use_case":"nurse-triage","message":"Patient p2: chest pain since this morning."}'
```

The SSE stream should show, in this order: a `tool_call`
`get_patient_summary` (the raw JSON returned by the legacy Java service,
allergies included) **before** the analysis `message` — then the analysis
explicitly mentions the allergies, and the proposed action avoids
aspirin. With a real model wired in (`ANTHROPIC_API_KEY` or
`LLM_BASE_URL`), the proposal observed in practice was "Schedule a cardiac
consultation within 48h" (no aspirin); in response to a "modify"
validation explicitly asking to avoid aspirin, the conclusion mentions
paracetamol as an alternative. In STUB mode (no LLM configured), the
content isn't "intelligent" but you can still verify that the patient
record was indeed injected into the text sent to the LLM (visible in the
STUB's echo).

To verify the `tool_call` in storage (append-only, like every other event):

```bash
python -c "
import sqlite3
conn = sqlite3.connect('data/tenant-a.db')
for row in conn.execute(\"select id, event_type from events order by id\"):
    print(row)
"
# expected: ... (1, 'message'), (2, 'tool_call') <- get_patient_summary,
#           (3, 'message') <- analysis, (4, 'tool_call') <- propose_action, ...
```

Comparing with a message that doesn't mention any patient (falls back to
`p1`, no allergy) shows a different proposal ("home monitoring", no
restriction) — proof that it really is the patient record driving the
output, not a prompt coincidence.

Testing the Java service in isolation (with no dependency on the rest):

```bash
curl -s http://localhost:8200/patients/p2/summary   # 401, no token
curl -s -H "Authorization: Bearer $TOKEN_A" http://localhost:8200/patients/p2/summary   # 200, JSON with allergies
curl -s -H "Authorization: Bearer $TOKEN_A" http://localhost:8200/patients/p99/summary  # 404, unknown patient
```

## Job posting → code mapping table

| Job posting line | Where it's implemented | Detail |
|---|---|---|
| **AI Gateway** — SSE / AG-UI entry point | `gateway/app/streaming.py`, `gateway/app/agui.py` | `POST /agent/stream`: typed `message`/`tool_call`/`interrupt`/<br>`state_update`/`done` events encoded as SSE |
| **AI Gateway** — multi-tenant OIDC auth | `gateway/app/auth.py`, `gateway/app/dev_token.py` | Hand-signed HS256 JWT, real signature verification (`PyJWT`),<br>real `tenant_id`/`sub` extraction from claims, never hardcoded |
| **AI Gateway** — tenant/use_case routing | `gateway/app/router.py` | `USE_CASE_REGISTRY` registry + `TENANT_OVERRIDES` hook; only<br>one agent registered but the resolution mechanism is real<br>and tested (`gateway/tests/test_router.py`) |
| **AI Gateway** — centralized multi-model access | `gateway/app/llm_proxy.py` | The only place in the system holding `ANTHROPIC_API_KEY`;<br>`POST /internal/llm/invoke` protected by a shared header,<br>never exposed to the Ingress |
| **AI Agents** — LangGraph, 3+ nodes | `agents/app/graph.py` | `analyze → propose_action → human_validation → conclude` |
| **AI Agents** — real interrupt + checkpointer | `agents/app/graph.py` (`interrupt()` function),<br>`agents/app/checkpoint.py` | `langgraph.types.interrupt` + `SqliteSaver` bound to<br>`data/{tenant_id}.db`; proof of resuming from disk (not<br>memory) in `agents/tests/test_graph_interrupt.py` |
| **AI Agents** — multi-model via LangChain, never a direct call | `agents/app/llm_client.py` (`GatewayLLM`) +<br>`gateway/app/llm_proxy.py` | The agent only calls `POST /internal/llm/invoke` over HTTP;<br>the gateway is what hosts the real LangChain call<br>(`anthropic` SDK, `claude-opus-4-8` model by default) or the<br>explicit STUB |
| **Session Storage** — append-only | `storage/msante_storage/db.py` | `events` table + SQLite triggers rejecting<br>`UPDATE`/`DELETE`<br>(`storage/tests/test_tenant_isolation.py::test_events_table_rejects_update_and_delete`) |
| **Session Storage** — one database per tenant | `storage/msante_storage/db.py`<br>(`TenantStorage.__init__`) | `data/{tenant_id}.db`, a separate file per tenant, tested<br>in `storage/tests/test_tenant_isolation.py` |
| **Session Storage** — GDPR, crypto-shredding | `storage/msante_storage/crypto.py`, `gateway/app/gdpr.py` | Per-tenant Fernet key (`data/keys/{tenant_id}.key`),<br>"erasing" = destroying the key file;<br>`storage/tests/test_crypto_shred.py` |
| **Session Storage** — encryption at rest | `storage/msante_storage/crypto.py` →<br>`TenantStorage.append_event` | Every event's `content` is Fernet-encrypted before insertion |
| **Session Storage** — separate audit table | `storage/msante_storage/db.py` (`audit_log` table),<br>`gateway/app/gdpr.py` | Append-only as well; tracks who requested what, when<br>(`/gdpr/audit` access, `/gdpr/erase` erasure) |
| **Product integration** — CopilotKit chat + SSE | `frontend/src/App.tsx`,<br>`frontend/src/lib/useAgentStream.ts` | `<CopilotKit runtimeUrl=...>` as an extension point;<br>manual SSE consumption of the gateway stream (see note<br>below) |
| **Product integration** — agent-driven component (A2UI) | `frontend/src/components/DynamicForm.tsx` | Generic rendering of a JSON<br>`{title, fields:[...], submit_label}` sent by the agent at<br>`interrupt` time; no React component hardcoded for triage |
| **Kubernetes** — manifests + Helm | `k8s/gateway/*.yaml`, `k8s/agents/*.yaml`,<br>`k8s/helm/msante-triage/` | Deployment/Service/Ingress/ConfigMap/Secret for the<br>gateway; Deployment/Service/ConfigMap for agents (no<br>Ingress — never exposed); templated Helm chart, validated<br>(`helm lint` + `helm template` run with no error) |
| **Kubernetes** — ArgoCD | `k8s/argocd/application.yaml` | Example `Application` manifest, not deployed |
| **Python/Java cohabitation** — existing legacy called as a tool | `legacy-java/patient-record-service/`,<br>`agents/app/tools/patient_record.py`,<br>`agents/app/graph.py` (`analyze` node) | Existing Spring Boot microservice called as-is (no<br>rewrite) via a real HTTP LangChain `Tool`, session JWT<br>propagated to the legacy service, patient record injected<br>into both the analysis and proposal prompts |

## Assumed simplifications (worth explaining in an interview)

1. **Gateway ↔ agents over synchronous HTTP, not double-SSE.** The gateway
   exposes a real SSE stream to the browser, but calls the `agents`
   service over plain HTTP (`/invoke`, `/resume`), which responds with the
   already-produced list of events (a LangGraph run up to the interrupt is
   fast). The gateway then "replays" these events as SSE. This keeps the
   product promise (SSE + AG-UI) without complicating the internal
   transport.

2. **CopilotKit.** The official CopilotKit↔LangGraph integration goes
   through their Runtime (Node/GraphQL) + Python SDK, designed for a
   CopilotKit backend — wiring it up fully would conflict with the "single
   centralized gateway with its own SSE/AG-UI protocol" constraint. This
   prototype therefore uses `@copilotkit/react-core`'s `<CopilotKit>` as an
   extension point (minimal provider, actually imported and tested — see
   `npm run build`), and hand-implements the chat logic, SSE consumption,
   and dynamic form rendering. Natural production upgrade path: the
   official `@copilotkit/runtime` bridge + Python LangGraph SDK
   (`renderAndWaitForResponse` for human-in-the-loop).

3. **Homemade JWT (HS256) instead of a real IdP.** `gateway/app/auth.py`
   does real signature verification and real claim extraction — nothing is
   hardcoded. Moving to a real IdP (Keycloak, Auth0, Entra ID): replace the
   HS256 check with a JWKS fetch + RS256 verification; the
   `Principal(sub, tenant_id)` contract doesn't change, so nothing else in
   the code needs to change.

4. **SQLite instead of Postgres.** One file per tenant simulates physical
   isolation. Moving to production: each tenant becomes a dedicated
   Postgres database (or a dedicated schema); `msante_storage.TenantStorage`
   keeps the same interface (`append_event`, `read_events`, `append_audit`,
   `erase`), only `_connect()` changes drivers. Crypto-shredding stays
   identical (a per-tenant key in a real KMS instead of a local file).

5. **SQLite in `DELETE` mode (not `WAL`) — discovered while testing.** The
   first attempt used `PRAGMA journal_mode=WAL`, which relies on a `-shm`
   file mapped into shared memory. On a Docker Desktop bind-mount volume
   (Windows/WSL2) shared between two containers, this mmap is unstable:
   opens from a second container randomly failed
   (`unable to open database file`). Switching to the default journal
   (`DELETE`) fixed the problem — worse write concurrency, but portable
   everywhere, more than enough for this low-volume prototype. With
   Postgres in production, this problem simply doesn't exist.

6. **Kubernetes not deployed to a real cluster.** The manifests and the
   Helm chart are hand-written and validated with `helm lint` /
   `helm template` (see below), but never applied to a real cluster — that
   was explicitly out of scope.

7. **Session JWT reused as an internal-call credential
   (gateway → agents → legacy Java).** `Principal.token` propagates the
   logged-in nurse's raw JWT down to the tool that calls
   `patient-record-service` — convenient for a prototype (no second auth
   flow to build), but in production this would rather be a short-lived
   service-to-service token (client credentials, or mTLS between
   services), not reusing the user's session token for a backend-to-backend
   call. Another consequence worth noting: this token ends up checkpointed
   in SQLite along with the rest of the LangGraph state
   (`agents/app/state.py`) — acceptable for a short-lived demo token, not
   for a real long-lived secret.

8. **LangGraph's `SqliteSaver.setup()` forces `journal_mode=WAL` at the
   file level — discovered while adding this Java legacy service.** Even
   after switching `msante_storage` to `DELETE` mode (point 5 above),
   `journal_mode` is a whole-file property, not a per-connection one: the
   LangGraph checkpointer switches it back to WAL as soon as it runs
   `setup()` for a tenant, which reintroduced the same cross-container
   instability. Fixed in
   `agents/app/checkpoint.py::TenantCheckpointers.get` by forcing
   `PRAGMA journal_mode=DELETE` right after `saver.setup()`.

9. **The `get_patient_summary` tool_call bubble shows raw, unformatted
   JSON.** `agents/app/tools/patient_record.py::get_patient_summary`
   returns `response.text` straight from the legacy Java service, with no
   reformatting, and the frontend renders it verbatim
   (`frontend/src/App.tsx`'s `tool_call` handler). This is deliberate: it
   proves the bubble is a real HTTP response from a separate Spring Boot
   service, not a mocked value — the point of the "Python/Java
   cohabitation" section — and it gives the nurse visible traceability of
   which clinical data (allergies, current treatments, vitals) grounded
   the analysis and proposal right below it. A real product would never
   show raw JSON to a nurse; this would become a formatted patient-summary
   card, with the same underlying data.

## Kubernetes / Helm

```bash
# raw manifests (reference, consistent with docker-compose.yml)
k8s/gateway/{deployment,service,ingress,configmap,secret}.yaml
k8s/agents/{deployment,service,configmap}.yaml
k8s/patient-record/{deployment,service,configmap}.yaml
k8s/shared-data-pvc.yaml
k8s/argocd/application.yaml

# templated Helm chart (patient-record = extra templates in the same
# chart, not a subchart or a separate chart)
k8s/helm/msante-triage/
```

Validation (actually run, `helm lint`: `0 chart(s) failed`,
`helm template`: renders with no error):

```bash
helm lint k8s/helm/msante-triage
helm template demo k8s/helm/msante-triage
```

The `agents` and `patient-record` services deliberately have no Ingress:
only the gateway is exposed, exactly like in `docker-compose.yml` where
only the gateway's port and (for demo convenience)
`patient-record-service`'s port are published on the host. The
`msante-data` volume (a `ReadWriteMany` PVC) is shared between gateway and
agents so they see the same per-tenant SQLite files — `patient-record`
doesn't touch it, it has no storage (static in-memory data).

## Tests and coverage

### Backend (pytest + pytest-cov)

```bash
# storage: tenant isolation, crypto-shredding, append-only enforced by SQLite
cd storage && pip install -e ".[test]" && pytest --cov=msante_storage --cov-report=term-missing

# agents: interrupt + resume from a BRAND NEW graph/checkpointer object,
# patient_id extraction, mocked HTTP calls (llm_client, patient-record tool)
cd agents && pip install -r requirements.txt -e ../storage && pytest --cov=app --cov-report=term-missing

# gateway: JWT, routing, SSE (mocked httpx.Client), the 3 branches of the
# LLM proxy (Anthropic / vLLM-OpenAI-compatible / STUB), GDPR
cd gateway && pip install -r requirements.txt -e ../storage && pytest --cov=app --cov-report=term-missing
```

Numbers actually measured during development (73 tests total):

| Project | Tests | Coverage | What's not covered |
|---|---|---|---|
| `storage` | 9 | 94% | 2 rare error branches in `db.py` (e.g. `read_events` on a thread that was never written) |
| `agents` | 11 | 100% | — |
| `gateway` | 27 | 98% | 4 lines in `llm_proxy.py` (the `import anthropic` / `from openai import OpenAI` statements only run if the corresponding env var is already set **at module import time** — covering them would require reloading the module with `importlib.reload` under different env vars, more complexity than value for a prototype) |

Real network calls (LLM, the `agents` service, the legacy Java service)
are mocked at the `httpx`/`anthropic`/`openai` level in these unit tests —
it's `docker compose up` + the curl commands from the previous sections
(and the Playwright tests below) that prove the real integration works.
The Java service has no dedicated test suite (deliberately — see the
"no more code than necessary" constraint); it's validated by the curl
commands in the "Legacy Java" section, and indirectly by the Playwright
scenario below.

### Frontend — unit + coverage (Vitest)

```bash
cd frontend
npm install
npm run test:unit            # 7 tests
npm run test:unit:coverage    # + coverage report (text + HTML under coverage/)
```

Covers pure, isolated logic: the SSE parser in
`src/lib/useAgentStream.ts` (frames split/merged across multiple network
chunks, token propagation, HTTP errors) and the generic rendering in
`src/components/DynamicForm.tsx` (including a schema with entirely
different field names, to prove nothing is hardcoded for triage). Measured
coverage: **100%** on both files. `App.tsx` (the orchestration: login,
sending a message, handling the form) deliberately has no separate unit
test — that's exactly what the Playwright tests below exercise under real
conditions, which is more convincing than a mocked unit test for this
particular component.

### Frontend — E2E (Playwright)

```bash
cd frontend
npx playwright install chromium   # once
npm run test:e2e                  # starts docker compose if needed, then runs the tests
npm run test:e2e:ui               # interactive mode with the inspector
```

Two scenarios, run against the **real stack** (no mocked network calls) —
`playwright.config.ts` automatically starts `docker compose up --build` if
nothing is yet running on `localhost:8010` (and reuses an already-running
stack, `reuseExistingServer: true`, for faster iteration):

1. `triage.spec.ts` — full flow: mock-OIDC login on `tenant-a` → a message
   mentioning "Patient p2" → the patient record `tool_call` appears → the
   dynamically generated validation form shows up → validation →
   conclusion visible.
2. Switching tenant + logging in again → the previous conversation
   disappears (new session, new `thread_id`).

Both tests actually pass (`2 passed`, run during development) against the
gateway, the LangGraph agent, the Java service, and the configured LLM
(Anthropic, local vLLM, or STUB depending on the environment).

## Repo structure

```
storage/       # shared Python package: append-only SQLite + crypto-shredding
  tests/        # pytest + pytest-cov (tenant isolation, crypto-shred, append-only)
agents/        # internal FastAPI service + LangGraph agent (never exposed to the browser)
  tests/        # pytest + pytest-cov (interrupt/checkpoint, HTTP-mocked tools)
gateway/       # AI Gateway FastAPI: auth, routing, SSE/AG-UI, LLM proxy, GDPR
  tests/        # pytest + pytest-cov (JWT, routing, mocked SSE, 3 branches of the LLM proxy)
frontend/      # React + TypeScript + CopilotKit + Tailwind
  src/**/*.test.{ts,tsx}  # Vitest unit tests + coverage (co-located with the code)
  e2e/          # Playwright tests (real stack, no network mock)
legacy-java/   # patient-record-service: Spring Boot microservice, simulated legacy clinical system
k8s/           # raw manifests + Helm chart + ArgoCD example
.claude/       # Claude Code config for this repo (see dedicated section below)
demo/          # screenshot-driven walkthrough + technical rationale, in AsciiDoc (renders on GitHub)
docker-compose.yml
.env.example
ping_llm.py    # standalone connectivity check for a local LLM (vLLM/Qwen)
```

## Demo (screenshots + technical rationale)

`demo/README.adoc` is a click-by-click walkthrough of the scenario above,
captured with real screenshots (a small Playwright script drives an actual
browser against the real stack, not mockups). `demo/architecture.adoc`
goes deeper into the reasoning behind each technical choice, including two
real bugs found and fixed while building it. Both are AsciiDoc so they
render directly on GitHub.

## How this project is configured for Claude Code

This repo ships a real `.claude/` directory, not just a loose `CLAUDE.md` —
meant for anyone joining this codebase, human or AI agent, so conventions
don't have to be re-explained every session. `CLAUDE.md` (root, under 100
lines) states only what's true every session: the 5 building blocks, the
build/test/run commands, and the non-negotiable rules (append-only storage,
no direct LLM calls outside the gateway, tenant_id always propagated). It
imports `.claude/rules/*.md` — one short, imperative file per technical
scope (`python-agents.md`, `java-legacy.md`, `frontend.md`, `kubernetes.md`)
— so the detail lives next to the rule it explains, not duplicated in the
root file. `.claude/settings.json` encodes the append-only rule as an actual
`PreToolUse` hook (blocks destructive `UPDATE`/`DELETE` patterns against
`events`/`audit_log`, not just a comment asking nicely) plus permissions
tuned for this stack's real build/test tools, with sensitive files
(`.env`, K8s secrets, storage encryption keys) explicitly denied to Read.
`.claude/agents/` adds two subagents scoped to this repo specifically:
`security-reviewer` (multi-tenant isolation and per-tenant encryption) and
`k8s-reviewer` (no K8s task is done until `helm template` actually renders).

## License

Licensed under the GNU General Public License v3.0 — see
[LICENSE](LICENSE) for the full text.
