import re
from typing import List, Dict, Any, Optional
import networkx as nx
from config import TRIGGER_SIMILARITY_THRESHOLD, MAX_RIPPLE_HOPS
from engines.nlp_processor import (
    encode_single_text,
    cosine_similarity,
    extract_entities_and_rules,
)


def _classify_severity(score: float) -> str:
    if score >= 0.72:
        return "High"
    if score >= 0.48:
        return "Medium"
    return "Low"


def _extract_rule_deltas(change_text: str, clause_text: str) -> List[str]:
    """Compare numeric thresholds, timelines, and percentages between old clause and proposed change."""
    old_ent = extract_entities_and_rules(clause_text)
    new_ent = extract_entities_and_rules(change_text)
    deltas: List[str] = []

    if old_ent["timelines"] or new_ent["timelines"]:
        old_t = ", ".join(old_ent["timelines"]) if old_ent["timelines"] else "Unspecified"
        new_t = ", ".join(new_ent["timelines"]) if new_ent["timelines"] else "Unspecified"
        if old_t != new_t:
            deltas.append(f"Timeline Shift: Existing rule specifies [{old_t}] vs. Proposed [{new_t}]")

    if old_ent["amounts"] or new_ent["amounts"]:
        old_a = ", ".join(old_ent["amounts"]) if old_ent["amounts"] else "Unspecified"
        new_a = ", ".join(new_ent["amounts"]) if new_ent["amounts"] else "Unspecified"
        if old_a != new_a:
            deltas.append(f"Financial / Quota Threshold Shift: Existing [{old_a}] vs. Proposed [{new_a}]")

    if not deltas:
        deltas.append("Policy Logic / Obligation Shift: Semantic rule conditions or approval authority modified")

    return deltas


def _predict_granular_impacts(
    change_description: str,
    node_data: Dict[str, Any],
    trigger_data: Dict[str, Any],
    hop: int,
    severity: str,
    shared_entities: List[str],
) -> Dict[str, Any]:
    """Predict detailed multi-stakeholder, user-role, workflow, financial, and system impacts."""
    dept = node_data.get("department", "General")
    clause_text = node_data.get("clause_text", "")
    combined_lower = f"{change_description} {clause_text} {dept}".lower()

    deltas = _extract_rule_deltas(change_description, clause_text)
    affected_users: List[str] = []
    role_impacts: List[Dict[str, str]] = []

    # 1. End-User / Customer Impact
    if any(k in combined_lower for k in ["customer", "client", "refund", "credit", "invoice", "sla", "uptime", "service", "quota"]):
        affected_users.append("End Customers / Enterprise Clients")
        if "refund" in combined_lower or "days" in combined_lower:
            role_impacts.append({
                "stakeholder": "End Customers & Account Holders",
                "impact_level": "Direct User Experience & Eligibility Change",
                "prediction": (
                    f"Customers gain modified eligibility/settlement terms under '{node_data['clause_ref']}'. "
                    f"If downstream {dept} rules are not synchronized, customers may face delayed payouts, "
                    f"rejected claims, or disputed billing statements."
                ),
            })
        else:
            role_impacts.append({
                "stakeholder": "Enterprise Clients & Subscribers",
                "impact_level": "Contractual SLA & Credit Exposure",
                "prediction": (
                    f"Service credits, billing adjustments, or contractual entitlements governed by "
                    f"'{node_data['clause_ref']}' will shift, directly altering customer-facing billing outcomes."
                ),
            })

    # 2. Frontline Operations & Support Agents Impact
    if any(k in combined_lower for k in ["support", "ticket", "escalation", "operations", "agent", "lead", "request"]):
        affected_users.append("Customer Support Agents & Team Leads")
        role_impacts.append({
            "stakeholder": "Support Agents & Operations Leads",
            "impact_level": "Approval Authority & Ticket Workflow Shift",
            "prediction": (
                f"Frontline agents and leads handling requests under '{node_data['clause_ref']}' will experience "
                f"altered escalation thresholds. Agents may auto-approve cases previously requiring dual sign-off, "
                f"requiring updated SOP playbooks and macro scripts."
            ),
        })

    # 3. Finance, Controller & Treasury Impact
    if any(k in combined_lower for k in ["finance", "controller", "treasury", "disbursement", "payout", "revenue", "ledger", "billing", "$", "usd"]):
        affected_users.extend(["Finance Controller", "Treasury & Accounting Team"])
        role_impacts.append({
            "stakeholder": "Finance Controller & Treasury Team",
            "impact_level": "Financial Control, Cash Flow & Ledger Risk",
            "prediction": (
                f"Financial controls in '{node_data['filename']}' ({node_data['clause_ref']}) face threshold or "
                f"settlement-window mismatch. Unsynchronized changes can cause locked revenue reversals, "
                f"unreviewed high-value disbursements, or Treasury batch-clearing bottlenecks."
            ),
        })

    # 4. Compliance, Legal & Audit Impact
    if any(k in combined_lower for k in ["compliance", "legal", "audit", "policy", "mandatory", "sign-off", "dual", "approval", "sla"]):
        affected_users.extend(["Compliance Officers", "Internal & External Auditors"])
        role_impacts.append({
            "stakeholder": "Compliance & Internal Audit Teams",
            "impact_level": "Governance & Policy Violation Exposure",
            "prediction": (
                f"Audit trail and dual-authorization rules in '{node_data['clause_ref']}' risk becoming non-compliant. "
                f"Executing the change without updating '{node_data['filename']}' creates documented policy drift during audits."
            ),
        })

    # 5. IT, Billing Engine & Automated Systems Impact
    if any(k in combined_lower for k in ["automated", "system", "gateway", "batch", "it", "security", "api", "portal", "invoice"]):
        affected_users.append("IT / Billing System Administrators")
        role_impacts.append({
            "stakeholder": "Billing Engine, ERP & Payment Gateway Systems",
            "impact_level": "Automated Rule & Configuration Drift",
            "prediction": (
                f"Hardcoded system timers, auto-credit caps, or payment gateway batch rules tied to "
                f"'{node_data['clause_ref']}' will operate on stale parameters unless updated concurrently."
            ),
        })

    # Fallback if a specialized department (e.g., HR, Procurement) is triggered
    if not role_impacts:
        affected_users.append(f"{dept} Department Staff & Managers")
        role_impacts.append({
            "stakeholder": f"{dept} Process Owners & Staff",
            "impact_level": "Operational SOP & Approval Impact",
            "prediction": (
                f"Staff executing workflows under '{node_data['clause_ref']}' in '{node_data['filename']}' "
                f"will encounter conflicting instructions until this rule is realigned."
            ),
        })

    unique_users = list(dict.fromkeys(affected_users))

    shared_str = ", ".join(shared_entities) if shared_entities else "semantic rule overlap"
    hop_label = "Direct trigger match" if hop == 0 else f"{hop}-hop downstream ripple dependency"
    stakeholder_summary = "; ".join(
        f"{r['stakeholder']}: {r['impact_level']}" for r in role_impacts
    )

    rationale = (
        f"{hop_label} linked to '{trigger_data['filename']}' ({trigger_data['clause_ref']}, "
        f"Page {trigger_data['page_number']}) via {shared_str}. "
        f"Rule Delta: {' | '.join(deltas)}. "
        f"Affected Roles ({len(unique_users)}): {', '.join(unique_users)}. "
        f"Breakdown — {stakeholder_summary}."
    )

    if severity == "High":
        action = (
            f"[BLOCKER] Convene {', '.join(unique_users[:3])} before rollout. "
            f"Update '{node_data['clause_ref']}' in '{node_data['filename']}' (Page {node_data['page_number']}) "
            f"and reconfigure automated system/approval thresholds simultaneously."
        )
    elif severity == "Medium":
        action = (
            f"[ALIGN REQUIRED] Notify {', '.join(unique_users[:3])} ({dept}). "
            f"Reconcile {' & '.join(deltas)} in '{node_data['clause_ref']}' and update team SOPs/system rules."
        )
    else:
        action = (
            f"[MONITOR] Share change advisory with {dept} owners ({', '.join(unique_users[:2])}) "
            f"to align '{node_data['clause_ref']}' in the next policy cycle."
        )

    return {
        "risk_rationale": rationale,
        "recommended_action": action,
        "affected_users": unique_users,
        "rule_deltas": deltas,
        "role_impacts": role_impacts,
    }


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
            "summary": {"High": 0, "Medium": 0, "Low": 0, "total": 0, "affected_roles": []},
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
            granular = _predict_granular_impacts(
                change_description, t_clause, t_clause, 0, sev, []
            )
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
                **granular,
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
                granular = _predict_granular_impacts(
                    change_description, n_clause, t_clause, hop, sev, shared_ents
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
                    **granular,
                }

    findings_list = sorted(
        best_findings.values(),
        key=lambda x: (x["impact_score"], -x["hop_distance"]),
        reverse=True,
    )

    all_roles = list(dict.fromkeys(
        role for f in findings_list for role in f.get("affected_users", [])
    ))

    summary = {
        "High": sum(1 for f in findings_list if f["severity"] == "High"),
        "Medium": sum(1 for f in findings_list if f["severity"] == "Medium"),
        "Low": sum(1 for f in findings_list if f["severity"] == "Low"),
        "total": len(findings_list),
        "affected_roles": all_roles,
    }

    return {
        "matched": True,
        "trigger_ids": [t["clause"]["id"] for t in triggers[:5]],
        "findings": findings_list,
        "summary": summary,
    }