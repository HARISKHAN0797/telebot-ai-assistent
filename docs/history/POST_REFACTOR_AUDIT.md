# TELEBOT — POST-REFACTOR AUDIT (OpenRouter Sole Provider)
Date: 2026-11-20 · Scope: Gemini removal refactor verification

## 1. Failure investigation — exact root causes

### test_ai_modification_live::test_generate_modification — FAIL (external provider quality)
Full trace captured. Chain of events:
1. OpenRouter attempt 1 returned `content=None` → `len(None)` TypeError (fixed: `or ""` guard added at ai_service.py:343,603).
2. Fallback `_call_openrouter_api` succeeded — model returned valid JSON — but **all generated changes targeted file paths not among the 5 files fetched** from `psf/requests` → path-validation guard correctly dropped them → `ValueError: all changes targeted files outside the repository`.
3. Test's skip-filter only matches quota/"openrouter"/"failed to generate" strings; this validation error is re-raised → FAIL.

**Root cause: OpenRouter free model (`cohere/north-mini-code:free`) hallucinated file paths.** Application logic (path validation, JSON parsing, error propagation) worked exactly as designed — it refused to emit code for unfetched files. Not an app defect; provider-quality limitation. Test is live/external by design and was not weakened.

### test_429_daily_quota_exhausted_no_retry + test_generate_code_changes_daily_quota_exhausted_no_retry — FIXED
Expected `RESOURCE_EXHAUSTED` token in error message; refactor's new message dropped it. Restored `(RESOURCE_EXHAUSTED)` in quota error string. Both pass now.

### test_telegram_keyboard_live — FLAKY (external)
Failed once in full suite, **passed on isolated rerun** and in the final full run. Telegram API timing flake, unrelated to refactor.

## 2. Final counts
**218 passed / 9 skipped / 1 failed** (was 215/9/2+1 flaky). The only failure is the live-provider test above. Frontend build: PASS (382.84 kB).

## 3. OpenRouter integration verified
- `ai_service.client` = OpenRouter client; `openrouter_client = client` alias.
- `_call_ai_api` (repo analysis) and `_call_ai_api_for_code_generation` (code gen) → OpenRouter, `OPENROUTER_MODEL`, bounded retries (3, exp backoff), timeout `OPENROUTER_REQUEST_TIMEOUT` (90s).
- `review_code()` → `_call_openrouter_api` only; raises ValueError on failure → caller uses labelled `static_review` fallback.
- Telegram `/modify` → `AIService.analyze_modification` + `generate_code_modification` → OpenRouter.
- Risk explanations: `assess_modification_risk` is deterministic keyword heuristics — no LLM, unchanged.

## 4. Gemini removal verified
- Zero `gemini`/`GEMINI` refs in `backend/app`, `main.py`, `tests`, `frontend/src`, `requirements.txt`, `.env.example` (only hit: binary telebot.db history + historical .md reports).
- No Gemini SDK was ever in requirements (OpenAI SDK used for both providers) — nothing to uninstall.
- Real `.env` untouched; `GEMINI_API_KEY` remains harmlessly inert.

## 5. Error/fallback honesty
- Provider failure → clear `ValueError` (quota, timeout, auth, invalid JSON all distinct messages). No mock output presented as AI.
- `local_fallback` provider explicitly tagged (`provider:"local_fallback"`, `fallback_used:true`, `model:null`) for `analyze_modification` only; `generate_code_changes`/`generate_code_modification` raise instead of faking.
- AI review falls back to `static_review` — explicitly labelled, not masqueraded as AI.

## 6. Security unchanged
Approval gate (`approval_gate.py`), diff-hash verification, atomic commit claim, session isolation, API-key enforcement, Telegram allowlist/webhook secret, path-traversal guards — all untouched; full suite (incl. approval-gate and security tests) passes.

## 7. Files changed this refactor
`app/services/ai_service.py`, `app/schemas/ai.py`, `app/schemas/code_modification.py`, `.env.example`, `tests/test_openrouter_fallback.py` (rewritten), `tests/test_ai_service.py`, `tests/test_ai_modification_live.py`, `tests/test_security.py`, `tests/test_integration.py`, `frontend/src/pages/AICodeModificationPage.jsx`, `frontend/src/services/api.js`, `frontend/src/platform/demoData.js`.

## 8. Remaining limitations
- Free OpenRouter model quality: may return changes for unfetched files → validation rejects (correct but means occasional live-test/demo failures). Consider a stronger `OPENROUTER_MODEL` for demos.
- `content=None` responses now handled, but empty-content is classified permanent → single fallback retry then clear error.
- `analyze_modification` returns `local_fallback` on provider failure (labelled) — dashboard repo-analysis still works offline, but it's keyword heuristics, not AI.
- Historical .md reports still mention Gemini (documentation of past states, not config).
