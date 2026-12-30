"""Phase 2g tests: consultant access disabled, historical data preserved.

UI-level login/portal blocking is covered by test_login_flow.py (AppTest).
These tests cover the backend guarantees: admin isolation, historical
record preservation, and marketplace functionality still working.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth
import comparison
import database
import workflow
from tools import customer_tools

PATCHED = (auth, workflow, customer_tools, comparison)


def _ok_client():
    report = "\n".join([
        "# Executive Summary", "x", "## Original Customer Requirements", "x",
        "## Side-by-Side Proposal Comparison", "x", "## Budget Analysis", "x",
        "## Land Suitability Analysis", "x", "## Construction Scope Comparison", "x",
        "## Timeline Comparison", "x", "## Strengths of Each Proposal", "x",
        "## Weaknesses and Limitations", "x", "## Missing Information and Risks", "x",
        "## Questions the Customer Should Ask", "x", "## Final Neutral Summary", "x",
    ])
    return SimpleNamespace(
        messages=SimpleNamespace(
            create=lambda **kw: SimpleNamespace(
                content=[SimpleNamespace(type="text", text=report)])))


class Phase2GTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        self._orig = {m: m.get_connection for m in PATCHED}
        for m in PATCHED:
            m.get_connection = database.get_connection

        self.consultant = auth.authenticate("consultant_demo", "demo123")
        self.customer = auth.authenticate("customer_demo", "demo123")
        self.company1 = auth.authenticate("company_demo", "demo123")
        assert self.consultant and self.customer and self.company1

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()

    def _new_project(self):
        return customer_tools.create_project_brief(
            full_name="P2G Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="test", customer_id=self.customer["customer_id"],
        )["project_id"]


class TestConsultantBlocked(Phase2GTestCase):
    def test_consultant_account_still_exists_but_is_not_admin(self):
        # Account and credentials are preserved (not deleted)
        user = auth.authenticate("consultant_demo", "demo123")
        self.assertIsNotNone(user)
        self.assertEqual(user["role"], "consultant")
        # ...but it carries no admin permission
        self.assertFalse(auth.is_admin(user))
        with self.assertRaises(auth.PermissionError_):
            auth.require_admin(user)
        with self.assertRaises(auth.PermissionError_):
            auth.list_pending_company_registrations(user)

    def test_consultant_cannot_perform_admin_actions(self):
        with self.assertRaises(auth.PermissionError_):
            auth.approve_company_registration(1, self.consultant)
        with self.assertRaises(auth.PermissionError_):
            auth.reject_company_registration(1, self.consultant)

    def test_register_consultant_function_preserved_but_unused_by_app(self):
        # The function still exists for historical compatibility; app.py no
        # longer imports or calls it (verified via test_login_flow UI tests).
        self.assertTrue(callable(auth.register_consultant))


class TestHistoricalDataPreserved(Phase2GTestCase):
    def test_consultant_tables_and_seed_records_intact(self):
        conn = database.get_connection()
        try:
            for table in ("consultant_reviews", "consultant_actions",
                          "project_assignments", "project_status_history"):
                conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
            # consultant user account preserved
            row = conn.execute(
                "SELECT role FROM users WHERE username='consultant_demo'"
            ).fetchone()
            self.assertEqual(row["role"], "consultant")
        finally:
            conn.close()

    def test_legacy_consultant_workflow_functions_still_work(self):
        # Historical functions remain callable for preserved records.
        pid = self._new_project()
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status='submitted' WHERE id=?", (pid,))
            conn.commit()
        finally:
            conn.close()
        res = workflow.consultant_approve_brief(pid, self.consultant, "legacy ok")
        self.assertEqual(res["status"], "approved")
        # review record readable
        reviews = workflow.get_project_reviews(pid, self.customer)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["decision"], "approved")


class TestMarketplaceStillWorks(Phase2GTestCase):
    def test_customer_company_admin_flows_intact(self):
        # customer submits -> open to companies
        pid = self._new_project()
        res = workflow.customer_submit_project(pid, self.customer)
        self.assertEqual(res["status"], "open_for_proposals")
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company1)})
        # company submits proposal -> customer sees it
        sub = workflow.company_submit_proposal(
            pid, self.company1, 48000.0, 9, "full build", "landscaping")
        self.assertNotIn("error", sub)
        visible = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual(len(visible), 1)
        # AI comparison still generates
        comp = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertNotIn("error", comp)
        self.assertEqual(comp["proposal_count"], 1)

    def test_admin_approval_still_works(self):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE users SET is_admin=1 WHERE id=?", (self.customer["id"],))
            conn.commit()
        finally:
            conn.close()
        fresh = auth.get_user(self.customer["id"])
        self.assertTrue(auth.is_admin(fresh))
        rows = auth.list_pending_company_registrations(fresh)
        self.assertIsInstance(rows, list)


if __name__ == "__main__":
    unittest.main()
