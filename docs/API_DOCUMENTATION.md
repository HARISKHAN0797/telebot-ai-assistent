# TeleBot — API Documentation

Base URL: `http://localhost:8000` (dev) · interactive docs at `/docs` (Swagger UI).

## Authentication

| Mechanism | Applies to | How |
|---|---|---|
| `X-API-Key` or `Authorization: Bearer <key>` | `/ai/modify`, `/repository/modify`, `/commit/*`, `/benchmark/latest`, admin endpoints | value = `TELEBOT_API_KEY` env |
| Session cookie | `/github/*` user-authenticated flows | HttpOnly cookie set by OAuth callback |
| `X-Telegram-Bot-Api-Secret-Token` | `/telegram/webhook*` | value = `TELEGRAM_SECRET_TOKEN` env |
| Admin session | `/api/admin/*` | session id listed in `TELEBOT_ADMIN_SESSION_IDS` |

When `TELEBOT_API_KEY` is unset, protected endpoints run unauthenticated
(development mode) — always set it in production.

## Core endpoints (`main.py`)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/` | — | service info |
| GET | `/health`, `/healthz` | — | liveness probes |
| POST | `/analyze` | — | repository analysis → `RepositoryAnalysisResponse` |
| POST | `/repository/tree` | — | file tree → `RepositoryTreeResponse` |
| POST | `/risk/analyze` | — | risk assessment → `RiskResponse` |
| POST | `/ai/modify` | API key | legacy AI modification → `AIResponse` |
| POST | `/repository/modify` | API key | **full pipeline** → `CodeModificationResponse` (diff, impact_analysis, risk, validation tiers, repair history) |
| POST | `/test/validate` | — | two-tier validation → `ValidationResponse` |
| POST | `/commit/create` | API key + approval | create git commit → `CommitResponse` |
| GET | `/commit/history` | — | commit audit trail |
| POST | `/commit/rollback` | API key + approval | rollback commit → `RollbackResponse` |
| GET | `/benchmark/latest` | API key | latest benchmark report (markdown) |

## GitHub endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/github/auth/config` | — | OAuth config status (client id configured?) |
| POST | `/github/auth/start` | — | begin OAuth → returns authorize URL |
| GET | `/github/auth/callback` | state cookie | OAuth callback → sets session cookie, redirects to frontend |
| GET | `/github/auth/status` | session | connection status for current session |
| POST | `/github/auth/disconnect` | session | revoke stored credential |
| GET | `/github/repo-access` | session/PAT | `{permissions{pull,push,admin}, default_branch, latest_commit_sha}` |
| POST | `/github/create-draft-pr` | session + `push` | creates `telebot/fix-*` draft PR; **403** on read-only repos |

## Telegram endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/telegram/webhook` | secret token | real Telegram `Update` format; returns 200 fast, processes in background |
| POST | `/telegram/webhook/legacy` | secret token | legacy `TelegramCommandRequest` format |
| GET | `/telegram/status` | — | bot configuration status |
| GET | `/telegram/test` | — | send a test message to `TELEGRAM_CHAT_ID` |

## Dashboard API (`/api/*`, `api_dashboard.py`)

| Method | Path | Description |
|---|---|---|
| GET | `/api/stats/overview` | dashboard KPI stats |
| GET | `/api/repos` | analyzed repositories |
| GET | `/api/activity` | activity feed |
| GET | `/api/activity/export` | activity export |
| GET | `/api/activity/{event_id}` | single activity event |
| GET | `/api/admin/me` | current session role |
| GET | `/api/admin/overview` | admin overview (admin) |
| GET | `/api/admin/users` | user management (admin) |
| GET | `/api/admin/audit` | admin audit logs (admin) |
| POST | `/api/admin/users/{user_id}/disable` | disable user (admin) |

## Advanced API (`/api/advanced/*`, `api_advanced.py`)

| Method | Path | Description |
|---|---|---|
| GET | `/api/advanced/notifications` | system notifications |
| GET | `/api/advanced/failures` | failure investigation feed |
| GET | `/api/advanced/analytics` | usage analytics |
| GET | `/api/advanced/ai-usage` | AI request usage stats |
| GET | `/api/advanced/security-trends` | security event trends |
| GET | `/api/advanced/health` | subsystem health |
| GET | `/api/advanced/approvals` | pending/decided approvals |
| GET | `/api/advanced/rollback-recommendations` | rollback suggestions |
| GET | `/api/advanced/coverage` | test coverage estimates |
| GET | `/api/advanced/compare` | modification comparison |
| GET | `/api/advanced/intelligence` | codebase intelligence summary |
| GET | `/api/advanced/impact` | impact analysis results |
| GET | `/api/advanced/architecture` | architecture summary |
| GET | `/api/advanced/review` | static code review findings |
| POST | `/api/advanced/review-ai` | AI-assisted code review |
| GET | `/api/advanced/ml-risk` | ML risk model output |
| GET | `/api/advanced/graph` | dependency graph data |
| GET | `/api/advanced/path` | file-path lookup |
| GET/POST | `/api/advanced/modifications` | modification records / create |
| POST | `/api/advanced/modifications/{id}/decision` | approve/reject a modification |
| GET | `/api/advanced/test-inventory` | discovered test files |
| GET | `/api/advanced/report` | aggregated report (JSON) |
| GET | `/api/advanced/report.csv` | report CSV export |

## Response conventions

- Errors: FastAPI `HTTPException` → `{"detail": "..."}` with appropriate status
  (400 validation, 401/403 auth, 429 rate limit, 502/503 upstream AI/GitHub).
- `CodeModificationResponse` includes: `preview` (unified diff), `all_changes`,
  `impact_analysis` (direct/indirect files, candidate tests, `impact_level`,
  `counts`, `limitations`), `risk_level`/`risk_score`/`reasons`/`recommendations`,
  `syntax_issues`, `repair_history`, `attempt_count`, `provider`, `model`,
  `fallback_used`, `signature_changes`, `blast_radius`.
- Validation statuses are honest: `passed` / `failed` / `skipped` (+`skip_reason`).
