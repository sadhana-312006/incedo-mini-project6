"""API key, rate limiting and upload size limit (no database)."""

import pytest
from fastapi import FastAPI, File, UploadFile
from fastapi.testclient import TestClient

from backend import config, security


def test_key_validation():
    assert security.key_is_valid(None, [])                      # auth off
    assert not security.key_is_valid(None, ["secret"])
    assert not security.key_is_valid("wrong", ["secret"])
    assert security.key_is_valid("secret", ["other", "secret"])


def test_extract_key_sources():
    assert security.extract_key({"x-api-key": "a"}, {}) == "a"
    assert security.extract_key({"authorization": "Bearer b"}, {}) == "b"
    assert security.extract_key({}, {"api_key": "c"}) == "c"
    assert security.extract_key({}, {}) is None


def test_client_id_never_contains_the_key():
    label = security.client_id("super-secret-key", "1.2.3.4")
    assert label.startswith("key:") and "super-secret" not in label
    assert security.client_id(None, "1.2.3.4") == "ip:1.2.3.4"


def test_rate_limiter_sliding_window():
    now = [0.0]
    limiter = security.RateLimiter(2, window=60, clock=lambda: now[0])
    assert limiter.allow("a")[0] and limiter.allow("a")[0]
    allowed, retry = limiter.allow("a")
    assert not allowed and retry > 0
    assert limiter.allow("b")[0]                                # other clients unaffected
    now[0] = 61
    assert limiter.allow("a")[0]


@pytest.fixture
def app_client(monkeypatch):
    monkeypatch.setattr(config, "API_KEYS", ["secret"])
    monkeypatch.setattr(security, "general_limiter", security.RateLimiter(5))
    monkeypatch.setattr(security, "ask_limiter", security.RateLimiter(2))
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 1)
    app = FastAPI()
    app.add_middleware(security.SecurityMiddleware)

    @app.get("/status")
    def status():
        return {"ok": True}

    @app.get("/documents")
    def documents():
        return {"documents": []}

    @app.post("/ask")
    def ask():
        return {"answer": "x"}

    @app.post("/documents")
    async def upload(file: UploadFile = File(...)):
        data = await file.read()
        security.check_upload_size(data)
        return {"size": len(data)}

    return TestClient(app)


def test_middleware_requires_key_except_public_paths(app_client):
    assert app_client.get("/status").status_code == 200
    assert app_client.get("/documents").status_code == 401
    assert app_client.get("/documents", headers={"X-API-Key": "secret"}).status_code == 200
    assert app_client.get("/documents?api_key=secret").status_code == 200


def test_middleware_rate_limits_questions(app_client):
    headers = {"X-API-Key": "secret"}
    codes = [app_client.post("/ask", headers=headers).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_upload_size_limit(app_client):
    headers = {"X-API-Key": "secret"}
    small = app_client.post("/documents", headers=headers, files={"file": ("a.pdf", b"x" * 10)})
    assert small.status_code == 200
    big = app_client.post("/documents", headers=headers, files={"file": ("a.pdf", b"x" * (1024 * 1024 + 10))})
    assert big.status_code == 413
