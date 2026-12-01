"""The live application uses the Review 3 evidence selector; benchmarks keep their own settings."""

import json

import pytest

from backend import cache, config
from backend.retrieval_settings import REVIEW3_SETTINGS, RetrievalSettings


def test_live_settings_equal_the_published_review3_system(monkeypatch):
    from backend.experiments import systems

    monkeypatch.setattr(config, "EVIDENCE_SELECTOR", "review3")
    (published,) = systems.get(["StructRAG_review3"])
    assert RetrievalSettings.live() == published.settings()
    assert RetrievalSettings.live().diff_from_default() == REVIEW3_SETTINGS


def test_default_settings_stay_the_frozen_v2(monkeypatch):
    monkeypatch.setattr(config, "EVIDENCE_SELECTOR", "review3")
    default = RetrievalSettings.default()
    assert default.selection == "adaptive" and default.gain_version == "v1"
    assert default.diff_from_default() == {}


def test_selector_can_be_switched_back_and_rejects_typos(monkeypatch):
    monkeypatch.setattr(config, "EVIDENCE_SELECTOR", "v2")
    assert RetrievalSettings.live() == RetrievalSettings.default()
    monkeypatch.setattr(config, "EVIDENCE_SELECTOR", "review-3")
    with pytest.raises(ValueError, match="EVIDENCE_SELECTOR"):
        RetrievalSettings.live()


def test_cache_version_depends_on_index_and_settings():
    v2 = RetrievalSettings.default()
    review3 = v2.replace(**REVIEW3_SETTINGS)
    assert cache.evidence_version("i1", v2) == cache.evidence_version("i1", RetrievalSettings.default())
    assert cache.evidence_version("i1", v2) != cache.evidence_version("i1", review3)
    assert cache.evidence_version("i1", v2) != cache.evidence_version("i2", v2)


# --- Through the API -------------------------------------------------------------------

ANSWER = "Error E-1047 means the impeller is blocked [1].\nFinal answer: impeller blocked"


class FakeClient:
    def chat(self, stream=False, **_):
        part = {"message": {"content": ANSWER}}
        return iter([part]) if stream else part


@pytest.fixture
def client(ingested, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import api, llm

    monkeypatch.setattr(llm, "get_client", lambda: FakeClient())
    return TestClient(api.app)


def _ask(client):
    document_id = next(d["document_id"] for d in client.get("/documents").json()["documents"]
                       if d["filename"] == "px200_manual.pdf")
    response = client.post("/ask/stream", json={"query": "What does error E-1047 mean?",
                                                "document_ids": [document_id]})
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    return next(e for e in events if e["type"] == "retrieval"), events[-1]


@pytest.mark.integration
@pytest.mark.parametrize("selector, method", [("review3", "marginal"), ("v2", "adaptive")])
def test_api_uses_the_configured_selector(client, monkeypatch, selector, method):
    monkeypatch.setattr(config, "EVIDENCE_SELECTOR", selector)
    retrieval, done = _ask(client)
    selection = retrieval["trace"]["selection"]
    kept = [d for d in selection["decisions"] if d["decision"] == "kept"]
    assert selection["method"] == method and kept
    assert all(d["reason"] == "review3_score" for d in kept) == (selector == "review3")
    assert done["models"]["evidence_selector"] == selector
    assert done["citations"][0]["page_number"] == 2


@pytest.mark.integration
def test_switching_selector_does_not_reuse_cached_answers_or_evidence(client, monkeypatch):
    monkeypatch.setattr(config, "CACHE_ENABLED", True)
    cache.invalidate("test")
    try:
        monkeypatch.setattr(config, "EVIDENCE_SELECTOR", "v2")
        assert _ask(client)[1]["cache"]["kind"] == "miss"
        assert _ask(client)[1]["cache"]["kind"] == "exact"
        monkeypatch.setattr(config, "EVIDENCE_SELECTOR", "review3")
        switched = _ask(client)[1]["cache"]          # semantic cache is on as well
        assert switched["kind"] == "miss" and not switched["retrieval_cached"]
    finally:
        cache.invalidate("test")
