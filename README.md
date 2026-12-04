# TeleBot — AI-Powered Codebase Modification, Risk Analysis & Automated Validation

[![CI](https://github.com/HARISKHAN0797/telebot-ai-assistent/actions/workflows/ci.yml/badge.svg)](https://github.com/HARISKHAN0797/telebot-ai-assistent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

TeleBot is an AI-assisted DevOps platform that analyzes GitHub repositories, generates
code modifications through an LLM, statically and dynamically validates the results,
assesses blast radius and change impact, and manages the full review → approve →
commit/rollback workflow — including a Telegram bot interface.

> **Status:** Capstone / portfolio project. Not publicly hosted — run it locally
> (see [Setup](#setup)). A production deployment guide is included in
> [`DEPLOYMENT.md`](DEPLOYMENT.md).

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [End-to-End Workflow](#end-to-end-workflow)
- [Project Structure](#project-structure)
- [Setup](#setup)
- [Testing](#testing)
- [API Overview](#api-overview)
- [GitHub & Telegram Integration](#github--telegram-integration)
- [Security Considerations](#security-considerations)
- [Known Limitations](#known-limitations)
- [Future Enhancements](#future-enhancements)
- [Documentation](#documentation)
- [License](#license)

---

## Problem Statement

AI coding assistants can produce plausible-looking diffs, but trusting them in a real
repository requires answers that most tools don't provide:

- **What else breaks?** A one-line change can break callers, subclasses and imports
  three modules away.
- **Is the generated code even valid?** Syntax errors and broken exported signatures
  are common in LLM output.
- **Can it be tested safely?** Running untrusted generated code inside the real repo
  risks dependency conflicts and side effects.
- **Who approved it?** Automated commits without a review gate are unacceptable in
  team workflows.

TeleBot addresses this by treating AI output as **untrusted input** and wrapping it in
a deterministic engineering pipeline: static analysis → bounded self-repair → two-tier
validation → impact/risk scoring → human approval → draft PR / commit with rollback.

## Key Features

All features below are implemented and covered by the test suite.

### Repository intelligence
- GitHub repository analysis (metadata, tree, languages) via REST API
- **Import-aware file selection** — builds a Python + JS/TS import graph and fetches
  the files most relevant to a change request, not just keyword matches
- **Symbol-level analysis** — AST extraction of functions, async functions, classes,
  methods, signatures, decorators, inheritance, calls and imports
- **Change Impact Analysis** — direct/indirect dependents, inheritance impact,
  candidate test discovery, LOW/MEDIUM/HIGH classification with stated limitations
- **Blast-radius analysis** — protected-path detection (`reconciler/`, `scheduler/`,
  `core/`, `api/`, `__init__.py`, entry points), importer counts, AST exported-
  signature diffing
- Nested manifest discovery for multi-ecosystem repos (e.g. `backend/requirements.txt`
  + `frontend/package.json`), excluding `node_modules`, `.git`, venvs and build dirs

### AI code modification
- OpenRouter-backed generation (default `deepseek/deepseek-chat`, configurable)
- **Bounded self-repair loop** — max 3 attempts (1 initial + 2 repairs) triggered by
  static syntax/signature errors *and* runtime test failures; every attempt recorded
  in `repair_history`
- Meaningfulness guard — rejects comment-only or identical-line "changes"
- Path-traversal protection on AI-suggested file paths

### Validation (two tiers, honest about limits)
- **Tier 1 — static:** AST syntax check + exported-signature compatibility
- **Tier 2 — runtime:** isolated `TemporaryDirectory` sandbox with a minimal safe
  environment, pytest/jest detection, 45 s timeout; returns `skipped` with an explicit
  `skip_reason` when dependencies/tests are absent — never fakes a pass

### Risk & workflow
- Deterministic risk scoring that **consumes the impact analysis** (dependency blast
  radius feeds the score, with deduplicated affected files and explainable reasons)
- Optional ML risk model (`backend/models/risk_model.joblib`, scikit-learn)
- Human approval gate before any commit; commit & rollback via GitPython
- **Draft PR export** to GitHub — blocked (HTTP 403) on read-only repos, branches
  off the default-branch SHA, PR body embeds analysis + risk + validation logs
- Repository access introspection (`permissions`, `default_branch`, latest SHA)

### Integrations
- **GitHub App user OAuth** — encrypted (Fernet) token storage, HttpOnly session
  cookies, per-user credential isolation, public-repo fallback without auth
- **Telegram bot** — webhook mode with secret-token verification, bounded
  update-idempotency store, chat-id responses
- Admin dashboard: users, audit logs, activity, analytics, failure investigation,
  approval center, test coverage, AI usage, security trends
- Offline **benchmark suite** — 16 deterministic tasks measuring static Pass@3,
  no-op discipline and safety guardrails

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 5, Tailwind CSS, Axios, Recharts, Radix UI |
| Backend | FastAPI, Uvicorn, SQLAlchemy 2, Pydantic v2 |
| Database | SQLite (dev/default) or PostgreSQL via `DATABASE_URL` |
| AI | OpenRouter API (OpenAI-compatible), configurable model |
| Git | GitPython, GitHub REST API, GitHub App OAuth |
| Security | Fernet encryption (`cryptography`), HMAC-style secret tokens, API-key + session auth |
| Validation | Python `ast`, isolated subprocess sandbox, pytest/jest detection |
| ML | scikit-learn + joblib (optional risk model) |
| Bot | Telegram Bot API (webhook) |
| Testing | pytest (25 test files), Vite build |

## System Architecture

```mermaid
flowchart LR
    subgraph Client
        FE[React SPA<br/>Vite + Tailwind]
        TG[Telegram User]
    end

    subgraph Backend["FastAPI Backend"]
        API[main.py<br/>REST endpoints]
        ADV[api_advanced.py<br/>api_dashboard.py]
        SVC[Services layer]
        DB[(SQLite / Postgres)]
    end

    subgraph Analysis["Static Analysis Pipeline"]
        RC[repo_context<br/>manifests + README]
        IG[import_graph<br/>Python + JS/TS]
        SA[symbol_analyzer<br/>AST symbols]
        BR[blast_radius<br/>protected paths]
        CIA[change_impact<br/>dependents + tests]
    end

    subgraph External
        GH[GitHub API<br/>REST + OAuth]
        OR[OpenRouter<br/>LLM]
        SBX[Sandbox<br/>TemporaryDirectory]
    end

    FE -->|HTTPS + X-API-Key| API
    TG -->|webhook + secret| API
    API --> ADV --> SVC
    SVC --> RC & IG & SA & BR & CIA
    SVC --> GH & OR
    SVC --> SBX
    SVC --> DB
```

The frontend is a pure API client — all analysis, AI calls, Git operations and bot
handling live in the backend. See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for
the service-by-service breakdown.

## End-to-End Workflow

```mermaid
sequenceDiagram
    participant U as User (UI / Telegram)
    participant B as Backend
    participant G as GitHub
    participant A as OpenRouter LLM

    U->>B: POST /repository/modify {repo_url, change_request}
    B->>G: fetch tree + relevant files (import-aware)
    B->>B: repo_context + import_graph + symbol_analyzer
    B->>A: generate changes (JSON)
    alt syntax/signature/runtime failure
        B->>A: repair attempt (max 2 retries)
    end
    B->>B: blast_radius + change_impact + risk score
    B->>B: Tier-1 static validation
    B->>B: Tier-2 sandboxed runtime validation
    B-->>U: diff + impact + risk + validation report
    U->>B: approve
    B->>G: create draft PR (or local commit + rollback path)
```

Human approval is mandatory — nothing is committed or pushed automatically.

## Project Structure

```
TELEBOT(5th sem)/
├── backend/
│   ├── main.py                  # FastAPI app, all core REST endpoints, Telegram webhook
│   ├── render.yaml              # Render deployment blueprint
│   ├── requirements.txt
│   ├── .env.example             # all env vars, placeholders only
│   ├── app/
│   │   ├── api_advanced.py      # /api/advanced/* - analytics, approvals, coverage, review
│   │   ├── api_dashboard.py     # /api/* - dashboard stats, repos, admin
│   │   ├── db/                  # engine, session, SQLAlchemy models
│   │   ├── schemas/             # Pydantic request/response models
│   │   └── services/            # business logic (see below)
│   ├── benchmarks/tasks.json    # 16-task offline benchmark suite
│   ├── scripts/run_benchmark.py # benchmark runner (offline + live modes)
│   ├── models/risk_model.joblib # optional trained risk model
│   └── tests/                   # 25 pytest files
├── frontend/
│   ├── src/
│   │   ├── services/api.js      # axios client (VITE_API_URL, session key)
│   │   ├── pages/               # AI modification, validation, Telegram, settings
│   │   ├── platform/            # dashboard pages, admin, advanced workflows
│   │   └── components/          # shared UI (DiffViewer, FileTreeExplorer, ...)
│   ├── vercel.json              # SPA rewrite + asset caching
│   └── package.json
├── docs/                        # architecture, API docs, audit reports, screenshots
├── database/                    # local SQLite file (git-ignored)
├── DEPLOYMENT.md                # Render + Vercel production guide
└── README.md
```

### Backend services (`backend/app/services/`)

| Module | Responsibility |
|---|---|
| `ai_service.py` | LLM orchestration: context building, generation, self-repair, risk wiring |
| `repo_context.py` | manifest/README discovery with budgets and vendored-dir exclusion |
| `import_graph.py` | Python + JS/TS import extraction and file resolution |
| `symbol_analyzer.py` | AST symbol extraction (functions, classes, calls, decorators) |
| `change_impact.py` | dependent-file analysis, test candidates, LOW/MED/HIGH classification |
| `blast_radius.py` | protected paths, importer counts, signature-diff detection |
| `risk_service.py` / `ml_risk.py` | deterministic + optional ML risk scoring |
| `sandbox_runner.py` | isolated runtime validation (tempdir, safe env, timeout) |
| `github.py` | GitHub REST: trees, contents, repo access, draft PRs |
| `github_auth_service.py` | OAuth state, Fernet-encrypted tokens, session cookies |
| `commit_service.py` | GitPython commit/rollback with locks |
| `approval_gate.py` | human-approval enforcement |
| `telegram_service.py` | bot commands, keyboards, responses |
| `testing_service.py`, `workspace_service.py`, `activity_service.py`, `repo_intel.py` | validation, workspaces, audit activity, repo intelligence |

## Setup

### Prerequisites

- Python 3.10+ and Node.js 18+
- Git (for commit/rollback features)
- API keys: [OpenRouter](https://openrouter.ai/keys), [GitHub token](https://github.com/settings/tokens) (optional for public repos), [Telegram bot](https://t.me/BotFather) (optional)

### Backend

```bash
cd backend
python -m venv venv && venv\Scripts\activate   # Windows; use source venv/bin/activate on Linux/macOS
pip install -r requirements.txt
copy .env.example .env                        # then fill in your keys
uvicorn main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies to :8000 via VITE_API_URL/localhost default
```

For a local frontend pointing at a non-default backend, create `frontend/.env.local`:

```
VITE_API_URL=http://localhost:8000
```

### Environment variables

See [`backend/.env.example`](backend/.env.example) — every variable is documented
there with placeholders only. The minimum for core AI features is
`OPENROUTER_API_KEY`; everything else degrades gracefully (public-repo analysis
works without GitHub auth, Telegram features without bot tokens, etc.).

Key production variables (see [`DEPLOYMENT.md`](DEPLOYMENT.md)):
`CORS_ORIGINS`, `SESSION_COOKIE_SAMESITE=none`, `BACKEND_PUBLIC_URL`,
`FRONTEND_URL`, `DATABASE_URL`.

## Testing

```bash
cd backend
pytest tests/                 # full suite
pytest tests/test_change_impact.py   # single module
python scripts/run_benchmark.py --mode offline   # 16-task guardrail benchmark
cd ../frontend && npm run build     # production build check
```

**Last verified results:** `329 passed, 10 skipped` (full backend suite);
benchmark 16/16 tasks pass (Static Pass@3 100%, No-Op Discipline 100%,
Safety 100%). `tests/test_ai_modification_live.py` makes a real OpenRouter call
and is environment-dependent (skips/fails on quota exhaustion).

## API Overview

The backend exposes ~60 endpoints. Highlights:

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /analyze` | public | repository analysis |
| `POST /repository/tree` | public | file tree for explorer |
| `POST /risk/analyze` | public | risk assessment |
| `POST /ai/modify` | `X-API-Key` | legacy AI modification |
| `POST /repository/modify` | `X-API-Key` | full modification pipeline (impact + risk + validation) |
| `POST /test/validate` | public | two-tier code validation |
| `POST /commit/create`, `/commit/rollback` | `X-API-Key` | Git operations with approval gate |
| `GET /commit/history` | public | commit audit trail |
| `GET /github/repo-access` | session | permissions + default branch + SHA |
| `POST /github/create-draft-pr` | session + push perm | draft PR export |
| `GET/POST /github/auth/*` | OAuth flow | GitHub App user authorization |
| `POST /telegram/webhook` | secret token | Telegram bot updates |
| `GET /api/advanced/*` | mixed | analytics, approvals, coverage, AI review, reports |
| `GET /api/*` | admin for `/admin/*` | dashboard stats, repos, admin |
| `GET /benchmark/latest` | `X-API-Key` | benchmark report |
| `GET /health`, `/healthz` | public | liveness |

Full reference: [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md).

## GitHub & Telegram Integration

### GitHub

- **Public repos:** analyzed anonymously or with `GITHUB_TOKEN`.
- **Private repos / user identity:** GitHub App OAuth flow
  (`/github/auth/start` → GitHub → `/github/auth/callback`). Tokens are Fernet-
  encrypted at rest and bound to an HttpOnly session cookie.
- **Draft PRs:** `POST /github/create-draft-pr` verifies `permissions.push`,
  branches `telebot/fix-<slug>-<ts>` off the default-branch SHA, and opens a
  **draft** PR with the full analysis/risk/validation report in the body.

### Telegram

Webhook mode only (no polling). `POST /telegram/webhook` verifies
`X-Telegram-Bot-Api-Secret-Token` against `TELEGRAM_SECRET_TOKEN`, deduplicates
`update_id`s, and processes commands in a background task after returning 200.
Setup command is in [`DEPLOYMENT.md`](DEPLOYMENT.md) §4.

## Security Considerations

- LLM output and repository file contents are treated as **untrusted data** —
  wrapped in `<untrusted_file>` boundaries, never executed during analysis
- AI-suggested paths are validated against traversal (`../`, absolute paths, etc.)
- Session tokens encrypted at rest (Fernet); cookies are HttpOnly + Secure(HTTPS)
- Sensitive endpoints require `X-API-Key` or an admin session; Telegram webhook
  requires a shared secret; optional `TELEGRAM_ALLOWED_USER_IDS` allowlist
- Sandbox runs generated test code in a temp dir with a minimal environment and
  hard timeout — repo dependencies are never installed or executed in-place
- No secrets in the repo: `.env*` files are git-ignored; `.env.example` holds
  placeholders only (verified by audit)

## Known Limitations

- Symbol/call-graph analysis is **Python-only** and static — dynamic dispatch,
  reflection and runtime imports are unresolved (disclosed in output)
- Test-file association is convention-based → reported as *candidates*, not
  confirmed coverage
- Sandbox validation returns `skipped` (not `passed`) when repo dependencies or
  tests can't be resolved — by design
- Impact analysis covers fetched files (bounded: 40 files, depth 3), not the
  entire repo graph
- Rate limiting and Telegram idempotency are **in-memory** — single instance only
- SQLite default DB is ephemeral on hosted platforms; use `DATABASE_URL`
- `test_ai_modification_live` depends on live OpenRouter quota/quality

## Future Enhancements

- JS/TS symbol-level analysis (AST via tree-sitter or ts-morph)
- Shared rate-limit/idempotency store (Redis) for horizontal scaling
- Webhook-driven CI checks on draft PRs
- Multi-file coordinated edits and patch-series export
- Plugin architecture for additional analyzers

## Documentation

| Document | Contents |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | service architecture & data flow |
| [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md) | annotated repo tree |
| [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md) | endpoint reference |
| [`docs/screenshots/`](docs/screenshots/) | UI screenshots index |
| [`DEPLOYMENT.md`](DEPLOYMENT.md) | Render + Vercel production guide |
| [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md) | latest benchmark scorecard |
| [`backend/.env.example`](backend/.env.example) | all environment variables |
| `docs/history/` | phase completion & audit reports |

## License

[MIT](LICENSE) — see the license file for terms.
