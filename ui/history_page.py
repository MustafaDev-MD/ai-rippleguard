import streamlit as st
from sqlalchemy.orm import Session
from database.impact_learning import list_runs
from database.repository import get_workspace_reports
from engines.generative_report import GROUNDED_BASIS
from ui.impact_page import prediction_rows, render_department_overview, render_narrative


def _use_proposed_change(workspace_id: int, change: str, department: str) -> None:
    st.session_state["active_nav"] = "impact"
    st.session_state[f"impact_view_{workspace_id}"] = "Predict"
    st.session_state[f"impact_change_{workspace_id}"] = change
    st.session_state[f"impact_department_{workspace_id}"] = department


def render_history_page(db: Session, workspace_id: int):
    st.header("Change impact history")
    learned = list_runs(db, workspace_id)
    if learned:
        st.subheader("Saved predictions")
        for run in learned:
            with st.expander(
                f"{run.created_at:%Y-%m-%d %H:%M} · {run.change_description[:90]}",
                key=f"learned_history_{workspace_id}_{run.id}", on_change="rerun",
            ) as panel:
                if panel.open:
                    grounded = (run.narrative_sources or {}).get("basis") == GROUNDED_BASIS
                    engine = "Indexed clause assessment" if grounded else "Earlier assessment"
                    st.caption(f"{engine} · {run.department}")
                    st.text(run.change_description)
                    st.button(
                        "Use this change again", key=f"reuse_impact_{run.id}",
                        on_click=_use_proposed_change,
                        args=(workspace_id, run.change_description, run.department or "All departments"),
                    )
                    if run.model_id is not None:
                        render_department_overview(run.findings)
                    if run.narrative:
                        render_narrative(run)
                    if run.model_id is not None:
                        st.dataframe(prediction_rows(run.findings), hide_index=True)
    reports = get_workspace_reports(db, workspace_id)

    if not reports:
        if not learned:
            st.info("No change impact analyses have been executed in this workspace yet.")
        return

    st.subheader("Earlier impact reports")
    for rep in reports:
        with st.expander(
            f"[{rep.created_at.strftime('%Y-%m-%d %H:%M')}] {rep.change_description[:90]} "
            f"— High: {rep.high_count} | Medium: {rep.medium_count} | Low: {rep.low_count}"
        ):
            st.markdown(f"**Proposed Change:** {rep.change_description}")
            st.markdown(f"**Target Filter:** `{rep.target_department or 'All Departments'}`")
            st.write(
                f"**Severity Breakdown:** High (`{rep.high_count}`), "
                f"Medium (`{rep.medium_count}`), Low (`{rep.low_count}`)"
            )
