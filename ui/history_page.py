import streamlit as st
from sqlalchemy.orm import Session
from database.repository import get_workspace_reports


def render_history_page(db: Session, workspace_id: int):
    st.header("Historical Change Impact Audit Log")
    reports = get_workspace_reports(db, workspace_id)

    if not reports:
        st.info("No change impact analyses have been executed in this workspace yet.")
        return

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