from datetime import date
import logging

import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from config import GENERATION_MODEL
from database.impact_learning import latest_model, load_outcomes, load_run, store_model, store_outcomes
from database.models import LearnedImpactRun
from database.repository import get_workspace_clauses, get_workspace_edges
from engines.generative_report import generate_impact_narrative, generate_pretrained_assessment
from engines.local_models import LocalModelError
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
        "Training is optional. Record reviewed outcomes to build a model for this workspace. "
        "Use the proposed wording and clause text from before the rollout. "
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
    clauses = get_workspace_clauses(db, workspace_id)
    model = latest_model(db, workspace_id) if clauses else None
    departments = ["All departments"] + sorted({clause["department"] or "General" for clause in clauses})
    run_key = f"learned_impact_run_{workspace_id}"
    new_run = False
    with st.container(key="impact_prediction"):
        change = st.text_area(
            "Proposed policy change", max_chars=4000,
            placeholder="Increase the vendor invoice payment deadline from 15 to 30 business days.",
            key=f"impact_change_{workspace_id}", persist_state="session",
        )
        department = "All departments"
        if clauses:
            department = st.selectbox("Department", departments, key=f"impact_department_{workspace_id}")
        use_trained = model is not None and st.toggle(
            "Use trained workspace model", key=f"impact_use_trained_{workspace_id}",
        )
        if use_trained:
            st.caption(f"Workspace model #{model.id} · Learned classes: {', '.join(model.metrics['trained_labels'])}")
            if model.metrics["macro_f1"] <= model.metrics["baseline_macro_f1"]:
                st.warning("On the held-out outcomes, this model scored at or below the majority class baseline.")
        elif clauses:
            st.caption("Pretrained local AI can use indexed policy clauses as evidence.")
        else:
            st.caption("Pretrained local AI can assess the proposed change. Add policy PDFs for workspace-specific evidence.")
        run_prediction = st.button(
            "Predict impact", type="primary", key=f"predict_impact_{workspace_id}",
        )
    if run_prediction:
        if not change.strip():
            st.error("Enter a proposed change.")
            return
        selected = clauses if department == "All departments" else [
            clause for clause in clauses if (clause["department"] or "General") == department
        ]
        try:
            model_id, checkpoint = (model.id, model.checkpoint) if use_trained else (None, None)
            db.rollback()
            change = change.strip()
            with st.spinner("Predicting impact on the app server. First use may download model files."):
                entry = LearnedImpactRun(
                    workspace_id=workspace_id, model_id=model_id, change_description=change,
                    department=department, findings=[],
                )
                if checkpoint is not None:
                    entry.findings = predict_impacts(change, selected, checkpoint)
                else:
                    scope = department if department != "All departments" else None
                    entry.narrative, entry.narrative_sources = generate_pretrained_assessment(change, selected, scope)
                    entry.generation_model = GENERATION_MODEL
                db.add(entry)
                db.flush()
                run_id = entry.id
                db.commit()
            st.session_state[run_key] = run_id
            new_run = checkpoint is not None
            if not new_run:
                st.toast("Impact assessment saved.", icon=":material/check_circle:")
        except LocalModelError as error:
            db.rollback()
            logger.exception("Could not load a local prediction model")
            st.error(str(error))
            return
        except ValueError as error:
            db.rollback()
            st.error(str(error))
            return
        except (OSError, RuntimeError, SQLAlchemyError):
            db.rollback()
            logger.exception("Could not predict policy impact")
            st.error("Prediction could not finish. Check the server log and try again.")
            return
    run_id = st.session_state.get(run_key)
    if run_id is not None and (run := load_run(db, workspace_id, run_id)) is not None:
        _render_result(db, workspace_id, run, new_run=new_run)


def prediction_rows(findings: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "Prediction": item["prediction"], "Impact score": round(item["impact_score"], 3),
            "Department": item["department"], "Document": item["filename"],
            "Clause": item["clause_ref"], "Page": item["page_number"],
        }
        for item in findings
    ])


def render_department_overview(findings: list[dict]) -> None:
    st.subheader("Department impact overview")
    rows = {}
    for finding in findings:
        department = finding["department"]
        row = rows.setdefault(department, {"Department": department, "Clauses checked": 0, **dict.fromkeys(IMPACT_LABELS, 0)})
        row["Clauses checked"] += 1
        row[finding["prediction"]] += 1
    st.dataframe(pd.DataFrame(sorted(rows.values(), key=lambda row: row["Department"])), hide_index=True)


def _save_assessment(db: Session, workspace_id: int, run: LearnedImpactRun) -> None:
    run_id, change, findings = run.id, run.change_description, run.findings
    try:
        outcomes = load_outcomes(db, workspace_id)
        edges = get_workspace_edges(db, workspace_id)
        db.rollback()
        with st.spinner("Finding possible benefits and risks by department with the local model…"):
            narrative, sources = generate_impact_narrative(change, findings, outcomes, edges)
            entry = load_run(db, workspace_id, run_id)
            if entry is None:
                raise ValueError("This prediction is no longer available.")
            entry.narrative, entry.narrative_sources, entry.generation_model = narrative, sources, GENERATION_MODEL
            db.commit()
        st.toast("Impact assessment saved.", icon=":material/check_circle:")
    except ValueError as error:
        db.rollback()
        st.warning(f"Clause predictions saved. {error}")
    except (OSError, RuntimeError, SQLAlchemyError):
        db.rollback()
        logger.exception("Could not generate policy assessment report")
        st.warning("Clause predictions saved. The local assessment could not be generated.")


def _render_result(db: Session, workspace_id: int, run: LearnedImpactRun, *, new_run: bool) -> None:
    if run.model_id is None:
        st.subheader("Pretrained impact assessment")
        st.caption(run.department or "All departments")
        st.text(run.change_description)
        render_narrative(run)
        return
    st.subheader(f"Prediction from model #{run.model_id}")
    st.caption(run.department or "All departments")
    st.text(run.change_description)
    render_department_overview(run.findings)
    if new_run:
        _save_assessment(db, workspace_id, run)
    if run.narrative:
        render_narrative(run)
    if "department_impacts" not in (run.narrative_sources or {}):
        if st.button("Generate detailed impacts", key=f"impact_generate_{workspace_id}_{run.id}"):
            _save_assessment(db, workspace_id, run)
            if run.narrative_sources and "department_impacts" in run.narrative_sources:
                st.rerun()
    st.subheader("Clause predictions")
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


def render_narrative(run: LearnedImpactRun) -> None:
    sources = run.narrative_sources or {}
    if "department_impacts" in sources:
        st.subheader("Possible benefits, risks and affected roles")
        if sources.get("basis") == "pretrained":
            st.caption("Pretrained AI estimates. Entries without a source are general estimates. Severity is estimated by the model.")
        else:
            st.caption("Local AI estimates based on indexed clauses. Review the supporting evidence before rollout.")
        assessed = next((i for i, item in enumerate(sources["department_impacts"]) if item["effects"]), None)
        for i, item in enumerate(sources["department_impacts"]):
            with st.expander(item["department"], expanded=i == assessed):
                if item["status"] == "no_signal":
                    st.caption("No impact signal in the indexed clauses.")
                elif item["status"] == "needs_review":
                    st.caption("The local model did not return a usable, source-linked effect. Review the evidence below.")
                for effect in item["effects"]:
                    with st.container(border=True):
                        source = f" · [{effect['source']}]" if effect["source"] else ""
                        st.text(f"{effect['role']}{source}")
                        if effect.get("severity"):
                            st.caption(f"Estimated severity · {effect['severity']}")
                        positive, negative = st.columns(2)
                        with positive:
                            st.markdown("**Possible benefit**")
                            st.text(effect["positive"])
                        with negative:
                            st.markdown("**Possible risk**")
                            st.text(effect["negative"])
                        st.markdown("**Before rollout**")
                        st.text(effect["action"])
                for first, second in item["links"]:
                    st.caption(f"Related policy clauses [{first}] and [{second}]")
    else:
        st.subheader("AI-generated assessment")
        st.caption(f"Review questions generated using {run.generation_model}.")
        st.text(run.narrative)

    clauses = sources.get("clauses", [])
    historical = sources.get("historical_outcomes", [])
    references = [
        f"[{item['source']}] {item['file']} · {item['reference']} · page {item['page']}"
        + (f" · predicted {item['prediction']}" if "prediction" in item else "")
        + (" · retrieved context" if item.get("cited") is False else "")
        for item in clauses
    ] + [
        f"[{item['source']}] {item['event']} · observed {item['observed_impact']}"
        for item in historical
    ]
    evidence_sections = []
    if references:
        with st.expander("Report evidence"):
            for label, item in zip(references, clauses + historical, strict=True):
                excerpt = item.get("excerpt") or f"{item['change']}\n{item['clause']}\n{item['notes']}".strip()
                st.text(label)
                st.text(excerpt)
                evidence_sections.append(f"{label}\n{excerpt}")
    st.download_button(
        "Download AI assessment", "\n\n".join([run.narrative, *evidence_sections]),
        "impact-assessment.txt", "text/plain", key=f"impact_report_download_{run.id}",
    )
