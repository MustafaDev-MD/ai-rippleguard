import streamlit as st
import pandas as pd
import plotly.express as px
from sqlalchemy.orm import Session
from config import TRIGGER_SIMILARITY_THRESHOLD, MAX_RIPPLE_HOPS
from database.repository import (
    get_workspace_clauses,
    get_workspace_edges,
    save_impact_report,
)
from engines.dependency_graph import construct_networkx_graph
from engines.impact_predictor import predict_change_impact
from engines.report_exporter import generate_csv_report, generate_markdown_report


def render_impact_page(db: Session, workspace_id: int, workspace_name: str):
    st.header("Change Impact Simulation & Assessment")

    clauses = get_workspace_clauses(db, workspace_id)
    edges = get_workspace_edges(db, workspace_id)

    if not clauses:
        st.info("Upload and index documents in the Document Ingestion page before running an impact simulation.")
        return

    departments = ["All Departments"] + sorted({c.get("department", "General") for c in clauses})

    with st.form("impact_form"):
        change_text = st.text_area(
            "Describe the Proposed Policy, Rule, or Requirement Change",
            placeholder="Example: Extend vendor invoice settlement period from 15 business days to 45 business days.",
            height=100,
        )
        col1, col2, col3 = st.columns(3)
        with col1:
            target_dept = st.selectbox("Target Department Filter", departments)
        with col2:
            trig_thresh = st.slider("Trigger Match Sensitivity", 0.35, 0.80, float(TRIGGER_SIMILARITY_THRESHOLD), 0.03)
        with col3:
            max_hops = st.selectbox("Ripple Traversal Depth (Hops)", [1, 2, 3], index=MAX_RIPPLE_HOPS - 1)

        run_btn = st.form_submit_button("Predict Downstream Impact", type="primary", use_container_width=True)

    if run_btn:
        if not change_text.strip():
            st.error("Please enter a proposed change description.")
            return

        with st.spinner("Tracing dependency graph and calculating ripple impact..."):
            graph = construct_networkx_graph(clauses, edges)
            result = predict_change_impact(
                change_description=change_text.strip(),
                clauses=clauses,
                graph=graph,
                target_department=target_dept,
                trigger_threshold=trig_thresh,
                max_hops=max_hops,
            )
            st.session_state["latest_impact"] = {
                "change_description": change_text.strip(),
                "target_department": target_dept,
                "result": result,
            }

            if result["matched"] and result["findings"]:
                save_impact_report(
                    db=db,
                    workspace_id=workspace_id,
                    change_description=change_text.strip(),
                    target_department=target_dept,
                    summary=result["summary"],
                    findings=result["findings"],
                )

    latest = st.session_state.get("latest_impact")
    if not latest:
        return

    result = latest["result"]
    if not result["matched"]:
        st.warning("No clauses matched above the trigger sensitivity threshold. Closest candidates:")
        for cand in result["closest_candidates"]:
            st.markdown(
                f"- **{cand['clause_ref']}** ({cand['filename']}, Page {cand['page_number']}) "
                f"— Similarity: `{cand['similarity']}`: {cand['clause_text']}"
            )
        return

    summary = result["summary"]
    findings = result["findings"]

    st.divider()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Impacted Rules", summary["total"])
    k2.metric("High Severity", summary["High"])
    k3.metric("Medium Severity", summary["Medium"])
    k4.metric("Low Severity", summary["Low"])

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        sev_df = pd.DataFrame({
            "Severity": ["High", "Medium", "Low"],
            "Count": [summary["High"], summary["Medium"], summary["Low"]],
        })
        fig_sev = px.bar(
            sev_df,
            x="Severity",
            y="Count",
            color="Severity",
            color_discrete_map={"High": "#dc2626", "Medium": "#d97706", "Low": "#2563eb"},
            title="Impacted Clauses by Severity",
        )
        st.plotly_chart(fig_sev, use_container_width=True)

    with chart_col2:
        dept_counts = pd.Series([f["department"] for f in findings]).value_counts().reset_index()
        dept_counts.columns = ["Department", "Impacted Rules"]
        fig_dept = px.pie(dept_counts, names="Department", values="Impacted Rules", title="Impact Distribution by Department")
        st.plotly_chart(fig_dept, use_container_width=True)

    st.subheader("Evidence-Backed Impact Findings")
    sev_filter = st.multiselect("Filter by Severity", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
    filtered = [f for f in findings if f["severity"] in sev_filter]

    for f in filtered:
        badge = {"High": "🔴 HIGH", "Medium": "🟠 MEDIUM", "Low": "🔵 LOW"}[f["severity"]]
        with st.expander(
            f"{badge} | {f['filename']} — {f['clause_ref']} (Page {f['page_number']}) | Score: {f['impact_score']}",
            expanded=(f["severity"] == "High"),
        ):
            st.markdown(f"**Department:** `{f['department']}` | **Section:** {f['section_title']} | **Ripple Distance:** `{f['hop_distance']} hop(s)`")
            st.info(f"**Source Clause Evidence:** \"{f['clause_text']}\"")
            st.warning(f"**Predicted Risk:** {f['risk_rationale']}")
            st.success(f"**Recommended Action:** {f['recommended_action']}")

    st.subheader("Export Impact Assessment Report")
    d1, d2 = st.columns(2)
    md_report = generate_markdown_report(workspace_name, latest["change_description"], summary, findings)
    csv_report = generate_csv_report(findings)

    d1.download_button(
        "Download Report (Markdown .md)",
        data=md_report,
        file_name="AI_RippleGuard_Impact_Report.md",
        mime="text/markdown",
        use_container_width=True,
    )
    d2.download_button(
        "Download Findings Table (CSV)",
        data=csv_report,
        file_name="AI_RippleGuard_Impact_Findings.csv",
        mime="text/csv",
        use_container_width=True,
    )