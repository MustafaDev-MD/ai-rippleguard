from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Float, Date, DateTime, ForeignKey, CheckConstraint,
    JSON, LargeBinary, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import deferred, relationship
from database.connection import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    workspaces = relationship("Workspace", back_populates="owner", cascade="all, delete-orphan")


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="workspaces")
    documents = relationship("Document", back_populates="workspace", cascade="all, delete-orphan")
    edges = relationship("DependencyEdge", back_populates="workspace", cascade="all, delete-orphan")
    reports = relationship("ImpactReport", back_populates="workspace", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    department = Column(String(100), default="General")
    total_pages = Column(Integer, nullable=False)
    file_hash = Column(String(64), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    workspace = relationship("Workspace", back_populates="documents")
    clauses = relationship("Clause", back_populates="document", cascade="all, delete-orphan")


class Clause(Base):
    __tablename__ = "clauses"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    clause_ref = Column(String(50), nullable=False)
    section_title = Column(String(255), default="General Section")
    page_number = Column(Integer, nullable=False)
    clause_text = Column(Text, nullable=False)
    entities_json = Column(JSONB, default=dict)
    embedding = Column(JSONB, nullable=False)

    document = relationship("Document", back_populates="clauses")


class DependencyEdge(Base):
    __tablename__ = "dependency_edges"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    source_clause_id = Column(Integer, ForeignKey("clauses.id", ondelete="CASCADE"), nullable=False)
    target_clause_id = Column(Integer, ForeignKey("clauses.id", ondelete="CASCADE"), nullable=False)
    semantic_score = Column(Float, nullable=False)
    entity_overlap = Column(Float, nullable=False)
    edge_weight = Column(Float, nullable=False)
    shared_entities = Column(JSONB, default=list)

    workspace = relationship("Workspace", back_populates="edges")


class ImpactReport(Base):
    __tablename__ = "impact_reports"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    change_description = Column(Text, nullable=False)
    target_department = Column(String(100), nullable=True)
    high_count = Column(Integer, default=0)
    medium_count = Column(Integer, default=0)
    low_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    workspace = relationship("Workspace", back_populates="reports")
    findings = relationship("ImpactFinding", back_populates="report", cascade="all, delete-orphan")


class ImpactFinding(Base):
    __tablename__ = "impact_findings"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("impact_reports.id", ondelete="CASCADE"), nullable=False)
    clause_id = Column(Integer, ForeignKey("clauses.id", ondelete="CASCADE"), nullable=False)
    trigger_clause_id = Column(Integer, ForeignKey("clauses.id", ondelete="SET NULL"), nullable=True)
    hop_distance = Column(Integer, nullable=False)
    impact_score = Column(Float, nullable=False)
    severity = Column(String(10), nullable=False)
    risk_rationale = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=False)

    __table_args__ = (
        CheckConstraint("severity IN ('High', 'Medium', 'Low')", name="check_severity_values"),
    )

    report = relationship("ImpactReport", back_populates="findings")


class ObservedImpactOutcome(Base):
    __tablename__ = "observed_impact_outcomes"
    __table_args__ = (
        UniqueConstraint("workspace_id", "event_id", "clause_key"),
        CheckConstraint("observed_impact IN ('No impact', 'Low', 'Medium', 'High')"),
    )

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(String(120), nullable=False)
    observed_on = Column(Date, nullable=False)
    change_description = Column(Text, nullable=False)
    clause_key = Column(String(64), nullable=False)
    clause_text = Column(Text, nullable=False)
    observed_impact = Column(String(10), nullable=False)
    outcome_notes = Column(Text, nullable=False)


class TrainedImpactModel(Base):
    __tablename__ = "trained_impact_models"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_fingerprint = Column(String(64), nullable=False)
    checkpoint = deferred(Column(LargeBinary, nullable=False))
    metrics = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class LearnedImpactRun(Base):
    __tablename__ = "learned_impact_runs"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id = Column(Integer, ForeignKey("trained_impact_models.id", ondelete="CASCADE"), nullable=False)
    change_description = Column(Text, nullable=False)
    department = Column(String(100), nullable=True)
    findings = deferred(Column(JSON, nullable=False))
    narrative = Column(Text, nullable=True)
    narrative_sources = deferred(Column(JSON, nullable=True))
    generation_model = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
