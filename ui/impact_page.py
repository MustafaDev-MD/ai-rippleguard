from datetime import date
import logging

import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from config import GENERATION_MODEL
from database.impact_learning import latest_model, load_outcomes, load_run, store_model, store_outcomes
from database.models import LearnedImpactRun
from database.repository import get_workspace_clauses
from engines.generative_report import generate_impact_narrative
from engines.learned_impact import predict_impacts, train_impact_model
from engines.outcome_data import (
    IMPACT_LABELS, OUTCOME_COLUMNS, Outcome, outcome_fingerprint, read_outcome_csv,
)


logger = logging.getLogger(__name__)


def render_impact_page(db: Session, workspace_id: int) -> None:
    st.header("Policy change prediction")
    view_key = f"impact_view_{workspace_id}"
    if st.session_state.get(view_key) is None:
        st.session_state[view_key] = "Predict"
    view = st.segmented_control(
        "Impact analysis view", ["Predict", "Training data"], required=True,
        key=view_key, label_visibility="collapsed",
    )
    if view == "Training data":
        _render_training(db, workspace_id)
    else:
        _render_prediction(db, workspace_id)


def _render_training(db: Session, workspace_id: int) -> None:
    st.caption(
        "Record reviewed outcomes from completed changes. Use the proposed wording and clause text from before the rollout. "
        "Include examples of clauses that were checked and had no impact."
    )
    with st.expander("Record a verified outcome"):
        with st.form(f"observed_outcome_{workspace_id}", clear_on_submit=False):
            event = st.text_input("Historical change ID", max_chars=120, help="Reuse this ID for clauses from the same change.")
            observed_on = st.date_input("Outcome observation date", max_value=date.today())
            change = st.text_area("Original proposed change")
            clause = st.text_area("Clause text before rollout")
            label = st.selectbox("Observed impact", IMPACT_LABELS, index=None)
            notes = st.text_area("Observed result or evidence (optional)")
            record = st.form_submit_button("Save observed outcome")
        if record:
            try:
                outcome = Outcome.from_fields({
                    "event_id": event, "observed_on": observed_on.isoformat() if observed_on else "",
                    "change_description": change, "clause_text": clause, "observed_impact": label or "",
                    "outcome_notes": notes,
                })
                store_outcomes(db, workspace_id, [outcome])
                st.success("Observed outcome saved.")
            except ValueError as error:
                st.error(str(error))
            except SQLAlchemyError:
                logger.exception("Could not record an observed impact outcome")
                st.error("The outcome could not be saved. Try again.")

    with st.expander("Import verified outcomes from CSV"):
        st.caption("Use one row per change and clause. Dates use YYYY-MM-DD. Outcome notes are optional.")
        st.download_button("Download CSV header", ",".join(OUTCOME_COLUMNS) + "\n", "observed-outcomes.csv", "text/csv")
        with st.form(f"impact_import_{workspace_id}"):
            upload = st.file_uploader("Observed outcomes CSV", type="csv")
            import_csv = st.form_submit_button("Import outcomes")
        if import_csv:
            try:
                if upload is None:
                    raise ValueError("Choose a CSV file first.")
                batch = read_outcome_csv(upload.getvalue())
                store_outcomes(db, workspace_id, batch)
                st.success(f"Saved {len(batch)} observed outcomes.")
            except ValueError as error:
                st.error(str(error))
            except SQLAlchemyError:
                logger.exception("Could not import observed impact outcomes")
                st.error("The outcomes could not be saved. Try again.")

    outcomes = load_outcomes(db, workspace_id)
    if not outcomes:
        st.info("This workspace has no verified outcomes yet. Start by recording outcomes or importing a CSV.")
        return
    st.write(f"{len(outcomes)} observed outcomes across {len({row.event_id for row in outcomes})} changes")
    st.dataframe(pd.DataFrame([
        {"Change ID": row.event_id, "Observed on": row.observed_on, "Observed impact": row.observed_impact,
         "Proposed change": row.change_description}
        for row in outcomes[:20]
    ]), hide_index=True)

    dataset_version = outcome_fingerprint(outcomes)
    if st.button("Train impact model", type="primary", key=f"impact_train_{workspace_id}"):
        try:
            db.rollback()
            with st.spinner("Training on older changes and evaluating on newer changes…"):
                checkpoint, metrics = train_impact_model(outcomes)
                store_model(db, workspace_id, dataset_version, checkpoint, metrics)
            st.success("Trained model saved to this workspace.")
        except ValueError as error:
            st.error(str(error))
        except (OSError, RuntimeError, SQLAlchemyError):
            logger.exception("Could not train the workspace impact model")
            st.error("Training could not finish. Check the server log and try again.")
    model = latest_model(db, workspace_id)
    if model is not None:
        if model.dataset_fingerprint != dataset_version:
            st.warning("Outcomes have changed since the current model was trained.")
        _render_evaluation(model.metrics)


def _render_evaluation(metrics: dict) -> None:
    st.subheader("Evaluation on later changes")
    st.write(
        f"Training used {metrics['training_rows']} outcomes across {metrics['training_events']} changes. "
        f"Evaluation used {metrics['evaluation_rows']} outcomes across {metrics['evaluation_events']} changes."
    )
    accuracy, f1, baseline = st.columns(3)
    accuracy.metric("Accuracy", f"{metrics['accuracy']:.1%}")
    f1.metric("Macro F1", f"{metrics['macro_f1']:.2f}")
    baseline.metric("Majority class baseline (macro F1)", f"{metrics['baseline_macro_f1']:.2f}")
    st.caption(f"Classes learned from training data: {', '.join(metrics['trained_labels'])}.")
    if metrics["unseen_evaluation_labels"]:
        st.warning(f"Evaluation includes classes missing from training: {', '.join(metrics['unseen_evaluation_labels'])}.")


def _render_prediction(db: Session, workspace_id: int) -> None:
    model = latest_model(db, workspace_id)
    clauses = get_workspace_clauses(db, workspace_id)
    ready = model is not None and bool(clauses)
    if model is not None:
        st.caption(f"Workspace model #{model.id} · Learned classes: {', '.join(model.metrics['trained_labels'])}")
        if model.metrics["macro_f1"] <= model.metrics["baseline_macro_f1"]:
            st.warning("On the held-out outcomes, this model scored at or below the majority class baseline.")
    departments = ["All departments"] + sorted({clause["department"] or "General" for clause in clauses})
    run_key = f"learned_impact_run_{workspace_id}"
    with st.container(key="impact_prediction"):
        change = st.text_area(
            "Proposed policy change", max_chars=4000,
            placeholder="Increase the vendor invoice payment deadline from 15 to 30 business days.",
            key=f"impact_change_{workspace_id}", persist_state="session",
        )
        department = st.selectbox("Department", departments, key=f"impact_department_{workspace_id}")
        run_prediction = st.button(
            "Predict impact", type="primary", key=f"predict_impact_{workspace_id}", disabled=not ready,
        )
        if not clauses:
            st.caption("Index policy PDFs to show which clauses the change could affect.")
            st.button("Open Documents", on_click=lambda: st.session_state.update(active_nav="ingest"))
        if model is None:
            st.caption("Train an impact model in this workspace to enable prediction.")
            st.button(
                "Open Training data",
                on_click=lambda: st.session_state.update({f"impact_view_{workspace_id}": "Training data"}),
            )
    if run_prediction and model is not None and clauses:
        if not change.strip():
            st.error("Enter a proposed change.")
            return
        selected = clauses if department == "All departments" else [
            clause for clause in clauses if (clause["department"] or "General") == department
        ]
        try:
            model_id, checkpoint = model.id, model.checkpoint
            db.rollback()
            with st.spinner("Running the trained model…"):
                findings = predict_impacts(change.strip(), selected, checkpoint)
                entry = LearnedImpactRun(
                    workspace_id=workspace_id, model_id=model_id,
                    change_description=change.strip(), department=department, findings=findings,
                )
                db.add(entry)
                db.flush()
                run_id = entry.id
                db.commit()
            st.session_state[run_key] = run_id
            st.toast(f"Impact prediction saved for {len(findings)} clauses.", icon=":material/check_circle:")
        except ValueError as error:
            st.error(str(error))
            return
        except (OSError, RuntimeError, SQLAlchemyError):
            db.rollback()
            logger.exception("Could not predict policy impact")
            st.error("Prediction could not finish. Check the server log and try again.")
            return
    run_id = st.session_state.get(run_key)
    if run_id is not None and (run := load_run(db, workspace_id, run_id)) is not None:
        _render_result(db, workspace_id, run)


def prediction_rows(findings: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "Prediction": item["prediction"], "Impact score": round(item["impact_score"], 3),
            "Department": item["department"], "Document": item["filename"],
            "Clause": item["clause_ref"], "Page": item["page_number"],
        }
        for item in findings
    ])


def _render_result(db: Session, workspace_id: int, run: LearnedImpactRun) -> None:
    st.subheader(f"Prediction from model #{run.model_id}")
    st.text(run.change_description)
    st.caption("The predicted class has the highest individual model score. Impact score combines Low, Medium and High scores. Probability calibration has not been measured.")
    rows = prediction_rows(run.findings)
    st.dataframe(rows, hide_index=True)
    evidence = st.selectbox(
        "View source clause", range(len(run.findings)), index=None,
        format_func=lambda index: f"{run.findings[index]['filename']} · {run.findings[index]['clause_ref']}",
        key=f"impact_evidence_{workspace_id}_{run.id}",
    )
    if evidence is not None:
        item = run.findings[evidence]
        st.text(item["clause_text"])
        st.caption(" · ".join(f"{label} {score:.1%}" for label, score in item["class_scores"].items()))
    st.download_button("Download prediction CSV", rows.to_csv(index=False), "impact-prediction.csv", "text/csv")
    st.caption("Report generation uses language model weights stored on the app server.")
    if st.button("Generate assessment report", key=f"impact_generate_{workspace_id}_{run.id}"):
        run_id, change, findings = run.id, run.change_description, run.findings
        outcomes = load_outcomes(db, workspace_id)
        db.rollback()
        try:
            with st.spinner("Generating a report from source clauses and observed cases…"):
                narrative, sources = generate_impact_narrative(change, findings, outcomes)
                run = load_run(db, workspace_id, run_id)
                if run is None:
                    raise ValueError("This prediction is no longer available.")
                run.narrative, run.narrative_sources, run.generation_model = narrative, sources, GENERATION_MODEL
                db.commit()
            st.toast("Assessment report saved.", icon=":material/check_circle:")
        except ValueError as error:
            st.error(str(error))
            return
        except (OSError, RuntimeError, SQLAlchemyError):
            db.rollback()
            logger.exception("Could not generate policy assessment report")
            st.error("The report could not be generated. Check the language model setup and try again.")
            return
    if run.narrative:
        render_narrative(run)


def render_narrative(run: LearnedImpactRun) -> None:
    st.subheader("AI-generated assessment")
    st.caption(f"Review questions generated using {run.generation_model}.")
    st.text(run.narrative)
    references = [
        f"[{item['source']}] {item['file']} · {item['reference']} · page {item['page']} · predicted {item['prediction']}"
        for item in run.narrative_sources["clauses"]
    ] + [
        f"[{item['source']}] {item['event']} · observed {item['observed_impact']}"
        for item in run.narrative_sources["historical_outcomes"]
    ]
    st.text("\n".join(references))
    with st.expander("Report evidence"):
        for item in run.narrative_sources["clauses"]:
            st.text(f"[{item['source']}] {item['excerpt']}")
        for item in run.narrative_sources["historical_outcomes"]:
            st.text(f"[{item['source']}] {item['change']}\n{item['clause']}\n{item['notes']}".strip())
    st.download_button(
        "Download AI assessment", f"{run.narrative}\n\nSources\n" + "\n".join(references),
        "impact-assessment.txt", "text/plain", key=f"impact_report_download_{run.id}",
    )
