"""Phase 2f tests: admin company-registration approval + project opening.

- Admin is users.is_admin (internal permission, not a role).
- Customer submission opens projects to companies (open_for_proposals).
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth
import database
import workflow
from tools import customer_tools

PATCHED = (auth, workflow, customer_tools)

COMPANY_KW = dict(
    company_name="Admin Test Co", contact_name="Admin Tester",
    email="admin-test@co.so", phone="+252-63-1111111", location="Hargeisa",
    description="d", business_details="b", password="secret123",
)


class Phase2FTestCase(unittest.TestCase):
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

    # -- helpers -------------------------------------------------------------

    def _register_company(self, **over):
        kw = dict(COMPANY_KW)
        kw.update(over)
        return auth.register_company(**kw)

    def _make_admin(self, user):
        """Simulate the owner's manual DB designation of an administrator."""
        conn = database.get_connection()
        try:
            conn.execute("UPDATE users SET is_admin=1 WHERE id=?", (user["id"],))
            conn.commit()
        finally:
            conn.close()
        return auth.get_user(user["id"])

    def _new_project(self):
        return customer_tools.create_project_brief(
            full_name="P2F Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="test", customer_id=self.customer["customer_id"],
        )["project_id"]

    def _status(self, pid):
        return customer_tools.get_project_brief(pid)["status"]


class TestAdminApproval(Phase2FTestCase):
    def test_admin_can_list_pending_companies(self):
        pending = self._register_company(username="pend_co1")
        admin = self._make_admin(self.customer)
        rows = auth.list_pending_company_registrations(admin)
        ids = {r["id"] for r in rows}
        self.assertIn(pending["id"], ids)
        self.assertTrue(all(r["role"] == "company" for r in rows))

    def test_admin_can_approve_pending_company(self):
        pending = self._register_company(username="pend_co2")
        admin = self._make_admin(self.customer)
        res = auth.approve_company_registration(pending["id"], admin)
        self.assertNotIn("error", res)
        self.assertEqual(res["approval_status"], "approved")
        user = auth.get_user(pending["id"])
        self.assertEqual(user["approval_status"], "approved")
        # Phase 3B: approval atomically activates the partnership
        conn = database.get_connection()
        try:
            ps = conn.execute(
                "SELECT partnership_status FROM construction_companies WHERE id=?",
                (user["company_id"],),
            ).fetchone()["partnership_status"]
        finally:
            conn.close()
        self.assertEqual(ps, "active_partner")
        # no longer pending -> disappears from the list
        ids = {r["id"] for r in auth.list_pending_company_registrations(admin)}
        self.assertNotIn(pending["id"], ids)

    def test_admin_can_reject_pending_company(self):
        pending = self._register_company(username="pend_co3")
        admin = self._make_admin(self.customer)
        res = auth.reject_company_registration(pending["id"], admin)
        self.assertNotIn("error", res)
        self.assertEqual(res["approval_status"], "rejected")
        user = auth.get_user(pending["id"])
        self.assertEqual(user["approval_status"], "rejected")
        # record preserved
        self.assertIsNotNone(user)
        # rejected account is blocked by the standard guards
        with self.assertRaises(auth.PermissionError_):
            auth.require_role(user, "company")

    def test_non_admin_cannot_list_approve_or_reject(self):
        pending = self._register_company(username="pend_co4")
        for actor in (self.customer, self.company1, self.consultant):
            self.assertFalse(auth.is_admin(actor))
            with self.assertRaises(auth.PermissionError_):
                auth.list_pending_company_registrations(actor)
            with self.assertRaises(auth.PermissionError_):
                auth.approve_company_registration(pending["id"], actor)
            with self.assertRaises(auth.PermissionError_):
                auth.reject_company_registration(pending["id"], actor)
        # nothing changed
        self.assertEqual(auth.get_user(pending["id"])["approval_status"], "pending")

    def test_admin_status_comes_from_user_record(self):
        # is_admin is read from the authenticated user row, not the role
        self.assertFalse(auth.is_admin(self.customer))
        self.assertFalse(auth.is_admin(self.company1))
        self.assertFalse(auth.is_admin(self.consultant))
        admin = self._make_admin(self.customer)
        self.assertTrue(auth.is_admin(admin))
        # a bare actor dict without the flag is not admin
        self.assertFalse(auth.is_admin({"role": "customer", "customer_id": 1}))
        self.assertFalse(auth.is_admin(None))

    def test_no_automatic_admin_promotion(self):
        # registration never sets is_admin
        user = self._register_company(username="pend_co5")
        self.assertEqual(user.get("is_admin", 0), 0)
        fresh = auth.get_user(user["id"])
        self.assertEqual(fresh["is_admin"], 0)
        # demo accounts are not admins either
        for u in (self.customer, self.company1, self.consultant):
            self.assertEqual(u.get("is_admin", 0), 0)

    def test_admin_functions_reject_non_company_users(self):
        admin = self._make_admin(self.customer)
        # approving a customer user id must fail cleanly
        res = auth.approve_company_registration(self.customer["id"], admin)
        self.assertIn("error", res)
        res = auth.reject_company_registration(self.customer["id"], admin)
        self.assertIn("error", res)
        # approving an already-approved company fails
        res = auth.approve_company_registration(self.company1["id"], admin)
        self.assertIn("error", res)


class TestProjectOpening(Phase2FTestCase):
    def test_submission_opens_project_to_companies(self):
        pid = self._new_project()
        self.assertEqual(self._status(pid), "draft")
        res = workflow.customer_submit_project(pid, self.customer)
        self.assertEqual(res["status"], "open_for_proposals")
        self.assertEqual(self._status(pid), "open_for_proposals")
        # active company sees it immediately in the opportunity feed
        seen = {p["id"] for p in auth.list_projects_for_actor(self.company1)}
        self.assertIn(pid, seen)
        auth.require_project_access(self.company1, pid)
        # customer sees their own submitted project
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.customer)})

    def test_incomplete_brief_cannot_open(self):
        pid = self._new_project()
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET location='' WHERE id=?", (pid,))
            conn.commit()
        finally:
            conn.close()
        res = workflow.customer_submit_project(pid, self.customer)
        self.assertIn("error", res)
        self.assertEqual(self._status(pid), "draft")
        # and it stays invisible to companies
        self.assertNotIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company1)})

    def test_draft_remains_draft_until_submitted(self):
        pid = self._new_project()
        self.assertEqual(self._status(pid), "draft")
        self.assertNotIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company1)})

    def test_cannot_resubmit_open_project(self):
        pid = self._new_project()
        workflow.customer_submit_project(pid, self.customer)
        res = workflow.customer_submit_project(pid, self.customer)
        self.assertIn("error", res)
        self.assertEqual(self._status(pid), "open_for_proposals")

    def test_legacy_statuses_untouched(self):
        # historical projects keep their statuses; nothing is migrated
        pid = self._new_project()
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status='submitted' WHERE id=?", (pid,))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(self._status(pid), "submitted")
        # legacy consultant flow still works on it
        self.assertNotIn("error", workflow.consultant_approve_brief(pid, self.consultant, "ok"))
        self.assertEqual(self._status(pid), "approved")


if __name__ == "__main__":
    unittest.main()
