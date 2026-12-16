from datetime import date
from unittest import TestCase

from engines.learned_impact import split_by_event
from engines.outcome_data import Outcome, read_outcome_csv


class ImpactLearningTests(TestCase):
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
