"""Element (chunk_type) and relationship type names.

chunk_type values keep the Docling class names used by the original pipeline
so previously ingested rows remain valid.
"""

TEXT = "TextItem"
HEADING = "SectionHeaderItem"
LIST = "ListItem"
TABLE = "TableItem"
TABLE_ROW = "TableRowItem"
IMAGE = "PictureItem"
CAPTION = "CaptionItem"
FORMULA = "FormulaItem"
CODE = "CodeItem"

CONTAINS = "CONTAINS"
NEXT = "NEXT"
PREVIOUS = "PREVIOUS"
SAME_PAGE = "SAME_PAGE"
SAME_SECTION = "SAME_SECTION"
CAPTION_OF = "CAPTION_OF"
REFERENCES = "REFERENCES"
REFERENCED_BY = "REFERENCED_BY"
PARENT_OF = "PARENT_OF"
CHILD_OF = "CHILD_OF"
TABLE_OF_SECTION = "TABLE_OF_SECTION"
IMAGE_OF_SECTION = "IMAGE_OF_SECTION"

# Spatial (layout) relationships derived from Docling bounding boxes (S1).
SPATIAL_NEAR = "SPATIAL_NEAR"          # boxes close on the page (symmetric)
ABOVE = "ABOVE"                        # source is directly above target in the same column
BELOW = "BELOW"                        # source is directly below target in the same column
INSIDE_REGION = "INSIDE_REGION"        # text lying on a figure/table (labels, legends)
REGION_CONTAINS = "REGION_CONTAINS"    # figure/table -> text lying on it
SPATIAL_TYPES = (SPATIAL_NEAR, ABOVE, BELOW, INSIDE_REGION, REGION_CONTAINS)
