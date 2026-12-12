from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from core import llm


@pytest.fixture(autouse=True)
def reset_settings():
    token = llm._settings.set(None)
    yield
    llm._settings.reset(token)


def test_gemini_routes_text_and_images(monkeypatch):
    import requests
    response = Mock(status_code=200)
    response.json.return_value = {"candidates": [{"content": {"parts": [{"text": '{"text":"product"}'}]}}]}
    factory = Mock(return_value=response)
    monkeypatch.setattr(requests, "post", factory)
    monkeypatch.setattr(llm, "_log", lambda record: None)
    llm.configure("gemini", "test-key", "test-model")
    assert llm.call_json("system", "read", "transcribe", images=["data:image/jpeg;base64,AAAA"]) == {"text": "product"}
    assert factory.call_args.args[0].endswith("/models/test-model:generateContent")
    assert factory.call_args.kwargs["headers"]["x-goog-api-key"] == "test-key"
    request = factory.call_args.kwargs["json"]
    assert request["contents"][0]["parts"][1]["inlineData"] == {"mimeType": "image/jpeg", "data": "AAAA"}


def test_missing_gemini_key_has_actionable_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    llm.configure("gemini", "", "test-model")
    with pytest.raises(ValueError, match="Enter your API key"):
        llm.call_json("system", "user", "check")


def test_mock_does_not_need_key():
    llm.configure("mock", "", "unused")
    assert llm.call_json("system", "user", "check") is None


def test_empty_key_in_app_falls_back_to_env_key(monkeypatch):
    import requests
    response = Mock(status_code=200)
    response.json.return_value = {"candidates": [{"content": {"parts": [{"text": '{"ok":true}'}]}}]}
    factory = Mock(return_value=response)
    monkeypatch.setattr(requests, "post", factory)
    monkeypatch.setattr(llm, "_log", lambda record: None)
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    llm.configure("gemini", "", "test-model")
    assert llm.call_json("system", "user", "check") == {"ok": True}
    assert factory.call_args.kwargs["headers"]["x-goog-api-key"] == "env-key"


def test_empty_model_uses_default(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "env-model")
    llm.configure("gemini", "", "")
    assert llm.model_name() == "env-model"


def _gemini_reply(monkeypatch, text, finish="STOP"):
    import requests
    response = Mock(status_code=200)
    response.json.return_value = {"candidates": [{"finishReason": finish, "content": {"parts": [{"text": text}]}}]}
    factory = Mock(return_value=response)
    monkeypatch.setattr(requests, "post", factory)
    monkeypatch.setattr(llm, "_log", lambda record: None)
    monkeypatch.setattr(llm, "_reserve_call", lambda: None)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    llm.configure("gemini", "test-key", "test-model")
    return factory


@pytest.mark.parametrize("reply", [
    '[{"text": "Dry clean only"}]',                      # object wrapped in a list
    '```json\n{"text": "Dry clean only"}\n```',          # code fence
    '{"text": "Line one\nDry clean only"}',              # raw newline inside a string
])
def test_gemini_format_slips_are_parsed(monkeypatch, reply):
    _gemini_reply(monkeypatch, reply)
    assert "Dry clean only" in llm.call_json("s", "u", "inspect_images")["text"]


def test_gemini_unreadable_reply_names_finish_reason(monkeypatch):
    _gemini_reply(monkeypatch, '{"text": "cut off', finish="MAX_TOKENS")
    with pytest.raises(RuntimeError, match="MAX_TOKENS"):
        llm.call_json("s", "u", "inspect_images")


def test_inspect_images_sends_schema(monkeypatch):
    from core import vision
    factory = _gemini_reply(monkeypatch, '{"text": "Dry clean only", "visual_title": "Coat", "visual_description": "camel"}')
    assert vision.inspect_images(["data:image/jpeg;base64,AAAA"])["text"] == "Dry clean only"
    config = factory.call_args.kwargs["json"]["generationConfig"]
    assert config["responseSchema"]["required"] == ["text", "visual_title", "visual_description"]
