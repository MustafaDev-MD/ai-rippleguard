from typing import List, Dict, Any, Optional
import networkx as nx
from config import TRIGGER_SIMILARITY_THRESHOLD, MAX_RIPPLE_HOPS
from engines.nlp_processor import encode_single_text, cosine_similarity


def _classify_severity(score: float) -> str:
    if score >= 0.72:
        return "High"
    if score >= 0.48:
        return "Medium"
    return "Low"


def _build_rationale_and_action(
    node_data: Dict[str, Any],
    trigger_data: Dict[str, Any],
    hop: int,
    severity: str,
    shared_entities: List[str]
) -> Dict[str, str]:
    shared_str = ", ".join(shared_entities) if shared_entities else "semantic rule overlap"
    hop_label = "Direct trigger match" if hop == 0 else f"{hop}-hop downstream dependency"

    rationale = (
        f"{hop_label} linked to '{trigger_data['filename']}' ({trigger_data['clause_ref']}, "
        f"Page {trigger_data['page_number']}) via {shared_str}. Modifying the source rule may "
        f"invalidate timelines, approvals, or obligations in '{node_data['filename']}'."
    )

    if severity == "High":
        action = (
            f"Mandatory pre-deployment review with {node_data['department']} owners. "
            f"Update '{node_data['clause_ref']}' (Page {node_data['page_number']}) concurrently before rollout."
        )
    elif severity == "Medium":
        action = (
            f"Schedule cross-departmental alignment check with {node_data['department']} to verify "
            f"workflow compatibility for '{node_data['clause_ref']}'."
        )
    else:
        action = (
            f"Log informational notice for {node_data['department']} documentation maintainers "
            f"during next scheduled policy review."
        )

    return {"risk_rationale": rationale, "recommended_action": action}


def predict_change_impact(
    change_description: str,
    clauses: List[Dict[str, Any]],
    graph: nx.Graph,
    target_department: Optional[str] = None,
    trigger_threshold: float = TRIGGER_SIMILARITY_THRESHOLD,
    max_hops: int = MAX_RIPPLE_HOPS,
) -> Dict[str, Any]:
    query_vec = encode_single_text(change_description)
    clause_map = {c["id"]: c for c in clauses}

    triggers: List[Dict[str, Any]] = []
    for c in clauses:
        if target_department and target_department != "All Departments":
            if c.get("department", "").lower() != target_department.lower():
                continue
        rel = cosine_similarity(query_vec, c["embedding"])
        if rel >= trigger_threshold:
            triggers.append({"clause": c, "relevance": rel})

    triggers.sort(key=lambda x: x["relevance"], reverse=True)

    if not triggers:
        scored_all = [
            {"clause": c, "relevance": cosine_similarity(query_vec, c["embedding"])}
            for c in clauses
        ]
        scored_all.sort(key=lambda x: x["relevance"], reverse=True)
        return {
            "matched": False,
            "closest_candidates": [
                {
                    "clause_ref": item["clause"]["clause_ref"],
                    "filename": item["clause"].get("filename", "Unknown"),
                    "page_number": item["clause"]["page_number"],
                    "similarity": round(item["relevance"], 4),
                    "clause_text": item["clause"]["clause_text"],
                }
                for item in scored_all[:3]
            ],
            "findings": [],
            "summary": {"High": 0, "Medium": 0, "Low": 0, "total": 0},
        }

    best_findings: Dict[int, Dict[str, Any]] = {}
    gamma = 0.75

    for trig in triggers[:5]:
        t_clause = trig["clause"]
        t_id = t_clause["id"]
        t_rel = trig["relevance"]

        t_cent = graph.nodes[t_id].get("centrality", 0.0) if graph.has_node(t_id) else 0.0
        t_score = round(min(1.0, (0.70 * t_rel) + (0.20 * 1.0) + (0.10 * t_cent)), 4)

        if t_id not in best_findings or t_score > best_findings[t_id]["impact_score"]:
            sev = _classify_severity(t_score)
            text_meta = _build_rationale_and_action(t_clause, t_clause, 0, sev, [])
            best_findings[t_id] = {
                "clause_id": t_id,
                "trigger_clause_id": t_id,
                "clause_ref": t_clause["clause_ref"],
                "filename": t_clause.get("filename", "Unknown"),
                "department": t_clause.get("department", "General"),
                "section_title": t_clause["section_title"],
                "page_number": t_clause["page_number"],
                "clause_text": t_clause["clause_text"],
                "hop_distance": 0,
                "impact_score": t_score,
                "severity": sev,
                **text_meta,
            }

        if not graph.has_node(t_id):
            continue

        lengths = nx.single_source_shortest_path_length(graph, t_id, cutoff=max_hops)
        for neighbor_id, hop in lengths.items():
            if hop == 0 or neighbor_id not in clause_map:
                continue

            path = nx.shortest_path(graph, source=t_id, target=neighbor_id)
            path_weights = [
                graph[path[k]][path[k + 1]]["weight"] for k in range(len(path) - 1)
            ]
            avg_path_weight = sum(path_weights) / len(path_weights)
            shared_ents = graph[path[-2]][path[-1]].get("shared_entities", [])
            n_cent = graph.nodes[neighbor_id].get("centrality", 0.0)

            raw_score = (0.55 * t_rel) + (0.30 * avg_path_weight) + (0.15 * n_cent)
            impact_score = round(min(1.0, raw_score * (gamma ** (hop - 1))), 4)

            if impact_score < 0.30:
                continue

            if neighbor_id not in best_findings or impact_score > best_findings[neighbor_id]["impact_score"]:
                n_clause = clause_map[neighbor_id]
                sev = _classify_severity(impact_score)
                text_meta = _build_rationale_and_action(
                    n_clause, t_clause, hop, sev, shared_ents
                )
                best_findings[neighbor_id] = {
                    "clause_id": neighbor_id,
                    "trigger_clause_id": t_id,
                    "clause_ref": n_clause["clause_ref"],
                    "filename": n_clause.get("filename", "Unknown"),
                    "department": n_clause.get("department", "General"),
                    "section_title": n_clause["section_title"],
                    "page_number": n_clause["page_number"],
                    "clause_text": n_clause["clause_text"],
                    "hop_distance": hop,
                    "impact_score": impact_score,
                    "severity": sev,
                    **text_meta,
                }

    findings_list = sorted(
        best_findings.values(),
        key=lambda x: (x["impact_score"], -x["hop_distance"]),
        reverse=True,
    )

    summary = {
        "High": sum(1 for f in findings_list if f["severity"] == "High"),
        "Medium": sum(1 for f in findings_list if f["severity"] == "Medium"),
        "Low": sum(1 for f in findings_list if f["severity"] == "Low"),
        "total": len(findings_list),
    }

    return {
        "matched": True,
        "trigger_ids": [t["clause"]["id"] for t in triggers[:5]],
        "findings": findings_list,
        "summary": summary,
    }