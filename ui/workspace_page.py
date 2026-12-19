from html import escape
import logging

from pymupdf import FileDataError
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from config import EDGE_SIMILARITY_THRESHOLD
from database.repository import (
    delete_document,
    document_exists,
    get_workspace_clauses,
    get_workspace_documents,
    get_workspace_index_counts,
    lock_workspace,
    replace_workspace_edges,
    save_document_with_clauses,
)
from engines.dependency_graph import build_dependency_edges
from engines.local_models import LocalModelError
from engines.nlp_processor import encode_texts, extract_entities_and_rules
from engines.pdf_processor import compute_file_hash, extract_clauses_from_pdf


logger = logging.getLogger(__name__)
DEPARTMENTS = ["Finance", "Operations", "Compliance", "Customer Support", "HR", "IT & Security", "Procurement", "General"]


def open_documents(workspace_id: int, *, library: bool = False) -> None:
    st.session_state["active_nav"] = "ingest"
    st.session_state[f"document_destination_{workspace_id}"] = "Indexed policies" if library else "Upload PDFs"


def _rebuild_graph(db: Session, workspace_id: int, threshold: float) -> None:
    db.flush()
    clauses = get_workspace_clauses(db, workspace_id)
    edges = build_dependency_edges(clauses, threshold=threshold)
    replace_workspace_edges(db, workspace_id, edges, commit=False)


def render_workspace_page(db: Session, workspace_id: int) -> None:
    st.header("Documents")
    docs = get_workspace_documents(db, workspace_id)
    counts, links = get_workspace_index_counts(db, workspace_id)
    with st.container(key="document_overview"):
        documents, clauses, dependencies = st.columns(3)
        documents.metric("Documents", len(docs))
        clauses.metric("Indexed clauses", sum(counts.values()))
        dependencies.metric("Dependency links", links)

    notice = st.session_state.pop(f"index_notice_{workspace_id}", None)
    if notice:
        indexed, skipped, invalid = notice
        if indexed:
            st.toast(f"Indexed {indexed} policy PDF{'s' if indexed != 1 else ''}.", icon=":material/check_circle:")
        if skipped:
            st.info(f"Skipped {skipped} duplicate PDF{'s' if skipped != 1 else ''}.")
        if invalid:
            st.warning("These PDFs could not be indexed. Check that they open and contain selectable text.")
            st.text("\n".join(invalid))

    view_key = f"document_view_{workspace_id}"
    destination = st.session_state.pop(f"document_destination_{workspace_id}", None)
    if destination:
        st.session_state[view_key] = destination
    else:
        st.session_state.setdefault(view_key, "Upload PDFs")
    view = st.segmented_control("Documents view", ["Upload PDFs", "Indexed policies"], required=True, key=view_key)
    if view == "Indexed policies":
        _render_library(db, workspace_id, docs, counts)
    else:
        _render_upload(db, workspace_id, {doc.file_hash for doc in docs})


def _render_upload(db: Session, workspace_id: int, existing_hashes: set[str]) -> None:
    version_key = f"upload_version_{workspace_id}"
    version = st.session_state.get(version_key, 0)
    with st.container(key="document_upload"):
        st.subheader("Upload policy PDFs")
        files = st.file_uploader(
            "PDF files", type="pdf", accept_multiple_files=True, key=f"policy_pdfs_{workspace_id}_{version}",
        )
        with st.container(key="document_upload_actions"):
            department_col, settings_col, action_col = st.columns([2, 1.3, 1.5], vertical_alignment="bottom")
            department = department_col.selectbox(
                "Department", DEPARTMENTS, help="Applies to every PDF in this upload.",
            )
            with settings_col:
                with st.popover("Graph settings", icon=":material/tune:", width="stretch"):
                    threshold = st.slider(
                        "Link threshold", min_value=0.45, max_value=0.85,
                        value=float(EDGE_SIMILARITY_THRESHOLD), step=0.02,
                        help="A higher threshold links only more similar clauses.",
                    )
            index_clicked = action_col.button(
                "Index PDFs", type="primary", icon=":material/upload_file:", width="stretch", disabled=not files,
            )
        if not index_clicked or not files:
            return

        db.rollback()
        prepared, invalid = [], []
        seen = set(existing_hashes)
        skipped = indexed = 0
        try:
            with st.spinner("Indexing policies and updating the dependency graph…"):
                for file in files:
                    data = file.getvalue()
                    digest = compute_file_hash(data)
                    if digest in seen:
                        skipped += 1
                        continue
                    try:
                        parsed = extract_clauses_from_pdf(data, doc_prefix=f"DOC-{digest[:12]}")
                    except (FileDataError, ValueError):
                        invalid.append(file.name)
                        continue
                    clauses = parsed["clauses"]
                    if not clauses:
                        invalid.append(file.name)
                        continue
                    embeddings = encode_texts([clause["clause_text"] for clause in clauses])
                    for clause, embedding in zip(clauses, embeddings, strict=True):
                        clause["entities_json"] = extract_entities_and_rules(clause["clause_text"])
                        clause["embedding"] = embedding
                    prepared.append((file.name, digest, parsed))
                    seen.add(digest)

                if prepared:
                    lock_workspace(db, workspace_id)
                    for filename, digest, parsed in prepared:
                        if document_exists(db, workspace_id, digest):
                            skipped += 1
                            continue
                        save_document_with_clauses(
                            db, workspace_id, filename, department, parsed["total_pages"],
                            digest, parsed["clauses"], commit=False,
                        )
                        indexed += 1
                    if indexed:
                        _rebuild_graph(db, workspace_id, threshold)
                    db.commit()
        except LocalModelError as error:
            db.rollback()
            logger.exception("The server could not load the document embedding model")
            st.error(str(error))
            return
        except (OSError, ValueError, RuntimeError, SQLAlchemyError):
            db.rollback()
            logger.exception("Could not index policy PDFs in workspace %s", workspace_id)
            st.error("Policy indexing did not finish. Your uploads are still selected.")
            return

        if not indexed and invalid:
            st.warning("Check that these PDFs open and contain selectable text.")
            st.text("\n".join(invalid))
            return

        st.session_state[f"index_notice_{workspace_id}"] = (indexed, skipped, invalid)
        st.session_state[version_key] = version + 1
        open_documents(workspace_id, library=True)
        st.rerun()


def _render_library(db: Session, workspace_id: int, docs: list, counts: dict[int, int]) -> None:
    if not docs:
        st.info("No policies have been indexed in this workspace.")
        return
    viewer_key = f"policy_viewer_{workspace_id}"
    with st.container(key="document_library", gap="small"):
        for doc in docs:
            doc_id = doc.id
            with st.container(key=f"document_row_{doc_id}"):
                details, view_col, delete_col = st.columns([4, 1.5, 1], vertical_alignment="center")
                pages = "page" if doc.total_pages == 1 else "pages"
                details.html(
                    '<div>'
                    f'<div class="rg-document-name">{escape(doc.filename)}</div>'
                    f'<div class="rg-document-meta">{escape(doc.department or "General")} · '
                    f'{doc.total_pages} {pages} · {counts.get(doc_id, 0)} indexed clauses</div>'
                    '</div>'
                )
                is_open = st.session_state.get(viewer_key) == doc_id
                if view_col.button(
                    "Hide clauses" if is_open else "View clauses",
                    key=f"view_policy_{doc_id}", icon=":material/article:", width="stretch",
                ):
                    st.session_state[viewer_key] = None if is_open else doc_id
                    st.rerun()
                if delete_col.button("Delete", icon=":material/delete:", key=f"del_doc_{doc_id}", width="stretch"):
                    try:
                        lock_workspace(db, workspace_id)
                        deleted = delete_document(db, doc_id, workspace_id, commit=False)
                        if deleted:
                            _rebuild_graph(db, workspace_id, EDGE_SIMILARITY_THRESHOLD)
                        db.commit()
                    except SQLAlchemyError:
                        db.rollback()
                        logger.exception("Could not delete policy %s", doc_id)
                        st.error("The policy could not be deleted.")
                    else:
                        st.session_state["notice"] = "Policy deleted." if deleted else "This policy is no longer available."
                        st.rerun()
                if is_open:
                    clauses = get_workspace_clauses(db, workspace_id, document_id=doc_id)
                    if not clauses:
                        st.caption("This policy has no indexed clauses.")
                        continue
                    chosen = st.selectbox(
                        "Select a policy clause", range(len(clauses)), key=f"policy_clause_{doc_id}",
                        format_func=lambda index: (
                            f"Page {clauses[index]['page_number']} · {clauses[index]['clause_ref']} · "
                            f"{clauses[index]['section_title']}"
                        ),
                    )
                    st.text(clauses[chosen]["clause_text"], width="stretch")
