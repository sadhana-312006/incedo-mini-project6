"""FastAPI endpoints used by the React frontend."""

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture
def client(ingested, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import api, llm

    class FakeClient:
        def chat(self, stream=False, **_):
            part = {"message": {"content": "Error E-1047 means the impeller is blocked [1]."}}
            return iter([part]) if stream else part

    monkeypatch.setattr(llm, "get_client", lambda: FakeClient())
    monkeypatch.setattr(api, "run_evaluation", lambda *args, **kwargs: None)
    return TestClient(api.app)


def test_health_and_documents(client):
    assert client.get("/health").json()["ok"] is True
    names = {d["filename"] for d in client.get("/documents").json()["documents"]}
    assert {"px200_manual.pdf", "hx900_manual.pdf"} <= names


def test_retrieve_returns_answer_citations_and_chunks(client, pdfs):
    body = {"query": "What does error E-1047 mean?", "mode": "specific", "documents": [str(pdfs["manual"])]}
    data = client.post("/retrieve", json=body).json()
    assert data["answer"].endswith("[1].")
    assert data["citations"][0]["page_number"] == 2 and data["citations"][0]["cited"]
    assert data["chunks"][0]["chunk"]["chunk_id"] == data["citations"][0]["chunk_id"]
    assert "E-1047" in data["chunks"][0]["retrieved_content"]


def test_ingest_duplicate_upload(client, pdfs):
    with open(pdfs["manual"], "rb") as handle:
        response = client.post("/ingest", files={"file": ("px200_manual.pdf", handle, "application/pdf")},
                               data={"ocr_mode": "Auto Detect"})
    assert response.status_code == 200
    assert response.json()["status"] == "duplicate"


def test_ask_stream_ndjson(client, pdfs, monkeypatch):
    import json

    from backend import llm

    class StreamClient:
        def chat(self, stream=False, **_):
            parts = ["Error E-1047 means ", "the impeller is blocked [1].", "\nFinal answer: impeller blocked"]
            if stream:
                return iter({"message": {"content": p}} for p in parts)
            return {"message": {"content": "".join(parts)}}

    monkeypatch.setattr(llm, "get_client", lambda: StreamClient())
    response = client.post("/ask/stream", json={"query": "What does error E-1047 mean?",
                                                 "document_ids": [_manual_id(client)]})
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages[:3] == ["checking", "searching", "writing"]
    retrieval = next(e for e in events if e["type"] == "retrieval")
    assert retrieval["evidence"] and retrieval["pipeline"]["selected"] == len(retrieval["evidence"])
    assert "channels" in retrieval["trace"]
    assert any(e["type"] == "token" for e in events)
    answer = next(e for e in events if e["type"] == "answer")
    assert answer["short_answer"] == "impeller blocked" and answer["citations"][0]["cited"]
    kinds = [e["type"] for e in events]
    assert kinds.index("answer") < kinds.index("done")
    done = events[-1]
    assert done["type"] == "done" and done["short_answer"] == "impeller blocked"
    assert done["citations"][0]["cited"] and "total" in done["timings"]
    assert {"generation", "input_guard", "retrieval_total"} <= set(done["timings"])
    assert done["models"]["generation"] and done["usage"]["evidence_items"] == len(retrieval["evidence"])


def _manual_id(client):
    return next(d["document_id"] for d in client.get("/documents").json()["documents"]
                if d["filename"] == "px200_manual.pdf")


def test_document_detail_outline_and_pdf(client):
    document_id = _manual_id(client)
    detail = client.get(f"/documents/{document_id}").json()
    assert detail["page_count"] == 2 and detail["element_counts"]["TableItem"] >= 1
    outline = client.get(f"/documents/{document_id}/outline").json()
    assert any(h["text"] == "5. Troubleshooting" for h in outline["headings"])
    assert outline["tables"][0]["table"]["headers"][0] == "Model"
    assert "Figure 1" in outline["figures"][0]["caption"]
    pdf = client.get(f"/documents/{document_id}/pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert client.get("/documents/doc_missing/outline").status_code == 404


def test_upload_job_reports_progress(client, pdfs):
    import time

    with open(pdfs["manual"], "rb") as handle:
        job = client.post("/documents", files={"file": ("px200_manual.pdf", handle, "application/pdf")}).json()
    for _ in range(100):
        state = client.get(f"/jobs/{job['job_id']}").json()
        if state["status"] not in ("queued", "running"):
            break
        time.sleep(0.2)
    assert state["status"] == "duplicate"
    assert [s["stage"] for s in state["stages"]][:3] == ["queued", "hashing", "checking"]


def test_eval_endpoints(client, tmp_path, monkeypatch):
    import json

    from backend import config

    run = tmp_path / "experiments" / "demo"
    (run / "report" / "figures").mkdir(parents=True)
    (run / "report" / "summary.json").write_text(json.dumps({"questions": 1, "systems": {"StructRAG": {}}}))
    (run / "manifest.json").write_text(json.dumps({"dataset": {"path": "none"}}))
    (run / "retrieval.jsonl").write_text(json.dumps({"status": "ok", "system": "StructRAG", "id": "q1",
                                                     "metrics": {"recall@5": 1.0}, "gold_pages": []}) + "\n")
    (run / "traces").mkdir()
    (run / "traces" / "StructRAG.jsonl").write_text(json.dumps({"stage": "retrieval", "id": "q1", "trace": {}}) + "\n")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    assert client.get("/eval/runs").json()["runs"][0]["name"] == "demo"
    assert client.get("/eval/runs/demo").json()["summary"]["questions"] == 1
    assert client.get("/eval/runs/demo/questions").json()["questions"][0]["id"] == "q1"
    assert client.get("/eval/runs/demo/trace/StructRAG/q1").json()["records"][0]["stage"] == "retrieval"
    assert client.get("/eval/runs/../../etc").status_code == 404


def test_ingest_invalid_upload_is_rejected(client):
    response = client.post("/ingest", files={"file": ("bad.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 422
