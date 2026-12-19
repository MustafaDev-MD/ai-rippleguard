from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from ui import session_auth


class SessionExpiryTests(TestCase):
    def setUp(self):
        self.state = {}
        self.params = {"session": "old-format", "workspace": "12", "tab": "impact", "theme": "Dark"}
        self.clock = self.enterContext(patch.object(session_auth, "monotonic", return_value=100))
        self.enterContext(patch.object(session_auth.st, "session_state", self.state))
        self.enterContext(patch.object(session_auth.st, "query_params", self.params))
        session_auth.sign_in(SimpleNamespace(id=7, full_name="Demo", email="demo@example.invalid"))

    def test_background_check_does_not_extend_idle_deadline(self):
        self.clock.return_value = 100 + session_auth.IDLE_TIMEOUT_SECONDS - 1
        self.assertEqual(session_auth.current_user()["id"], 7)
        self.clock.return_value += 1
        self.assertIsNone(session_auth.current_user(activity=True))
        self.assertNotIn("user", self.state)
        self.assertIn("expired", self.state["notice"])
        self.assertEqual(self.params, {"theme": "Dark"})

    def test_absolute_deadline_applies_to_an_active_session(self):
        deadline = 100 + session_auth.MAX_SESSION_SECONDS
        self.state["session_active_at"] = deadline - 2
        self.clock.return_value = deadline - 1
        self.assertEqual(session_auth.current_user(activity=True)["id"], 7)
        self.assertEqual(self.state["session_active_at"], deadline - 1)
        self.clock.return_value = deadline
        self.assertIsNone(session_auth.current_user(activity=True))
