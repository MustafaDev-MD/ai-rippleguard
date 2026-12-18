from html import escape
import logging

import streamlit as st
from sqlalchemy.orm import Session
from config import EDGE_SIMILARITY_THRESHOLD
from database.repository import (
    document_exists,
    save_document_with_clauses,
    get_workspace_documents,
    delete_document,
    get_workspace_clauses,
    replace_workspace_edges,
    get_workspace_edges,
)
from engines.pdf_processor import compute_file_hash, extract_clauses_from_pdf
from engines.local_models import LocalModelError
from engines.nlp_processor import encode_texts, extract_entities_and_rules
from engines.dependency_graph import build_dependency_edges


logger = logging.getLogger(__name__)


def _rebuild_graph(db: Session, workspace_id: int, threshold: float):
    clauses = get_workspace_clauses(db, workspace_id)
    edges = build_dependency_edges(clauses, threshold=threshold)
    replace_workspace_edges(db, workspace_id, edges)
    return len(clauses), len(edges)


def render_workspace_page(db: Session, workspace_id: int):
    st.header("Documents")
    overview = st.empty()

    with st.container(key="document_upload"):
        st.subheader("Upload policy PDFs")
        uploaded_files = st.file_uploader("PDF files", type=["pdf"], accept_multiple_files=True)
        with st.container(key="document_upload_actions"):
            department_col, settings_col, action_col = st.columns([2, 1.3, 1.5], vertical_alignment="bottom")
            with department_col:
                department = st.selectbox(
                    "Department",
                    ["Finance", "Operations", "Compliance", "Customer Support", "HR", "IT & Security", "Procurement", "General"],
                    help="Applies to every PDF in this upload.",
                )
            with settings_col:
                with st.popover("Graph settings", icon=":material/tune:", width="stretch"):
                    sim_threshold = st.slider(
                        "Link threshold", min_value=0.45, max_value=0.85,
                        value=float(EDGE_SIMILARITY_THRESHOLD), step=0.02,
                        help="A higher threshold links only more similar clauses.",
                    )
            with action_col:
                index_clicked = st.button("Index PDFs", type="primary", icon=":material/upload_file:", width="stretch")

        if index_clicked:
            if not uploaded_files:
                st.warning("Please upload at least one PDF file first.")
            else:
                existing_docs = get_workspace_documents(db, workspace_id)
                doc_index = len(existing_docs) + 1

                for idx, uf in enumerate(uploaded_files):
                    file_bytes = uf.getvalue()
                    file_hash = compute_file_hash(file_bytes)

                    if document_exists(db, workspace_id, file_hash):
                        st.info(f"Skipped duplicate file: **{uf.name}**")
                        continue

                    with st.spinner(f"Parsing & embedding '{uf.name}'..."):
                        prefix = f"DOC{doc_index + idx}"
                        parsed = extract_clauses_from_pdf(file_bytes, doc_prefix=prefix)
                        raw_clauses = parsed["clauses"]

                        if not raw_clauses:
                            st.warning(f"No selectable text found in '{uf.name}' (OCR required for scanned PDFs).")
                            continue

                        texts = [c["clause_text"] for c in raw_clauses]
                        try:
                            embeddings = encode_texts(texts)
                        except LocalModelError as error:
                            logger.exception("The server could not load the document embedding model")
                            st.error(str(error))
                            break

                        for c_obj, emb in zip(raw_clauses, embeddings):
                            c_obj["entities_json"] = extract_entities_and_rules(c_obj["clause_text"])
                            c_obj["embedding"] = emb

                        save_document_with_clauses(
                            db=db,
                            workspace_id=workspace_id,
                            filename=uf.name,
                            department=department,
                            total_pages=parsed["total_pages"],
                            file_hash=file_hash,
                            clauses_data=raw_clauses,
                        )
                        st.success(f"Indexed **{uf.name}** ({parsed['total_pages']} pages, {len(raw_clauses)} clauses)")

                else:
                    with st.spinner("Constructing cross-document dependency network..."):
                        total_c, total_e = _rebuild_graph(db, workspace_id, sim_threshold)
                        st.success(f"Dependency network updated: **{total_c} clauses** and **{total_e} cross-document links**.")

    docs = get_workspace_documents(db, workspace_id)
    clauses = get_workspace_clauses(db, workspace_id)
    edges = get_workspace_edges(db, workspace_id)

    with overview.container():
        with st.container(key="document_overview"):
            m1, m2, m3 = st.columns(3)
            m1.metric("Documents", len(docs))
            m2.metric("Indexed clauses", len(clauses))
            m3.metric("Dependency links", len(edges))

    if not docs:
        return

    with st.container(key="document_library", gap="small"):
        st.subheader("Indexed documents")
        for doc in docs:
            with st.container(key=f"document_row_{doc.id}"):
                details, actions = st.columns([5, 1], vertical_alignment="center")
                with details:
                    pages = "page" if doc.total_pages == 1 else "pages"
                    department = escape(doc.department or "General")
                    st.html(
                        '<div>'
                        f'<div class="rg-document-name">{escape(doc.filename)}</div>'
                        f'<div class="rg-document-meta">{department} · {doc.total_pages} {pages}</div>'
                        '</div>'
                    )
                if actions.button("Delete", icon=":material/delete:", key=f"del_doc_{doc.id}"):
                    notice = f"Deleted {doc.filename}."
                    delete_document(db, doc.id)
                    _rebuild_graph(db, workspace_id, EDGE_SIMILARITY_THRESHOLD)
                    st.session_state["notice"] = notice
                    st.rerun()
