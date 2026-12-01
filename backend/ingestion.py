"""Document ingestion: Docling -> structured elements -> PostgreSQL + FAISS.

PDFs go through the full pipeline below (OCR planning, batching, page
recovery). Word, PowerPoint, HTML, Markdown, plain text, Excel and CSV files
are converted by Docling's own format backends into the same element model;
documents without pages are treated as one page, and spreadsheet rows become
searchable table-row elements like PDF tables.

Pipeline per document:
  1. sha256 identity, duplicate check (unchanged files are skipped)
  2. Docling parse (batched for large PDFs, with missing-page recovery)
  3. structured elements: headings, text, lists, tables (+ rows), images,
     captions, formulas, code - each with page, section path and bbox
  4. structural relationships
  5. embeddings (one batch)
  6. PostgreSQL rows flushed, FAISS/mapping staged, PostgreSQL committed,
     FAISS/mapping moved into place (see vector_store.append_and_commit)
Every attempt is recorded in ingestion_runs.
"""

import gc
import hashlib
import os
import re
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path

import fitz

from backend import config
from backend import models as m
from backend import vector_store
from backend.embeddings import encode_passages
from backend.models import Chunk, Document, IngestionRun, Relationship, SessionLocal, utcnow
from backend.serializers import (caption_label, is_bare_table_label, row_text,
                                 serialize_formula, serialize_picture,
                                 serialize_table, serialize_text)
from backend.structural import (build_relationships, build_spatial_relationships,
                                extract_references, heading_label, heading_level)

logger = config.get_logger("structrag.ingestion")

PROJECT_ROOT = config.PROJECT_ROOT
UPLOAD_DIR = config.UPLOAD_DIR
EXTRACTED_IMAGES_DIR = config.EXTRACTED_IMAGES_DIR
TEMP_BATCH_DIR = config.TEMP_BATCH_DIR

OCR_MODES = ("Auto Detect", "Force OCR", "Disable OCR")


class IngestionError(Exception):
    """Expected, user-facing ingestion failure (invalid/empty PDF, ...)."""


# --- Identity & uploads ------------------------------------------------------

def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def document_id_for(file_hash):
    return f"doc_{file_hash[:16]}"


def persist_upload(data, filename):
    """Save uploaded bytes under UPLOAD_DIR without overwriting a different
    file of the same name. Returns the path."""
    safe_name = Path(filename).name or "upload.pdf"
    digest = sha256_bytes(data)
    target = UPLOAD_DIR / safe_name
    if target.exists():
        if file_sha256(target) == digest:
            return target
        target = UPLOAD_DIR / f"{Path(safe_name).stem}_{digest[:8]}{Path(safe_name).suffix}"
        if target.exists():
            return target
    partial = target.with_name(target.name + ".part")
    with open(partial, "wb") as handle:
        handle.write(data)
    os.replace(partial, target)
    return target


def find_document_by_hash(session, file_hash):
    return session.query(Document).filter(Document.file_hash == file_hash).first()


# --- Supported formats -----------------------------------------------------------

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".md", ".txt", ".csv"}


def supported_upload(filename):
    return Path(filename or "").suffix.lower() in SUPPORTED_EXTENSIONS


def is_pdf(path):
    return Path(path).suffix.lower() == ".pdf"


_generic_converter = None


def _get_generic_converter():
    """Docling converter for non-PDF formats (no OCR or layout model needed)."""
    global _generic_converter
    if _generic_converter is None:
        from docling.document_converter import DocumentConverter

        _generic_converter = DocumentConverter()
    return _generic_converter


class FormatPlan:
    """Same interface as OcrPlan for formats that need no OCR."""

    mode = "n/a"
    do_ocr = False
    pages_needing_ocr = []
    image_ocr = True

    def __init__(self, path):
        self.extension = Path(path).suffix.lower()
        self.errors = []

    def convert(self, path):
        source = str(path)
        if self.extension == ".txt":
            # Docling has no plain-text backend; Markdown parsing keeps the paragraphs.
            copy = _temp_path(Path(path).stem + ".md")
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with open(copy, "w", encoding="utf-8") as handle:
                handle.write(text)
            try:
                return _get_generic_converter().convert(str(copy))
            finally:
                if os.path.exists(copy):
                    os.remove(copy)
        return _get_generic_converter().convert(source)

    def describe(self):
        return {"mode": "n/a", "ocr_used": False, "force_full_page_ocr": False, "pages_needing_ocr": [],
                "ocr_failed": False, "format": self.extension.lstrip(".")}


def validate_document(path):
    """Basic checks for non-PDF uploads (PDFs use validate_pdf)."""
    extension = Path(path).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise IngestionError(f"Unsupported file type: {extension or 'none'}")
    if os.path.getsize(path) == 0:
        raise IngestionError("File is empty.")


def parse_other(path, plan, image_stem):
    """Parse a non-PDF document into elements; pages default to 1."""
    builder = ElementBuilder(image_stem, run_image_ocr=plan.image_ocr)
    builder.last_page = 1
    try:
        result = plan.convert(path)
    except Exception as error:
        raise IngestionError(f"Could not parse {Path(path).suffix} file: {error}") from error
    builder.add_docling_document(result.document, page_offset=0)
    builder.conversion_errors = conversion_problems(result)
    builder.errors.extend(builder.conversion_errors)
    del result
    gc.collect()
    return builder


# --- PDF helpers (batching & OCR detection) ----------------------------------

def validate_pdf(pdf_path):
    try:
        with fitz.open(pdf_path) as pdf:
            if not pdf.is_pdf:
                raise IngestionError("File is not a PDF.")
            if pdf.needs_pass:
                raise IngestionError("PDF is password protected.")
            page_count = len(pdf)
    except IngestionError:
        raise
    except Exception as error:
        raise IngestionError(f"Invalid or corrupted PDF: {error}") from error
    if page_count == 0:
        raise IngestionError("PDF has no pages.")
    return page_count


def detect_pages_needing_ocr(pdf_path, min_chars=20):
    """Pages with (almost) no text layer but with visual content."""
    pages = []
    with fitz.open(pdf_path) as pdf:
        for number, page in enumerate(pdf, start=1):
            if len(page.get_text("text").strip()) >= min_chars:
                continue
            if page.get_images(full=False) or page.get_drawings():
                pages.append(number)
    return pages


def detect_scanned_pdf(pdf_path):
    """[EXISTING interface] True when OCR is needed for the document."""
    return bool(detect_pages_needing_ocr(pdf_path))


def _temp_path(name):
    return TEMP_BATCH_DIR / f"{uuid.uuid4().hex[:8]}_{name}"


def create_page_range_pdf(original_pdf, first, last):
    """Copy pages first..last (0-based, inclusive) into a temporary PDF."""
    with fitz.open(original_pdf) as pdf, fitz.open() as mini:
        mini.insert_pdf(pdf, from_page=first, to_page=last)
        output = _temp_path(f"pages_{first + 1}_to_{last + 1}.pdf")
        mini.save(str(output))
    return str(output)


def create_single_page_pdf(original_pdf, page_number):
    return create_page_range_pdf(original_pdf, page_number, page_number)


def pages_with_content(pdf_path, min_chars=20):
    """Pages (1-based) that must produce something: they have text, images or drawings."""
    pages = set()
    with fitz.open(pdf_path) as pdf:
        for number, page in enumerate(pdf, start=1):
            if len(page.get_text("text").strip()) >= min_chars or page.get_images(full=False) or page.get_drawings():
                pages.add(number)
    return pages


def _item_pages(item):
    """Every page an item is on: Docling joins a paragraph that continues on the next page."""
    return {prov.page_no for prov in getattr(item, "prov", None) or []}


def get_processed_pages(document):
    pages = set()
    for item, _ in document.iterate_items():
        pages |= _item_pages(item)
    return pages


def conversion_problems(result):
    """Why a Docling result is incomplete; empty when it reports full success.

    Docling doesn't raise when only some pages fail: it returns the pages it could read
    with the status "partial_success"."""
    status = getattr(result.status, "value", result.status)
    if status == "success":
        return []
    messages = [e.error_message for e in getattr(result, "errors", None) or [] if e.error_message]
    return messages or [f"Docling status: {status}"]


def _is_memory_error(error):
    text = str(error).lower()
    return isinstance(error, MemoryError) or any(
        sign in text for sign in ("bad_alloc", "bad allocation", "out of memory", "not enough memory", "can't allocate"))


# --- Docling conversion --------------------------------------------------------

_converters = {}


_docling_models = {"path": None, "checked": False}


def _docling_artifacts_path():
    """Folder with Docling's layout/table models, downloaded once into a plain folder.

    Docling otherwise downloads its models into the Hugging Face cache with several
    threads at once. On Windows without Developer Mode, huggingface_hub can then try
    to create a symlink before its own "are symlinks supported?" check has finished,
    and the download fails with WinError 1314. A plain folder needs no symlinks.
    Returns None (Docling's default behaviour) if the download is not possible."""
    if _docling_models["checked"]:
        return _docling_models["path"]
    _docling_models["checked"] = True
    folder = config.DOCLING_MODELS_DIR
    try:
        if not (folder.exists() and any(folder.iterdir())):
            from docling.utils.model_downloader import download_models

            logger.info("Downloading Docling models to %s (first run only)", folder)
            download_models(output_dir=folder, progress=False)
        _docling_models["path"] = folder
    except Exception as error:
        logger.warning("Could not prepare Docling models in %s (%s); using Docling defaults", folder, error)
    return _docling_models["path"]


def release_converters():
    """Drop the loaded Docling PDF models to free memory; they load again when needed."""
    _converters.clear()
    gc.collect()


def _get_converter(do_ocr, force_full_page_ocr):
    key = (do_ocr, force_full_page_ocr)
    if key not in _converters:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = PdfPipelineOptions()
        options.generate_picture_images = True
        options.generate_page_images = False
        options.images_scale = 2
        options.do_table_structure = True
        options.do_ocr = do_ocr
        artifacts = _docling_artifacts_path()
        if artifacts is not None:
            options.artifacts_path = str(artifacts)
        if do_ocr and force_full_page_ocr:
            options.ocr_options.force_full_page_ocr = True
        _converters[key] = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
    return _converters[key]


class OcrPlan:
    def __init__(self, mode, pdf_path):
        if mode not in OCR_MODES:
            mode = "Auto Detect"
        self.mode = mode
        self.pages_needing_ocr = detect_pages_needing_ocr(pdf_path)
        if mode == "Force OCR":
            self.do_ocr, self.force_full_page = True, True
        elif mode == "Disable OCR":
            self.do_ocr, self.force_full_page = False, False
        else:
            self.do_ocr, self.force_full_page = bool(self.pages_needing_ocr), False
        self.ocr_failed = False
        self.errors = []

    @property
    def image_ocr(self):
        return self.mode != "Disable OCR"

    def convert(self, path):
        """Convert with OCR as planned; if OCR itself fails, fall back to the
        text layer rather than losing the document."""
        if self.do_ocr and not self.ocr_failed:
            try:
                return _get_converter(True, self.force_full_page).convert(str(path))
            except Exception as error:
                if _is_memory_error(error):
                    raise      # not an OCR fault: the pages are retried, still with OCR
                self.ocr_failed = True
                self.errors.append(f"OCR conversion failed: {error}")
                logger.warning("OCR conversion failed for %s (%s); retrying without OCR", path, error)
        return _get_converter(False, False).convert(str(path))

    def describe(self):
        return {
            "mode": self.mode,
            "ocr_used": self.do_ocr and not self.ocr_failed,
            "force_full_page_ocr": self.force_full_page,
            "pages_needing_ocr": self.pages_needing_ocr,
            "ocr_failed": self.ocr_failed,
        }


# --- Element builder ----------------------------------------------------------

def split_text(text, limit):
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            if current:
                parts.append(current)
                current = ""
            parts.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if current and len(current) + 1 + len(sentence) > limit:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return [part for part in parts if part]


def project_relative(path):
    """Project-relative POSIX path when inside the project, else absolute."""
    path = Path(path).resolve()
    try:
        return str(path.relative_to(PROJECT_ROOT.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def resolve_stored_path(path):
    """Inverse of project_relative for reading files back."""
    if not path:
        return None
    candidate = Path(path)
    return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate


def _label_value(item):
    label = getattr(item, "label", None)
    return str(getattr(label, "value", label) or "")


ELEMENT_TYPE_NAMES = {
    m.TEXT: "text", m.HEADING: "heading", m.LIST: "list", m.TABLE: "table",
    m.TABLE_ROW: "table_row", m.IMAGE: "image", m.CAPTION: "caption",
    m.FORMULA: "formula", m.CODE: "code",
}


class ElementBuilder:
    """Turns one or more Docling documents (page batches) into an ordered list
    of element dicts. Heading state carries across batches."""

    def __init__(self, image_stem, run_image_ocr=True):
        self.image_stem = image_stem
        self.run_image_ocr = run_image_ocr
        self.elements = []
        self.heading_stack = []
        self.pending_table_caption = None
        self.pending_figure_caption = None
        self.last_picture = None
        self.last_page = None
        self.read_pages = set()        # pages that gave at least one stored element
        self.conversion_errors = []    # set when a non-PDF file was only partly read
        self.errors = []

    # element construction
    def _new(self, chunk_type, content, page, bbox=None, **overrides):
        heading = self.heading_stack[-1][1] if self.heading_stack else None
        element = {
            "order": len(self.elements),
            "chunk_type": chunk_type,
            "content": content,
            "page_number": page,
            "bbox": bbox,
            "section": heading["content"] if heading else "",
            "section_path": [e["content"] for _, e in self.heading_stack],
            "section_ref": heading["order"] if heading else None,
            "parent_heading_ref": None,
            "caption_of_ref": None,
            "parent_ref": None,
            "metadata": {},
            "labels": set(),
            "image_path": None,
        }
        element.update(overrides)
        self.elements.append(element)
        return element

    def _location(self, item, document, page_offset):
        prov = getattr(item, "prov", None)
        if not prov:
            return self.last_page, None
        prov = prov[0]
        page = prov.page_no + page_offset
        self.last_page = page
        bbox = None
        try:
            size = document.pages[prov.page_no].size
            box = prov.bbox.to_top_left_origin(size.height)
            bbox = {"l": round(box.l, 1), "t": round(box.t, 1), "r": round(box.r, 1), "b": round(box.b, 1),
                    "page_width": round(size.width, 1), "page_height": round(size.height, 1)}
        except Exception:
            pass
        return page, bbox

    def _recent(self, element, distance):
        return element is not None and len(self.elements) - element["order"] <= distance

    def add_docling_document(self, document, page_offset=0):
        text_lookup, caption_owner, list_groups = {}, {}, defaultdict(list)
        items = list(document.iterate_items())
        for item, _ in items:
            ref = str(item.self_ref)
            text_lookup[ref] = (getattr(item, "text", "") or "").strip()
            for caption in getattr(item, "captions", None) or []:
                caption_owner[str(caption.cref)] = ref
            if type(item).__name__ == "ListItem" and getattr(item, "parent", None):
                list_groups[self._list_key(item)].append(item)

        done_lists = set()
        for item, _ in items:
            kind = type(item).__name__
            if str(item.self_ref) in caption_owner:
                continue  # emitted together with its table/picture
            page, bbox = self._location(item, document, page_offset)
            count = len(self.elements)
            try:
                if kind in ("TitleItem", "SectionHeaderItem"):
                    self._heading(item, kind, page, bbox)
                elif kind == "TableItem":
                    self._table(item, text_lookup, page, bbox)
                elif kind == "PictureItem":
                    self._picture(item, document, text_lookup, page, bbox)
                elif kind == "ListItem":
                    self._list(item, list_groups, done_lists, page, bbox)
                elif kind == "FormulaItem":
                    content = serialize_formula(item)
                    if content:
                        self._new(m.FORMULA, content, page, bbox)
                elif kind == "CodeItem":
                    content = serialize_text(item)
                    if content:
                        self._new(m.CODE, content, page, bbox)
                elif hasattr(item, "text"):
                    self._text(item, page, bbox)
                # Text can also be added to an existing element (a list, a table title).
                if len(self.elements) > count or (getattr(item, "text", None) or "").strip():
                    self.read_pages |= {p + page_offset for p in _item_pages(item)}
            except Exception as error:
                message = f"{kind} on page {page}: {error}"
                logger.warning("Skipping element: %s", message)
                self.errors.append(message)

    def _append_to_pending_table_caption(self, text):
        caption = self.pending_table_caption
        caption["content"] = f"{caption['content']} {text}".strip()
        caption["titled"] = True

    def _heading(self, item, kind, page, bbox):
        text = serialize_text(item)
        if not text:
            return
        last = self.elements[-1] if self.elements else None
        # IEEE layout: a bare "TABLE IX" line followed by the table title,
        # which Docling often labels as a section header.
        if self.pending_table_caption is not None and last is self.pending_table_caption \
                and not self.pending_table_caption.get("titled"):
            self._append_to_pending_table_caption(text)
            return
        level = 0 if kind == "TitleItem" else heading_level(text, getattr(item, "level", None))
        while self.heading_stack and self.heading_stack[-1][0] >= level:
            self.heading_stack.pop()
        parent = self.heading_stack[-1][1] if self.heading_stack else None
        path = [e["content"] for _, e in self.heading_stack] + [text]
        element = self._new(m.HEADING, text, page, bbox, section=text, section_path=path,
                            parent_heading_ref=parent["order"] if parent else None)
        element["section_ref"] = element["order"]
        element["metadata"]["heading_level"] = level
        label = heading_label(text)
        if label:
            element["labels"].add(label)
        self.heading_stack.append((level, element))

    def _text(self, item, page, bbox):
        text = serialize_text(item)
        if not text:
            return
        last = self.elements[-1] if self.elements else None
        label = caption_label(text)
        is_caption_label = _label_value(item) == "caption"

        if self.pending_table_caption is not None and last is self.pending_table_caption \
                and not self.pending_table_caption.get("titled") and len(text) < 200:
            self._append_to_pending_table_caption(text)
            return
        if label and label[0] == "figure" and self.last_picture is not None \
                and not self.last_picture["metadata"].get("caption") and self._recent(self.last_picture, 3):
            self._attach_caption(self.last_picture, text, page, bbox)
            return
        if label and label[0] == "table" and (is_bare_table_label(text) or is_caption_label):
            self.pending_table_caption = self._new(m.CAPTION, text, page, bbox, caption_label=f"table:{label[1]}")
            return
        if is_caption_label or (label and label[0] == "figure" and len(text) < 300):
            kind = f"{label[0]}:{label[1]}" if label else None
            self.pending_figure_caption = self._new(m.CAPTION, text, page, bbox, caption_label=kind)
            return

        parts = split_text(text, config.MAX_CHUNK_CHARS)
        first = None
        for index, part in enumerate(parts):
            element = self._new(m.TEXT, part, page, bbox)
            element["metadata"]["docling_label"] = _label_value(item)
            if len(parts) > 1:
                first = first or element
                element["metadata"].update(split_part=index + 1, split_total=len(parts), split_group=first["order"])

    def _attach_caption(self, owner, text, page, bbox):
        caption = self._new(m.CAPTION, text, page, bbox, caption_of_ref=owner["order"])
        owner["metadata"]["caption"] = text
        label = caption_label(text)
        if label:
            owner["labels"].add(f"{label[0]}:{label[1]}")
        if owner["chunk_type"] == m.IMAGE:
            owner["content"] = owner["content"].replace("IMAGE CAPTION: \n", f"IMAGE CAPTION: {text}\n", 1)
        return caption

    @staticmethod
    def _list_key(item):
        """A list and the page: one list can run over many pages, and each page's bullets
        are stored on their own page so that citations open the right one."""
        parent = str(item.parent.cref) if getattr(item, "parent", None) else str(item.self_ref)
        prov = getattr(item, "prov", None)
        return parent, prov[0].page_no if prov else None

    def _list(self, item, list_groups, done_lists, page, bbox):
        key = self._list_key(item)
        if key in done_lists:
            return
        done_lists.add(key)
        parent, group = key[0], list_groups.get(key) or [item]
        lines = [f"• {(entry.text or '').strip()}" for entry in group if (entry.text or "").strip()]
        chunks, current = [], []
        for line in lines:
            if current and sum(len(x) + 1 for x in current) + len(line) > config.MAX_CHUNK_CHARS:
                chunks.append(current)
                current = []
            current.append(line)
        if current:
            chunks.append(current)
        for index, chunk_lines in enumerate(chunks):
            element = self._new(m.LIST, "\n".join(chunk_lines), page, bbox)
            element["metadata"].update(list_group=parent, list_size=len(group), list_part=index + 1,
                                       list_parts=len(chunks))

    def _table(self, item, text_lookup, page, bbox):
        captions = [text_lookup.get(str(c.cref), "") for c in getattr(item, "captions", None) or []]
        captions = [c for c in captions if c]
        pending = self.pending_table_caption if self._recent(self.pending_table_caption, 3) else None
        if pending is not None and pending.get("caption_of_ref") is not None:
            pending = None
        title = " ".join(captions) if captions else (pending["content"] if pending else "")
        self.pending_table_caption = None

        content, metadata = serialize_table(item, title)
        table = self._new(m.TABLE, content, page, bbox)
        table["metadata"].update(metadata)
        label = caption_label(title)
        if label and label[0] == "table":
            table["labels"].add(f"table:{label[1]}")
        if captions:
            for text in captions:
                self._new(m.CAPTION, text, page, None, caption_of_ref=table["order"])
        elif pending is not None:
            pending["caption_of_ref"] = table["order"]

        rows = metadata["table"]["rows"]
        if config.TABLE_ROW_CHUNKS and len(rows) >= 2:
            for index, row in enumerate(rows):
                text = row_text(metadata["headers"], row)
                if text:
                    element = self._new(m.TABLE_ROW, text, page, None, parent_ref=table["order"])
                    element["metadata"].update(row_index=index, table_title=title)

    def _picture(self, item, document, text_lookup, page, bbox):
        captions = [text_lookup.get(str(c.cref), "") for c in getattr(item, "captions", None) or []]
        captions = [c for c in captions if c]
        pending = None
        if not captions and self._recent(self.pending_figure_caption, 2) \
                and self.pending_figure_caption.get("caption_of_ref") is None:
            pending = self.pending_figure_caption
            captions = [pending["content"]]
        self.pending_figure_caption = None
        caption = " ".join(captions)

        content, image, details = serialize_picture(item, document, caption, run_ocr=self.run_image_ocr)
        picture = self._new(m.IMAGE, content, page, bbox)
        image_number = sum(1 for e in self.elements if e["chunk_type"] == m.IMAGE)
        if image is not None:
            filename = f"{self.image_stem}_page_{page}_picture_{image_number}.png"
            try:
                image.save(str(EXTRACTED_IMAGES_DIR / filename))
                picture["image_path"] = project_relative(EXTRACTED_IMAGES_DIR / filename)
            except Exception as error:
                details["errors"].append(f"save: {error}")
        picture["metadata"].update(
            caption=caption, ocr_text=details["ocr_text"], description=details["description"],
            width=details.get("width"), height=details.get("height"), image_number=image_number,
        )
        if details["errors"]:
            picture["metadata"]["image_errors"] = details["errors"]
            self.errors.extend(f"image p{page}: {e}" for e in details["errors"])
        label = caption_label(caption)
        if label and label[0] == "figure":
            picture["labels"].add(f"figure:{label[1]}")
        if pending is not None:
            pending["caption_of_ref"] = picture["order"]
        else:
            for text in captions:
                self._new(m.CAPTION, text, page, None, caption_of_ref=picture["order"])
        self.last_picture = picture

    # finalisation
    def finalize(self, prefix, document_id, source_file):
        """Assign chunk ids, resolve references and build DB-ready dicts."""
        elements = self.elements
        document_name = os.path.basename(source_file)
        id_of = {e["order"]: f"{prefix}_chunk_{e['order']}" for e in elements}

        # Captions never linked to an owner keep their label themselves.
        for element in elements:
            if element["chunk_type"] == m.CAPTION and element.get("caption_of_ref") is None and element.get("caption_label"):
                element["labels"].add(element["caption_label"])
            if element["chunk_type"] == m.CAPTION and element.get("caption_of_ref") is not None:
                owner = elements[element["caption_of_ref"]]
                owner["metadata"].setdefault("caption", element["content"])
                label = caption_label(element["content"])
                if label and label[0] == ("figure" if owner["chunk_type"] == m.IMAGE else "table"):
                    owner["labels"].add(f"{label[0]}:{label[1]}")

        flow = [e for e in elements if e["chunk_type"] not in (m.TABLE_ROW,)]
        for position, element in enumerate(flow):
            if element["chunk_type"] in (m.IMAGE, m.TABLE):
                element["metadata"]["context_before"] = _nearby_text(flow, position, -1)
                element["metadata"]["context_after"] = _nearby_text(flow, position, +1)
            elif element["chunk_type"] in (m.TEXT, m.FORMULA, m.LIST) and len(element["content"]) < SHORT_ELEMENT_CHARS:
                # Short fragments ("where R = 6371 km ...") are meaningless
                # without the paragraph that introduces them.
                element["metadata"]["context_before"] = _nearby_text(flow, position, -1, limit=400)

        results = []
        for element in elements:
            chunk_id = id_of[element["order"]]
            element["chunk_id"] = chunk_id
            element["section_key"] = id_of.get(element["section_ref"]) if element["section_ref"] is not None else None
            element["parent_heading"] = id_of.get(element["parent_heading_ref"]) if element["parent_heading_ref"] is not None else None
            element["caption_of"] = id_of.get(element["caption_of_ref"]) if element["caption_of_ref"] is not None else None
            element["parent_id"] = id_of.get(element["parent_ref"]) if element["parent_ref"] is not None else None
            if element["chunk_type"] in (m.TEXT, m.LIST, m.CAPTION, m.TABLE):
                element["references"] = extract_references(element["content"])
            else:
                element["references"] = set()

            metadata = element["metadata"]
            metadata.update(
                docling_type=element["chunk_type"],
                element_type=ELEMENT_TYPE_NAMES.get(element["chunk_type"], "text"),
                document_name=document_name,
                section=element["section"],
                section_path=element["section_path"],
                section_id=element["section_key"],
                bbox=element["bbox"],
                labels=sorted(element["labels"]),
                references=sorted(element["references"]),
            )
            if element["chunk_type"] == m.TABLE:
                metadata["table_id"] = chunk_id
            elif element["chunk_type"] == m.TABLE_ROW:
                metadata["table_id"] = element["parent_id"]
            elif element["chunk_type"] == m.IMAGE:
                metadata["image_id"] = chunk_id
            if element["caption_of"]:
                metadata["caption_of"] = element["caption_of"]
            element["search_text"] = build_search_text(element, elements)
            results.append(element)
        return results


SHORT_ELEMENT_CHARS = 250


def _nearby_text(flow, position, step, max_distance=3, limit=600):
    for distance in range(1, max_distance + 1):
        index = position + step * distance
        if not 0 <= index < len(flow):
            return ""
        if flow[index]["chunk_type"] in (m.TEXT, m.LIST):
            return flow[index]["content"][:limit]
    return ""


def build_search_text(element, elements):
    """Contextualised representation used for embedding, BM25 and reranking."""
    section = " > ".join(element["section_path"]) or element["section"]
    prefix = f"Section: {section}\n" if section else ""
    kind, metadata = element["chunk_type"], element["metadata"]
    if kind == m.HEADING:
        return f"Section heading: {section}"
    if kind == m.TABLE:
        title = metadata.get("title") or ""
        columns = ", ".join(metadata.get("headers") or [])
        return f"{prefix}Table: {title}\nColumns: {columns}\n{element['content'][:2500]}"
    if kind == m.TABLE_ROW:
        return f"{prefix}Table: {metadata.get('table_title', '')}\nRow: {element['content']}"
    if kind == m.IMAGE:
        return (f"{prefix}Figure: {metadata.get('caption', '')}\n"
                f"Description: {metadata.get('description', '')}\n"
                f"Text in image: {metadata.get('ocr_text', '')[:800]}\n"
                f"Context: {metadata.get('context_before', '')[:400]} {metadata.get('context_after', '')[:400]}")
    if kind == m.CAPTION:
        owner = elements[element["caption_of_ref"]]["chunk_type"] if element.get("caption_of_ref") is not None else ""
        what = {m.TABLE: "table", m.IMAGE: "figure"}.get(owner, "figure/table")
        return f"{prefix}Caption of {what}: {element['content']}"
    if metadata.get("context_before"):
        return f"{prefix}Context: {metadata['context_before']}\n{element['content']}"
    return f"{prefix}{element['content']}"


# --- Main entry point ----------------------------------------------------------

def _record_run(run_id=None, **fields):
    session = SessionLocal()
    try:
        if run_id is None:
            run = IngestionRun(**fields)
            session.add(run)
        else:
            run = session.get(IngestionRun, run_id)
            for key, value in fields.items():
                setattr(run, key, value)
        session.commit()
        return run.id
    except Exception as error:
        session.rollback()
        logger.error("Could not record ingestion run: %s", error)
        return run_id
    finally:
        session.close()


def _choose_prefix(session, filename, file_hash, replacing=None):
    if replacing:
        # New ids: after a crash between the database commit and the index swap, the old
        # vectors must not point to the new text. `manage check` finds the mismatch instead.
        return f"{filename}_{file_hash[:8]}_{uuid.uuid4().hex[:6]}"
    prefix = filename
    clash = session.query(Chunk.id).filter(Chunk.chunk_id.startswith(f"{prefix}_chunk_", autoescape=True)).first()
    return f"{filename}_{file_hash[:8]}" if clash else prefix


def delete_document_rows(session, document_id):
    """Delete a document's rows without committing. Returns its chunk ids."""
    chunk_ids = [row[0] for row in session.query(Chunk.chunk_id).filter(Chunk.document_id == document_id)]
    session.query(Relationship).filter(
        Relationship.source_element_id.in_(chunk_ids) | Relationship.target_element_id.in_(chunk_ids)
    ).delete(synchronize_session=False)
    session.query(Chunk).filter(Chunk.document_id == document_id).delete(synchronize_session=False)
    session.query(Document).filter(Document.document_id == document_id).delete(synchronize_session=False)
    return chunk_ids


def _page_list(pages, limit=20):
    return ", ".join(map(str, pages[:limit])) + (f" and {len(pages) - limit} more" if len(pages) > limit else "")


def _check_replacement(old_metadata, failed_pages, conversion_errors):
    """Refuse to replace a stored document with a copy that is missing more of it."""
    new = sorted(set(failed_pages) - set((old_metadata or {}).get("failed_pages") or []))
    if new:
        raise IngestionError(f"{'Page' if len(new) == 1 else 'Pages'} {_page_list(new)} could not be read, so the stored copy was kept unchanged. "
                             "Close other programs to free memory, then reindex again.")
    if conversion_errors:
        raise IngestionError("Only part of the file could be read, so the stored copy was kept unchanged.")


def _read_pages(plan, path, expected):
    """Convert one file. Returns (Docling result or None, problem or None); there is a
    problem unless Docling reports full success and every expected page has content."""
    try:
        result = plan.convert(path)
    except Exception as error:
        return None, str(error) or type(error).__name__
    problems = conversion_problems(result)
    if problems:
        return result, "; ".join(problems)
    missing = sorted(set(expected) - get_processed_pages(result.document))
    return result, f"nothing found on {len(missing)} page(s)" if missing else None


def _read_single_page(pdf_path, page, plan, builder, expected):
    """Read one page (1-based) on its own, trying twice. Returns the problem, or None."""
    page_pdf = create_single_page_pdf(pdf_path, page - 1)
    try:
        result = problem = None
        for attempt in (1, 2):
            if attempt == 2:
                result = None
                release_converters()      # frees the memory Docling holds before the last try
            result, problem = _read_pages(plan, page_pdf, {1} if expected else set())
            # A clean read that found nothing would find nothing again.
            if problem is None or (result is not None and not conversion_problems(result)):
                break
        if result is not None:
            builder.add_docling_document(result.document, page - 1)
        return problem
    finally:
        result = None
        gc.collect()
        if os.path.exists(page_pdf):
            os.remove(page_pdf)


def parse_pdf(pdf_path, total_pages, plan, image_stem):
    """Read a PDF in small groups of pages. Returns (builder, failed page numbers).

    Docling's memory use grows with the pages read in one go. When memory runs out
    (std::bad_alloc) it skips the remaining pages and still returns a result, so every
    group must report full success and have content on every page that has any.
    Otherwise nothing from the group is used and its pages are read one at a time."""
    builder = ElementBuilder(image_stem, run_image_ocr=plan.image_ocr)
    expected = pages_with_content(pdf_path)
    size = max(1, config.BATCH_SIZE_PAGES)
    failed = {}
    logger.info("Reading %d pages, up to %d at a time", total_pages, size)
    for start in range(0, total_pages, size):
        pages = range(start + 1, min(start + size, total_pages) + 1)
        whole = len(pages) == total_pages
        group_pdf = pdf_path if whole else create_page_range_pdf(pdf_path, start, pages[-1] - 1)
        result = None
        try:
            result, problem = _read_pages(plan, group_pdf, {p - start for p in pages if p in expected})
            if problem is None:
                builder.add_docling_document(result.document, start)
        finally:
            result = None
            gc.collect()
            if not whole and os.path.exists(group_pdf):
                os.remove(group_pdf)
        if problem is None:
            continue
        logger.warning("Pages %d-%d: %s; reading them one at a time", pages[0], pages[-1], problem[:300])
        for page in pages:
            page_problem = _read_single_page(pdf_path, page, plan, builder, page in expected)
            if page_problem:
                failed[page] = page_problem
    # Last check, on what will actually be stored.
    for page in sorted(expected - builder.read_pages - set(failed)):
        failed[page] = "nothing from this page could be stored"
    for page, problem in sorted(failed.items()):
        logger.error("Page %d of %s could not be read fully: %s", page, pdf_path, problem[:300])
        builder.errors.append(f"page {page}: {problem[:300]}")
    return builder, sorted(failed)


def ingest_document(pdf_path, ocr_mode="Auto Detect", progress=None, replace_document_id=None):
    """Ingest one document. Returns a result dict with "status" in
    {"ingested", "duplicate", "failed"}. Unexpected errors are recorded in
    ingestion_runs and re-raised. Pages that could not be read are listed in
    "failed_pages", and the document's own status is then "incomplete".

    replace_document_id: reindex this document. The stored copy stays in use until
    the new one has been read and checked; they are then swapped in one step. The
    reindex fails, and nothing changes, if the new copy is missing more pages.

    progress: optional callable(stage, info_dict) called at each stage
    (hashing, checking, parsing, structuring, embedding, saving, done)."""
    started = time.time()
    pdf_path = str(Path(pdf_path).resolve())
    filename = os.path.basename(pdf_path)
    stages = {"postgres_committed": False, "faiss_persisted": False}
    run_id = _record_run(filename=filename, status="started", stages_json=stages)
    file_hash = document_id = None

    def report(stage, **info):
        if progress:
            try:
                progress(stage, info)
            except Exception:
                logger.debug("progress callback failed", exc_info=True)

    def finish(status, error=None, **result):
        _record_run(run_id, status=status, error=error, stages_json=stages, finished_at=utcnow(),
                    document_id=document_id, file_hash=file_hash)
        return {"status": status, "filename": filename, "document_id": document_id, "error": error, **result}

    try:
        if not os.path.exists(pdf_path):
            raise IngestionError(f"File not found: {pdf_path}")
        report("hashing")
        file_hash = file_sha256(pdf_path)
        document_id = document_id_for(file_hash)
        logger.info("Ingestion start: %s document_id=%s sha256=%s", filename, document_id, file_hash[:12])

        report("checking", document_id=document_id)
        session = SessionLocal()
        try:
            existing = find_document_by_hash(session, file_hash)
            if existing and existing.document_id != replace_document_id:
                document_id = existing.document_id
                logger.info("Duplicate: %s already ingested as %s (%s)", filename, existing.document_id, existing.filename)
                return finish("duplicate", message=f"Already ingested as {existing.filename}",
                              existing_filename=existing.filename)
            prefix = _choose_prefix(session, filename, file_hash, replace_document_id)
        finally:
            session.close()

        image_stem = f"{Path(filename).stem}_{file_hash[:8]}"
        if replace_document_id:      # never overwrite images the stored copy still uses
            image_stem += f"_{uuid.uuid4().hex[:6]}"
        if is_pdf(pdf_path):
            total_pages = validate_pdf(pdf_path)
            plan = OcrPlan(ocr_mode, pdf_path)
            logger.info("Pages=%d OCR mode=%s ocr=%s pages_needing_ocr=%s", total_pages, plan.mode, plan.do_ocr,
                        plan.pages_needing_ocr[:20])
            report("parsing", pages=total_pages, ocr=plan.describe())
            parse_start = time.time()
            builder, failed_pages = parse_pdf(pdf_path, total_pages, plan, image_stem=image_stem)
        else:
            validate_document(pdf_path)
            plan = FormatPlan(pdf_path)
            report("parsing", pages=None, ocr=plan.describe())
            parse_start = time.time()
            builder, failed_pages = parse_other(pdf_path, plan, image_stem), []
            pages = [e.get("page_number") for e in builder.elements if e.get("page_number")]
            total_pages = max(pages) if pages else 1
        stages["parse_seconds"] = round(time.time() - parse_start, 2)
        if not builder.elements:
            hint = " The PDF appears to be scanned; enable OCR." if plan.pages_needing_ocr and not plan.do_ocr else ""
            if any(_is_memory_error(e) for e in builder.errors):
                hint = " The computer ran out of memory; close other programs and try again."
            raise IngestionError(f"No extractable content found.{hint}")
        stages["failed_pages"] = failed_pages
        incomplete = bool(failed_pages or builder.conversion_errors)
        if replace_document_id:      # fail early; checked again under the lock before saving
            session = SessionLocal()
            try:
                old = session.query(Document).filter_by(document_id=replace_document_id).first()
                if old is not None:
                    _check_replacement(old.metadata_json, failed_pages, builder.conversion_errors)
            finally:
                session.close()

        report("structuring", parse_seconds=stages["parse_seconds"])
        elements = builder.finalize(prefix, document_id, pdf_path)
        file_format = Path(pdf_path).suffix.lower().lstrip(".")
        if file_format != "pdf":
            for element in elements:
                element["metadata"]["format"] = file_format
        try:
            from backend.guardrails import scan_elements

            stages["safety_scan"] = scan_elements(elements)
        except Exception as error:   # the scan must never block ingestion
            logger.warning("Injection scan skipped: %s", error)
        edges = build_relationships(elements) + build_spatial_relationships(elements)
        counts = Counter(e["chunk_type"] for e in elements)
        stages["elements"] = len(elements)

        report("embedding", elements=len(elements), element_counts=dict(counts), relationships=len(edges))
        embed_start = time.time()
        vectors = encode_passages([e["search_text"] for e in elements])
        stages["embedding_seconds"] = round(time.time() - embed_start, 2)

        chunk_ids = [e["chunk_id"] for e in elements]
        metadata = {
            "page_count": total_pages,
            "element_counts": dict(counts),
            "relationship_count": len(edges),
            "ocr": plan.describe(),
            "failed_pages": failed_pages,
            "pages_checked": file_format == "pdf",      # absent: stored before pages were checked
            "parse_errors": (plan.errors + builder.errors)[:50],
            "chunk_prefix": prefix,
            "embedding_model": config.EMBEDDING_MODEL,
            "format": file_format,
            "safety_scan": stages.get("safety_scan"),     # None: the scan did not run
        }

        report("saving", embedding_seconds=stages["embedding_seconds"])
        faiss_start = time.time()
        with vector_store.write_lock():
            session = SessionLocal()
            try:
                existing = find_document_by_hash(session, file_hash)
                if existing and existing.document_id != replace_document_id:
                    return finish("duplicate", message="Ingested concurrently by another process")
                removed = []
                if replace_document_id:
                    old = session.query(Document).filter_by(document_id=replace_document_id).first()
                    if old is None:
                        raise IngestionError("The document was removed while it was being reindexed.")
                    _check_replacement(old.metadata_json, failed_pages, builder.conversion_errors)
                    session.expunge_all()
                    removed = delete_document_rows(session, replace_document_id)
                session.add(Document(document_id=document_id, filename=filename, file_path=pdf_path,
                                     file_hash=file_hash, status="incomplete" if incomplete else "completed",
                                     metadata_json=metadata))
                session.flush()
                session.add_all(
                    Chunk(chunk_id=e["chunk_id"], document_id=document_id, source_file=pdf_path,
                          page_number=e["page_number"], chunk_index=e["order"], chunk_type=e["chunk_type"],
                          section=e["section"], content=e["content"], search_text=e["search_text"],
                          title=e["metadata"].get("title") or e["metadata"].get("caption") or None,
                          metadata_json=e["metadata"], image_path=e["image_path"])
                    for e in elements
                )
                session.flush()
                session.add_all(
                    Relationship(document_id=document_id, source_element_id=s, target_element_id=t,
                                 relationship_type=r, metadata_json=meta)
                    for s, t, r, meta in edges
                )
                session.flush()

                def commit():
                    session.commit()
                    stages["postgres_committed"] = True

                total_vectors = vector_store.append_and_commit(vectors, chunk_ids, commit, remove=removed)
                stages["faiss_persisted"] = True
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
        stages["faiss_seconds"] = round(time.time() - faiss_start, 2)
        stages["total_seconds"] = round(time.time() - started, 2)

        logger.info(
            "Ingestion end: %s pages=%d elements=%d text=%d tables=%d rows=%d images=%d captions=%d "
            "relationships=%d ocr_used=%s embed=%.1fs faiss+db=%.1fs total=%.1fs",
            filename, total_pages, len(elements), counts[m.TEXT], counts[m.TABLE], counts[m.TABLE_ROW],
            counts[m.IMAGE], counts[m.CAPTION], len(edges), plan.describe()["ocr_used"],
            stages["embedding_seconds"], stages["faiss_seconds"], stages["total_seconds"],
        )
        try:
            from backend import cache

            cache.invalidate(f"ingested {filename}")
        except Exception as error:
            logger.warning("Cache invalidation after ingestion failed: %s", error)
        report("done", total_seconds=stages["total_seconds"])
        return finish("ingested", page_count=total_pages, element_counts=dict(counts),
                      relationship_count=len(edges), total_vectors=total_vectors, ocr=plan.describe(),
                      failed_pages=failed_pages, warnings=metadata["parse_errors"], timings=dict(stages))

    except IngestionError as error:
        logger.warning("Ingestion failed for %s: %s", filename, error)
        return finish("failed", error=str(error))
    except Exception as error:
        logger.exception("Ingestion crashed for %s", filename)
        finish("failed", error=f"{type(error).__name__}: {error}")
        raise
