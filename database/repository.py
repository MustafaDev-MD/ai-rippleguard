from typing import List, Dict, Any, Optional
import bcrypt
from sqlalchemy import func
from sqlalchemy.orm import Session
from database.models import (
    User, Workspace, Document, Clause, DependencyEdge, ImpactReport, ImpactFinding
)


def create_user(db: Session, full_name: str, email: str, password: str) -> User:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    user = User(full_name=full_name.strip(), email=email.strip().lower(), password_hash=hashed)
    db.add(user)
    db.commit()
    db.refresh(user)

    default_ws = Workspace(
        user_id=user.id,
        name="Default Organization Workspace",
        description="Primary policy and SOP repository"
    )
    db.add(default_ws)
    db.commit()
    return user


def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if not user:
        return None
    if bcrypt.checkpw(password.encode("utf-8"), user.password_hash.encode("utf-8")):
        return user
    return None


def get_user_workspaces(db: Session, user_id: int) -> List[Workspace]:
    return db.query(Workspace).filter(Workspace.user_id == user_id).order_by(Workspace.id.asc()).all()


def create_workspace(db: Session, user_id: int, name: str, description: str = "") -> Workspace:
    ws = Workspace(user_id=user_id, name=name.strip(), description=description.strip())
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return ws


def update_workspace(db: Session, user_id: int, workspace_id: int, name: str, description: str) -> bool:
    changed = db.query(Workspace).filter_by(id=workspace_id, user_id=user_id).update({
        Workspace.name: name.strip(),
        Workspace.description: description.strip(),
    })
    db.commit()
    return changed == 1


def delete_workspace(db: Session, user_id: int, workspace_id: int) -> bool:
    removed = db.query(Workspace).filter_by(id=workspace_id, user_id=user_id).delete()
    db.commit()
    return removed == 1


def lock_workspace(db: Session, workspace_id: int) -> None:
    db.query(Workspace.id).filter_by(id=workspace_id).with_for_update().one()


def document_exists(db: Session, workspace_id: int, file_hash: str) -> bool:
    return (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id, Document.file_hash == file_hash)
        .first()
        is not None
    )


def save_document_with_clauses(
    db: Session,
    workspace_id: int,
    filename: str,
    department: str,
    total_pages: int,
    file_hash: str,
    clauses_data: List[Dict[str, Any]],
    *,
    commit: bool = True,
) -> Document:
    doc = Document(
        workspace_id=workspace_id,
        filename=filename,
        department=department,
        total_pages=total_pages,
        file_hash=file_hash,
    )
    db.add(doc)
    db.flush()

    for c in clauses_data:
        clause = Clause(
            document_id=doc.id,
            clause_ref=c["clause_ref"],
            section_title=c["section_title"],
            page_number=c["page_number"],
            clause_text=c["clause_text"],
            entities_json=c["entities_json"],
            embedding=c["embedding"],
        )
        db.add(clause)

    if commit:
        db.commit()
        db.refresh(doc)
    return doc


def get_workspace_documents(db: Session, workspace_id: int) -> List[Document]:
    return (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )


def get_workspace_index_counts(db: Session, workspace_id: int) -> tuple[dict[int, int], int]:
    counts = (
        db.query(Clause.document_id, func.count(Clause.id))
        .join(Document, Clause.document_id == Document.id)
        .filter(Document.workspace_id == workspace_id)
        .group_by(Clause.document_id)
        .all()
    )
    links = db.query(func.count(DependencyEdge.id)).filter(DependencyEdge.workspace_id == workspace_id).scalar()
    return dict(counts), links


def delete_document(db: Session, document_id: int, workspace_id: int, *, commit: bool = True) -> bool:
    doc = db.query(Document).filter_by(id=document_id, workspace_id=workspace_id).first()
    if doc:
        db.delete(doc)
        if commit:
            db.commit()
    return doc is not None


def get_workspace_clauses(db: Session, workspace_id: int, *, document_id: int | None = None) -> List[Dict[str, Any]]:
    query = (
        db.query(Clause, Document)
        .join(Document, Clause.document_id == Document.id)
        .filter(Document.workspace_id == workspace_id)
    )
    if document_id is not None:
        query = query.filter(Clause.document_id == document_id)
    rows = query.order_by(Clause.id.asc()).all()
    result = []
    for clause, doc in rows:
        result.append({
            "id": clause.id,
            "document_id": doc.id,
            "filename": doc.filename,
            "department": doc.department,
            "clause_ref": clause.clause_ref,
            "section_title": clause.section_title,
            "page_number": clause.page_number,
            "clause_text": clause.clause_text,
            "entities_json": clause.entities_json or {},
            "embedding": clause.embedding,
        })
    return result


def replace_workspace_edges(
    db: Session, workspace_id: int, edges_data: List[Dict[str, Any]], *, commit: bool = True,
) -> None:
    db.query(DependencyEdge).filter(DependencyEdge.workspace_id == workspace_id).delete()
    for e in edges_data:
        edge = DependencyEdge(
            workspace_id=workspace_id,
            source_clause_id=e["source_clause_id"],
            target_clause_id=e["target_clause_id"],
            semantic_score=e["semantic_score"],
            entity_overlap=e["entity_overlap"],
            edge_weight=e["edge_weight"],
            shared_entities=e.get("shared_entities", []),
        )
        db.add(edge)
    if commit:
        db.commit()


def get_workspace_edges(db: Session, workspace_id: int) -> List[Dict[str, Any]]:
    edges = (
        db.query(DependencyEdge)
        .filter(DependencyEdge.workspace_id == workspace_id)
        .all()
    )
    return [
        {
            "id": e.id,
            "source_clause_id": e.source_clause_id,
            "target_clause_id": e.target_clause_id,
            "semantic_score": e.semantic_score,
            "entity_overlap": e.entity_overlap,
            "edge_weight": e.edge_weight,
            "shared_entities": e.shared_entities or [],
        }
        for e in edges
    ]


def save_impact_report(
    db: Session,
    workspace_id: int,
    change_description: str,
    target_department: str,
    summary: Dict[str, int],
    findings: List[Dict[str, Any]],
) -> ImpactReport:
    report = ImpactReport(
        workspace_id=workspace_id,
        change_description=change_description,
        target_department=target_department,
        high_count=summary.get("High", 0),
        medium_count=summary.get("Medium", 0),
        low_count=summary.get("Low", 0),
    )
    db.add(report)
    db.flush()

    for f in findings:
        item = ImpactFinding(
            report_id=report.id,
            clause_id=f["clause_id"],
            trigger_clause_id=f.get("trigger_clause_id"),
            hop_distance=f["hop_distance"],
            impact_score=f["impact_score"],
            severity=f["severity"],
            risk_rationale=f["risk_rationale"],
            recommended_action=f["recommended_action"],
        )
        db.add(item)

    db.commit()
    db.refresh(report)
    return report


def get_workspace_reports(db: Session, workspace_id: int) -> List[ImpactReport]:
    return (
        db.query(ImpactReport)
        .filter(ImpactReport.workspace_id == workspace_id)
        .order_by(ImpactReport.created_at.desc())
        .all()
    )

def get_user_by_id(db: Session, user_id: int):
    return db.query(User).filter(User.id == user_id).first()
