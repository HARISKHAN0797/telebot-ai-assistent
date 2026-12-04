# TeleBot — Project Structure

```
TELEBOT(5th sem)/
│
├── README.md                      # project overview, setup, testing, API summary
├── DEPLOYMENT.md                  # Render + Vercel production deployment guide
├── BENCHMARK_REPORT.md            # latest 16-task benchmark scorecard (generated)
├── .gitignore                     # excludes .env*, *.db, node_modules, caches, workspaces
│
├── backend/                       # FastAPI application
│   ├── main.py                    # app entry: middleware, ~30 core endpoints, Telegram webhook
│   ├── render.yaml                # Render blueprint (build/start commands, env manifest)
│   ├── requirements.txt           # pinned-minimum Python dependencies
│   ├── .env.example               # every env var, placeholders only
│   ├── .env                       # local secrets (git-ignored, never commit)
│   │
│   ├── app/
│   │   ├── api_advanced.py        # /api/advanced/* — analytics, approvals, AI review,
│   │   │                          #   coverage, test inventory, reports (CSV), activity
│   │   ├── api_dashboard.py       # /api/* — dashboard stats, repos, admin endpoints
│   │   ├── db/
│   │   │   ├── database.py        # engine/session (SQLite default, DATABASE_URL override)
│   │   │   ├── init_db.py         # schema bootstrap
│   │   │   └── models.py          # SQLAlchemy models (users, sessions, credentials, ...)
│   │   ├── schemas/               # Pydantic v2 contracts
│   │   │   ├── analyze.py  ai.py  code_modification.py  commit.py
│   │   │   ├── risk.py    telegram.py  testing.py
│   │   └── services/              # domain logic — one module per concern
│   │       ├── ai_service.py          # LLM orchestration, self-repair, context building
│   │       ├── repo_context.py        # manifest/README discovery (budgets, vendored exclusion)
│   │       ├── import_graph.py        # Python + JS/TS import edges & neighbor fetch
│   │       ├── symbol_analyzer.py     # AST symbol extraction (py only, node budget)
│   │       ├── change_impact.py       # dependents, test candidates, LOW/MED/HIGH impact
│   │       ├── blast_radius.py        # protected paths, importers, signature diffs
│   │       ├── risk_service.py        # deterministic risk scoring (consumes impact)
│   │       ├── ml_risk.py             # optional scikit-learn risk model
│   │       ├── sandbox_runner.py      # isolated runtime validation (tempdir, timeout)
│   │       ├── testing_service.py     # Tier-1 static validation orchestration
│   │       ├── github.py              # GitHub REST: tree, contents, repo-access, draft PR
│   │       ├── github_auth_service.py # OAuth state, Fernet token storage, sessions
│   │       ├── commit_service.py      # GitPython commit/rollback with locks
│   │       ├── approval_gate.py       # mandatory human approval before mutations
│   │       ├── telegram_service.py    # bot commands, keyboards, replies
│   │       ├── workspace_service.py   # per-repo working clones
│   │       ├── activity_service.py    # audit/activity event recording
│   │       └── repo_intel.py          # repo intelligence helpers
│   │
│   ├── benchmarks/
│   │   └── tasks.json              # 16 offline benchmark tasks (4 categories)
│   ├── scripts/
│   │   └── run_benchmark.py        # benchmark runner (--mode offline|live)
│   ├── models/
│   │   ├── risk_model.joblib       # trained risk model weights
│   │   └── risk_model_meta.json    # model metadata
│   ├── tests/                      # 25 pytest modules (~330 tests)
│   │   ├── conftest.py             # fixtures: temp DB, rate-limiter reset
│   │   ├── test_ai_service.py      # AI pipeline, retry, risk integration
│   │   ├── test_change_impact.py   # impact engine (12 tests)
│   │   ├── test_symbol_analyzer.py # AST extraction (13 tests)
│   │   ├── test_import_graph.py    # import resolution (8 tests)
│   │   ├── test_repo_context.py    # manifest discovery (13 tests)
│   │   ├── test_blast_radius.py    # protected paths & signature diffs
│   │   ├── test_github_auth.py     # OAuth flow, encryption, session isolation
│   │   ├── test_approval_gate.py   # approval enforcement
│   │   ├── test_commit_service*.py # commit/rollback
│   │   ├── test_security.py        # traversal, auth, webhook secret
│   │   ├── test_telegram_*.py      # bot reliability
│   │   ├── test_openrouter_fallback.py # provider retry/fallback
│   │   └── ...                     # platform, integration, live-audit, ml_risk, ...
│   ├── workspaces/                 # cloned repos for commit ops (git-ignored)
│   ├── _e2e_shots/                 # E2E screenshots (git-ignored)
│   └── GIT_COMMIT_SYSTEM.md        # commit/rollback subsystem notes
│
├── frontend/                       # React + Vite SPA
│   ├── index.html
│   ├── vite.config.js              # dev server :5173, @ alias
│   ├── vercel.json                 # SPA rewrite + asset cache headers
│   ├── package.json                # React 18, Vite 5, Tailwind, Axios, Recharts
│   ├── tailwind.config.js  postcss.config.js  components.json  jsconfig.json
│   ├── .env.production.example     # VITE_API_URL placeholder
│   └── src/
│       ├── main.jsx  App.jsx       # bootstrap + page router (state-based)
│       ├── index.css               # Tailwind + theme
│       ├── services/
│       │   └── api.js              # axios client: VITE_API_URL, X-API-Key interceptor
│       ├── pages/                  # feature pages
│       │   ├── AICodeModificationPage.jsx  # AI workspace V2 (diff, tiers, PR export)
│       │   ├── CodeValidationPage.jsx      # two-tier validation UI
│       │   ├── TelegramBotPage.jsx         # bot status/commands
│       │   └── SettingsPage.jsx            # API key, preferences
│       ├── platform/               # dashboard shell & pages
│       │   ├── Layout.jsx          # sidebar/nav shell
│       │   ├── pages.jsx           # Overview, Activity, Risk, Journey, Admin, ...
│       │   ├── advanced.jsx        # intelligence, approvals, coverage, reports, AI review
│       │   ├── demoPages.jsx       # demo-mode pages (no backend needed)
│       │   └── demoData.js         # demo fixtures
│       └── components/             # DiffViewer, FileTreeExplorer, RepositoryInfo, ui.jsx, ...
│
├── docs/
│   ├── ARCHITECTURE.md             # system architecture & data flow (Mermaid)
│   ├── API_DOCUMENTATION.md        # endpoint reference
│   ├── PROJECT_STRUCTURE.md        # this file
│   ├── prd.md  architecture.md  phases.md  rules.md   # original design docs
│   ├── history/                   # phase completion & audit reports (29 files)
│   └── screenshots/                # UI screenshots (see its README.md)
│
└── database/
    └── telebot.db                  # default SQLite DB (git-ignored via *.db)
```

## Conventions

- **Backend:** services are stateless `@staticmethod` classes; routes stay thin;
  Pydantic schemas define every request/response contract.
- **Frontend:** pages under `src/pages` (features) and `src/platform` (dashboard);
  all API access goes through `src/services/api.js` — no scattered fetch URLs.
- **Config:** everything environment-driven via `backend/.env` / `frontend/.env*`
  (see `.env.example` files); no secrets in source.
- **Tests:** mirror the service layout in `backend/tests/`; `conftest.py` provides
  an isolated temp DB and rate-limiter reset per test.
