"""Headless UI tests for the three-portal login flow using Streamlit AppTest.

These exercise the REAL app.py against the real seeded database (read-only
operations only - no workflow mutations).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / "app.py"


def fresh_app() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception, f"app crashed on load: {at.exception}"
    return at


def choose_portal(at: AppTest, role: str) -> AppTest:
    at.button(key=f"role_{role}").click().run()
    assert at.session_state.get("login_role") == role
    return at


def submit_login(at: AppTest, username: str, pin: str) -> AppTest:
    inputs = at.text_input
    inputs[0].set_value(username).run()
    inputs = at.text_input
    inputs[1].set_value(pin).run()
    inputs = at.text_input
    # Re-fetch after reruns; set both then submit in one run
    at.text_input[0].set_value(username)
    at.text_input[1].set_value(pin)
    at.button(key="FormSubmitter:login_form-Sign in").click().run()
    return at


class TestLoginFlow(unittest.TestCase):
    def test_initial_screen_shows_three_portals(self):
        at = fresh_app()
        keys = {b.key for b in at.button}
        self.assertIn("role_customer", keys)
        self.assertIn("role_company", keys)
        self.assertIn("role_administration", keys)
        self.assertNotIn("role_consultant", keys)
        self.assertNotIn("user", at.session_state)

    def test_customer_login(self):
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "customer_demo", "demo123")
        self.assertEqual(at.session_state["user"]["role"], "customer")
        self.assertEqual(at.session_state["user"]["username"], "customer_demo")
        # Customer portal content rendered
        titles = " ".join(m.value for m in at.markdown) + " ".join(t.value for t in at.title) if hasattr(at, "title") else ""
        self.assertTrue(at.session_state["user"]["customer_id"])

    def test_consultant_login_rejected(self):
        # No consultant portal exists - consultant credentials entered in
        # the customer portal are refused before any session is created.
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "consultant_demo", "demo123")
        self.assertNotIn("user", at.session_state)
        errors = [e.value for e in at.error]
        self.assertTrue(any("no longer available" in e for e in errors), errors)

    def test_consultant_session_blocked(self):
        # A legacy/manipulated consultant session cannot reach any portal.
        at = fresh_app()
        at.session_state["user"] = {
            "id": 1, "username": "consultant_demo", "role": "consultant",
            "full_name": "Demo Consultant", "customer_id": None,
            "company_id": None, "is_demo": 1,
            "approval_status": "approved", "is_admin": 0,
        }
        at.run()
        self.assertFalse(at.exception)
        text = " ".join(m.value for m in at.markdown)
        self.assertIn("no longer available", text.lower())
        # and no portal navigation is rendered
        self.assertFalse([b for b in at.button if b.label == "Sign out" and b.key])

    def test_company_login(self):
        at = choose_portal(fresh_app(), "company")
        at = submit_login(at, "company_demo", "demo123")
        self.assertEqual(at.session_state["user"]["role"], "company")
        self.assertTrue(at.session_state["user"]["company_id"])

    def test_administration_signin_rejects_non_admin(self):
        at = choose_portal(fresh_app(), "administration")
        at = submit_login(at, "customer_demo", "demo123")
        self.assertNotIn("user", at.session_state)
        errors = [e.value for e in at.error]
        self.assertTrue(any("not an approved administrator" in e for e in errors), errors)

    def test_existing_account_option_opens_customer_and_company_signin(self):
        at = fresh_app()
        at.button(key="existing_account_signin").click().run()
        self.assertTrue(at.session_state.get("account_signin"))
        keys = {b.key for b in at.button}
        self.assertIn("account_customer_signin", keys)
        self.assertIn("account_company_signin", keys)
        at.button(key="account_company_signin").click().run()
        self.assertEqual(at.session_state.get("login_role"), "company")
        self.assertEqual(at.session_state.get("auth_mode"), "signin")

    def test_second_company_account(self):
        at = choose_portal(fresh_app(), "company")
        at = submit_login(at, "company_demo2", "demo123")
        self.assertEqual(at.session_state["user"]["username"], "company_demo2")
        self.assertEqual(at.session_state["user"]["role"], "company")
        self.assertTrue(at.session_state["user"]["company_id"])
        # Must be a different company record than company_demo
        import auth
        other = auth.authenticate("company_demo", "demo123")
        self.assertNotEqual(
            at.session_state["user"]["company_id"], other["company_id"]
        )

    def test_wrong_pin_rejected(self):
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "customer_demo", "wrongpin")
        self.assertNotIn("user", at.session_state)
        errors = [e.value for e in at.error]
        self.assertTrue(any("Invalid demo credentials" in e for e in errors), errors)

    def test_unknown_user_rejected(self):
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "nobody", "demo123")
        self.assertNotIn("user", at.session_state)

    def test_cross_role_rejected(self):
        # Company credentials entered in the customer portal must fail
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "company_demo", "demo123")
        self.assertNotIn("user", at.session_state)
        errors = [e.value for e in at.error]
        self.assertTrue(any("company" in e for e in errors), errors)

    def test_logout_returns_to_login(self):
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "customer_demo", "demo123")
        self.assertIn("user", at.session_state)
        # Find and click Sign out in the sidebar
        signout = [b for b in at.button if b.label == "Sign out"]
        self.assertTrue(signout, "Sign out button missing")
        signout[0].click().run()
        self.assertNotIn("user", at.session_state)
        keys = {b.key for b in at.button}
        self.assertIn("role_customer", keys)

    def test_switch_accounts_after_logout(self):
        at = choose_portal(fresh_app(), "customer")
        at = submit_login(at, "customer_demo", "demo123")
        [b for b in at.button if b.label == "Sign out"][0].click().run()
        at = choose_portal(at, "company")
        at = submit_login(at, "company_demo", "demo123")
        self.assertEqual(at.session_state["user"]["role"], "company")

    def test_auth_persists_across_reruns(self):
        at = choose_portal(fresh_app(), "company")
        at = submit_login(at, "company_demo", "demo123")
        at.run()  # plain rerun, no interaction
        self.assertEqual(at.session_state["user"]["role"], "company")
        self.assertFalse(at.exception)


if __name__ == "__main__":
    unittest.main()
