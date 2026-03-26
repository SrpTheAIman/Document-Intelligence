import os
from typing import List,Optional
from azure.ai.formrecognizer import DocumentAnalysisClient
from azure.core.credentials import AzureKeyCredential

# Correct import
from app.models import ExtractedField, DocumentExtractionResult, BoundingPolygon, PolygonPoint
from app.config import AZURE_ENDPOINT, AZURE_KEY


client = DocumentAnalysisClient(
    endpoint=AZURE_ENDPOINT,
    credential=AzureKeyCredential(AZURE_KEY)
)


def polygon_to_bounding(polygon) -> Optional[BoundingPolygon]:
    """
    Convert Azure polygon points to labeled BoundingPolygon.
    Azure returns 4 points clockwise: top-left, top-right, bottom-right, bottom-left
    """
    if not polygon or len(polygon) < 4:
        return None
    return BoundingPolygon(
        tl=PolygonPoint(x=polygon[0].x, y=polygon[0].y),
        tr=PolygonPoint(x=polygon[1].x, y=polygon[1].y),
        br=PolygonPoint(x=polygon[2].x, y=polygon[2].y),
        bl=PolygonPoint(x=polygon[3].x, y=polygon[3].y),
    )



def analyze_document(file_bytes: bytes, filename: str) -> DocumentExtractionResult:
    poller = client.begin_analyze_document("prebuilt-document", file_bytes)
    result = poller.result()

    extracted: List[ExtractedField] = []

    for kv in result.key_value_pairs:
        if not kv.key:
            continue

        key_text = kv.key.content.strip()

        confidence = (
            round(kv.confidence, 4)
            if kv.confidence is not None else 0.0
        )

        value_text = (
            kv.value.content.strip()
            if kv.value and kv.value.content else None
        )

        # --- Citation: page number + bounding polygons ---
        page_number = None
        key_polygon = None
        value_polygon = None

        if kv.key.bounding_regions:
            page_number = kv.key.bounding_regions[0].page_number
            key_polygon = polygon_to_bounding(kv.key.bounding_regions[0].polygon)

        if kv.value and kv.value.bounding_regions:
            value_polygon = polygon_to_bounding(kv.value.bounding_regions[0].polygon)

        extracted.append(
            ExtractedField(
                key=key_text,
                value=value_text,
                confidence=confidence,
                page_number=page_number,
                key_polygon=key_polygon,
                value_polygon=value_polygon
            )
        )

    with_values = sum(1 for f in extracted if f.value)

    return DocumentExtractionResult(
        source_file=filename,
        total_fields=len(extracted),
        fields_with_values=with_values,
        fields_without_values=len(extracted) - with_values,
        extracted_fields=extracted
    )