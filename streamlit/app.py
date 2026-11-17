import os
import sys

import streamlit as st

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)
from backend.ingestion import OCR_MODES, ingest_document, persist_upload, resolve_stored_path
from backend.retrieval import RetrievalError, legacy_table_structure, list_documents, search_documents
from backend.rag import answer_question
from backend import vector_store
from backend.models import SessionLocal
from streamlit_pdf_viewer import pdf_viewer

TYPE_LABELS = {
    "TextItem": "Text", "SectionHeaderItem": "Heading", "ListItem": "List", "TableItem": "Table",
    "TableRowItem": "Table row", "PictureItem": "Figure", "CaptionItem": "Caption",
    "FormulaItem": "Formula", "CodeItem": "Code",
}

st.set_page_config(page_title="StructRAG", page_icon="📚", layout="wide")
st.title("StructRAG — Structure-aware Multimodal RAG")


# --- Sidebar: document management -------------------------------------------------

st.sidebar.header("Document Management")
uploaded_file = st.sidebar.file_uploader("Upload PDF", type=["pdf"])

if uploaded_file:
    ocr_mode = st.sidebar.radio("OCR Mode", list(OCR_MODES))

    if st.sidebar.button("Ingest Document"):
        save_path = persist_upload(uploaded_file.getvalue(), uploaded_file.name)
        with st.spinner("Ingesting (parsing, extracting tables/images, embedding)..."):
            try:
                st.session_state.ingest_result = ingest_document(str(save_path), ocr_mode=ocr_mode)
            except Exception as error:
                st.session_state.ingest_result = {"status": "failed", "error": str(error),
                                                  "filename": uploaded_file.name}

result = st.session_state.get("ingest_result")
if result:
    if result["status"] == "ingested":
        counts = result.get("element_counts", {})
        st.sidebar.success(f"Ingested {result['filename']}")
        st.sidebar.caption(
            f"{result.get('page_count')} pages · {sum(counts.values())} elements · "
            f"{counts.get('TableItem', 0)} tables · {counts.get('PictureItem', 0)} figures · "
            f"{result.get('relationship_count', 0)} relationships · "
            f"OCR {'used' if result.get('ocr', {}).get('ocr_used') else 'not used'}"
        )
        if result.get("failed_pages"):
            st.sidebar.warning(f"Pages that could not be parsed: {result['failed_pages']}")
        if result.get("warnings"):
            with st.sidebar.expander(f"{len(result['warnings'])} extraction warnings"):
                for warning in result["warnings"]:
                    st.write(f"- {warning}")
    elif result["status"] == "duplicate":
        st.sidebar.info(f"{result['filename']} is already ingested ({result.get('message', '')}). Nothing was changed.")
    else:
        st.sidebar.error(f"Ingestion failed: {result.get('error')}")

with st.sidebar.expander("Indexed documents"):
    try:
        documents = list_documents()
    except Exception as error:
        documents = []
        st.error(f"Could not list documents: {error}")
    for document in documents:
        pages = document["metadata"].get("page_count", "?")
        st.write(f"**{document['filename']}** — {pages} pages ({document['status']})")
    if not documents:
        st.caption("No documents yet.")

if st.sidebar.button("Check index consistency"):
    session = SessionLocal()
    try:
        report = vector_store.diagnose(session)
    finally:
        session.close()
    (st.sidebar.success if report["ok"] else st.sidebar.error)(
        "FAISS / mapping / PostgreSQL consistent" if report["ok"] else "Inconsistencies found")
    for check in report["checks"]:
        st.sidebar.caption(f"{'✅' if check['ok'] else '❌'} {check['check']}: {check['detail']}")


# --- Search -------------------------------------------------------------------------

st.header("Search")
search_mode = st.radio("Search Mode", ["Specific Document", "All Documents"])
selected_documents = []
if search_mode == "Specific Document":
    document_keyword = st.text_input("Search Document")
    if document_keyword:
        matching_documents = search_documents(document_keyword)
        if matching_documents:
            selected_documents = st.multiselect("Matching Documents", matching_documents,
                                                format_func=os.path.basename)
        else:
            st.warning("No matching documents found.")

query = st.text_input("Ask a Question")

if st.button("Ask"):
    if not query:
        st.warning("Please enter a question.")
    elif search_mode == "Specific Document" and not selected_documents:
        st.warning("Please select a document.")
    else:
        with st.spinner("Retrieving evidence and generating a grounded answer..."):
            try:
                st.session_state.result = answer_question(
                    query, source_files=selected_documents if search_mode == "Specific Document" else None)
                st.session_state.pop("pdf_path", None)
            except RetrievalError as error:
                st.error(f"Retrieval failed: {error}")
                st.info("Run `python -m backend.manage check` for a full diagnostic.")


def open_source(chunk):
    st.session_state.pdf_path = chunk.source_file
    st.session_state.page_no = chunk.page_number
    st.session_state.bbox = (chunk.metadata_json or {}).get("bbox")


def render_table(item):
    chunk = item["chunk"]
    table = chunk.metadata_json.get("table") or legacy_table_structure(chunk)
    title = chunk.metadata_json.get("title")
    if title:
        st.markdown(f"**{title}**")
    if table and table.get("headers"):
        import pandas as pd

        headers = [f"{h} ({i + 1})" if table["headers"].count(h) > 1 else h for i, h in enumerate(table["headers"])]
        frame = pd.DataFrame(table["rows"], columns=headers)
        matched = set(item.get("matched_rows") or [])
        if matched:
            st.caption("Highlighted rows matched the question.")
            frame = frame.style.apply(
                lambda row: ["background-color: rgba(255, 215, 0, 0.3)" if row.name in matched else ""] * len(row),
                axis=1)
        st.dataframe(frame, width="stretch", hide_index=True)
    else:
        st.text(item["retrieved_content"])


def render_image(item):
    chunk = item["chunk"]
    metadata = chunk.metadata_json
    image_path = resolve_stored_path(chunk.image_path)
    if image_path and os.path.exists(image_path):
        st.image(str(image_path), caption=metadata.get("caption") or f"Page {chunk.page_number}")
    else:
        st.caption("Image file not available.")
    if metadata.get("caption"):
        st.markdown(f"**Caption:** {metadata['caption']}")
    if metadata.get("description"):
        st.markdown(f"**Description (vision model):** {metadata['description']}")
    if metadata.get("ocr_text"):
        with st.expander("Text inside image (OCR)"):
            st.text(metadata["ocr_text"])


if "result" in st.session_state:
    result = st.session_state.result
    evidence = result["evidence"]

    st.subheader("Answer")
    if result["insufficient_evidence"]:
        st.warning(result["answer"])
    elif result.get("error"):
        st.error(result["answer"])
    else:
        st.write(result["answer"])

    if result["citations"]:
        st.subheader("Sources")
        if not result["citations"][0].get("cited"):
            st.caption("The model did not cite specific evidence; all evidence supplied to it is listed.")
        by_number = {item["number"]: item for item in evidence}
        for citation in result["citations"]:
            kind = TYPE_LABELS.get(citation["chunk_type"], citation["chunk_type"])
            columns = st.columns([6, 1])
            columns[0].markdown(
                f"[{citation['marker']}] **{citation['filename']}** — Page {citation['page_number']}"
                f" · {kind}" + (f" · _{citation['section']}_" if citation.get("section") else ""))
            if columns[1].button("Open", key=f"cite_{citation['marker']}"):
                open_source(by_number[citation["marker"]]["chunk"])

    with st.expander(f"Retrieved Context ({len(evidence)} evidence items)"):
        for item in evidence:
            chunk = item["chunk"]
            kind = TYPE_LABELS.get(chunk.chunk_type, chunk.chunk_type)
            st.markdown(f"### Evidence [{item['number']}] — {kind}")
            provenance = ", ".join(item["retrieval_sources"])
            if item.get("relation"):
                provenance += f" · via {item['relation']}"
            st.markdown(
                f"**Source:** {chunk.filename}  \n**Section:** {chunk.section_path or 'N/A'}  \n"
                f"**Page:** {chunk.page_number}  \n**Type:** {kind}  \n"
                f"**Retrieved by:** {provenance} · score {item['score']}"
            )
            if st.button(f"Open Page {chunk.page_number}", key=f"open_{item['number']}"):
                open_source(chunk)
            if chunk.chunk_type == "TableItem":
                render_table(item)
            elif chunk.chunk_type == "PictureItem":
                render_image(item)
            else:
                st.markdown(f"**Content:** {item['retrieved_content']}")
            st.divider()

    with st.expander("Diagnostics"):
        st.json({"analysis": result["analysis"], **result["diagnostics"]})

    if "pdf_path" in st.session_state:
        pdf_path = st.session_state.pdf_path
        page_no = st.session_state.page_no
        if not pdf_path or not os.path.exists(pdf_path):
            st.error(f"Source file not found: {pdf_path}")
        elif page_no:
            st.subheader(f"PDF Viewer — {os.path.basename(pdf_path)}, Page {page_no}")
            annotations = []
            bbox = st.session_state.get("bbox")
            if bbox:
                annotations.append({"page": page_no, "x": bbox["l"], "y": bbox["t"],
                                    "width": bbox["r"] - bbox["l"], "height": bbox["b"] - bbox["t"],
                                    "color": "red"})
            with open(pdf_path, "rb") as handle:
                pdf_bytes = handle.read()
            pdf_viewer(pdf_bytes, pages_to_render=[page_no], annotations=annotations,
                       key=f"pdf_{os.path.basename(pdf_path)}_{page_no}")
