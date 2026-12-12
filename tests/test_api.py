import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import UpstreamError, app, chunk_text

client = TestClient(app)


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.delenv("SONAWAVE_API_KEY", raising=False)


def fake_synth(calls):
    async def _synth(client, text, voice_id, model_id, api_key, stability, similarity_boost, speed):
        calls.append({"text": text, "voice_id": voice_id, "speed": speed, "api_key": api_key})
        return f"[{len(calls)}]".encode()
    return _synth


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_narrate_returns_mp3(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "synthesize_chunk", fake_synth(calls))
    r = client.post("/narrate", json={"text": "Breathe in. Breathe out."})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/mpeg"
    assert r.content == b"[1]"
    assert calls[0]["speed"] == 0.9


def test_long_script_is_chunked_in_order(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "synthesize_chunk", fake_synth(calls))
    script = "\n\n".join(f"Paragraph {i}. " + "calm " * 200 for i in range(6))
    r = client.post("/narrate", json={"text": script})
    assert r.status_code == 200
    assert int(r.headers["x-chunks"]) == len(calls) > 1
    assert r.content == b"".join(f"[{i}]".encode() for i in range(1, len(calls) + 1))


def test_chunk_text_respects_limit():
    text = "A sentence here. " * 400
    assert all(len(c) <= 2500 for c in chunk_text(text))


def test_missing_eleven_key(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY")
    assert client.post("/narrate", json={"text": "hi"}).status_code == 500


def test_auth_required_when_configured(monkeypatch):
    monkeypatch.setenv("SONAWAVE_API_KEY", "secret")
    monkeypatch.setattr(main, "synthesize_chunk", fake_synth([]))
    assert client.post("/narrate", json={"text": "hi"}).status_code == 401
    ok = client.post("/narrate", json={"text": "hi"}, headers={"X-API-Key": "secret"})
    assert ok.status_code == 200


def test_upstream_error_maps_to_502(monkeypatch):
    async def boom(*a, **k):
        raise UpstreamError(401, "invalid key")
    monkeypatch.setattr(main, "synthesize_chunk", boom)
    r = client.post("/narrate", json={"text": "hi"})
    assert r.status_code == 502 and "401" in r.json()["detail"]


def test_validation():
    assert client.post("/narrate", json={"text": ""}).status_code == 422
    assert client.post("/narrate", json={"text": "hi", "speed": 3}).status_code == 422
