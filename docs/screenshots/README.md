# Screenshots

UI captures for documentation and portfolio use. All files below **exist** in this
directory — they were captured from the running application, not generated.

| File | Screen | Shows |
|---|---|---|
| `dashboard-overview.png` | Overview Command Center | real-data KPIs, workflow pipeline, repo intelligence, activity timeline |
| `repository-explorer.png` | Repository Explorer | GitHub repo file tree + metadata |
| `risk-assessment.png` | Risk Analysis | deterministic + ML risk output, factor breakdown |
| `ai-code-modification.png` | AI Code Modification workspace | two-column layout, repo badges, DiffViewer, Tier-1/Tier-2 validation, blast-radius & repair badges, draft-PR gating |
| `code-validation.png` | Code Validation | static + sandboxed runtime validation results |
| `approvals.png` | Approval Center | pending modifications awaiting human decision |
| `reports.png` | Reports | aggregated activity/usage report + CSV export |
| `telegram-bot.png` | Telegram Bot | bot command interface / status |

## How they were captured

With both services running locally:

```bash
cd backend && uvicorn main:app --port 8000
cd frontend && npm run dev
```

Then open `http://localhost:5173` and capture each dashboard page at 1440×900.
For the Telegram screen, screenshot the chat with the bot after `/start`.

## Refreshing

Re-capture after major UI changes and overwrite the files (same names) so README
and docs links stay valid. Do not commit screenshots of real secrets — the app
never renders API keys, so standard captures are safe.
