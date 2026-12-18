import os
import re
from threading import Lock
from typing import List, Dict, Any
import numpy as np
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL
from engines.local_models import LocalModelError, local_model_path

_model_instance = None
_model_lock = Lock()

DEPARTMENT_KEYWORDS = [
    "finance", "accounting", "billing", "procurement", "legal", "compliance",
    "hr", "human resources", "operations", "it", "security", "customer support",
    "sales", "logistics", "audit", "management", "vendor"
]


def get_embedding_model() -> SentenceTransformer:
    global _model_instance
    with _model_lock:
        if _model_instance is None:
            folder = local_model_path(
                EMBEDDING_MODEL, "EMBEDDING_MODEL", default_namespace="sentence-transformers",
                cache_dir=os.getenv("SENTENCE_TRANSFORMERS_HOME"),
            )
            try:
                _model_instance = SentenceTransformer(folder, local_files_only=True)
            except (OSError, ValueError, RuntimeError) as error:
                raise LocalModelError(
                    "The server could not load the embedding model. Ask the app administrator to check the model files."
                ) from error
        return _model_instance


def encode_texts(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []
    model = get_embedding_model()
    embeddings = model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    return embeddings.tolist()


def encode_single_text(text: str) -> List[float]:
    return encode_texts([text])[0]


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    a = np.array(vec_a, dtype=np.float32)
    b = np.array(vec_b, dtype=np.float32)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def extract_entities_and_rules(text: str) -> Dict[str, Any]:
    lower_text = text.lower()

    departments = sorted({
        dept.title() for dept in DEPARTMENT_KEYWORDS
        if re.search(rf"\b{re.escape(dept)}\b", lower_text)
    })

    timelines = sorted(set(re.findall(
        r"\b\d+\s*(?:business\s+days?|calendar\s+days?|days?|hours?|weeks?|months?|years?)\b",
        lower_text
    )))

    amounts = sorted(set(re.findall(
        r"(?:\$|USD|PKR|EUR|GBP)\s?\d+(?:,\d{3})*(?:\.\d+)?|\b\d+(?:\.\d+)?%",
        text
    )))

    obligations = sorted(set(re.findall(
        r"\b(?:must|shall|required|mandatory|prohibited|approval|sla|penalty|audit)\b",
        lower_text
    )))

    flat_tokens = sorted(set(
        [d.lower() for d in departments] + timelines + [a.lower() for a in amounts] + obligations
    ))

    return {
        "departments": departments,
        "timelines": timelines,
        "amounts": amounts,
        "obligations": obligations,
        "tokens": flat_tokens,
    }


def compute_entity_jaccard(entities_a: Dict[str, Any], entities_b: Dict[str, Any]) -> Dict[str, Any]:
    set_a = set(entities_a.get("tokens", []))
    set_b = set(entities_b.get("tokens", []))
    if not set_a or not set_b:
        return {"score": 0.0, "shared": []}
    shared = sorted(set_a.intersection(set_b))
    union = set_a.union(set_b)
    return {
        "score": len(shared) / len(union),
        "shared": shared,
    }
