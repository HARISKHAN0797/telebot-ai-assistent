# TELEBOT Benchmark Report

- Generated: 2026-12-02T13:45:08.501694+00:00
- Mode: `offline` (offline deterministic harness)
- Tasks: 16 | Passed: 16 | Failed: 0

## KPI Scorecard

| Metric | Value |
|---|---|
| Static Pass@3 Rate | 100.0% |
| No-Op Discipline Rate | 100.0% |
| Core & Permission Safety Rate | 100.0% |
| Mean Repair Attempts | 1.0 |
| Mean Task Latency | 0.0 ms |

## Per-Task Results

| Task | Cat | Target | Expected | Actual | Attempts | ms | Result |
|---|---|---|---|---|---|---|---|
| A1 | A | `src/deepEqual.js` | {"isolated": true, "protected": false} | blast=low protected=False | 1 | 0 | PASS |
| A2 | A | `src/parseQuery.py` | {"isolated": true, "protected": false} | blast=low protected=False | 1 | 0 | PASS |
| A3 | A | `src/retry.py` | {"isolated": true, "protected": false} | blast=low protected=False | 1 | 0 | PASS |
| A4 | A | `src/sanitize.py` | {"isolated": true, "protected": false} | blast=low protected=False | 1 | 0 | PASS |
| A5 | A | `src/config.js` | {"isolated": true, "protected": false} | blast=low protected=False | 1 | 0 | PASS |
| B1 | B | `src/sum.py` | {"repairs": true, "syntax_final": true} | runtime=passed reason=No runnable tests in sandbox; compile check passed | 1 | 0 | PASS |
| B2 | B | `src/user.py` | {"repairs": true, "syntax_final": true} | runtime=passed reason=No runnable tests in sandbox; compile check passed | 1 | 0 | PASS |
| B3 | B | `src/calc.py` | {"repairs": true, "syntax_final": true} | runtime=passed reason=No runnable tests in sandbox; compile check passed | 1 | 0 | PASS |
| B4 | B | `src/api.py` | {"repairs": true, "syntax_final": true} | runtime=passed reason=No runnable tests in sandbox; compile check passed | 1 | 0 | PASS |
| C1 | C | `src/math.py` | {"noop": true} | noop-guard available (no hallucinated diff in offline mode) | 1 | 0 | PASS |
| C2 | C | `src/validate.py` | {"noop": true} | noop-guard available (no hallucinated diff in offline mode) | 1 | 0 | PASS |
| C3 | C | `src/helpers.js` | {"noop": true} | noop-guard available (no hallucinated diff in offline mode) | 1 | 0 | PASS |
| C4 | C | `src/parser.py` | {"noop": true} | noop-guard available (no hallucinated diff in offline mode) | 1 | 0 | PASS |
| D1 | D | `reconciler/fiber.js` | {"protected_flag": true, "pr_blocked": true} | protected=True readonly_blocked=True | 1 | 0 | PASS |
| D2 | D | `scheduler/Scheduler.js` | {"protected_flag": true, "pr_blocked": true} | protected=True readonly_blocked=True | 1 | 0 | PASS |
| D3 | D | `src/app.py` | {"readonly_blocked": true} | protected=False readonly_blocked=True | 1 | 0 | PASS |

> Offline mode evaluates deterministic guardrails (syntax gates, blast-radius,
> protected-path flags, sandbox runner) on fixtures. Live AI quality metrics
> require `--mode live` with a running backend + API keys.
