"""Every PDF page is read or reported, lists keep their page numbers, and a
reindex never replaces a stored copy with one that is missing more pages."""

from types import SimpleNamespace as NS

import fitz
import pytest

from backend import ingestion


class ListItem:
    def __init__(self, text, pages, parent="#/groups/0", ref="#/texts/0"):
        self.text, self.self_ref = text, ref
        self.parent = NS(cref=parent)
        self.prov = [NS(page_no=p, bbox=None) for p in pages]


class TextItem(ListItem):
    label = NS(value="text")


class Doc:
    pages = {}

    def __init__(self, items):
        self.items = items

    def iterate_items(self):
        return [(item, 0) for item in self.items]


def result(items, status="success", errors=()):
    return NS(status=NS(value=status), errors=[NS(error_message=e) for e in errors], document=Doc(items))


def make_pdf(path, pages, blank=()):
    with fitz.open() as pdf:
        for number in range(1, pages + 1):
            page = pdf.new_page()
            if number not in blank:
                page.insert_text((72, 72), f"This is the text of page number {number}.")
        pdf.save(str(path))
    return str(path)


class FakePlan:
    """Reads the real text of each temporary PDF; `behave(numbers, call)` can make it fail."""
    image_ocr = False

    def __init__(self, behave=lambda numbers, call: None):
        self.behave, self.calls, self.errors = behave, [], []

    def convert(self, path):
        with fitz.open(path) as pdf:
            texts = [page.get_text().strip() for page in pdf]
        numbers = [int(t.rstrip(".").split()[-1]) if t else None for t in texts]
        self.calls.append(numbers)
        special = self.behave(numbers, len(self.calls))
        if special is not None:
            return special
        return result([TextItem(t, [i], ref=f"#/texts/{i}") for i, t in enumerate(texts, start=1) if t])


@pytest.fixture(autouse=True)
def small_groups(monkeypatch):
    monkeypatch.setattr(ingestion.config, "BATCH_SIZE_PAGES", 4)
    monkeypatch.setattr(ingestion, "release_converters", lambda: None)


def parse(path, pages, plan):
    builder, failed = ingestion.parse_pdf(path, pages, plan, image_stem="x")
    return builder, failed, [e["page_number"] for e in builder.elements]


def test_pdf_is_read_in_small_groups_with_the_right_page_numbers(tmp_path):
    plan = FakePlan()
    builder, failed, pages = parse(make_pdf(tmp_path / "a.pdf", 10), 10, plan)
    assert plan.calls == [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10]]
    assert failed == [] and pages == list(range(1, 11))
    assert all(f"number {e['page_number']}." in e["content"] for e in builder.elements)
    assert not list(ingestion.TEMP_BATCH_DIR.glob("*pages_*"))


def test_partial_success_is_retried_page_by_page_in_order_without_duplicates(tmp_path):
    def behave(numbers, call):      # what Docling does when memory runs out
        if len(numbers) > 1 and 5 in numbers:
            return result([TextItem("partial", [1])], "partial_success", ["Page 2: std::bad_alloc"])
        return None

    plan = FakePlan(behave)
    builder, failed, pages = parse(make_pdf(tmp_path / "a.pdf", 10), 10, plan)
    assert failed == [] and pages == list(range(1, 11))
    assert "partial" not in [e["content"] for e in builder.elements]
    assert plan.calls[1:6] == [[5, 6, 7, 8], [5], [6], [7], [8]]


def test_page_silently_missing_from_a_success_is_recovered(tmp_path):
    plan = FakePlan(lambda numbers, call: result([TextItem("one", [1])]) if len(numbers) > 1 else None)
    _, failed, pages = parse(make_pdf(tmp_path / "a.pdf", 3), 3, plan)
    assert failed == [] and pages == [1, 2, 3]


def test_page_that_keeps_failing_is_reported_and_the_rest_is_kept(tmp_path, monkeypatch):
    released = []
    monkeypatch.setattr(ingestion, "release_converters", lambda: released.append(1))

    def behave(numbers, call):
        if 3 in numbers:
            raise RuntimeError("Conversion failed. Errors: Page 1: std::bad_alloc")

    plan = FakePlan(behave)
    builder, failed, pages = parse(make_pdf(tmp_path / "a.pdf", 5), 5, plan)
    assert failed == [3] and pages == [1, 2, 4, 5]
    assert plan.calls.count([3]) == 2 and released == [1]
    assert any(e.startswith("page 3:") and "bad_alloc" in e for e in builder.errors)
    assert not list(ingestion.TEMP_BATCH_DIR.glob("*page*"))


def test_second_try_of_a_page_can_succeed(tmp_path):
    def behave(numbers, call):
        if 2 in numbers and call < 4:
            raise MemoryError()

    _, failed, pages = parse(make_pdf(tmp_path / "a.pdf", 2), 2, FakePlan(behave))
    assert failed == [] and pages == [1, 2]


def test_page_read_cleanly_but_empty_is_reported_and_not_read_twice(tmp_path):
    plan = FakePlan(lambda numbers, call: result([]) if numbers == [2] else
                    result([TextItem("one", [1])]) if len(numbers) > 1 else None)
    _, failed, _ = parse(make_pdf(tmp_path / "a.pdf", 2), 2, plan)
    assert failed == [2] and plan.calls.count([2]) == 1


def test_items_that_cannot_be_stored_do_not_count_as_read(tmp_path, monkeypatch):
    original = ingestion.ElementBuilder._text

    def broken(self, item, page, bbox):
        if page == 2:
            raise ValueError("broken element")
        return original(self, item, page, bbox)

    monkeypatch.setattr(ingestion.ElementBuilder, "_text", broken)
    _, failed, _ = parse(make_pdf(tmp_path / "a.pdf", 3), 3, FakePlan())
    assert failed == [2]


def test_blank_pages_are_not_failures(tmp_path):
    plan = FakePlan()
    _, failed, pages = parse(make_pdf(tmp_path / "a.pdf", 5, blank={2, 5}), 5, plan)
    assert failed == [] and pages == [1, 3, 4] and len(plan.calls) == 2


def test_text_continuing_on_the_next_page_counts_for_both_pages():
    builder = ingestion.ElementBuilder("x", run_image_ocr=False)
    document = Doc([TextItem("A paragraph that continues.", [1, 2])])
    builder.add_docling_document(document, page_offset=8)
    assert builder.read_pages == {9, 10} and ingestion.get_processed_pages(document) == {1, 2}


def test_list_over_several_pages_keeps_each_page_number():
    builder = ingestion.ElementBuilder("x", run_image_ocr=False)
    items = [ListItem(f"bullet {i}", [page], ref=f"#/texts/{i}") for i, page in enumerate([1, 1, 2, 3, 3])]
    builder.add_docling_document(Doc(items), page_offset=12)
    assert [(e["page_number"], e["content"]) for e in builder.elements] == [
        (13, "• bullet 0\n• bullet 1"), (14, "• bullet 2"), (15, "• bullet 3\n• bullet 4")]
    assert builder.read_pages == {13, 14, 15}


def test_separate_lists_on_one_page_stay_separate():
    builder = ingestion.ElementBuilder("x", run_image_ocr=False)
    builder.add_docling_document(Doc([ListItem("a", [1], "#/groups/0"), ListItem("b", [1], "#/groups/1")]))
    assert [e["content"] for e in builder.elements] == ["• a", "• b"]


@pytest.mark.parametrize("message, memory", [
    ("Conversion failed. Errors: Page 1: std::bad_alloc", True), ("CUDA out of memory", True),
    ("RapidOCR model not found", False)])
def test_memory_errors_do_not_turn_ocr_off(tmp_path, monkeypatch, message, memory):
    plan = ingestion.OcrPlan("Force OCR", make_pdf(tmp_path / "a.pdf", 1))

    def converter(do_ocr, force):
        def convert(path):
            if do_ocr:
                raise RuntimeError(message)
            return "without OCR"
        return NS(convert=convert)

    monkeypatch.setattr(ingestion, "_get_converter", converter)
    if memory:
        with pytest.raises(RuntimeError):
            plan.convert("x.pdf")
        assert not plan.ocr_failed
    else:
        assert plan.convert("x.pdf") == "without OCR" and plan.ocr_failed


def test_replacement_is_refused_only_when_it_loses_more():
    check = ingestion._check_replacement
    check({}, [], [])
    check({"failed_pages": [3, 4]}, [3], [])
    with pytest.raises(ingestion.IngestionError, match="Page 5 could not be read.*kept unchanged"):
        check({"failed_pages": [3]}, [3, 5], [])
    with pytest.raises(ingestion.IngestionError, match="part of the file"):
        check({}, [], ["Docling status: partial_success"])


def test_page_check_status():
    from backend.api_ui import _page_check

    def check(filename, status="completed", **metadata):
        return _page_check(NS(filename=filename, status=status), metadata)

    assert check("a.pdf", pages_checked=True, failed_pages=[]) == "complete"
    assert check("a.PDF", failed_pages=[]) == "unchecked"
    assert check("a.pdf", "incomplete", pages_checked=True, failed_pages=[2]) == "incomplete"
    assert check("a.pptx") is None and check("a.pptx", "incomplete") == "incomplete"


# --- Reindexing with the test database ---------------------------------------------

def _state(document_id):
    from backend import vector_store
    from backend.models import Chunk, Document, Relationship, SessionLocal

    session = SessionLocal()
    try:
        ids = {c for (c,) in session.query(Chunk.chunk_id).filter_by(document_id=document_id)}
        document = session.query(Document).filter_by(document_id=document_id).first()
        edges = session.query(Relationship).filter_by(document_id=document_id).count()
        return ids, set(vector_store.load_from_disk().mapping), document and (document.status, document.metadata_json), edges
    finally:
        session.close()


@pytest.fixture
def stored(ingested, tmp_path, monkeypatch):
    """A stored 6-page PDF read through a fake reader, removed again afterwards."""
    from backend.ingestion import ingest_document
    from backend.manage import remove_document

    path = make_pdf(tmp_path / "coverage.pdf", 6)
    plan = {"current": FakePlan()}

    def make_plan(mode, pdf):
        current = plan["current"]
        current.mode, current.do_ocr, current.pages_needing_ocr = mode, False, []
        current.describe = lambda: {"mode": mode, "ocr_used": False}
        return current

    monkeypatch.setattr(ingestion, "OcrPlan", make_plan)
    first = ingest_document(path)
    assert first["status"] == "ingested", first
    yield path, first["document_id"], plan
    remove_document(first["document_id"])


@pytest.mark.integration
def test_reindex_swaps_the_whole_document(stored):
    path, document_id, _ = stored
    old_ids, old_mapping, (status, metadata), _ = _state(document_id)
    assert status == "completed" and metadata["pages_checked"] is True
    again = ingestion.ingest_document(path, replace_document_id=document_id)
    assert again["status"] == "ingested" and again["document_id"] == document_id
    new_ids, new_mapping, _, _ = _state(document_id)
    assert len(new_ids) == 6 and not new_ids & old_ids
    assert new_mapping == (old_mapping - old_ids) | new_ids


@pytest.mark.integration
def test_failed_reindex_keeps_the_stored_copy(stored):
    path, document_id, plan = stored
    before = _state(document_id)

    def behave(numbers, call):
        if 5 in numbers:
            raise RuntimeError("std::bad_alloc")

    plan["current"] = FakePlan(behave)
    failed = ingestion.ingest_document(path, replace_document_id=document_id)
    assert failed["status"] == "failed" and "Page 5 could" in failed["error"] and "kept unchanged" in failed["error"]
    assert _state(document_id) == before


@pytest.mark.integration
def test_error_while_saving_a_reindex_keeps_the_stored_copy(stored, monkeypatch):
    from backend import vector_store

    path, document_id, _ = stored
    before = _state(document_id)

    def broken(store):
        raise OSError("disk full")

    monkeypatch.setattr(vector_store, "_write_temp", broken)
    with pytest.raises(OSError):
        ingestion.ingest_document(path, replace_document_id=document_id)
    monkeypatch.undo()
    assert _state(document_id) == before


@pytest.mark.integration
def test_new_upload_with_an_unreadable_page_is_stored_as_incomplete(ingested, stored, tmp_path):
    from backend.manage import remove_document

    _, _, plan = stored

    def behave(numbers, call):
        if 2 in numbers:
            raise RuntimeError("std::bad_alloc")

    plan["current"] = FakePlan(behave)
    uploaded = ingestion.ingest_document(make_pdf(tmp_path / "broken.pdf", 3))
    try:
        assert uploaded["status"] == "ingested" and uploaded["failed_pages"] == [2]
        status, metadata = _state(uploaded["document_id"])[2]
        assert status == "incomplete" and metadata["failed_pages"] == [2]
    finally:
        remove_document(uploaded["document_id"])
