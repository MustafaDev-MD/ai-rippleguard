import hashlib
import re
from typing import List, Dict, Any
import fitz  # PyMuPDF


def compute_file_hash(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def _is_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 110:
        return False
    if re.match(r"^(\d+(\.\d+)*\.?\s+[A-Z]|Section\s+\d+|Article\s+\d+|Policy\s+\d+)", stripped):
        return True
    if stripped.isupper() and len(stripped.split()) >= 2:
        return True
    return False


def extract_clauses_from_pdf(file_bytes: bytes, doc_prefix: str = "DOC") -> Dict[str, Any]:
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    total_pages = len(doc)
    clauses: List[Dict[str, Any]] = []
    current_section = "General Overview"
    clause_counter = 1

    for page_idx in range(total_pages):
        page = doc[page_idx]
        page_num = page_idx + 1
        raw_text = page.get_text("text")

        if not raw_text or not raw_text.strip():
            continue

        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        buffer: List[str] = []

        for line in lines:
            if _is_heading(line):
                if buffer:
                    paragraph = " ".join(buffer).strip()
                    if len(paragraph) >= 35:
                        clauses.append({
                            "clause_ref": f"{doc_prefix}-P{page_num:02d}-C{clause_counter:03d}",
                            "section_title": current_section,
                            "page_number": page_num,
                            "clause_text": paragraph,
                        })
                        clause_counter += 1
                    buffer = []
                current_section = line
            else:
                buffer.append(line)
                if line.endswith((".", ";", ":")) and len(" ".join(buffer)) >= 140:
                    paragraph = " ".join(buffer).strip()
                    clauses.append({
                        "clause_ref": f"{doc_prefix}-P{page_num:02d}-C{clause_counter:03d}",
                        "section_title": current_section,
                        "page_number": page_num,
                        "clause_text": paragraph,
                    })
                    clause_counter += 1
                    buffer = []

        if buffer:
            paragraph = " ".join(buffer).strip()
            if len(paragraph) >= 35:
                clauses.append({
                    "clause_ref": f"{doc_prefix}-P{page_num:02d}-C{clause_counter:03d}",
                    "section_title": current_section,
                    "page_number": page_num,
                    "clause_text": paragraph,
                })
                clause_counter += 1

    doc.close()
    return {
        "total_pages": total_pages,
        "clauses": clauses,
    }