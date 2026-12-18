from datetime import date
from unittest import TestCase
from unittest.mock import patch

from engines import generative_report
from engines.generative_report import generate_impact_narrative
from engines.learned_impact import split_by_event
from engines.outcome_data import Outcome, read_outcome_csv


class ImpactLearningTests(TestCase):
    def test_pretrained_prediction_needs_no_documents_or_outcomes(self):
        with (
            patch.object(generative_report, "encode_texts", side_effect=AssertionError("No clauses to embed")),
            patch.object(generative_report, "_generate_text", create=True, return_value=[
                "Finance | Accounts payable | Medium | More reconciliation time. | Later settlement. | Check payment terms. | None\n"
                "Procurement | Vendors | High | More time to resolve disputes. | Less predictable cash flow. | Notify vendors. | C9"
            ]),
        ):
            narrative, sources = generative_report.generate_pretrained_assessment("Extend payment time", [])
        self.assertEqual(sources["basis"], "pretrained")
        self.assertEqual(sources["clauses"], [])
        self.assertEqual(len(sources["department_impacts"]), 1)
        effect = sources["department_impacts"][0]["effects"][0]
        self.assertIsNone(effect["source"])
        self.assertEqual(effect["severity"], "Medium")
        self.assertIn("Later settlement.", narrative)

    def test_temporal_holdout_keeps_events_together_and_excludes_repeated_changes(self):
        older = date(2024, 1, 1)
        newer = date(2024, 1, 2)
        past = [
            Outcome("old", older, "Update the payment deadline", "Invoice rule", "High"),
            Outcome("old", older, "Update the payment deadline", "Leave policy", "No impact"),
        ]
        repeated = Outcome("repeated", newer, "  update THE payment deadline ", "Invoice rule", "Medium")
        recent = Outcome("recent", newer, "Change the staff escalation policy", "Support policy", "Low")
        self.assertEqual(split_by_event([recent, *past, repeated]), (past, [recent]))

    def test_requires_confirmed_negative_examples_in_training(self):
        rows = [
            Outcome("old", date(2024, 1, 1), "Change payment rules", "Invoice rule", "Low"),
            Outcome("recent", date(2024, 1, 2), "Change leave rules", "Leave policy", "No impact"),
        ]
        with self.assertRaisesRegex(ValueError, "Older changes must contain"):
            split_by_event(rows)

    def test_csv_preserves_verified_no_impact_and_multiline_evidence(self):
        records = read_outcome_csv(
            b'event_id,observed_on,change_description,clause_text,observed_impact,outcome_notes\n'
            b'CH-2,2024-01-02,Update invoice policy,"Clause one, section A",no impact,"Checked\nwith HR"\n'
        )
        self.assertEqual(records[0].observed_impact, "No impact")
        self.assertEqual(records[0].clause_text, "Clause one, section A")
        self.assertEqual(records[0].outcome_notes, "Checked\nwith HR")

    def test_assessment_keeps_department_scope_and_checks_role_citations(self):
        findings = [
            {
                "clause_id": i, "department": department, "prediction": prediction, "clause_text": clause,
                "clause_ref": f"REF-{i}", "filename": f"{department}.pdf", "page_number": i,
            }
            for i, department, prediction, clause in [
                (1, "Finance", "High", "Accounts payable staff approve vendor payments."),
                (2, "Procurement", "No impact", "Procurement officers confirm terms with suppliers."),
                (3, "HR", "No impact", "HR analysts manage staff records."),
            ]
        ]
        edges = [{"source_clause_id": 1, "target_clause_id": 2, "edge_weight": 0.85}]
        with patch("engines.generative_report._generate_department_rows") as generate:
            generate.return_value = [
                "C9 | Accounts payable staff | Unverified benefit. | Unverified risk. | Review.\n"
                "C1 | Cashiers | Unsupported role. | Unsupported role. | Review.\n"
                "C1 | Accounts payable staff | More time to reconcile. | Slower settlement. | Check invoice aging.",
                "C2 | TEAM | More time to settle disputes. | Suppliers may object. | Confirm terms.",
            ]
            narrative, sources = generate_impact_narrative("Extend payment time", findings, [], edges)

        finance, hr, procurement = sources["department_impacts"]
        self.assertEqual(finance["department"], "Finance")
        self.assertEqual([effect["role"] for effect in finance["effects"]], ["Accounts payable staff"])
        self.assertEqual(hr["status"], "no_signal")
        self.assertEqual(procurement["links"], [["C2", "C1"]])
        self.assertEqual(procurement["effects"][0]["role"], "Procurement team")
        self.assertEqual(procurement["effects"][0]["negative"], "Suppliers may object.")
        self.assertIn("Check invoice aging.", narrative)
