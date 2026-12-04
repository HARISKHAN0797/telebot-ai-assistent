# TeleBot — System Architecture

## 1. High-Level Overview

TeleBot is a three-tier application:

```
React SPA (Vite)  ──HTTP/JSON──►  FastAPI backend  ──►  External services
   (browser)                      (single process)      GitHub · OpenRouter · Telegram
```

The frontend holds **no business logic** — it renders dashboard state and calls the
API. All repository access, AI calls, git operations and bot handling are backend-side,
which keeps credentials server-only.

## 2. Backend layering

```
main.py                      # app factory, core endpoints, middleware, webhook
app/
├── api_advanced.py          # /api/advanced/*  (analytics, approvals, review, reports)
├── api_dashboard.py         # /api/*           (stats, repos, admin)
├── db/                      # SQLAlchemy engine/session/models (SQLite|Postgres)
├── schemas/                 # Pydantic v2 request/response contracts
└── services/                # all domain logic
```

### Request pipeline (main.py)

1. **Rate-limit middleware** — in-memory per-IP limiter on every request.
2. **Routers** — `_dashboard_router` (`/api/*`) and `_advanced_router` (`/api/advanced/*`).
3. **Endpoint handlers** — validate via Pydantic schemas, call services, return typed responses.
4. **Auth** — three mechanisms:
   - `X-API-Key` / `Authorization: Bearer` vs `TELEBOT_API_KEY` for sensitive endpoints
   - HttpOnly session cookie (`SESSION_COOKIE`) for GitHub OAuth identity
   - `TELEGRAM_SECRET_TOKEN` header check on the webhook
5. **Activity logging** — request metadata recorded for the audit trail.

## 3. AI modification pipeline (core flow)

`POST /repository/modify` → `AIService.generate_code_modification()`:

```mermaid
flowchart TD
    A[change_request + repo_url] --> B[_fetch_repository_files]
    B --> C[repo_context: manifests + README]
    B --> D[import_graph: neighbor expansion]
    C & D --> E[_build_context_block + symbol_analyzer map]
    E --> F[generate_code_changes]
    F --> G{static checks}
    G -->|syntax/signature fail| H[repair attempt ≤2]
    G -->|ok| I[diff preview]
    H --> F
    I --> J[change_impact.analyze_impact]
    J --> K[assess_modification_risk impact=...]
    K --> L[blast_radius report]
    L --> M[validate: Tier-1 static + Tier-2 sandbox]
    M --> N[CodeModificationResponse]
```

Key properties:

- **Bounded repair:** `max_attempts = 3` total; `repair_history` records each attempt.
- **Honest validation:** `sandbox_runner` returns `skipped` + `skip_reason` when the
  environment can't support execution — it never reports a fake pass.
- **Untrusted-content boundary:** file contents are wrapped in `<untrusted_file>`
  tags inside the prompt; AI output paths are traversal-checked.
- **No side effects:** analysis never executes repo code; commits require the
  approval gate and explicit user action.

## 4. Repository intelligence modules

| Module | Input | Output |
|---|---|---|
| `repo_context.py` | file listing + contents | prioritized manifests/README within 8-file / 4000-char budgets; excludes `node_modules`, `.git`, venvs, `dist/`, `build/`, `vendor/` |
| `import_graph.py` | file contents | import edges (Python `import`/`from`, JS/TS `import`/`require`), resolved repo paths, neighbor expansion for context fetch |
| `symbol_analyzer.py` | Python source | functions, async defs, classes, methods, signatures, decorators, bases, line ranges, calls, imports — `ast` only, `MAX_NODES=5000` budget, syntax-error safe |
| `change_impact.py` | modified files + contents | direct callers/inheritors/importers, indirect dependents (BFS depth ≤3, ≤40 files), candidate tests, unresolved list, LOW/MEDIUM/HIGH level |
| `blast_radius.py` | modified files + session files | protected-path flags, importer counts, exported-signature diffs |

Impact → risk wiring: `generate_code_modification` computes `impact_analysis`
**before** risk scoring and passes it into `assess_modification_risk`, so dependency
blast radius deterministically affects `risk_score`/`risk_level` (deduplicated
file sets; HIGH impact ⇒ ≥ Medium).

## 5. GitHub integration

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant B as Backend
    participant GH as GitHub

    FE->>B: POST /github/auth/start
    B-->>FE: redirect to github.com/login/oauth/authorize
    GH-->>B: GET /github/auth/callback?code&state
    B->>GH: exchange code → user tokens
    B->>B: Fernet-encrypt tokens, bind to session cookie
    B-->>FE: redirect FRONTEND_URL/?github=connected
    FE->>B: POST /github/create-draft-pr
    B->>GH: verify permissions.push → branch off default SHA → draft PR
```

- Tokens are encrypted at rest (`GITHUB_TOKEN_ENCRYPTION_KEY`, Fernet).
- Session cookie: HttpOnly, `Secure` on HTTPS, `SameSite` configurable
  (`SESSION_COOKIE_SAMESITE`; `none` required for cross-site prod deployments).
- Without user auth, public-repo analysis still works via `GITHUB_TOKEN`/anonymous.

## 6. Validation engine

| Tier | Mechanism | Failure behavior |
|---|---|---|
| Static | `ast.parse` on generated snippets + signature-diff vs original exports | feeds repair loop |
| Runtime | `sandbox_runner`: `TemporaryDirectory`, allow-listed env (`SAFE_ENV_KEYS`), pytest/jest detection, 45 s timeout | `status:"failed"` feeds stderr back into repair prompt; `status:"skipped"` is non-blocking with explicit reason |

## 7. Telegram bot

- Webhook only: `POST /telegram/webhook` (real Telegram `Update` format) and
  `/telegram/webhook/legacy`.
- Auth: `X-Telegram-Bot-Api-Secret-Token` must equal `TELEGRAM_SECRET_TOKEN`.
- Idempotency: bounded store of processed `update_id`s prevents duplicate handling.
- Commands are processed in a FastAPI `BackgroundTasks` job after HTTP 200 so
  Telegram doesn't time out; optional `TELEGRAM_ALLOWED_USER_IDS` allowlist gates
  sensitive commands.

## 8. Data & state

- **DB (SQLAlchemy):** users, sessions, GitHub OAuth states/credentials (encrypted),
  commits, approvals, activity events, admin audit logs.
- `DATABASE_URL` env selects SQLite (default, `database/telebot.db`) or Postgres.
- **Workspaces:** `backend/workspaces/` holds per-repo clones for commit/rollback
  (git-ignored).
- **In-memory state:** rate limiter + webhook idempotency — single instance only.

## 9. Deployment shape

- `backend/render.yaml` — Render web service (uvicorn, `/health` check, env manifest).
- `frontend/vercel.json` — SPA fallback rewrite + long-cache for hashed assets.
- `DEPLOYMENT.md` — env vars, GitHub App callback, Telegram `setWebhook`, checklist.
