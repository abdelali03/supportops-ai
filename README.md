# SupportOps AI

FastAPI/LangGraph support operations with Gemini, PostgreSQL/pgvector, and a Next.js dashboard. Analytics reads real return statistics, Knowledge retrieves company policies with sources, and Email creates drafts requiring human approval. Approval never sends an email.

## Docker / M10

Four services run on one machine: Nginx routes `/` to Next.js and `/api/` to FastAPI, removing the `/api` prefix. Only Nginx publishes a host port, restricted to `127.0.0.1:8080` by default. Frontend, backend and PostgreSQL have no published ports. Backend and frontend run as non-root users. The backend can reach Gemini; PostgreSQL is on a separate internal Docker network.

Use Docker Engine with the Compose plugin (Docker Desktop on Windows). For a new installation, copy `.env.example` to `.env`; if `.env` already exists, edit it rather than overwriting it. Set these values:

| Variable | Docker purpose |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database credentials; keep existing values when reusing existing data |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Existing provider key/model |
| `API_TOKENS` | JSON mapping of stable user IDs to distinct random 32+ character bearer tokens |
| `HTTP_PORT` | Local Nginx port, default `8080` |
| `CORS_ORIGINS` | Explicit allowed origins, e.g. `["http://localhost:8080","http://127.0.0.1:8080"]` |

`DATABASE_URL` remains available for Python running directly on the host. Inside Docker, the entrypoint derives it from `POSTGRES_*` with proper password escaping and the internal hostname `db`. The browser uses the relative path `/ui-api`; a Next.js server route forwards the supported workflow/readiness requests with the first configured `API_TOKENS` identity. Compose supplies this existing mapping to the frontend server at runtime; no token is included in browser JavaScript or entered in the UI. The direct `/api` backend routes still require bearer authentication. `.env` files, local virtual environments and build artifacts are excluded from Docker contexts.

From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

Open **http://localhost:8080**, type an Anfrage and click **Workflow starten**. No token or workflow ID is requested. The most recent workflow is restored automatically in the same browser after reload. Existing authentication, workflow ownership, drafts, charts and traces remain in place. Service startup waits for health checks. The entrypoint creates the vector extension and missing business tables; FastAPI lifespan runs existing checkpoint/trace migrations. Both are additive/idempotent. It never drops tables, seeds business records or re-embeds documents automatically.

The Compose project name remains `supportops-ai`, and the `postgres_data` volume key remains unchanged, preserving the existing `supportops-ai_postgres_data` volume. A fresh EC2 host needs its existing data restored separately; local Docker volumes are not automatically transferred to AWS. Changing `POSTGRES_*` does not rotate credentials inside an already initialized database.

For a **fresh demo database only**, initialize demo records and ingest checked-in policies:

```bash
docker compose run --rm --no-deps backend python -m app.db.seed
docker compose run --rm --no-deps backend python -m app.rag.ingest
```

Ingestion makes billed Gemini embedding calls. Existing embeddings are retained unless you explicitly rerun ingestion, which upserts the checked-in document IDs. Do not run demo seeding against a real business database. Maintenance commands use `compose run` so the entrypoint supplies the internal database URL; a plain `compose exec ... python` does not inherit environment variables created by the entrypoint process.

```bash
docker compose logs --tail=100 -f nginx backend frontend db
docker compose exec nginx nginx -t
docker compose restart backend
docker compose stop
docker compose start
docker compose down
```

`down` removes containers/networks and retains the named data volume. **Do not use `down -v` or `docker volume prune` with data you want to keep.** Health checks report readiness; Compose restart policies restart exited processes, not merely unhealthy containers. Back up and test restoration of business records, RAG embeddings, checkpoints and traces before moving machines or changing PostgreSQL major versions. PostgreSQL remains on major version 17.

The UI is a shared workspace using the first server-configured API identity: anyone with access to it can start workflows and use that identity. Keep access private/restricted and use HTTPS for deployment. For host development, set `BACKEND_URL` and the matching backend `API_TOKENS` mapping in `frontend/.env.local` (see `frontend/.env.example`); never use `NEXT_PUBLIC_*` for credentials.

### Local Docker checks

Use a separate project and ignored environment file to keep tests away from existing data:

```bash
docker compose --project-name supportops-m10-test --env-file .env.docker-test up -d --build
docker compose --project-name supportops-m10-test --env-file .env.docker-test run --rm --no-deps backend python -m app.db.seed
docker compose --project-name supportops-m10-test --env-file .env.docker-test run --rm --no-deps backend python -m app.rag.ingest
```

The test environment needs its own credentials/tokens and an unused `HTTP_PORT` (e.g. `8088`). For browser checks from `frontend`, set `DOCKER_SMOKE_URL=http://127.0.0.1:8088` and `E2E_API_TOKEN` to that stack's bearer token, then run `npm run test:e2e`. Add `DOCKER_LIVE_TESTS=1` to run actual Gemini agents, RAG/chart checks and approval/rejection after a real backend container restart. This live test expects the demo return total of four, incurs provider calls, and must only target the disposable test project. Optional `E2E_OTHER_API_TOKEN` checks owner isolation after restart. `DOCKER_TEST_PROJECT` and `DOCKER_TEST_ENV_FILE` override the test project/environment file used for the restart.

### Manual Ubuntu EC2 deployment (next step; no AWS resources created)

Frontend message IDs use the shared `frontend/lib/uuid.ts` utility. It prefers `crypto.randomUUID()` and falls back to cryptographically secure `crypto.getRandomValues()` with UUID v4 version/variant bits when `randomUUID` is unavailable (for example, when visiting an EC2 public IP over HTTP). This improves browser compatibility; it does **not** replace HTTPS or protect tokens and traffic over HTTP. Public deployments still require HTTPS as described below. Run UUID unit tests with `cd frontend && npm run test:unit`.

1. Use an Ubuntu LTS instance with sufficient memory for the Next.js build and persistent disk for PostgreSQL. Install [Docker Engine and the Compose plugin using Docker's Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/). Transfer/clone the repository, configure `.env` on the instance and protect it with `chmod 600 .env`.
2. Initially allow SSH only from your own IP in the [EC2 security group](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/creating-security-group.html). Leave ports 3000, 8000, 5432 and 8080 closed publicly. Start with `docker compose up -d --build`. For private review use `ssh -L 8080:127.0.0.1:8080 ubuntu@<ec2-host>` and browse localhost. There is no public plaintext application endpoint.
3. Before public access, point your domain at the instance and obtain a valid certificate using Certbot with a [DNS provider plugin / DNS-01 challenge](https://eff-certbot.readthedocs.io/en/stable/using.html#dns-plugins). This can validate the domain while HTTP stays private. Set up automated renewal; the manual DNS plugin alone does not provide unattended renewal.
4. In `nginx/default.conf`, keep the internal port-80 listener for its health check and add `listen 443 ssl;`, `server_name <your-domain>;`, `ssl_certificate /etc/letsencrypt/live/<your-domain>/fullchain.pem;`, `ssl_certificate_key /etc/letsencrypt/live/<your-domain>/privkey.pem;`, and `ssl_protocols TLSv1.2 TLSv1.3;`. Mount `/etc/letsencrypt` read-only. Nginx terminates TLS; internal proxy routes/authentication stay the same.
5. Create the following EC2-only `compose.https.yaml` after certificates exist. `!override` requires a current Compose plugin and replaces the loopback HTTP publication, leaving only HTTPS exposed:

```yaml
services:
  nginx:
    ports: !override
      - "443:443"
    volumes:
      - /etc/letsencrypt:/etc/letsencrypt:ro
```

```bash
docker compose -f compose.yaml -f compose.https.yaml up -d
docker compose -f compose.yaml -f compose.https.yaml exec nginx nginx -t
```

Only then allow inbound TCP 443 in the EC2 security group and verify the certificate and application at `https://<your-domain>`. Keep HTTP closed. Set `CORS_ORIGINS` to the HTTPS origin. Configure the certificate renewal deploy hook to reload Nginx with `docker compose -f compose.yaml -f compose.https.yaml exec -T nginx nginx -s reload` from this repository directory. HTTPS/certificate issuance and AWS deployment are documented preparation, not executed or claimed tested here.

## Run locally

For development outside Docker, use Python 3.11+ (tested with 3.14), a separately reachable PostgreSQL/pgvector database, and Node compatible with the installed Next.js/ESLint versions (Node 22.13+ recommended). Copy `.env.example` to `.env` and replace placeholders. The Docker database is private; it is not published to host development tools.

Generate a separate random bearer token for each user:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set `API_TOKENS` to a JSON mapping of stable user IDs to these tokens. Set `DATABASE_URL`, `GEMINI_API_KEY`, and `GEMINI_MODEL`. Never put tokens in `NEXT_PUBLIC_*` variables. The backend refuses startup without persistent storage and valid authentication configuration.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scripts.serve
```

The launcher uses a psycopg-compatible selector event loop on Windows. On other platforms, `uvicorn app.main:app` also works. For an empty local **demo** database, `python -m app.db.seed` initializes business tables/demo records; `python -m app.rag.ingest` embeds the checked-in policy files (billed Gemini embedding calls). Startup only initializes checkpoint/operational tables; it does not seed or change business records.

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Set server-only `BACKEND_URL` and `API_TOKENS` in `frontend/.env.local` as shown in its example. Type your request and click **Workflow starten**. The browser handles workflow IDs internally and automatically restores the most recent workflow after reload.

## M9 architecture

FastAPI lifespan owns an `AsyncConnectionPool` and `AsyncPostgresSaver`. Checkpoint migrations run idempotently under a PostgreSQL advisory lock. The graph takes a checkpointer dependency; tests explicitly inject `InMemorySaver`. There is no storage fallback. Graph writes use synchronous durability before the HTTP response is returned, preserving existing UUID `thread_id` execution.

The graph remains Supervisor → Router → Analytics/Knowledge/Email → Advance → Router → Finalize. Email always enters an `interrupt()` node, with the approval decision applied via `Command(resume=...)` against the same thread. Unsupported or ambiguous requests can produce an empty plan and an `unsupported` response. Supervisor tasks, inner agent recursion, and total workflow time are bounded.

Ownership and approval decisions are separate from model-controlled graph state. `workflow_runs` stores the stable owner ID, status, decision, and safe error type. A session advisory lock excludes concurrent resumes across backend workers. The decision is committed before resuming; a request after a crash may continue the same decision. Opposite decisions and completed/failed workflows return 409. A completed checkpoint with stale operational metadata is reconciled without rerunning actions. Email has no sending capability, and the graph independently clears recipients.

## API and trace dashboard

All business, chat, workflow, and trace endpoints require `Authorization: Bearer <token>`. Existing request/response fields remain, with additive `running`, `failed`, and `unsupported` statuses. New read endpoints are:

| Endpoint | Behavior |
| --- | --- |
| `POST /workflow/run` | Starts a new owned workflow |
| `POST /workflow/approve` | Existing `{thread_id, approved}` contract; strict boolean |
| `GET /workflow/{thread_id}` | Reloads owned state and durable failure status |
| `GET /workflow/{thread_id}/trace?after=0&limit=1000` | Ordered, paginated owned trace events |
| `GET /health` | Public process liveness |
| `GET /ready` | Public database/checkpoint schema readiness; 503 on failure |

`workflow_trace_events` stores ordered JSONB events with event/workflow/thread/request IDs, agent/node/tool, timestamp, duration, status, and allowlisted metadata. Explicit graph instrumentation records routing, agents, interruption, approval, resume, completion and failure. LangChain callbacks record actual tool calls and model token usage when provided. JSON application logs use the same content-free event schema. `X-Request-ID` is accepted only in a bounded safe format and returned in response headers.

The dashboard fetches these events and shows order, per-agent/tool duration, active workflow time excluding human wait, retries, status, errors, approvals and optional tokens. It includes loading/empty/error states and manual refresh. Execution events reflect actual calls, including read-only work retried after transient failures. No costs are guessed. External LangSmith tracing is disabled around production executions to avoid forwarding raw inputs or outputs.

## Reliability

One application retry layer handles timeouts, connection failures, rate limits, and provider errors marked retryable. Backoff uses exponential full jitter with a bounded attempt count. Invalid inputs and structured output errors fail immediately. SDK internal retries are disabled using the installed integration's one-total-attempt setting. Agent invocations are safe to repeat because tools are read-only and email only drafts.

PostgreSQL connection/statement timeouts, SDK timeouts, async tool deadlines, workflow deadlines and recursion limits bound execution. A cancelled synchronous tool worker may finish in its background thread; native database/HTTP deadlines bound that work too. Validation failure, agent failure, exhausted retries, recursion exhaustion and timeout produce a failed workflow that cannot be approved. Error responses and logs omit exception text, SQL parameters and raw model content.

## Security and threat model

This portfolio deployment uses per-user static bearer tokens from server environment configuration with constant-time credential comparison. Protect transport with HTTPS when deployed. Workflow ownership is persisted in PostgreSQL, so restarting the backend does not weaken authorization. Unknown and foreign workflows both return 404. Token rotation can preserve access by keeping the user ID unchanged.

Input schemas constrain message length, UUIDs, strict tool arguments, plan size, draft size and chart totals. Middleware caps actual body bytes (including chunked requests), uses an explicit CORS allowlist, and enforces configurable rate limits. Validation responses do not echo submitted customer content.

Analytics receives only a fixed parameterized aggregate query tool and runs inside a read-only business transaction. Knowledge receives only bounded retrieval; source paths and obvious embedded instructions are filtered. Email receives no tools. There are no arbitrary SQL, filesystem, network, or email-send tools exposed to agents. Approval and ownership are enforced by application code rather than prompts.

Assumed attackers include unauthenticated callers, authenticated users guessing another user's workflow ID, malicious prompts and poisoned policy chunks. Prompt filters are defense in depth and cannot prove semantic grounding or prevent every injection. The capability boundaries and approval requirement remain in force even if a model follows malicious text.

Remaining limitations: static tokens have no expiry/MFA/self-service login; rate limits are per process and reset on restart; business analytics/policies are shared organization-wide for authenticated users (ownership isolation applies to workflows); there is no database row-level security, checkpoint encryption, retention automation, recovery worker or externally approved side-effect outbox. Checkpoints intentionally store user requests, results and drafts, so restrict database access and arrange encryption/backups/retention before real customer data. No email is sent. AWS deployment remains a separate manual step.

## Configuration

All variables are documented with placeholders in `.env.example`.

| Variable | Default / purpose |
| --- | --- |
| `DATABASE_URL` | Required existing PostgreSQL URL; SQLAlchemy psycopg or plain PostgreSQL form |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Provider credentials/model; model defaults to existing project choice |
| `API_TOKENS` | Required JSON mapping of stable user IDs to distinct 32+ character random tokens |
| `CORS_ORIGINS` | Explicit local frontend origins; wildcard rejected on normal startup |
| `POOL_SIZE`, `DB_TIMEOUT_SECONDS` | 10 connections; 10-second acquisition/connect/statement limit |
| `LLM_TIMEOUT_SECONDS`, `TOOL_TIMEOUT_SECONDS` | 45-second attempt; 20-second tool deadline |
| `WORKFLOW_TIMEOUT_SECONDS`, `RECURSION_LIMIT` | 180 seconds per run/resume; 24 graph steps |
| `RETRY_ATTEMPTS`, `RETRY_BASE_SECONDS` | 3 total attempts; 0.5-second initial backoff bound |
| `MAX_REQUEST_BYTES`, `RATE_LIMIT_PER_MINUTE` | 16384 body bytes; 30 requests per identity per process |
| `TEST_DATABASE_URL` | Dedicated test database; database name must include `test` |
| `E2E_API_TOKEN`, `E2E_API_URL`, `E2E_BACKEND_PORT` | Local test server/browser configuration; default port 8001 |
| `EVAL_API_TOKEN`, `RUN_LIVE_GEMINI_TESTS` | Explicit opt-in provider/evaluation tests |

## Tests and evaluations

From `backend`, with its virtual environment active:

```powershell
python -m pytest -m "not integration and not live" -q
$env:TEST_DATABASE_URL='postgresql://<test-user>:<test-password>@127.0.0.1:55432/<test-database>'
python -m pytest -m integration -q
python -m pytest -q
python -m evaluations.run --mode fixture --output evaluations/results.json
```

Integration tests use real PostgreSQL and pgvector with deterministic embeddings, dedicated test records/collections and fresh connections. They verify persistent checkpoints, both approval outcomes after restart, cross-connection exclusion, crash-after-decision recovery, durable ownership, SQL read-only transactions, trace persistence and API contracts. They do not alter the application's normal database. Use a disposable database; tests leave their isolated records in it.

The version-controlled dataset covers analytics, knowledge, email, combined, ambiguous, unsupported, invalid inputs, direct/indirect injection, approval and insufficient-evidence scenarios. Fixture mode executes production graph/agents/tools using mocked LLM providers, SQLite SQL fixture data, and deterministic retrieval. JSON results and a human summary come from those executions. Metrics cover routing/tools, unnecessary agents, source attribution, source-file recall/precision at 3, structured output, SQL/chart totals, approval, required email fields, reference answer matches, latency and optional token usage. Reference matching is not semantic groundedness or an LLM judge; no semantic quality score is fabricated.

Optional live evaluation calls the running service and may incur Gemini costs. Live analytics cases currently retain demo totals and therefore expect the matching demo dataset; do not interpret mismatches against different business data as fabricated scores. Live runs create pending drafts but never approve or send them.

```powershell
$env:EVAL_API_TOKEN='<your-token>'
python -m evaluations.run --mode live --url http://127.0.0.1:8000 --output evaluations/results-live.json
$env:RUN_LIVE_GEMINI_TESTS='1'
python -m pytest -m live -q
```

Browser tests use a production frontend and a test-only backend with real PostgreSQL checkpoint/trace persistence and mocked provider responses. The graph-recreation hook is defined only in `tests/e2e_server.py` and is absent from the production app. In one backend terminal:

```powershell
$env:TEST_DATABASE_URL='postgresql://<test-user>:<test-password>@127.0.0.1:55432/<test-database>'
$env:E2E_API_TOKEN='<random-test-token>'
python -m tests.e2e_server
```

In a frontend terminal:

```powershell
npm ci
npx playwright install chromium
$env:BACKEND_URL='http://127.0.0.1:8001'
$env:API_TOKENS='{"e2e":"<same-random-test-token>"}'
$env:E2E_API_TOKEN='<same-random-test-token>'
npm run lint
npm run build
npm run test:e2e
```

For E2E, point the frontend server `BACKEND_URL` at the dedicated test backend and supply its matching `API_TOKENS` mapping. Browser tests cover charts, sources, actual tool traces, approval/rejection after graph restart and page reload, duplicate approval, failures, authentication and trace panel states. The last test intentionally stubs only the trace HTTP response to exercise empty/error states.

The live workflow demo now requires `SUPPORTOPS_API_TOKEN`: `python -m scripts.workflow_live_demo` (or `--reject`). It makes real provider calls and remains separate from automated tests.
