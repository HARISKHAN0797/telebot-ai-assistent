# TELEBOT — Production Deployment Guide

Targets: **Frontend → Vercel**, **Backend → Render**.

```
Browser ──► Vercel (React/Vite static SPA)
                │  VITE_API_URL
                ▼
            Render (FastAPI + uvicorn)
                ├──► GitHub API / GitHub App OAuth
                ├──► OpenRouter API
                ├──► Telegram webhook (POST /telegram/webhook)
                └──► Postgres (recommended) or SQLite (ephemeral)
```

---

## 1. Backend — Render

Render reads `backend/render.yaml` automatically if you use **Blueprint** deploy;
otherwise create a **Web Service** manually with these settings:

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Root directory | `backend` |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` |

### Environment variables (Render dashboard → Environment)

Secrets (never commit real values):

```
OPENROUTER_API_KEY=...
GITHUB_TOKEN=...                  # optional PAT fallback
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
TELEGRAM_SECRET_TOKEN=...         # REQUIRED - protects /telegram/webhook
TELEGRAM_ALLOWED_USER_IDS=...     # optional restriction
TELEBOT_API_KEY=...               # protects /ai/modify, /commit/* etc.
GITHUB_APP_CLIENT_ID=...
GITHUB_APP_CLIENT_SECRET=...
GITHUB_TOKEN_ENCRYPTION_KEY=...   # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
DATABASE_URL=...                  # see Database section
```

Non-secret configuration:

```
BACKEND_PUBLIC_URL=https://<your-service>.onrender.com
FRONTEND_URL=https://<your-app>.vercel.app
CORS_ORIGINS=https://<your-app>.vercel.app
SESSION_COOKIE_SAMESITE=none      # REQUIRED for cross-site cookie flow
OPENROUTER_MODEL=deepseek/deepseek-chat
OPENROUTER_REQUEST_TIMEOUT=90
```

> **`SESSION_COOKIE_SAMESITE=none` is mandatory** in production. The session
> cookie carries the GitHub OAuth identity; `SameSite=Lax` cookies are not sent
> on cross-site credentialed requests (vercel.app → onrender.com), which would
> silently break GitHub connect. `Secure` is set automatically on HTTPS.

### Database

- **Recommended:** Render Postgres (or Neon/Supabase free Postgres). Set
  `DATABASE_URL=postgresql://user:pass@host:5432/telebot`. The engine now only
  passes `check_same_thread` for SQLite URLs, so Postgres works out of the box.
- **SQLite fallback:** works but the file lives on Render's ephemeral disk —
  all data (sessions, OAuth credentials, audit logs) is wiped on every redeploy
  or restart. Fine for a demo, not for real use.

### Single instance only

The rate limiter and Telegram update-idempotency store are **in-memory**.
Run exactly **one** web service instance / one uvicorn worker. Do not scale to
multiple instances without a shared store (Redis) — documented limitation.

---

## 2. Frontend — Vercel

`frontend/vercel.json` already contains the SPA rewrite and asset caching.

1. Import the repo in Vercel → set **Root Directory** to `frontend`.
2. Framework preset: **Vite** (auto-detected).
3. Build command `vite build`, output `dist` (defaults are correct).
4. Environment variable:

```
VITE_API_URL=https://<your-service>.onrender.com
```

> `VITE_API_URL` is inlined into the JS bundle at build time — it is **not** a
> secret (it is a public URL). Never put API keys in `VITE_*` vars; the app
> keeps `TELEBOT_API_KEY` in sessionStorage only.

---

## 3. GitHub App OAuth callback

In your GitHub App settings (https://github.com/settings/apps):

- **Callback URL** must exactly match:
  `https://<your-service>.onrender.com/github/auth/callback`
  (i.e. `${BACKEND_PUBLIC_URL}/github/auth/callback`)
- **Frontend URL** env var points the post-auth redirect back to Vercel.

---

## 4. Telegram webhook

TELEBOT uses webhook mode only (no polling). After the backend is live:

```bash
curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://<your-service>.onrender.com/telegram/webhook",
    "secret_token": "<TELEGRAM_SECRET_TOKEN>",
    "allowed_updates": ["message"]
  }'
```

Verify:

```bash
curl "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/getWebhookInfo"
```

The backend verifies `X-Telegram-Bot-Api-Secret-Token` against
`TELEGRAM_SECRET_TOKEN`; without it the endpoint logs a warning and accepts
unauthenticated requests — always set it in production.

---

## 5. Post-deploy verification checklist

- [ ] `GET https://<backend>/health` → 200
- [ ] Frontend loads from Vercel; browser devtools shows API calls to the Render URL (no localhost)
- [ ] `POST /telegram/webhook` rejects requests without the secret token (401/403)
- [ ] GitHub connect flow: OAuth redirect → callback → session cookie set → returns to frontend `/?github=connected`
- [ ] AI Code Modification page: generate changes, view impact/risk, Create Draft PR on a repo you own
- [ ] Telegram: send `/start` to the bot → reply received

---

## Local development (unchanged)

```bash
cd backend && uvicorn main:app --reload --port 8000
cd frontend && npm run dev
```

Defaults (`CORS_ORIGINS`, `SESSION_COOKIE_SAMESITE=lax`, `BACKEND_PUBLIC_URL`,
`FRONTEND_URL`) all point at localhost, so no env changes are needed locally.
