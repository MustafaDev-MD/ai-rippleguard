import streamlit as st
import networkx as nx
import plotly.graph_objects as go
from sqlalchemy.orm import Session
from database.repository import get_workspace_clauses, get_workspace_edges
from engines.dependency_graph import construct_networkx_graph


def render_network_page(db: Session, workspace_id: int):
    st.header("Interactive Dependency Network")

    clauses = get_workspace_clauses(db, workspace_id)
    edges = get_workspace_edges(db, workspace_id)

    if not clauses:
        st.info("Upload and index documents first to view the dependency network.")
        return

    graph = construct_networkx_graph(clauses, edges)
    pos = nx.spring_layout(graph, seed=42, k=0.85)

    edge_x, edge_y = [], []
    for u, v in graph.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])

    edge_trace = go.Scatter(
        x=edge_x,
        y=edge_y,
        line=dict(width=1.8, color="#8585AF"),
        hoverinfo="none",
        mode="lines",
    )

    departments = sorted({data.get("department", "General") for _, data in graph.nodes(data=True)})
    palette = ["#526FC2", "#A074CB", "#6050BA", "#899DE0", "#725195", "#B58ED5", "#5F8DC4", "#8053A7"]
    dept_colors = {dept: palette[i % len(palette)] for i, dept in enumerate(departments)}

    node_x, node_y, node_text, node_colors, node_sizes = [], [], [], [], []
    for node_id, data in graph.nodes(data=True):
        x, y = pos[node_id]
        node_x.append(x)
        node_y.append(y)
        deg = graph.degree(node_id)
        node_sizes.append(12 + min(deg * 3, 24))
        node_colors.append(dept_colors.get(data.get("department", "General"), palette[0]))
        node_text.append(
            f"<b>{data['clause_ref']}</b> ({data['filename']} - p.{data['page_number']})<br>"
            f"Dept: {data['department']} | Connections: {deg}<br>"
            f"<i>{data['clause_text'][:140]}...</i>"
        )

    node_trace = go.Scatter(
        x=node_x,
        y=node_y,
        mode="markers",
        hoverinfo="text",
        text=node_text,
        marker=dict(
            size=node_sizes,
            color=node_colors,
            line=dict(width=1.5, color="#E8D9EE"),
        ),
    )

    fig = go.Figure(
        data=[edge_trace, node_trace],
        layout=go.Layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            hoverlabel=dict(bgcolor="#322340", font_color="#F2EAF5"),
            showlegend=False,
            hovermode="closest",
            margin=dict(b=10, l=10, r=10, t=30),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            height=560,
        ),
    )
    st.plotly_chart(fig, width="stretch", theme=None)

    with st.container(key="dependency_inspector"):
        st.subheader("Clause & Dependency Inspector")
        clause_labels = {
            f"{c['clause_ref']} — {c['filename']} (Page {c['page_number']})": c for c in clauses
        }
        selected_label = st.selectbox("Inspect Clause Connections", list(clause_labels.keys()))
        if selected_label:
            sel = clause_labels[selected_label]
            st.markdown(f"**Section:** {sel['section_title']} | **Department:** `{sel['department']}`")
            st.info(sel["clause_text"])
            neighbors = list(graph.neighbors(sel["id"]))
            if neighbors:
                st.write(f"**Connected Downstream / Related Clauses ({len(neighbors)}):**")
                for nid in neighbors:
                    ndata = graph.nodes[nid]
                    weight = graph[sel["id"]][nid]["weight"]
                    st.markdown(
                        f"- **{ndata['clause_ref']}** (`{ndata['filename']}`, Page {ndata['page_number']}) "
                        f"— Link Strength: `{weight}`: {ndata['clause_text'][:180]}..."
                    )
            else:
                st.caption("No cross-document links above the similarity threshold for this clause.")
