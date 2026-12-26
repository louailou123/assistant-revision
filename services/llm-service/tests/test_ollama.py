import json

import httpx
import pytest

from app import ollama


def fake_server(monkeypatch, handler):
    monkeypatch.setattr(ollama, "client", httpx.Client(
        base_url="http://ollama", transport=httpx.MockTransport(handler)))


def test_missing_model_is_downloaded(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": []})
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"response": ""})
        steps = [{"status": "pulling", "total": 200, "completed": 50}, {"status": "success"}]
        return httpx.Response(200, text="\n".join(json.dumps(step) for step in steps))

    fake_server(monkeypatch, handler)
    ollama.ensure_model()
    assert calls == ["/api/tags", "/api/pull", "/api/generate"]
    assert ollama.model_state["status"] == "ready"


def test_installed_model_is_not_downloaded(monkeypatch):
    fake_server(monkeypatch, lambda request: httpx.Response(200, json={"models": [{"name": ollama.MODEL}]})
                if request.url.path != "/api/pull" else pytest.fail("téléchargement inutile"))
    ollama.ensure_model()


def test_loading_failure_is_not_blocking(monkeypatch):
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": ollama.MODEL}]})
        return httpx.Response(500, json={"error": "model requires more system memory"})

    fake_server(monkeypatch, handler)
    ollama.ensure_model()
    assert ollama.model_state["status"] == "ready"


def test_ollama_down(monkeypatch):
    def handler(request):
        raise httpx.ConnectError("refusé")

    fake_server(monkeypatch, handler)
    with pytest.raises(ollama.OllamaUnavailable):
        ollama.ensure_model()
    with pytest.raises(ollama.OllamaUnavailable):
        ollama.generate("x", {}, 0.2)
    assert ollama.model_state["status"] == "unavailable" and ollama.loaded_memory_mb() is None


def test_not_enough_memory_is_a_clear_error(monkeypatch):
    fake_server(monkeypatch, lambda request: httpx.Response(
        500, json={"error": "model requires more system memory"}))
    with pytest.raises(ValueError, match="more system memory"):
        ollama.generate("x", {}, 0.2)
