import csv
import json
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from io import StringIO


IMPACT_LABELS = ("No impact", "Low", "Medium", "High")
OUTCOME_COLUMNS = (
    "event_id", "observed_on", "change_description", "clause_text",
    "observed_impact", "outcome_notes",
)


@dataclass(frozen=True)
class Outcome:
    event_id: str
    observed_on: date
    change_description: str
    clause_text: str
    observed_impact: str
    outcome_notes: str = ""

    @classmethod
    def from_fields(cls, fields: dict[str, str]) -> "Outcome":
        values = {key: (fields.get(key) or "").strip() for key in OUTCOME_COLUMNS}
        for key in OUTCOME_COLUMNS[:-1]:
            if not values[key]:
                raise ValueError(f"{key} is required.")
        if len(values["event_id"]) > 120:
            raise ValueError("event_id must be 120 characters or fewer.")
        try:
            observed_on = date.fromisoformat(values["observed_on"])
        except ValueError as error:
            raise ValueError("Use YYYY-MM-DD for observed_on.") from error
        if observed_on > date.today():
            raise ValueError("observed_on must describe an outcome already observed.")
        labels = {label.casefold(): label for label in IMPACT_LABELS}
        label = labels.get(values["observed_impact"].casefold())
        if label is None:
            raise ValueError(f"observed_impact must be one of {', '.join(IMPACT_LABELS)}.")
        return cls(
            values["event_id"], observed_on, values["change_description"],
            values["clause_text"], label, values["outcome_notes"],
        )

    @property
    def clause_key(self) -> str:
        return sha256(normalize_text(self.clause_text).encode()).hexdigest()


def normalize_text(text: str) -> str:
    return " ".join(text.casefold().split())


def read_outcome_csv(data: bytes) -> list[Outcome]:
    try:
        reader = csv.DictReader(StringIO(data.decode("utf-8-sig")), strict=True)
        if not set(OUTCOME_COLUMNS[:-1]).issubset(reader.fieldnames or []):
            raise ValueError(f"Required CSV columns are {', '.join(OUTCOME_COLUMNS[:-1])}.")
        outcomes = []
        for row in reader:
            try:
                outcomes.append(Outcome.from_fields(row))
            except ValueError as error:
                raise ValueError(f"CSV line {reader.line_num}. {error}") from error
    except (UnicodeError, csv.Error) as error:
        raise ValueError("Upload a valid UTF-8 CSV file.") from error
    if not outcomes:
        raise ValueError("The CSV needs at least one observed outcome.")
    return outcomes


def validate_outcomes(outcomes: list[Outcome]) -> None:
    events = {}
    pairs = set()
    for outcome in outcomes:
        event = (outcome.observed_on, normalize_text(outcome.change_description))
        if events.setdefault(outcome.event_id, event) != event:
            raise ValueError(f"Use one observation date and change description for {outcome.event_id}.")
        pair = (outcome.event_id, outcome.clause_key)
        if pair in pairs:
            raise ValueError(f"The same clause appears twice for {outcome.event_id}.")
        pairs.add(pair)


def outcome_fingerprint(outcomes: list[Outcome]) -> str:
    ordered = sorted(outcomes, key=lambda row: (row.event_id, row.clause_key))
    payload = json.dumps([asdict(row) for row in ordered], sort_keys=True, default=str)
    return sha256(payload.encode()).hexdigest()
