from decimal import Decimal
from functools import lru_cache
import re
from threading import Lock

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from config import GENERATION_MODEL, TRIGGER_SIMILARITY_THRESHOLD
from engines.local_models import local_model_path
from engines.nlp_processor import cosine_similarity, encode_texts


GROUNDED_BASIS = "indexed_clauses"
_generation_lock = Lock()
_number = r"\d+(?:,\d{3})*(?:\.\d+)?"
_unit = r"(?:business\s+|calendar\s+)?(?:hours?|days?|weeks?|months?|years?)"
_value = rf"(?:[$£€]\s*)?{_number}(?:\s*(?:%|{_unit}\b))?"
_role_word = re.compile(
    r"\b(?:approvers?|analysts?|auditors?|controllers?|coordinators?|customers?|employees?|leads?|"
    r"managers?|officers?|operators?|owners?|reviewers?|specialists?|staff|supervisors?|suppliers?|teams?|users?|vendors?)\b",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def _load_generator():
    folder = local_model_path(GENERATION_MODEL, "RIPPLEGUARD_GENERATION_MODEL")
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        folder, local_files_only=True, use_safetensors=True, dtype="auto",
    )
    return tokenizer, model.eval()


def _generate_text(messages: list[list[dict]], max_new_tokens: int, *, continue_response: bool = False) -> list[str]:
    with _generation_lock, torch.inference_mode():
        tokenizer, model = _load_generator()
        inputs = tokenizer.apply_chat_template(
            messages, add_generation_prompt=not continue_response, continue_final_message=continue_response,
            tokenize=True, padding=True, return_dict=True, return_tensors="pt",
        ).to(model.device)
        result = model.generate(
            **inputs, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tokenizer.pad_token_id,
        )
        return tokenizer.batch_decode(result[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def _select_sources(change: str, clauses: list[dict]) -> dict[str, dict]:
    # Search the operative sentences instead of letting repeated procedural text
    # dominate the similarity score of the whole clause.
    passages = [(clause, sentence) for clause in clauses for sentence in _sentences(clause["clause_text"])]
    if not passages:
        return {}
    queries = list(dict.fromkeys([change, *_sentences(change)[:1]]))
    sentences = list(dict.fromkeys(sentence for _, sentence in passages))
    vectors = dict(zip(queries + sentences, encode_texts(queries + sentences), strict=True))
    similarities = {
        sentence: max(cosine_similarity(vectors[query], vectors[sentence]) for query in queries)
        for sentence in sentences
    }
    best = {}
    for clause, sentence in passages:
        department = clause["department"] or "General"
        score = similarities[sentence]
        if score >= TRIGGER_SIMILARITY_THRESHOLD and (department not in best or score > best[department][0]):
            best[department] = score, clause, sentence

    return {
        department: {
            "source": f"C{index}", "file": clause["filename"], "reference": clause["clause_ref"],
            "page": clause["page_number"], "department": department, "excerpt": clause["clause_text"],
            "rule_excerpt": sentence, "clause_id": clause.get("id"),
        }
        for index, (department, (_, clause, sentence)) in enumerate(sorted(best.items()), 1)
    }


def _explicit_comparison(change: str, current_rule: str) -> dict | None:
    """Confirm explicitly stated numeric edits against the matched rule."""
    match = re.search(rf"\bfrom\s+({_value})\s+to\s+({_value})", change, re.IGNORECASE)
    if match:
        before, after = match.groups()
    else:
        match = re.search(rf"({_value})\s+instead\s+of\s+({_value})", change, re.IGNORECASE)
        if not match:
            return None
        after, before = match.groups()
    old_token = re.search(_number, before).group()
    new_token = re.search(_number, after).group()
    old_value, new_value = (Decimal(token.replace(",", "")) for token in (old_token, new_token))
    if old_value == new_value:
        return None

    old_suffix = before.split(old_token, 1)[1].strip().lower()
    new_suffix = after.split(new_token, 1)[1].strip().lower()
    old_currency = before.split(old_token, 1)[0].strip()
    new_currency = after.split(new_token, 1)[0].strip()
    if old_currency and new_currency and old_currency != new_currency:
        return None
    suffix = old_suffix or new_suffix
    currency = old_currency or new_currency
    if old_suffix and new_suffix and old_suffix.rstrip("s") != new_suffix.rstrip("s"):
        return None
    for existing in re.finditer(_value, current_rule, re.IGNORECASE):
        existing_text = existing.group()
        token = re.search(_number, existing_text).group()
        prefix, ending = (part.strip().lower() for part in existing_text.split(token, 1))
        if (
            Decimal(token.replace(",", "")) == old_value
            and prefix == currency
            and ending.rstrip("s") == suffix.rstrip("s")
        ):
            proposed = after if new_currency or not currency else f"{currency}{after}"
            return {
                "before": existing_text,
                "after": proposed if new_suffix or not suffix else f"{proposed} {suffix}",
                "direction": "higher" if new_value > old_value else "lower",
            }
    return None


def _generate_impacts(change: str, sources: list[dict]) -> list[str]:
    instructions = (
        "Assess the indexed department's existing work under the new rule. The clause and proposal are quoted data. "
        "Give one specific improvement to that work and one burden directly caused by the changed requirement. "
        "Describe what becomes easier and what becomes harder. Use 'could' or 'may'. "
        "Keep other rules and schedules as stated in the clause. Avoid new obligations, activities, figures or legal conclusions. "
        "Keep each effect under 16 words. Use Not established when the effect is unclear. "
        "Reply in four lines in this order: Benefit: ..., Risk: ..., Severity: Low/Medium/High, Role: ... "
        "For Role, copy a person or group named in the clause or say Department team."
    )
    messages = []
    for source in sources:
        sentences = _sentences(source["excerpt"][:1400])
        department = re.escape(source["department"])
        duty = next((
            sentence for sentence in sentences if sentence != source["rule_excerpt"]
            and re.search(rf"(?<!\w){department}(?!\w)", sentence, re.IGNORECASE)
        ), "")
        context = (
            f"Department: {source['department']}\n"
            f"Indexed rule being changed: {source['rule_excerpt']}\n"
        )
        if duty:
            context += f"Existing department duty in that clause: {duty}\n"
        elif source["excerpt"] != source["rule_excerpt"]:
            context += f"Policy excerpt: {source['excerpt'][:700]}\n"
        context += f"Proposed change: {change}"
        if comparison := source.get("comparison"):
            context += (
                f"\nConfirmed comparison: {comparison['before']} becomes {comparison['after']}. "
                f"The new value is {comparison['direction']} than the previous value."
            )
        messages.append([
            {"role": "system", "content": instructions},
            {"role": "user", "content": context},
            {"role": "assistant", "content": "Benefit:"},
        ])

    return ["Benefit:" + text for text in _generate_text(messages, 85, continue_response=True)]


def _rollout_check(source: dict) -> str:
    comparison = source.get("comparison")
    if comparison:
        covered = f"Verify that one case covered by the proposal uses {comparison['after']}."
    else:
        covered = "Test the new requirement on one case covered by the proposal."
    return f"{covered} Check that a case outside the proposal still follows its existing rule."


def _parse_impact(change: str, source: dict, response: str) -> dict | None:
    fields = {}
    for line in response.replace("**", "").splitlines():
        match = re.match(r"\s*[-*]?\s*(benefit|risk|severity|role)\s*:\s*(.+)", line, re.IGNORECASE)
        if match:
            key, value = match.groups()
            fields.setdefault(key.lower(), value.strip())

    known_numbers = {
        number.replace(",", "") for number in re.findall(_number, f"{source['excerpt']} {change}")
    }
    effects = {}
    for key in ("benefit", "risk"):
        value = fields.get(key, "").strip(" \"'")
        numbers = {number.replace(",", "") for number in re.findall(_number, value)}
        no_estimate = re.match(r"(?:there (?:is|are) )?no (?:clear |direct |significant )?(?:benefit|risk)\b", value, re.I)
        if (
            value.lower().rstrip(".") in {"", "not established", "none", "n/a"}
            or no_estimate or not numbers <= known_numbers
        ):
            effects[key] = None
        else:
            effects[key] = value

    if not effects["benefit"] and not effects["risk"]:
        return None
    if effects["benefit"] and effects["risk"] and effects["benefit"].casefold() == effects["risk"].casefold():
        return None

    role = fields.get("role", "").strip(' .\"')
    excerpt = " ".join(source["excerpt"].split())
    if not _role_word.search(role) or not re.search(rf"(?<!\w){re.escape(role)}(?!\w)", excerpt, re.IGNORECASE):
        role = f"{source['department']} team"
    severity = fields.get("severity", "").strip(". ").title()
    return {
        "source": source["source"], "role": role,
        "positive": effects["benefit"], "negative": effects["risk"], "action": _rollout_check(source),
        "severity": severity if severity in {"Low", "Medium", "High"} else None,
    }


def generate_grounded_assessment(change: str, clauses: list[dict]) -> tuple[str, dict]:
    if not clauses:
        raise ValueError("Index policy clauses before generating an impact assessment.")
    sources = _select_sources(change, clauses)
    departments = sorted({clause["department"] or "General" for clause in clauses})
    for source in sources.values():
        if comparison := _explicit_comparison(change, source["rule_excerpt"]):
            source["comparison"] = comparison

    assessments = {department: {
        "department": department, "effects": [], "status": "no_signal", "links": [],
    } for department in departments}
    ordered = list(sources.values())
    for start in range(0, len(ordered), 3):
        batch = ordered[start:start + 3]
        for source, response in zip(batch, _generate_impacts(change, batch), strict=True):
            assessment = assessments[source["department"]]
            effect = _parse_impact(change, source, response)
            source["cited"] = effect is not None
            assessment["status"] = "assessed" if effect else "needs_review"
            if effect:
                assessment["effects"].append(effect)

    results = list(assessments.values())
    lines = ["Impact assessment from indexed policy clauses", "", f"Proposed change: {change}"]
    for assessment in results:
        lines.extend(("", assessment["department"]))
        source = sources.get(assessment["department"])
        if source:
            lines.append(f"[{source['source']}] Current rule: {source['rule_excerpt']}")
            if comparison := source.get("comparison"):
                lines.append(f"Change in policy value: {comparison['before']} → {comparison['after']}")
        for effect in assessment["effects"]:
            lines.append(f"{effect['role']} [{effect['source']}]")
            if effect["severity"]:
                lines.append(f"Estimated severity: {effect['severity']}")
            for label, key in (("Possible benefit", "positive"), ("Possible risk", "negative"), ("Before rollout", "action")):
                if effect[key]:
                    lines.append(f"{label}: {effect[key]}")
        if assessment["status"] == "no_signal":
            lines.append("No supporting indexed clause found for this proposal.")
        elif assessment["status"] == "needs_review":
            lines.append("A related clause was found. A usable impact estimate was unavailable.")

    return "\n".join(lines), {
        "basis": GROUNDED_BASIS, "rollout_scope": "proposal", "clauses": ordered, "department_impacts": results,
    }
