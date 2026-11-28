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
            "Evidence Clause": f["clause_text"],
            "Risk Rationale": f["risk_rationale"],
            "Recommended Action": f["recommended_action"],
        }
        for f in findings
    ])
    return df.to_csv(index=False).encode("utf-8")


def generate_markdown_report(
    workspace_name: str,
    change_description: str,
    summary: Dict[str, int],
    findings: List[Dict[str, Any]],
) -> str:
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# AI RippleGuard — Change Impact Assessment Report",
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
        "",
        "## 3. Detailed Evidence-Backed Findings",
    ]

    for idx, f in enumerate(findings, start=1):
        lines.extend([
            f"### {idx}. [{f['severity'].upper()}] {f['filename']} — {f['clause_ref']} (Page {f['page_number']})",
            f"- **Department:** {f['department']} | **Section:** {f['section_title']}",
            f"- **Impact Score:** `{f['impact_score']}` | **Ripple Distance:** `{f['hop_distance']} hop(s)`",
            f"- **Source Evidence:** *\"{f['clause_text']}\"*",
            f"- **Predicted Risk:** {f['risk_rationale']}",
            f"- **Recommended Action:** {f['recommended_action']}",
            "",
        ])

    return "\n".join(lines)