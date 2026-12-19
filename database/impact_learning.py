from dataclasses import asdict

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from database.models import LearnedImpactRun, ObservedImpactOutcome, TrainedImpactModel
from database.repository import lock_workspace
from engines.outcome_data import OUTCOME_COLUMNS, Outcome, outcome_fingerprint, validate_outcomes


def load_outcomes(db: Session, workspace_id: int) -> list[Outcome]:
    rows = (
        db.query(ObservedImpactOutcome)
        .filter_by(workspace_id=workspace_id)
        .order_by(ObservedImpactOutcome.observed_on.desc(), ObservedImpactOutcome.id.desc())
        .all()
    )
    return [Outcome(**{name: getattr(row, name) for name in OUTCOME_COLUMNS}) for row in rows]


def store_outcomes(db: Session, workspace_id: int, outcomes: list[Outcome]) -> None:
    validate_outcomes(outcomes)
    try:
        lock_workspace(db, workspace_id)
        merged = {(row.event_id, row.clause_key): row for row in load_outcomes(db, workspace_id)}
        merged.update({(row.event_id, row.clause_key): row for row in outcomes})
        validate_outcomes(list(merged.values()))
        statement = insert(ObservedImpactOutcome)
        db.execute(statement.on_conflict_do_update(
            index_elements=["workspace_id", "event_id", "clause_key"],
            set_={
                field: getattr(statement.excluded, field) for field in OUTCOME_COLUMNS if field != "event_id"
            },
        ), [dict(asdict(row), workspace_id=workspace_id, clause_key=row.clause_key) for row in outcomes])
        db.commit()
    except Exception:
        db.rollback()
        raise


def store_model(db: Session, workspace_id: int, fingerprint: str, checkpoint: bytes, metrics: dict) -> None:
    try:
        lock_workspace(db, workspace_id)
        if outcome_fingerprint(load_outcomes(db, workspace_id)) != fingerprint:
            raise ValueError("Outcomes changed during training. Automatic training will use the latest data on the next prediction.")
        current = latest_model(db, workspace_id)
        if current is None or current.dataset_fingerprint != fingerprint:
            db.add(TrainedImpactModel(
                workspace_id=workspace_id, dataset_fingerprint=fingerprint,
                checkpoint=checkpoint, metrics=metrics,
            ))
        db.commit()
    except Exception:
        db.rollback()
        raise


def latest_model(db: Session, workspace_id: int) -> TrainedImpactModel | None:
    return (
        db.query(TrainedImpactModel).filter_by(workspace_id=workspace_id)
        .order_by(TrainedImpactModel.id.desc()).first()
    )


def load_run(db: Session, workspace_id: int, run_id: int) -> LearnedImpactRun | None:
    return db.query(LearnedImpactRun).filter_by(workspace_id=workspace_id, id=run_id).first()


def list_runs(db: Session, workspace_id: int) -> list[LearnedImpactRun]:
    return (
        db.query(LearnedImpactRun).filter_by(workspace_id=workspace_id)
        .order_by(LearnedImpactRun.id.desc()).all()
    )
