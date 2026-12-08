from datetime import datetime
from typing import List, Dict, Any
import pandas as pd


def generate_csv_report(findings: List[Dict[str, Any]]) -> bytes:
    if not findings:
        return b""
    df = pd.DataFrame([
        {
            "Severity": f["severity"],
            "Impact Score": f["impact_score"],
            "Hop Distance": f["hop_distance"],
            "Clause ID": f["clause_ref"],
            "Document": f["filename"],
            "Department": f["department"],
            "Section": f["section_title"],
            "Page": f["page_number"],
            "Affected Users & Roles": ", ".join(f.get("affected_users", [])),
            "Rule Deltas": " | ".join(f.get("rule_deltas", [])),
            "Evidence Clause": f["clause_text"],
            "Granular Risk Rationale": f["risk_rationale"],
            "Recommended Action": f["recommended_action"],
        }
        for f in findings
    ])
    return df.to_csv(index=False).encode("utf-8")


def generate_markdown_report(
    workspace_name: str,
    change_description: str,
    summary: Dict[str, Any],
    findings: List[Dict[str, Any]],
) -> str:
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    affected_roles = summary.get("affected_roles", [])
    roles_line = ", ".join(affected_roles) if affected_roles else "Department Process Owners"

    lines = [
        "# AI RippleGuard — Multi-Stakeholder Change Impact Assessment Report",
        f"**Workspace:** {workspace_name}  ",
        f"**Generated At:** {timestamp}  ",
        "",
        "## 1. Proposed Change",
        f"> {change_description}",
        "",
        "## 2. Executive Impact Summary",
        f"- **Total Impacted Clauses:** {summary.get('total', 0)}",
        f"- **High Severity:** {summary.get('High', 0)}",
        f"- **Medium Severity:** {summary.get('Medium', 0)}",
        f"- **Low Severity:** {summary.get('Low', 0)}",
        f"- **Impacted Users & Organizational Roles:** {roles_line}",
        "",
        "## 3. Detailed Multi-Dimension Findings",
    ]

    for idx, f in enumerate(findings, start=1):
        users_str = ", ".join(f.get("affected_users", []))
        deltas_str = " | ".join(f.get("rule_deltas", []))
        lines.extend([
            f"### {idx}. [{f['severity'].upper()}] {f['filename']} — {f['clause_ref']} (Page {f['page_number']})",
            f"- **Department:** {f['department']} | **Section:** {f['section_title']}",
            f"- **Impact Score:** `{f['impact_score']}` | **Ripple Distance:** `{f['hop_distance']} hop(s)`",
            f"- **Affected Users & Roles:** {users_str}",
            f"- **Detected Rule Delta:** {deltas_str}",
            f"- **Source Evidence:** *\"{f['clause_text']}\"*",
        ])

        role_impacts = f.get("role_impacts", [])
        if role_impacts:
            lines.append("- **Stakeholder-Specific Impact Predictions:**")
            for r in role_impacts:
                lines.append(f"  - **{r['stakeholder']}** (*{r['impact_level']}*): {r['prediction']}")

        lines.extend([
            f"- **Recommended Action:** {f['recommended_action']}",
            "",
        ])

    return "\n".join(lines)