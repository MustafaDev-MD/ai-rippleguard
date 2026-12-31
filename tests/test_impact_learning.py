from datetime import date
from unittest import TestCase
from unittest.mock import patch

from engines import generative_report
from engines.learned_impact import split_by_event
from engines.outcome_data import Outcome, read_outcome_csv


class ImpactLearningTests(TestCase):
    def test_prediction_requires_indexed_clauses(self):
        with self.assertRaisesRegex(ValueError, "Index policy clauses"):
            generative_report.generate_grounded_assessment("Extend payment time", [])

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

    def test_assessment_binds_departments_roles_and_citations_to_selected_clauses(self):
        change = "Extend retention from 90 days to 365 days."
        clauses = [
            {
                "id": i, "department": department, "clause_text": clause,
                "clause_ref": f"REF-{i}", "filename": f"{department}.pdf", "page_number": i,
            }
            for i, department, clause in [
                (1, "Finance", "Accounts payable staff retain invoices for 90 days."),
                (2, "Procurement", "Procurement officers retain vendor files for 90 days."),
                (3, "HR", "HR analysts manage staff leave."),
            ]
        ]
        with (
            patch.object(generative_report, "encode_texts", return_value=[[1, 0], [1, 0], [1, 0], [0, 1]]),
            patch.object(generative_report, "_generate_impacts") as generate,
        ):
            generate.return_value = [
                "Benefit: Access older invoices.\nRisk: Store more records.\n"
                "Action: Apply the new 365-day policy to all financial documents.\n"
                "Severity: Medium\nRole: Accounts payable staff",
                "Benefit: Access older vendor records.\nRisk: Add 999 GB of storage.\n"
                "Role: HR analysts\nCitation: C9",
            ]
            narrative, sources = generative_report.generate_grounded_assessment(change, clauses)

        finance, hr, procurement = sources["department_impacts"]
        self.assertEqual(finance["effects"][0]["role"], "Accounts payable staff")
        self.assertEqual(hr["status"], "no_signal")
        self.assertEqual(procurement["effects"][0]["role"], "Procurement team")
        self.assertEqual(procurement["effects"][0]["source"], "C2")
        self.assertIsNone(procurement["effects"][0]["negative"])
        self.assertNotIn("999 GB", narrative)
        self.assertNotIn("C9", narrative)
        self.assertNotIn("all financial documents", narrative)
        self.assertIn("365 days", finance["effects"][0]["action"])
        self.assertIn("covered by the proposal", finance["effects"][0]["action"])
        self.assertIn("outside the proposal", finance["effects"][0]["action"])
        source = sources["clauses"][0]
        self.assertEqual((source["file"], source["reference"], source["page"]), ("Finance.pdf", "REF-1", 1))
        self.assertEqual(source["comparison"], {"before": "90 days", "after": "365 days", "direction": "higher"})

    def test_rollout_check_handles_a_proposal_without_a_numeric_change(self):
        effect = generative_report._parse_impact(
            "Require written approval for vendor onboarding.",
            {"source": "C1", "department": "Procurement", "excerpt": "Procurement staff onboard vendors."},
            "Benefit: Easier approval tracking.\nRisk: Additional review.\nAction: Extend approval to all purchases.",
        )
        self.assertIn("covered by the proposal", effect["action"])
        self.assertIn("outside the proposal", effect["action"])
        self.assertNotIn("all purchases", effect["action"])

    def test_unrelated_policy_produces_no_generated_estimate(self):
        with (
            patch.object(generative_report, "encode_texts", return_value=[[1, 0], [0, 1]]),
            patch.object(generative_report, "_generate_impacts") as generate,
        ):
            _, sources = generative_report.generate_grounded_assessment("Add parental leave.", [{
                "department": "Finance", "clause_text": "Invoice records are archived for 90 days.",
            }])
        generate.assert_not_called()
        self.assertFalse(sources["clauses"])
        self.assertEqual(sources["department_impacts"][0]["status"], "no_signal")

    def test_compares_lower_threshold_and_ignores_a_different_old_value(self):
        change = "Require independent double approval starting at $2,500 instead of $5,000."
        self.assertEqual(generative_report._explicit_comparison(
            change, "Invoices of $5,000 or more require a second approver.",
        ), {"before": "$5,000", "after": "$2,500", "direction": "lower"})
        self.assertIsNone(generative_report._explicit_comparison(
            change, "Invoices of $4,000 or more require a second approver.",
        ))
