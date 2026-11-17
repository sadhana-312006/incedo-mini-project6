"""Serialization of Docling items into StructRAG element content."""

import re

from backend import config

logger = config.get_logger("structrag.serializers")

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman_to_int(value):
    value = value.upper()
    if not value or any(ch not in _ROMAN for ch in value):
        return None
    total = 0
    for index, ch in enumerate(value):
        current = _ROMAN[ch]
        following = _ROMAN[value[index + 1]] if index + 1 < len(value) else 0
        total += -current if current < following else current
    return total


def normalize_number(token):
    """'IX' -> '9', '3' -> '3', '3.2' -> '3.2'."""
    token = token.strip().rstrip(".")
    if re.fullmatch(r"\d+(\.\d+)*", token):
        return token
    as_int = roman_to_int(token)
    return str(as_int) if as_int else None


_FIGURE_CAPTION = re.compile(r"^\s*(?:fig(?:ure)?\.?)\s*(\d+)\s*[.:\-]?", re.IGNORECASE)
_TABLE_CAPTION = re.compile(r"^\s*table\s+([IVXLCDM]+|\d+)\b\.?", re.IGNORECASE)


def caption_label(text):
    """Return ('figure'|'table', number) if text looks like a caption."""
    if not text:
        return None
    match = _FIGURE_CAPTION.match(text)
    if match:
        return ("figure", match.group(1))
    match = _TABLE_CAPTION.match(text)
    if match:
        number = normalize_number(match.group(1))
        if number:
            return ("table", number)
    return None


def is_bare_table_label(text):
    """True for IEEE-style table labels on their own line, e.g. 'TABLE IX'."""
    return bool(re.fullmatch(r"\s*TABLE\s+([IVXLCDM]+|\d+)\.?\s*", text or "", re.IGNORECASE))


def serialize_text(item):
    return (item.text or "").strip()


def serialize_formula(item):
    for attribute in ("orig", "text"):
        try:
            value = getattr(item, attribute)
            if value and value.strip():
                return f"FORMULA: {value.strip()}"
        except Exception:
            pass
    return ""


# --- Tables ------------------------------------------------------------------

def _cell_text(cell):
    return " ".join((cell.text or "").split())


def table_structure(table_item):
    """Return {"headers": [...], "rows": [[...], ...]} preserving the grid."""
    data = getattr(table_item, "data", None)
    grid = getattr(data, "grid", None) if data else None
    if not grid:
        return {"headers": [], "rows": []}

    header_count = 0
    for row in grid:
        flagged = [cell for cell in row if _cell_text(cell)]
        if flagged and all(getattr(cell, "column_header", False) for cell in flagged):
            header_count += 1
        else:
            break
    if header_count == 0 and len(grid) > 1:
        header_count = 1

    width = max(len(row) for row in grid)
    headers = []
    for column in range(width):
        parts = []
        for row in grid[:header_count]:
            if column < len(row):
                text = _cell_text(row[column])
                if text and text not in parts:
                    parts.append(text)
        headers.append(" / ".join(parts) or f"Column {column + 1}")

    rows = []
    for row in grid[header_count:]:
        values = [_cell_text(cell) for cell in row] + [""] * (width - len(row))
        if any(values):
            rows.append(values)
    return {"headers": headers, "rows": rows}


def _md_escape(value):
    return value.replace("|", "\\|")


def table_markdown(headers, rows, row_marks=None):
    if not headers:
        return ""
    lines = ["| " + " | ".join(_md_escape(h) for h in headers) + " |",
             "|" + "---|" * len(headers)]
    for index, row in enumerate(rows):
        mark = "► " if row_marks and index in row_marks else ""
        lines.append("| " + mark + " | ".join(_md_escape(v) for v in row) + " |")
    return "\n".join(lines)


def row_text(headers, row):
    return " | ".join(f"{header}: {value}" for header, value in zip(headers, row) if value)


def serialize_table(table_item, title=""):
    """Return (content, metadata) for a whole table."""
    structure = table_structure(table_item)
    headers, rows = structure["headers"], structure["rows"]
    markdown = table_markdown(headers, rows)
    content = markdown or "EMPTY TABLE"
    if title:
        content = f"TABLE: {title}\n\n{content}"
    metadata = {
        "title": title,
        "headers": headers,
        "row_count": len(rows),
        "column_count": len(headers),
        "table": structure,
    }
    return content, metadata


# --- Pictures ----------------------------------------------------------------

def extract_ocr_text(image):
    try:
        import pytesseract

        return pytesseract.image_to_string(image.convert("L")).strip()
    except Exception as error:
        logger.warning("Image OCR failed: %s", error)
        return ""


def serialize_picture(picture_item, document, caption, run_ocr=True):
    """Return (content, image, details). Each step is isolated so that one
    failing image never aborts document ingestion."""
    details = {"caption": caption, "ocr_text": "", "description": "", "errors": []}
    image = None
    try:
        image = picture_item.get_image(document)
    except Exception as error:
        details["errors"].append(f"image extraction: {error}")

    if image is not None:
        width, height = image.size
        details["width"], details["height"] = width, height
        if min(width, height) < config.MIN_IMAGE_SIDE_PX:
            details["errors"].append("image too small for OCR/description")
        else:
            if run_ocr:
                details["ocr_text"] = extract_ocr_text(image)
            if config.ENABLE_IMAGE_DESCRIPTION:
                try:
                    from backend.vision_model import generate_image_description

                    details["description"] = generate_image_description(image)
                except Exception as error:
                    logger.warning("Image description failed: %s", error)
                    details["errors"].append(f"description: {error}")

    content = (
        f"IMAGE CAPTION: {caption}\n"
        f"OCR TEXT: {details['ocr_text']}\n"
        f"VISION DESCRIPTION: {details['description']}"
    )
    return content, image, details
