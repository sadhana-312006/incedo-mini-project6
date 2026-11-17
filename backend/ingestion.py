"""PDF ingestion: Docling -> structured elements -> PostgreSQL + FAISS.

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


def split_pdf_into_batches(pdf_path, batch_size=None):
    batch_size = batch_size or config.BATCH_SIZE_PAGES
    batch_files = []
    with fitz.open(pdf_path) as pdf:
        total_pages = len(pdf)
        for start in range(0, total_pages, batch_size):
            end = min(start + batch_size, total_pages)
            with fitz.open() as batch_pdf:
                batch_pdf.insert_pdf(pdf, from_page=start, to_page=end - 1)
                batch_path = _temp_path(f"batch_{start}_to_{end}.pdf")
                batch_pdf.save(str(batch_path))
            batch_files.append((batch_path, start))
    return batch_files


def create_single_page_pdf(original_pdf, page_number):
    with fitz.open(original_pdf) as pdf, fitz.open() as mini:
        mini.insert_pdf(pdf, from_page=page_number, to_page=page_number)
        output = _temp_path(f"page_{page_number + 1}.pdf")
        mini.save(str(output))
    return str(output)


def get_processed_pages(document):
    pages = set()
    for element, _ in document.iterate_items():
        prov = getattr(element, "prov", None)
        if prov:
            pages.add(prov[0].page_no)
    return pages


# --- Docling conversion --------------------------------------------------------

_converters = {}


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
                list_groups[str(item.parent.cref)].append(item)

        done_lists = set()
        for item, _ in items:
            kind = type(item).__name__
            if str(item.self_ref) in caption_owner:
                continue  # emitted together with its table/picture
            page, bbox = self._location(item, document, page_offset)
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

    def _list(self, item, list_groups, done_lists, page, bbox):
        parent = str(item.parent.cref) if getattr(item, "parent", None) else str(item.self_ref)
        if parent in done_lists:
            return
        done_lists.add(parent)
        group = list_groups.get(parent) or [item]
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


def _choose_prefix(session, filename, file_hash):
    prefix = filename
    clash = session.query(Chunk.id).filter(Chunk.chunk_id.startswith(f"{prefix}_chunk_", autoescape=True)).first()
    return f"{filename}_{file_hash[:8]}" if clash else prefix


def parse_pdf(pdf_path, total_pages, plan, image_stem):
    builder = ElementBuilder(image_stem, run_image_ocr=plan.image_ocr)
    failed_pages = []
    if total_pages < config.BATCH_PAGE_THRESHOLD:
        result = plan.convert(pdf_path)
        builder.add_docling_document(result.document, page_offset=0)
        del result
        gc.collect()
        return builder, failed_pages

    logger.info("Large PDF (%d pages): batch ingestion, %d pages per batch", total_pages, config.BATCH_SIZE_PAGES)
    for batch_path, page_offset in split_pdf_into_batches(pdf_path):
        try:
            result = plan.convert(batch_path)
            processed = get_processed_pages(result.document)
            builder.add_docling_document(result.document, page_offset)
            batch_pages = min(config.BATCH_SIZE_PAGES, total_pages - page_offset)
            missing = sorted(set(range(1, batch_pages + 1)) - processed)
            del result
            gc.collect()
            for page in missing:
                absolute_page = page_offset + page - 1
                retry_pdf = create_single_page_pdf(pdf_path, absolute_page)
                try:
                    retry = plan.convert(retry_pdf)
                    if get_processed_pages(retry.document):
                        builder.add_docling_document(retry.document, absolute_page)
                        logger.info("Recovered page %d", absolute_page + 1)
                    else:
                        failed_pages.append(absolute_page + 1)
                    del retry
                except Exception as error:
                    logger.warning("Retry failed for page %d: %s", absolute_page + 1, error)
                    failed_pages.append(absolute_page + 1)
                finally:
                    if os.path.exists(retry_pdf):
                        os.remove(retry_pdf)
        except Exception as error:
            logger.error("Batch starting at page %d failed: %s", page_offset + 1, error)
            failed_pages.extend(range(page_offset + 1, min(page_offset + config.BATCH_SIZE_PAGES, total_pages) + 1))
        finally:
            if os.path.exists(batch_path):
                os.remove(batch_path)
    return builder, sorted(set(failed_pages))


def ingest_document(pdf_path, ocr_mode="Auto Detect", progress=None):
    """Ingest one PDF. Returns a result dict with "status" in
    {"ingested", "duplicate", "failed"}. Unexpected errors are recorded in
    ingestion_runs and re-raised.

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
            if existing:
                document_id = existing.document_id
                logger.info("Duplicate: %s already ingested as %s (%s)", filename, existing.document_id, existing.filename)
                return finish("duplicate", message=f"Already ingested as {existing.filename}",
                              existing_filename=existing.filename)
            prefix = _choose_prefix(session, filename, file_hash)
        finally:
            session.close()

        total_pages = validate_pdf(pdf_path)
        plan = OcrPlan(ocr_mode, pdf_path)
        logger.info("Pages=%d OCR mode=%s ocr=%s pages_needing_ocr=%s", total_pages, plan.mode, plan.do_ocr,
                    plan.pages_needing_ocr[:20])

        report("parsing", pages=total_pages, ocr=plan.describe())
        parse_start = time.time()
        builder, failed_pages = parse_pdf(pdf_path, total_pages, plan, image_stem=f"{Path(filename).stem}_{file_hash[:8]}")
        stages["parse_seconds"] = round(time.time() - parse_start, 2)
        if not builder.elements:
            hint = " The PDF appears to be scanned; enable OCR." if plan.pages_needing_ocr and not plan.do_ocr else ""
            raise IngestionError(f"No extractable content found.{hint}")

        report("structuring", parse_seconds=stages["parse_seconds"])
        elements = builder.finalize(prefix, document_id, pdf_path)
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
            "parse_errors": (plan.errors + builder.errors)[:50],
            "chunk_prefix": prefix,
            "embedding_model": config.EMBEDDING_MODEL,
        }

        report("saving", embedding_seconds=stages["embedding_seconds"])
        faiss_start = time.time()
        with vector_store.write_lock():
            session = SessionLocal()
            try:
                if find_document_by_hash(session, file_hash):
                    return finish("duplicate", message="Ingested concurrently by another process")
                session.add(Document(document_id=document_id, filename=filename, file_path=pdf_path,
                                     file_hash=file_hash, status="completed", metadata_json=metadata))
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

                total_vectors = vector_store.append_and_commit(vectors, chunk_ids, commit)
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
