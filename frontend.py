import streamlit as st
import requests
import json
import pandas as pd
import io
import base64
import fitz
from PIL import Image, ImageDraw

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Azure Document Extractor", page_icon="📄", layout="wide")
st.title("📄 Azure Document Extractor")
st.caption("Upload PDFs to extract key-value data using Azure Document Intelligence")

# --- Initialize session state ---
if "api_response" not in st.session_state:
    st.session_state.api_response = None
if "uploaded_file_names" not in st.session_state:
    st.session_state.uploaded_file_names = []


def render_page_with_highlight(pdf_bytes: bytes, page_num: int,
                                key_polygon, value_polygon) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[page_num - 1]
    DPI = 150
    scale = DPI / 72
    mat = fitz.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=mat)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    draw = ImageDraw.Draw(img, "RGBA")

    page_width_inches = page.rect.width / 72
    page_height_inches = page.rect.height / 72
    px_per_inch_x = pix.width / page_width_inches
    px_per_inch_y = pix.height / page_height_inches

    def polygon_to_pixels(polygon):
        if not polygon:                          
            return None                          
        xs = [polygon["tl"]["x"], polygon["tr"]["x"],
              polygon["br"]["x"], polygon["bl"]["x"]]
        ys = [polygon["tl"]["y"], polygon["tr"]["y"],
              polygon["br"]["y"], polygon["bl"]["y"]]
        xs_px = [x * px_per_inch_x for x in xs]
        ys_px = [y * px_per_inch_y for y in ys]
        return (min(xs_px), min(ys_px), max(xs_px), max(ys_px))

    if key_polygon:
        bbox = polygon_to_pixels(key_polygon)
        if bbox:
            draw.rectangle(bbox, fill=(59, 130, 246, 80),
                           outline=(59, 130, 246, 255), width=2)

    if value_polygon:
        bbox = polygon_to_pixels(value_polygon)
        if bbox:
            draw.rectangle(bbox, fill=(251, 146, 60, 80),
                           outline=(234, 88, 12, 255), width=2)

    doc.close()
    return img


# --- File Upload ---
uploaded_files = st.file_uploader(
    "Upload PDF files", type=["pdf"],
    accept_multiple_files=True,
    help="You can upload multiple PDFs at once"
)

if uploaded_files:
    st.info(f"📂 {len(uploaded_files)} file(s) selected: "
            f"{', '.join([f.name for f in uploaded_files])}")
    extract_btn = st.button("⚡ Extract Data", type="primary")

    if extract_btn:
        with st.spinner(f"Processing {len(uploaded_files)} file(s) via API..."):
            try:
                files_payload = [
                    ("files", (f.name, f.read(), "application/pdf"))
                    for f in uploaded_files
                ]
                response = requests.post(
                    f"{API_URL}/extract", files=files_payload, timeout=300
                )
                response.raise_for_status()
                # ✅ Save to session state — survives row-click reruns
                st.session_state.api_response = response.json()
                st.session_state.uploaded_file_names = [f.name for f in uploaded_files]

            except requests.exceptions.ConnectionError:
                st.error("❌ Cannot connect to FastAPI. Run: `uvicorn app.main:app --reload`")
                st.stop()
            except requests.exceptions.Timeout:
                st.error("❌ Request timed out. Try fewer or smaller PDFs.")
                st.stop()
            except requests.exceptions.HTTPError:
                st.error(f"❌ API error {response.status_code}: {response.text}")
                st.stop()

# --- Show results if available in session state ---
if st.session_state.api_response:
    api_response = st.session_state.api_response

    c1, c2, c3 = st.columns(3)
    c1.metric("Total Uploaded", api_response["total_files"])
    c2.metric("✅ Successful", api_response["successful"])
    c3.metric("❌ Failed", api_response["failed"])

    if api_response["errors"]:
        for err in api_response["errors"]:
            st.error(f"❌ {err['file']}: {err['error']}")

    st.divider()
    all_results = api_response["documents"]

    if all_results:
        st.success(f"Extracted data from {len(all_results)} file(s)")

        for doc_idx, doc in enumerate(all_results):
            with st.expander(f"📄 {doc['source_file']}", expanded=True):
                m1, m2, m3 = st.columns(3)
                m1.metric("Total Fields", doc["total_fields"])
                m2.metric("With Values", doc["fields_with_values"])
                m3.metric("Empty Fields", doc["fields_without_values"])

                if not doc["extracted_fields"]:
                    st.warning("No key-value pairs found.")
                    continue

                df = pd.DataFrame([
                    {
                        "Key": f["key"],
                        "Value": f["value"] if f["value"] else "—",
                        "Confidence": f"{round(f['confidence'] * 100, 1)}%",
                        "Page": f["page_number"] if f["page_number"] else "—",
                    }
                    for f in doc["extracted_fields"]
                ])

                col_table, col_citation = st.columns([3, 2])

                with col_table:
                    st.markdown("**Extracted Fields**")
                    # Unique key per document so selections don't clash
                    selected = st.dataframe(
                        df,
                        use_container_width=True,
                        hide_index=False,
                        on_select="rerun",
                        selection_mode="single-row",
                        key=f"df_{doc_idx}"
                    )

                with col_citation:
                    st.markdown("**Citation — select a row to highlight**")
                    selected_rows = (
                        selected.selection.rows
                        if selected and selected.selection
                        else []
                    )

                    if selected_rows:
                        row_idx = selected_rows[0]
                        field = doc["extracted_fields"][row_idx]

                        if field.get("page_number") and doc.get("pdf_base64"):
                            pdf_bytes = base64.b64decode(doc["pdf_base64"])
                            img = render_page_with_highlight(
                                pdf_bytes,
                                field["page_number"],
                                field.get("key_polygon"),
                                field.get("value_polygon")
                            )
                            st.image(
                                img,
                                caption=(
                                    f"Page {field['page_number']} — "
                                    f"🔵 Key: {field['key']}  |  "
                                    f"🟠 Value: {field['value'] or '—'}"
                                ),
                                use_container_width=True
                            )
                        else:
                            st.info("No location data available for this field.")
                    else:
                        st.info("👆 Click any row in the table to see its location in the PDF.")

        st.divider()

        # --- Export (strip pdf_base64) ---
        st.subheader("⬇️ Export Results")
        col_json, col_csv = st.columns(2)

        export_docs = [
            {k: v for k, v in doc.items() if k != "pdf_base64"}
            for doc in all_results
        ]

        col_json.download_button(
            label="⬇️ Download JSON",
            data=json.dumps(export_docs, indent=2),
            file_name="extraction_result.json",
            mime="application/json",
            type="primary",
            use_container_width=True
        )

        rows = []
        for doc in export_docs:
            for field in doc["extracted_fields"]:
                rows.append({
                    "source_file": doc["source_file"],
                    "key": field["key"],
                    "value": field["value"],
                    "confidence": field["confidence"],
                    "page_number": field.get("page_number"),
                })
        csv_buffer = io.StringIO()
        pd.DataFrame(rows).to_csv(csv_buffer, index=False)
        col_csv.download_button(
            label="⬇️ Download CSV",
            data=csv_buffer.getvalue(),
            file_name="extraction_result.csv",
            mime="text/csv",
            type="primary",
            use_container_width=True
        )

    # --- Clear results button ---
    st.divider()
    if st.button("🔄 Clear & Upload New Files"):
        st.session_state.api_response = None
        st.session_state.uploaded_file_names = []
        st.rerun()