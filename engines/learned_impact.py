from io import BytesIO

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from config import EMBEDDING_MODEL
from engines.nlp_processor import encode_texts
from engines.outcome_data import IMPACT_LABELS, Outcome, normalize_text, validate_outcomes


class ImpactClassifier(nn.Sequential):
    def __init__(self, embedding_size: int, classes: int):
        super().__init__(
            nn.Linear(embedding_size * 4, 96),
            nn.LayerNorm(96),
            nn.GELU(),
            nn.Linear(96, 32),
            nn.GELU(),
            nn.Linear(32, classes),
        )


def split_by_event(outcomes: list[Outcome]) -> tuple[list[Outcome], list[Outcome]]:
    validate_outcomes(outcomes)
    dates = sorted({row.observed_on for row in outcomes})
    if len(dates) < 2:
        raise ValueError("Add outcomes from changes observed on at least two different dates.")
    cutoff = dates[int(len(dates) * 0.8)]
    train = [row for row in outcomes if row.observed_on < cutoff]
    seen = {normalize_text(row.change_description) for row in train}
    evaluation = [
        row for row in outcomes
        if row.observed_on >= cutoff and normalize_text(row.change_description) not in seen
    ]
    if not evaluation:
        raise ValueError("Add a more recent change with a description that differs from the training changes.")
    training_labels = {row.observed_impact for row in train}
    if "No impact" not in training_labels or len(training_labels) < 2:
        raise ValueError("Older changes must contain confirmed impact and confirmed no-impact examples.")
    return train, evaluation


def _embeddings(texts: list[str]) -> dict[str, torch.Tensor]:
    unique = list(dict.fromkeys(texts))
    vectors = torch.tensor(encode_texts(unique), dtype=torch.float32)
    return dict(zip(unique, vectors))


def _features(changes: torch.Tensor, clauses: torch.Tensor) -> torch.Tensor:
    return torch.cat((changes, clauses, (changes - clauses).abs(), changes * clauses), dim=-1)


def _macro_f1(actual: list[str], predicted: list[str]) -> float:
    scores = []
    for label in set(actual) | set(predicted):
        matches = sum(a == p == label for a, p in zip(actual, predicted))
        scores.append(2 * matches / (actual.count(label) + predicted.count(label)))
    return sum(scores) / len(scores)


def train_impact_model(outcomes: list[Outcome]) -> tuple[bytes, dict]:
    train, evaluation = split_by_event(outcomes)
    labels = [label for label in IMPACT_LABELS if any(row.observed_impact == label for row in train)]
    vectors = _embeddings([text for row in train + evaluation for text in (row.change_description, row.clause_text)])
    embedding_size = next(iter(vectors.values())).numel()

    def features_for(rows: list[Outcome]) -> torch.Tensor:
        return _features(
            torch.stack([vectors[row.change_description] for row in rows]),
            torch.stack([vectors[row.clause_text] for row in rows]),
        )

    targets = torch.tensor([labels.index(row.observed_impact) for row in train])
    batches = DataLoader(TensorDataset(features_for(train), targets), batch_size=64, shuffle=True)
    model = ImpactClassifier(embedding_size, len(labels))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002)
    loss = nn.CrossEntropyLoss()
    for _ in range(35):
        for features, outcomes_in_batch in batches:
            optimizer.zero_grad()
            loss(model(features), outcomes_in_batch).backward()
            optimizer.step()

    model.eval()
    with torch.inference_mode():
        predicted = [labels[i] for i in model(features_for(evaluation)).argmax(dim=1).tolist()]
    actual = [row.observed_impact for row in evaluation]
    majority = max(labels, key=lambda label: sum(row.observed_impact == label for row in train))
    metrics = {
        "trained_labels": labels,
        "training_rows": len(train),
        "evaluation_rows": len(evaluation),
        "training_events": len({row.event_id for row in train}),
        "evaluation_events": len({row.event_id for row in evaluation}),
        "accuracy": sum(a == p for a, p in zip(actual, predicted)) / len(actual),
        "macro_f1": _macro_f1(actual, predicted),
        "baseline_macro_f1": _macro_f1(actual, [majority] * len(actual)),
        "unseen_evaluation_labels": sorted(set(actual) - set(labels)),
    }
    checkpoint = BytesIO()
    torch.save({
        "version": 1,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_size": embedding_size,
        "labels": labels,
        "weights": model.state_dict(),
    }, checkpoint)
    return checkpoint.getvalue(), metrics


def predict_impacts(change: str, clauses: list[dict], checkpoint: bytes) -> list[dict]:
    if not clauses:
        return []
    state = torch.load(BytesIO(checkpoint), map_location="cpu", weights_only=True)
    if state["version"] != 1 or state["embedding_model"] != EMBEDDING_MODEL:
        raise ValueError("Retrain the workspace model for the active model configuration.")
    labels = state["labels"]
    model = ImpactClassifier(state["embedding_size"], len(labels))
    model.load_state_dict(state["weights"])
    model.eval()
    vectors = _embeddings([change] + [clause["clause_text"] for clause in clauses])
    if vectors[change].numel() != state["embedding_size"]:
        raise ValueError("The embedding dimensions changed. Retrain the workspace model.")
    clause_vectors = torch.stack([vectors[clause["clause_text"]] for clause in clauses])
    with torch.inference_mode():
        features = _features(vectors[change].expand_as(clause_vectors), clause_vectors)
        distributions = model(features).softmax(dim=1).tolist()

    findings = []
    for clause, distribution in zip(clauses, distributions):
        scores = dict(zip(labels, distribution))
        findings.append({
            "clause_id": clause.get("id"),
            "clause_ref": clause["clause_ref"],
            "filename": clause["filename"],
            "page_number": clause["page_number"],
            "department": clause["department"] or "General",
            "clause_text": clause["clause_text"],
            "prediction": max(scores, key=scores.__getitem__),
            "impact_score": 1 - scores["No impact"],
            "class_scores": scores,
        })
    return sorted(findings, key=lambda finding: -finding["impact_score"])
