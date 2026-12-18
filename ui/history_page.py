import streamlit as st
from sqlalchemy.orm import Session
from database.impact_learning import list_runs
from database.repository import get_workspace_reports
from ui.impact_page import prediction_rows, render_department_overview, render_narrative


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
                    engine = f"Workspace model #{run.model_id}" if run.model_id is not None else "Pretrained local model"
                    st.caption(f"{engine} · {run.department}")
                    st.text(run.change_description)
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
