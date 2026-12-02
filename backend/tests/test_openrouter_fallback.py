"""OpenRouter provider tests — sole external AI provider, all calls mocked."""
import json
import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock

import app.services.ai_service as ai


VALID_JSON = json.dumps({
    "target_files": ["app.py"],
    "reasoning": "r",
    "modification_summary": "s",
    "changes": [{"file": "app.py", "line": 1, "old": "a", "new": "b"}],
})


def _resp(content):
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=content))])


def _client(side_effect=None, content=VALID_JSON):
    c = MagicMock()
    if side_effect:
        c.chat.completions.create.side_effect = side_effect
    else:
        c.chat.completions.create.return_value = _resp(content)
    return c


FC = {"app.py": "print('hi')"}


def _patch(monkeypatch, client):
    monkeypatch.setattr(ai, "client", client)
    monkeypatch.setattr(ai, "openrouter_client", client)
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)


def test_ai_api_success(monkeypatch):
    c = _client()
    _patch(monkeypatch, c)
    out = ai.AIService._call_ai_api("add logging", FC)
    assert out["target_files"] == ["app.py"]
    assert out["_provider"] == "openrouter"
    assert out["_model"] == ai.OPENROUTER_MODEL
    kw = c.chat.completions.create.call_args.kwargs
    assert kw["model"] == ai.OPENROUTER_MODEL


def test_ai_api_retries_transient_503(monkeypatch):
    c = _client(side_effect=[Exception("503 Service Unavailable"), _resp(VALID_JSON)])
    _patch(monkeypatch, c)
    out = ai.AIService._call_ai_api("x", FC)
    assert out["target_files"] == ["app.py"]
    assert c.chat.completions.create.call_count == 2


def test_ai_api_gives_up_after_max_retries(monkeypatch):
    c = _client(side_effect=Exception("503 Service Unavailable"))
    _patch(monkeypatch, c)
    with pytest.raises(ValueError):
        ai.AIService._call_ai_api("x", FC)
    assert c.chat.completions.create.call_count <= 4  # bounded retries + fallback attempt


def test_ai_api_auth_error_no_retry_fallback(monkeypatch):
    c = _client(side_effect=Exception("401 Unauthorized API_KEY_INVALID"))
    _patch(monkeypatch, c)
    with pytest.raises(ValueError):
        ai.AIService._call_ai_api("x", FC)
    assert c.chat.completions.create.call_count == 1


def test_ai_api_invalid_json_rejected(monkeypatch):
    _patch(monkeypatch, _client(content="not json at all"))
    with pytest.raises(ValueError):
        ai.AIService._call_ai_api("x", FC)


def test_ai_api_json_fence_stripped(monkeypatch):
    _patch(monkeypatch, _client(content="```json\n" + VALID_JSON + "\n```"))
    out = ai.AIService._call_ai_api("x", FC)
    assert out["target_files"] == ["app.py"]


def test_ai_api_empty_content_rejected(monkeypatch):
    _patch(monkeypatch, _client(content="   "))
    with pytest.raises(ValueError):
        ai.AIService._call_ai_api("x", FC)


def test_ai_api_timeout_error(monkeypatch):
    _patch(monkeypatch, _client(side_effect=ai.APITimeoutError(request=MagicMock())))
    with pytest.raises(ValueError):
        ai.AIService._call_ai_api("x", FC)


def test_ai_api_not_configured(monkeypatch):
    monkeypatch.setattr(ai, "client", None)
    monkeypatch.setattr(ai, "openrouter_client", None)
    with pytest.raises(ValueError):
        ai.AIService._call_ai_api("x", FC)


def test_code_generation_path_uses_openrouter(monkeypatch):
    c = _client(content=json.dumps({
        "reasoning": "r", "changes": [
            {"file": "app.py", "line": 1, "old": "a", "new": "b"}]}))
    _patch(monkeypatch, c)
    out = ai.AIService._call_ai_api_for_code_generation("x", FC, ["app.py"])
    assert out["changes"][0]["file"] == "app.py"
    assert c.chat.completions.create.call_args.kwargs["model"] == ai.OPENROUTER_MODEL


def test_is_provider_failure_classification():
    assert ai._is_provider_failure("OpenRouter API daily request quota exceeded (RESOURCE_EXHAUSTED)")
    assert ai._is_provider_failure("503 Service Unavailable")
    assert ai._is_provider_failure("timed out after 60s")
    assert not ai._is_provider_failure("Invalid OpenRouter API key. Please check your OPENROUTER_API_KEY")
    assert not ai._is_provider_failure("OpenRouter API permission denied")
    assert not ai._is_provider_failure("Invalid request to OpenRouter API")
    assert not ai._is_provider_failure("OpenRouter model 'x' not found")


def test_provider_metadata_tagged_openrouter(monkeypatch):
    _patch(monkeypatch, _client())
    out = ai.AIService._call_ai_api("add logging", FC)
    assert out["_provider"] == "openrouter"
    assert out["_model"] == ai.OPENROUTER_MODEL


def test_provider_metadata_local_fallback():
    out = ai.AIService._analyze_modification_fallback(
        "https://github.com/o/r", "add email validation")
    assert out["provider"] == "local_fallback"
    assert out["fallback_used"] is True


def test_review_code_openrouter_success(monkeypatch):
    c = _client(content='{"summary":"ok","score":80,"findings":[]}')
    monkeypatch.setattr(ai, "openrouter_client", c)
    out = ai.AIService.review_code("review this")
    assert out["_provider"] == "openrouter" and out["score"] == 80
    assert c.chat.completions.create.call_args.kwargs["model"] == ai.OPENROUTER_MODEL


def test_review_code_provider_failure_raises(monkeypatch):
    c = _client(side_effect=Exception("503 Service Unavailable"))
    monkeypatch.setattr(ai, "openrouter_client", c)
    with pytest.raises(ValueError):
        ai.AIService.review_code("review this")


def test_review_code_not_configured_raises(monkeypatch):
    monkeypatch.setattr(ai, "openrouter_client", None)
    with pytest.raises(ValueError):
        ai.AIService.review_code("review this")
