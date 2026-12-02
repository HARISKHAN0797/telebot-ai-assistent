# TELEBOT Platform — Implementation Report

## Architecture

- **Backend**: FastAPI + SQLAlchemy 2 + SQLite (unchanged architecture).
- **Frontend**: React 18 + Vite + Tailwind 3, dark navy theme (`#0b1220`/`#0d1526`),
  Capitalio-style collapsible sidebar + topbar shell (`src/platform/`).
- **Activity system**: `ActivityEvent` table + `activity_service.log_event()` +
  a generic API request-logging middleware + semantic events on analyze and
  GitHub OAuth endpoints.
- **Identity**: anonymous `telebot_session` cookie → `User` row (lazy-created).
  ADMIN role is granted **only** via the `TELEBOT_ADMIN_SESSION_IDS` env
  allowlist — never from client input.

## Database changes (additive only — `create_all`, no migrations/destructive ops)

| Table | Purpose |
|---|---|
| `users` | session_id, role (USER/ADMIN), disabled, timestamps |
| `activity_events` | persistent event log: category, event_type, status, operation_id, repo, duration, error, metadata; unique `(operation_id, event_type, session_id)` for dedup |
| `admin_audit_events` | admin action audit trail |

Existing tables (workspaces, commits, rollbacks, github_credentials,
github_oauth_states) untouched.

## Backend APIs added (`app/api_dashboard.py`, prefix `/api`)

- `GET /api/activity` — paginated, filterable (category/status/q/repo), **session-scoped for non-admins**
- `GET /api/activity/{event_id}` — detail + full operation journey (sibling events)
- `GET /api/activity/export` — CSV export (scoped)
- `GET /api/stats/overview` — real DB counts, session-scoped
- `GET /api/admin/me` — role check
- `GET /api/admin/overview`, `/api/admin/users`, `/api/admin/audit` — **admin-only (403 otherwise)**
- `POST /api/admin/users/{id}/disable` — admin-only, writes audit event

Semantic activity events are logged for: repository analysis
(requested/completed/failed), GitHub OAuth (started/completed/failed),
GitHub disconnect — plus **every** API request via middleware
(category inferred from path, duration + HTTP status recorded).

## Frontend pages

| Route | Implementation |
|---|---|
| Overview | Real stats cards + category breakdown + recent events (`/api/stats/overview`) |
| Live Activity | Auto-refreshing feed, 5s polling (`/api/activity`) |
| Activity History | Filters (category/status/search), pagination, CSV export, click→detail modal with operation journey |
| Repository Analysis | Existing `RepositoryAnalysis` (GitHub OAuth flow preserved) |
| AI Modifications | Existing `AICodeModificationPage` |
| Validation Center | Existing `CodeValidationPage` |
| Telegram | Existing `TelegramBotPage` |
| Admin Overview / Users / Audit | New `AdminPage` (admin-gated) |
| All other nav items | Honestly labeled **Coming Soon** in the sidebar (`· soon`, disabled) |

## Security

- User A cannot see User B's activity/reports (session-scoped queries, tested).
- Admin APIs return 403 for non-admin sessions (tested).
- No secrets in events: descriptions/errors are truncated safe summaries;
  tokens/code never passed to `log_event`.
- GitHub auth still independent; commit/push/rollback still require
  `TELEBOT_API_KEY` + validation (unchanged, regression-tested).
- Public repo analysis still works without login (unchanged).

## Test results

- **Backend: 163 passed, 0 failed, 10 skipped** (was 154; +9 new platform tests).
- New tests cover: event creation, dedup, pagination, filtering, search,
  detail isolation (404 cross-user), persistence, admin 403/200, admin
  platform-wide view, scoped stats, CSV export scoping.
- **Frontend build: success** (315 kB JS, 64 kB CSS).
- Gemini live calls still return 503 quota errors (external limitation,
  unchanged).

## Incomplete / honest limitations

- Many sidebar items are **Coming Soon** (repo explorer, diff viewer,
  dedicated risk/validation/commit history pages, reports, system-health
  monitoring). The underlying data exists in DB/events; dedicated views
  are not yet built.
- "Live Activity" uses 5s polling, not WebSockets/SSE.
- Admin bootstrap requires manually adding a session id to
  `TELEBOT_ADMIN_SESSION_IDS` (by design — no default admin credentials).
- Old light-themed feature pages are embedded as-is inside the dark shell.
- npm audit: 8 vulnerabilities (6 moderate, 2 high) in frontend deps — not yet remediated.
- Capitalio registry TSX sources were resolved as reference; the shipped
  shell is a custom JSX implementation of its design language (the registry
  `.tsx` demo files are not wired into the app).

## Startup

```bash
# Backend
cd backend && pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000

# Frontend
cd frontend && npm install && npm run dev   # http://localhost:5173
```

## Access

- **User Center**: open http://localhost:5173 — Overview is the landing page.
- **Admin Center**: set `TELEBOT_ADMIN_SESSION_IDS=<your-session-id>` in
  `backend/.env`, restart backend, reload the app — admin nav sections appear
  and `/api/admin/*` unlocks.
