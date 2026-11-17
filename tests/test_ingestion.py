"""Ingestion: normal, duplicate, scanned, empty, invalid PDFs; tables; images."""

import pytest

pytestmark = pytest.mark.integration


def _session():
    from backend.models import SessionLocal

    return SessionLocal()


def test_normal_pdf_ingests_structured_elements(ingested):
    from backend.models import Chunk, Document

    result = ingested["manual"]
    assert result["status"] == "ingested", result
    counts = result["element_counts"]
    assert counts.get("SectionHeaderItem", 0) >= 4
    assert counts.get("TextItem", 0) >= 4
    session = _session()
    try:
        document = session.query(Document).filter_by(document_id=result["document_id"]).one()
        assert document.file_hash and document.metadata_json["page_count"] == 2
        chunks = session.query(Chunk).filter_by(document_id=result["document_id"]).order_by(Chunk.chunk_index).all()
        for chunk in chunks:
            assert chunk.chunk_id == f"{document.metadata_json['chunk_prefix']}_chunk_{chunk.chunk_index}"
            assert chunk.page_number in (1, 2)
            assert chunk.search_text
            assert chunk.metadata_json["element_type"]
        troubleshooting = next(c for c in chunks if "E-1047" in c.content)
        assert troubleshooting.section == "5. Troubleshooting"
        assert troubleshooting.page_number == 2
        assert troubleshooting.metadata_json["bbox"]["page_height"] > 0
    finally:
        session.close()


def test_table_is_first_class(ingested):
    from backend.models import Chunk

    session = _session()
    try:
        tables = session.query(Chunk).filter_by(document_id=ingested["manual"]["document_id"], chunk_type="TableItem").all()
        assert tables, "Docling did not detect the ratings table"
        table = tables[0].metadata_json
        assert table["table"]["headers"][0] == "Model"
        assert ["PX-200", "240", "3.0"] in table["table"]["rows"]
        assert "Table 1" in table["title"]
        assert table["table_id"] == tables[0].chunk_id
        rows = session.query(Chunk).filter_by(document_id=ingested["manual"]["document_id"], chunk_type="TableRowItem").all()
        assert len(rows) == len(table["table"]["rows"])
        assert all(r.metadata_json["table_id"] == tables[0].chunk_id for r in rows)
    finally:
        session.close()


def test_image_is_extracted_with_caption_and_context(ingested):
    from backend.ingestion import resolve_stored_path
    from backend.models import Chunk

    session = _session()
    try:
        images = session.query(Chunk).filter_by(document_id=ingested["manual"]["document_id"], chunk_type="PictureItem").all()
        assert images
        image = images[0]
        assert resolve_stored_path(image.image_path).exists()
        assert "Figure 1" in image.metadata_json["caption"]
        assert image.metadata_json["section"] == "3. Controller Architecture"
        assert image.metadata_json["image_id"] == image.chunk_id
        assert image.metadata_json["bbox"]
        assert "figure:1" in image.metadata_json["labels"]
        assert image.metadata_json["context_after"] or image.metadata_json["context_before"]
    finally:
        session.close()


def test_duplicate_is_detected_without_new_rows(ingested, pdfs):
    from backend import vector_store
    from backend.ingestion import ingest_document
    from backend.models import Chunk, Relationship

    session = _session()
    try:
        before = (session.query(Chunk).count(), session.query(Relationship).count(), vector_store.load_from_disk().count)
    finally:
        session.close()
    result = ingest_document(str(pdfs["manual"]))
    assert result["status"] == "duplicate"
    assert result["document_id"] == ingested["manual"]["document_id"]
    session = _session()
    try:
        after = (session.query(Chunk).count(), session.query(Relationship).count(), vector_store.load_from_disk().count)
    finally:
        session.close()
    assert before == after


def test_upload_is_not_silently_overwritten(pdfs):
    from backend.ingestion import persist_upload

    first = persist_upload(pdfs["manual"].read_bytes(), "manual.pdf")
    same = persist_upload(pdfs["manual"].read_bytes(), "manual.pdf")
    different = persist_upload(pdfs["other"].read_bytes(), "manual.pdf")
    assert first == same
    assert different != first and different.exists() and first.exists()
    assert first.read_bytes() == pdfs["manual"].read_bytes()


def test_invalid_pdf_fails_cleanly(ingested, pdfs):
    from backend.ingestion import ingest_document

    result = ingest_document(str(pdfs["invalid"]))
    assert result["status"] == "failed"
    assert "PDF" in result["error"]


def test_empty_pdf_fails_cleanly(ingested, pdfs):
    from backend.ingestion import ingest_document
    from backend.models import Document, IngestionRun

    result = ingest_document(str(pdfs["empty"]))
    assert result["status"] == "failed"
    assert "No extractable content" in result["error"]
    session = _session()
    try:
        assert session.query(Document).filter_by(document_id=result["document_id"]).first() is None
        runs = session.query(IngestionRun).filter_by(filename="empty.pdf").order_by(IngestionRun.id).all()
        assert runs and runs[-1].status == "failed"
    finally:
        session.close()


def test_scanned_pdf_disable_ocr_reports_scanned(ingested, pdfs):
    from backend.ingestion import ingest_document

    result = ingest_document(str(pdfs["scanned"]), ocr_mode="Disable OCR")
    # With OCR disabled a page image yields at most a picture element.
    if result["status"] == "failed":
        assert "scanned" in result["error"].lower() or "No extractable content" in result["error"]
    else:
        assert result["ocr"]["ocr_used"] is False
        assert result["element_counts"].get("TextItem", 0) == 0


def test_scanned_pdf_auto_detect_uses_ocr(ingested, pdfs):
    from backend.ingestion import detect_pages_needing_ocr, ingest_document
    from backend.models import Chunk
    from backend.manage import remove_document

    assert detect_pages_needing_ocr(str(pdfs["scanned"])) == [1, 2]
    # A previous test may have ingested it with OCR disabled; start clean.
    from backend.ingestion import document_id_for, file_sha256

    remove_document(document_id_for(file_sha256(str(pdfs["scanned"]))))
    result = ingest_document(str(pdfs["scanned"]), ocr_mode="Auto Detect")
    assert result["ocr"]["pages_needing_ocr"] == [1, 2]
    if result["ocr"]["ocr_failed"]:
        pytest.skip(f"OCR engine unavailable in this environment: {result.get('warnings')}")
    assert result["status"] == "ingested", result
    assert result["ocr"]["ocr_used"]
    session = _session()
    try:
        text = " ".join(c.content for c in session.query(Chunk).filter_by(document_id=result["document_id"]))
        assert "1047" in text  # OCR text is attached to the right document/page
    finally:
        session.close()


def test_real_paper_tables_and_figures(ingested):
    if "paper" not in ingested:
        pytest.skip("real sample PDF not available")
    result = ingested["paper"]
    assert result["status"] == "ingested"
    counts = result["element_counts"]
    assert counts["TableItem"] == 9
    assert counts["PictureItem"] == 6
    from backend.models import Chunk

    session = _session()
    try:
        titles = [c.metadata_json["title"] for c in session.query(Chunk).filter_by(
            document_id=result["document_id"], chunk_type="TableItem").order_by(Chunk.chunk_index)]
        assert titles[0].startswith("TABLE I ") and "SOFTWARE COMPONENTS" in titles[0]
        assert all(title for title in titles), titles
    finally:
        session.close()
