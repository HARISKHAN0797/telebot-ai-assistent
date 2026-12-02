# TeleBot - AI Repository Analysis Assistant

TeleBot helps developers understand, analyze and safely modify code repositories using natural language. It can be used from a web dashboard or from Telegram.

## Features
- **Repository analysis** - structure, file tree, import graph and blast-radius estimate for a change
- **Risk assessment** - rule-based plus ML risk scoring before any change is applied
- **AI code modification** - describe a change in plain English; an AI model (via OpenRouter) proposes it
- **Validation** - syntax checks and scoped runtime checks in a temporary sandbox directory
- **Approval gate, commit and rollback** - nothing is committed without approval, and changes can be rolled back
- **Telegram bot** - run the same workflow from chat
- **Private repository access** through a GitHub App (OAuth user authorization)

## Tech Stack
- **Frontend:** React, Vite, Tailwind CSS
- **Backend:** FastAPI (Python), SQLAlchemy
- **Database:** SQLite (created automatically in `database/`)
- **AI:** OpenRouter API

## Project Structure
```
.
├── backend/
│   ├── main.py            # FastAPI app and core routes
│   ├── app/
│   │   ├── api_dashboard.py   # Dashboard endpoints
│   │   ├── api_advanced.py    # Advanced / admin endpoints
│   │   ├── services/          # Business logic (AI, GitHub, Telegram, risk, commit...)
│   │   ├── schemas/           # Pydantic schemas
│   │   └── db/                # Database setup and models
│   ├── tests/             # pytest suite
│   ├── scripts/           # Benchmark runner
│   └── benchmarks/        # Benchmark tasks
├── frontend/              # React application
└── docs/                  # PRD, architecture, rules, phases, past audit reports (docs/history)
```

## Getting Started

### Prerequisites
- Python 3.10+
- Node.js 18+
- Git installed on your system

### 1. Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then fill in your own values
uvicorn main:app --reload
```
The API runs at http://localhost:8000 (interactive docs at `/docs`).

At minimum set `OPENROUTER_API_KEY`. Telegram and GitHub App settings are optional - see the comments in `backend/.env.example`.

### 2. Frontend
```bash
cd frontend
npm install
cp .env.example .env            # set VITE_API_URL if the backend is not on localhost:8000
npm run dev
```
The app runs at http://localhost:5173.

## Running Tests
```bash
cd backend
pip install -r requirements-dev.txt
pytest
```
Some `*_live*` tests call real external services and need valid API keys in `.env`.

## Configuration
All backend settings are environment variables - see `backend/.env.example`. Important ones:

| Variable | Purpose |
|---|---|
| `OPENROUTER_API_KEY` | AI provider key |
| `TELEBOT_API_KEY` | Protects modify / commit / rollback endpoints |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_SECRET_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS` | Telegram bot and webhook protection |
| `CORS_ALLOWED_ORIGINS` | Frontend origins allowed to call the API |

> **Security note:** if `TELEBOT_API_KEY`, `TELEGRAM_SECRET_TOKEN` or `TELEGRAM_ALLOWED_USER_IDS` are unset, the related endpoints are open. This is intended for local development only - set all three before deploying anywhere public.

## Documentation
- [`docs/prd.md`](docs/prd.md) - product requirements
- [`docs/architecture.md`](docs/architecture.md) - architecture
- [`docs/phases.md`](docs/phases.md) - development phases
- [`docs/rules.md`](docs/rules.md) - development rules
- [`docs/history/`](docs/history) - audit and phase reports from development

## License
MIT - see [LICENSE](LICENSE).
