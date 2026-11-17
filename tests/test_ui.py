"""Streamlit UI: render, query, source display and PDF navigation.

Upload itself is exercised through persist_upload/ingest_document in
test_ingestion.py (AppTest cannot drive st.file_uploader).
"""

from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

APP = str(Path(__file__).resolve().parent.parent / "streamlit" / "app.py")


class FakeClient:
    def chat(self, **_):
        return {"message": {"content": "The PX-200 delivers a maximum flow of 240 L/min [1]."}}


@pytest.fixture
def app(ingested, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from backend import llm

    monkeypatch.setattr(llm, "get_client", lambda: FakeClient())
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    assert not at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_app_renders_controls(app):
    assert app.title[0].value.startswith("StructRAG")
    assert app.radio[0].options == ["Specific Document", "All Documents"]
    assert any(b.label == "Check index consistency" for b in app.sidebar.button)


def test_query_shows_answer_sources_and_navigates_to_page(app, pdfs):
    app.radio[0].set_value("All Documents").run()
    app.text_input[0].input("What is the maximum flow rate of the PX-200?").run()
    _button(app, "Ask").click().run()
    assert not app.exception

    result = app.session_state["result"]
    assert result["answer"].endswith("[1].")
    citation = result["citations"][0]
    assert citation["cited"] and citation["marker"] == 1
    markdown = " ".join(block.value for block in app.markdown)
    assert f"**{citation['filename']}** — Page {citation['page_number']}" in markdown

    _button(app, "Open").click().run()
    assert not app.exception
    evidence = result["evidence"][0]["chunk"]
    assert app.session_state["pdf_path"] == evidence.source_file
    assert app.session_state["page_no"] == evidence.page_number
    headers = [h.value for h in app.subheader]
    assert any(h.startswith("PDF Viewer") and f"Page {evidence.page_number}" in h for h in headers)


def test_specific_document_search_lists_matches(app):
    app.radio[0].set_value("Specific Document").run()
    app.text_input[0].input("hx900").run()
    assert not app.exception
    options = app.multiselect[0].options
    assert len(options) == 1 and "hx900_manual.pdf" in options[0]


def test_consistency_button(app):
    next(b for b in app.sidebar.button if b.label == "Check index consistency").click().run()
    assert not app.exception
    assert any("consistent" in s.value for s in app.sidebar.success)
