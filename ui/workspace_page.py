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
from engines.nlp_processor import encode_texts, extract_entities_and_rules
from engines.dependency_graph import build_dependency_edges


def _rebuild_graph(db: Session, workspace_id: int, threshold: float):
    clauses = get_workspace_clauses(db, workspace_id)
    edges = build_dependency_edges(clauses, threshold=threshold)
    replace_workspace_edges(db, workspace_id, edges)
    return len(clauses), len(edges)


def render_workspace_page(db: Session, workspace_id: int):
    st.header("Document Ingestion & Dependency Indexing")

    with st.expander("Upload Organizational PDFs (Policies, SOPs, BRDs, SLAs)", expanded=True):
        col1, col2 = st.columns([2, 1])
        with col1:
            uploaded_files = st.file_uploader(
                "Select one or more PDF files",
                type=["pdf"],
                accept_multiple_files=True,
            )
        with col2:
            department = st.selectbox(
                "Document Department Tag",
                ["Finance", "Operations", "Compliance", "Customer Support", "HR", "IT & Security", "Procurement", "General"],
            )
            sim_threshold = st.slider(
                "Dependency Edge Threshold",
                min_value=0.45,
                max_value=0.85,
                value=float(EDGE_SIMILARITY_THRESHOLD),
                step=0.02,
            )

        if st.button("Process & Index Uploaded PDFs", type="primary"):
            if not uploaded_files:
                st.warning("Please upload at least one PDF file first.")
            else:
                existing_docs = get_workspace_documents(db, workspace_id)
                doc_index = len(existing_docs) + 1

                for idx, uf in enumerate(uploaded_files):
                    file_bytes = uf.read()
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
                        embeddings = encode_texts(texts)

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

                with st.spinner("Constructing cross-document dependency network..."):
                    total_c, total_e = _rebuild_graph(db, workspace_id, sim_threshold)
                    st.success(f"Dependency network updated: **{total_c} clauses** and **{total_e} cross-document links**.")

    st.subheader("Indexed Documents")
    docs = get_workspace_documents(db, workspace_id)
    clauses = get_workspace_clauses(db, workspace_id)
    edges = get_workspace_edges(db, workspace_id)

    m1, m2, m3 = st.columns(3)
    m1.metric("Uploaded Documents", len(docs))
    m2.metric("Indexed Clauses", len(clauses))
    m3.metric("Detected Dependencies", len(edges))

    if not docs:
        st.info("No documents uploaded in this workspace yet.")
        return

    for d in docs:
        c1, c2, c3, c4 = st.columns([3, 2, 1, 1])
        c1.write(f"**{d.filename}**")
        c2.write(f"Dept: `{d.department}`")
        c3.write(f"{d.total_pages} pages")
        if c4.button("Delete", key=f"del_doc_{d.id}"):
            delete_document(db, d.id)
            _rebuild_graph(db, workspace_id, EDGE_SIMILARITY_THRESHOLD)
            st.rerun()

    for d in docs:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([3.5, 2, 1.2, 1])
            c1.markdown(f"**📄 {d.filename}**")
            c2.markdown(f"Department: **`{d.department}`**")
            c3.markdown(f"Pages: **{d.total_pages}**")
            if c4.button("🗑️ Delete", key=f"del_doc_{d.id}", use_container_width=True):
                delete_document(db, d.id)
                _rebuild_graph(db, workspace_id, EDGE_SIMILARITY_THRESHOLD)
                st.rerun()