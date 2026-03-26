from pydantic import BaseModel
from typing import Optional, List


class PolygonPoint(BaseModel):
    x: float
    y: float


class BoundingPolygon(BaseModel):
    tl: PolygonPoint  # top-left
    tr: PolygonPoint  # top-right
    br: PolygonPoint  # bottom-right
    bl: PolygonPoint  # bottom-left
    


class ExtractedField(BaseModel):
    key: str
    value: Optional[str]
    confidence: float
    page_number: Optional[int] = None
    key_polygon: Optional[BoundingPolygon] = None
    value_polygon: Optional[BoundingPolygon] = None


class DocumentExtractionResult(BaseModel):
    source_file: str
    total_fields: int
    fields_with_values: int
    fields_without_values: int
    extracted_fields: List[ExtractedField]