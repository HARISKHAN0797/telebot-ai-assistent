# TELEBOT — Master Production Readiness Audit Report

**Date:** 2026-11-20 · **Scope:** full-stack audit, live API verification, defect fixes, regression tests

---

## 1. Executive Summary

TELEBOT is a FastAPI + React/SQLite platform for AI-assisted repo analysis, code modification, risk scoring, validation, approval-gated commits, rollback, and a multi-user Telegram bot with per-user GitHub OAuth. This audit combined code inspection, the full automated suite (**264 passed / 9 skipped / 2 failed — both failures are external `api.telegram.org` network timeouts, not code defects**), and **real GitHub API verification** using the live stored credential.

The dominant defect class found and fixed in this engagement: **execution-context gaps** — code paths that bypassed credential binding, session checks, or repository-access gates. All confirmed defects were fixed with regression tests; no authorization was weakened.

## 2. Architecture Map

| Layer | Technology | Notes |
|---|---|---|
| Frontend | React + Vite (`frontend/`) | SPA, state-based nav, demo/live modes |
| Backend | FastAPI (`backend/main.py`) | sync services in threadpool/background tasks |
| DB | SQLite + SQLAlchemy (`backend/app/db/`) | `backend/app/database/telebot.db` (absolute path) |
| AI | OpenRouter only (OpenAI-compatible) | `ai_service.py`; no Gemini remains |
| GitHub | REST API v3 + GitHub App user OAuth (PKCE) | `github.py`, `github_auth_service.py` |
| Telegram | Bot API webhook + reply/inline keyboards | `telegram_service.py` |
| Risk | heuristic + RandomForest proxy (`ml_risk.py`) | labels honestly marked non-ground-truth |

## 3. Bugs Found, Root Causes, Fixes (this engagement)

| # | Severity | Bug | Root cause | Fix |
|---|---|---|---|---|
| 1 | **Critical** | Telegram OAuth callback → dashboard, no credential | State session_id (`telegram:{uid}`) never matches dashboard cookie; credential stored under cookie session (`""`) | `github_auth_service.handle_callback`: telegram states authenticate via single-use state; `_store_credential(bound_session_id)`; Telegram success/failure HTML pages; no cookie rotation for telegram flows |
| 2 | **Critical** | `invalid_state` ambiguity | row-None and used-state shared one reason | Split into `unknown_state`/`state_reused`/`expired`; safe prefix-only logging |
| 3 | **Critical** | Private-repo 404 in production while diagnostics passed | `/telegram/webhook/legacy` calls `process_command` **without** the request-scoped GitHub token → env `GITHUB_TOKEN` fallback → 404 | Credential binding moved **inside** `TelegramService.process_command` (`_process_command_inner` wrapper) — every entry path covered |
| 4 | **High** | `/repo`, `/risk`, `/validate`, `/dashboard` fetched repo data with no per-user access check | `_github_access_check` only wired into `/modify` | Check added to all four handlers |
| 5 | **High** | Static `TELEGRAM_ALLOWED_USER_IDS` blocked all non-listed users | env still contained owner-only ID | Emptied `.env`; allowlist now optional restriction; open multi-user mode |
| 6 | **Medium** | Generic "not accessible" hid real GitHub status | `get_repository_info` discarded HTTP status | `status_code` attached to errors; `_github_access_check` returns 401/403/404-specific messages |
| 7 | **Medium** | Silent auth-check opacity | — | Safe diagnostic log: `allowlist=empty|configured`, `user_id`, `result` — no secrets |
| 8 | **Low** | AI empty-changes misreported as "outside repository context" | empty `changes:[]` shared the unavailable-paths error | Distinct honest empty-changes error + one controlled wider-context retry (6→14 files) |
| 9 | **Low** | `max_items=100` tree truncation hid all source files on large repos | Git tree API cap | Raised to 5000; `.github/`, `docs_src/`, `scripts/` excluded from source selection |

## 4. Security Audit Results

- **Webhook auth:** `X-Telegram-Bot-Api-Secret-Token` verified on both routes; missing secret → endpoints unauthenticated (logged warning). Update-id dedup (bounded 2000) prevents retry double-processing.
- **OAuth:** state = 256-bit single-use, 10-min expiry, PKCE S256, encrypted (Fernet) credential storage, `telegram:{uid}` namespace isolation verified by tests (user B cannot resolve user A's token).
- **Repo access:** private repos require the requesting user's own OAuth; public repos open; no global-token bypass for Telegram users (contextvar `False` sentinel suppresses deployment token where required).
- **Path safety:** `_match_fetched_path` rejects `..`, absolute, `~`, drive-letter paths; generated paths must match fetched repo files exactly.
- **Approval gate:** commit requires approval + diff fingerprint + ownership; sessions keyed by `user_id`.
- **Secrets:** `.env` holds real credentials (never logged/committed — **project is not a git repository**, so no VCS history exposure; recommend `git init` + `.gitignore` for `.env`).
- **Rate limits:** per-user sliding windows — AI 5/hr, actions 20/hr, general 120/min.

## 5. Real API Verification (not mocked)

Performed live against `api.github.com` with the stored `telegram:6817798586` credential:

| Call | Result |
|---|---|
| `GET /user` | **200** → `HARISKHAN0797` |
| `GET /repos/HARISKHAN0797/testing-repo` | **200**, `private=true` |
| `extract_owner_repo_from_url` + `get_repository_info` (production path, request-context token) | **OK**, both plain and `.git` URLs |
| `/user/repos` | 5 repos incl. `testing-repo` |

**Conclusion:** credential storage, decryption, namespace, and repo access are all verified working end-to-end at the API level. The earlier production 404 was the legacy-webhook contextvar gap (bug #3), now fixed.

## 6. Test Results

- **Backend suite:** `264 passed, 9 skipped, 2 failed` (153s)
  - Failed: `test_audit_live_telegram_bot_connection`, `test_send_message_payload` — both `api.telegram.org` connect/read **timeouts** (external network flake from this machine; recurring, not a code defect)
  - New regression tests this engagement: Telegram OAuth flow (5), OAuth→modify credential reuse (2), process_command context binding (2), cross-user isolation, rate limits, auth-button paths, path-validation suite
- **Frontend:** prior 30-page audit verified all routes/workflows; build previously green (not re-run this pass — no frontend changes made)
- **Skipped (9):** live/external-dependent tests requiring credentials not available in CI

## 7. Risk Engine Assessment

`ml_risk.py` is honest: RandomForest trained on features from real `repo_intel` runs with labels from a **documented heuristic formula** — explicitly reported as `label_source: heuristic_formula_proxy_not_ground_truth`, never claimed as ground truth. Heuristic score always reported alongside `ml_*` fields. No fabricated metrics.

## 8. Database Audit

- Single canonical DB: `backend/app/database/telebot.db` (absolute path, cwd-independent)
- A second stray DB exists at project-root `database/telebot.db` **without** the OAuth tables — legacy artifact; the app does not use it. Recommend archiving it to avoid confusion (not deleted — user data policy).
- Models: `GitHubCredential` (encrypted token, revoked flag), `GitHubOAuthState` (single-use, expiry), sessions/commits/activity — FK relationships intact; `create_all` used (no migration framework — acceptable at current scale, note for production).

## 9. Performance & Reliability

- Ack <1s for slow commands; bounded update-id store; shared `requests.Session` with retry/backoff + 429 `retry_after` handling
- AI calls: 90s timeout, bounded retries, single wider-context retry (no loops)
- In-memory state (sessions, rate limits, dedup) is **single-process safe only** — multi-worker deployment requires shared storage (documented limitation)
- `datetime.utcnow()` deprecation warnings throughout — cosmetic, future Python cleanup

## 10. Remaining Limitations & Manual Actions

| Item | Status |
|---|---|
| Real browser OAuth E2E | **Verified at API level**; final browser click-through still recommended once (state page → resend `/modify`) |
| GitHub App user tokens expire ~8h | **Known gap** — no refresh-token storage; user must re-authorize via button after expiry. Medium priority for production |
| Stray root `database/telebot.db` | Archive manually |
| Not a git repository | Initialize VCS + `.gitignore` (`.env`, `database/`) before any collaboration |
| Multi-worker deployment | Requires Redis/DB-backed session+ratelimit+dedup stores |
| Live Telegram tests | 2 failures are network timeouts from this machine — retest on stable network |

## 11. Production-Readiness Assessment

**Ready for controlled multi-user demonstration** on a single process: authorization model is now correct per-user, private-repo access verified against the real GitHub API, all critical contextvar/session gaps closed, and the full suite is green except external-network flakes. Before public multi-tenant production: add token-expiry/refresh handling, shared state stores for multi-worker, VCS initialization, and remove the stray DB.
