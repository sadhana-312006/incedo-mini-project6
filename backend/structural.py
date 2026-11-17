"""Document structure: heading hierarchy, cross-references and relationships.

Elements passed to build_relationships are plain dicts produced by the
ingestion builder with at least:
    chunk_id, chunk_type, order, page_number, section_key (chunk_id of the
    governing heading or None), parent_heading (for headings), caption_of,
    parent_id (table rows), labels, references
"""

import re

from backend import config
from backend import element_types as m
from backend.serializers import normalize_number

_DOTTED = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+\S")
_ROMAN_HEADING = re.compile(r"^([IVXLC]+)\.\s+\S")
_LETTER_HEADING = re.compile(r"^([A-Z])\.\s+\S")
_PAREN_HEADING = re.compile(r"^(\d+)\)\s+\S")


def heading_level(text, docling_level=None):
    """Infer heading depth from numbering; fall back to Docling's level."""
    text = (text or "").strip()
    match = _DOTTED.match(text)
    if match:
        return match.group(1).count(".") + 1
    roman = _ROMAN_HEADING.match(text)
    # Single letters other than I/V/X ("C. Encryption") are subsection letters.
    if roman and (len(roman.group(1)) > 1 or roman.group(1) in "IVX"):
        return 1
    if _LETTER_HEADING.match(text):
        return 2
    if _PAREN_HEADING.match(text):
        return 3
    try:
        return max(1, int(docling_level)) if docling_level is not None else 1
    except (TypeError, ValueError):
        return 1


def heading_label(text):
    """'IV. SYSTEM ARCHITECTURE' -> 'section:4', '3.2 Foo' -> 'section:3.2'."""
    text = (text or "").strip()
    match = _DOTTED.match(text)
    if match:
        return f"section:{match.group(1)}"
    match = _ROMAN_HEADING.match(text)
    if match and (len(match.group(1)) > 1 or match.group(1) in "IVX"):
        number = normalize_number(match.group(1))
        return f"section:{number}" if number else None
    return None


_REFERENCE_PATTERNS = [
    ("figure", re.compile(r"\bfig(?:ure)?s?\.?\s*(\d+)", re.IGNORECASE)),
    # Keyword is case-insensitive; roman numerals must be upper case.
    ("table", re.compile(r"\b(?i:tables?)\s+([IVXLCDM]+|\d+)\b")),
    ("section", re.compile(r"\b(?i:sec(?:tion)?s?\.?)\s+([IVXLC]+|\d+(?:\.\d+)*)\b")),
]


def extract_references(text):
    """Return labels such as {'figure:2', 'table:9'} mentioned in text."""
    labels = set()
    for kind, pattern in _REFERENCE_PATTERNS:
        for match in pattern.finditer(text or ""):
            number = normalize_number(match.group(1))
            if number:
                labels.add(f"{kind}:{number}")
    return labels


FLOW_TYPES = {m.TEXT, m.HEADING, m.LIST, m.TABLE, m.IMAGE, m.CAPTION, m.FORMULA, m.CODE}


def _windowed_pairs(members, window):
    for i, source in enumerate(members):
        for target in members[i + 1:i + 1 + window]:
            yield source, target


def build_relationships(elements, window=None):
    """Return a list of (source_chunk_id, target_chunk_id, type, metadata)."""
    window = window or config.RELATION_WINDOW
    edges = {}

    def add(source, target, relationship_type, **metadata):
        if source and target and source != target:
            edges.setdefault((source, target, relationship_type), metadata or None)

    ordered = sorted(elements, key=lambda e: e["order"])
    flow = [e for e in ordered if e["chunk_type"] in FLOW_TYPES]

    for previous, current in zip(flow, flow[1:]):
        add(previous["chunk_id"], current["chunk_id"], m.NEXT)
        add(current["chunk_id"], previous["chunk_id"], m.PREVIOUS)

    by_page, by_section = {}, {}
    for element in flow:
        if element.get("page_number") is not None:
            by_page.setdefault(element["page_number"], []).append(element["chunk_id"])
        if element.get("section_key"):
            by_section.setdefault(element["section_key"], []).append(element["chunk_id"])
    for relationship_type, groups in ((m.SAME_PAGE, by_page), (m.SAME_SECTION, by_section)):
        for members in groups.values():
            for source, target in _windowed_pairs(members, window):
                add(source, target, relationship_type)
                add(target, source, relationship_type)

    by_label = {}
    for element in ordered:
        for label in element.get("labels") or ():
            by_label.setdefault(label, element["chunk_id"])

    for element in ordered:
        chunk_id, chunk_type = element["chunk_id"], element["chunk_type"]
        section_key = element.get("section_key")

        # A heading's section_key is itself; its container is parent_heading.
        if chunk_type == m.HEADING:
            parent = element.get("parent_heading")
            if parent:
                add(parent, chunk_id, m.CONTAINS)
                add(parent, chunk_id, m.PARENT_OF)
                add(chunk_id, parent, m.CHILD_OF)
        elif section_key and chunk_type != m.TABLE_ROW:
            add(section_key, chunk_id, m.CONTAINS)
            if chunk_type == m.TABLE:
                add(chunk_id, section_key, m.TABLE_OF_SECTION)
            elif chunk_type == m.IMAGE:
                add(chunk_id, section_key, m.IMAGE_OF_SECTION)

        if element.get("caption_of"):
            add(chunk_id, element["caption_of"], m.CAPTION_OF)

        if element.get("parent_id"):
            add(element["parent_id"], chunk_id, m.PARENT_OF)
            add(chunk_id, element["parent_id"], m.CHILD_OF)

        own_labels = set(element.get("labels") or ())
        for label in element.get("references") or ():
            target = by_label.get(label)
            if target and label not in own_labels and target != element.get("caption_of"):
                add(chunk_id, target, m.REFERENCES, label=label)
                add(target, chunk_id, m.REFERENCED_BY, label=label)

    return [(s, t, r, meta) for (s, t, r), meta in edges.items()]


# --- Spatial relationships from bounding boxes (S1) --------------------------------------

NEAR_FRACTION = 0.03        # max edge-to-edge gap, as a fraction of page height (~25 pt on A4)
MAX_NEAR_PER_ELEMENT = 6
REGION_OVERLAP = 0.5        # share of a text box that must lie on a figure/table
COLUMN_OVERLAP = 0.5        # horizontal overlap needed for ABOVE/BELOW


def _box(element):
    box = element.get("bbox")
    if not box or box.get("page_height") in (None, 0):
        return None
    return box


def _gap(a, b):
    dx = max(0.0, max(a["l"], b["l"]) - min(a["r"], b["r"]))
    dy = max(0.0, max(a["t"], b["t"]) - min(a["b"], b["b"]))
    return (dx * dx + dy * dy) ** 0.5


def _overlap_share(inner, outer):
    width = max(0.0, min(inner["r"], outer["r"]) - max(inner["l"], outer["l"]))
    height = max(0.0, min(inner["b"], outer["b"]) - max(inner["t"], outer["t"]))
    area = max(1e-6, (inner["r"] - inner["l"]) * (inner["b"] - inner["t"]))
    return width * height / area


def build_spatial_relationships(elements):
    """Layout edges between elements on the same page, from Docling bounding
    boxes (top-left origin, PDF points). Elements need chunk_id, chunk_type,
    page_number and bbox. Table rows have no box of their own and are skipped.

    Returns [(source, target, type, metadata)]."""
    edges = {}

    def add(source, target, relationship_type, **metadata):
        if source != target:
            edges.setdefault((source, target, relationship_type), metadata or None)

    pages = {}
    for element in elements:
        box = _box(element)
        if box is not None and element.get("page_number") is not None and element["chunk_type"] != m.TABLE_ROW:
            pages.setdefault((element.get("document"), element["page_number"]), []).append((element, box))

    for members in pages.values():
        page_height = members[0][1]["page_height"]
        near_limit = NEAR_FRACTION * page_height
        regions = [(e, b) for e, b in members if e["chunk_type"] in (m.IMAGE, m.TABLE)]
        for element, box in members:
            if element["chunk_type"] not in (m.IMAGE, m.TABLE):
                for region, region_box in regions:
                    share = _overlap_share(box, region_box)
                    if share >= REGION_OVERLAP:
                        add(element["chunk_id"], region["chunk_id"], m.INSIDE_REGION, overlap=round(share, 2))
                        add(region["chunk_id"], element["chunk_id"], m.REGION_CONTAINS, overlap=round(share, 2))

            distances = sorted(
                ((_gap(box, other_box), other) for other, other_box in members if other is not element),
                key=lambda pair: pair[0])
            for distance, other in distances[:MAX_NEAR_PER_ELEMENT]:
                if distance <= near_limit:
                    add(element["chunk_id"], other["chunk_id"], m.SPATIAL_NEAR, gap=round(distance, 1))
                    add(other["chunk_id"], element["chunk_id"], m.SPATIAL_NEAR, gap=round(distance, 1))

            below = None
            for other, other_box in members:
                if other is element or other_box["t"] < box["b"] - 2:
                    continue
                shared = min(box["r"], other_box["r"]) - max(box["l"], other_box["l"])
                narrow = max(1e-6, min(box["r"] - box["l"], other_box["r"] - other_box["l"]))
                if shared / narrow >= COLUMN_OVERLAP and (below is None or other_box["t"] < below[1]["t"]):
                    below = (other, other_box)
            if below is not None:
                gap = round(below[1]["t"] - box["b"], 1)
                add(element["chunk_id"], below[0]["chunk_id"], m.ABOVE, gap=gap)
                add(below[0]["chunk_id"], element["chunk_id"], m.BELOW, gap=gap)

    return [(s, t, r, meta) for (s, t, r), meta in edges.items()]
