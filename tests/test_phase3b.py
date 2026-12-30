"""Phase 3B tests: automatic company activation + admin management.

- Admin approval atomically sets approval_status='approved' AND
  partnership_status='active_partner'.
- Approved-but-inactive companies can be explicitly activated by admin.
- Activation is admin-only, validated, idempotent, and preserves demo
  partners.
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
    company_name="P3B Co", contact_name="P3B Tester",
    email="p3b@co.so", phone="+252-63-2222222", location="Hargeisa",
    description="d", business_details="b", password="secret123",
)


class Phase3BTestCase(unittest.TestCase):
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
        # admin = the demo customer account promoted manually (owner action)
        conn = database.get_connection()
        try:
            conn.execute("UPDATE users SET is_admin=1 WHERE id=?", (self.customer["id"],))
            conn.commit()
        finally:
            conn.close()
        self.admin = auth.get_user(self.customer["id"])
        assert auth.is_admin(self.admin)

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()

    # -- helpers -------------------------------------------------------------

    def _register_company(self, **over):
        kw = dict(COMPANY_KW)
        kw.update(over)
        if "company_name" not in over:
            kw["company_name"] = f"P3B Co {kw.get('username', 'x')}"
        if "email" not in over:
            kw["email"] = f"{kw.get('username', 'x')}@co.so"
        return auth.register_company(**kw)

    def _partnership(self, user_id):
        conn = database.get_connection()
        try:
            row = conn.execute(
                """SELECT co.partnership_status FROM users u
                   JOIN construction_companies co ON co.id = u.company_id
                   WHERE u.id = ?""",
                (int(user_id),),
            ).fetchone()
            return row["partnership_status"] if row else None
        finally:
            conn.close()

    def _approval(self, user_id):
        return auth.get_user(user_id)["approval_status"]

    def _new_open_project(self):
        pid = customer_tools.create_project_brief(
            full_name="P3B Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="test", customer_id=self.customer["customer_id"],
        )["project_id"]
        res = workflow.customer_submit_project(pid, self.customer)
        assert res["status"] == "open_for_proposals"
        return pid

    def _approved_inactive(self, username):
        """Create a company approved under the OLD workflow (no activation)."""
        user = self._register_company(username=username)
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE users SET approval_status='approved' WHERE id=?", (user["id"],))
            conn.commit()
        finally:
            conn.close()
        return auth.get_user(user["id"])

    def _company_actor(self, user):
        return {"role": "company", "company_id": user["company_id"],
                "username": user["username"], "approval_status": "approved"}


class TestAutomaticActivation(Phase3BTestCase):
    def test_approval_sets_both_statuses(self):
        pending = self._register_company(username="p3b_co1")
        res = auth.approve_company_registration(pending["id"], self.admin)
        self.assertNotIn("error", res)
        self.assertEqual(self._approval(pending["id"]), "approved")
        self.assertEqual(self._partnership(pending["id"]), "active_partner")
        self.assertEqual(res["partnership_status"], "active_partner")

    def test_newly_approved_company_sees_opportunities(self):
        pending = self._register_company(username="p3b_co2")
        auth.approve_company_registration(pending["id"], self.admin)
        pid = self._new_open_project()
        actor = self._company_actor(auth.get_user(pending["id"]))
        seen = {p["id"] for p in auth.list_projects_for_actor(actor)}
        self.assertIn(pid, seen)

    def test_newly_approved_company_can_submit_proposal(self):
        pending = self._register_company(username="p3b_co3")
        auth.approve_company_registration(pending["id"], self.admin)
        pid = self._new_open_project()
        actor = self._company_actor(auth.get_user(pending["id"]))
        res = workflow.company_submit_proposal(
            pid, actor, 55000.0, 10, "full build", "landscaping")
        self.assertNotIn("error", res)
        visible = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual(len(visible), 1)

    def test_full_workflow_with_real_authentication(self):
        """End-to-end: register -> admin approve/activate -> real login ->
        opportunity feed -> proposal -> customer visibility. Uses the actor
        returned by auth.authenticate() - no synthetic actor."""
        # 1. Register a pending company with real credentials
        pending = self._register_company(username="p3b_e2e")
        self.assertEqual(pending["approval_status"], "pending")
        # 2. Admin approves and activates
        res = auth.approve_company_registration(pending["id"], self.admin)
        self.assertNotIn("error", res)
        # 3. Real sign-in with username + password
        actor = auth.authenticate("p3b_e2e", "secret123")
        self.assertIsNotNone(actor)
        # 4. Assert identity, role and active partnership
        self.assertEqual(actor["role"], "company")
        self.assertEqual(actor["id"], pending["id"])
        self.assertEqual(actor["approval_status"], "approved")
        self.assertEqual(self._partnership(actor["id"]), "active_partner")
        # 5. Real opportunity feed via the authenticated actor
        pid = self._new_open_project()
        seen = {p["id"] for p in auth.list_projects_for_actor(actor)}
        self.assertIn(pid, seen)
        # 6. Real proposal submission via the authenticated actor
        sub = workflow.company_submit_proposal(
            pid, actor, 52000.0, 8, "full build", "none")
        self.assertNotIn("error", sub)
        # 7. Customer retrieves the proposal
        visible = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["company_id"], actor["company_id"])

    def test_rejected_company_not_activated(self):
        pending = self._register_company(username="p3b_co4")
        auth.reject_company_registration(pending["id"], self.admin)
        self.assertEqual(self._approval(pending["id"]), "rejected")
        self.assertEqual(self._partnership(pending["id"]), "pending_approval")


class TestExplicitActivation(Phase3BTestCase):
    def test_admin_can_activate_approved_inactive_company(self):
        user = self._approved_inactive("p3b_co5")
        self.assertEqual(self._partnership(user["id"]), "pending_approval")
        res = auth.activate_company_registration(user["id"], self.admin)
        self.assertNotIn("error", res)
        self.assertEqual(self._partnership(user["id"]), "active_partner")
        # and it can now see opportunities
        pid = self._new_open_project()
        actor = self._company_actor(user)
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(actor)})

    def test_pending_company_cannot_be_activated(self):
        pending = self._register_company(username="p3b_co6")
        res = auth.activate_company_registration(pending["id"], self.admin)
        self.assertIn("error", res)
        self.assertEqual(self._partnership(pending["id"]), "pending_approval")

    def test_rejected_company_cannot_be_activated(self):
        pending = self._register_company(username="p3b_co7")
        auth.reject_company_registration(pending["id"], self.admin)
        res = auth.activate_company_registration(pending["id"], self.admin)
        self.assertIn("error", res)
        self.assertEqual(self._partnership(pending["id"]), "pending_approval")

    def test_repeated_activation_is_safe(self):
        user = self._approved_inactive("p3b_co8")
        r1 = auth.activate_company_registration(user["id"], self.admin)
        r2 = auth.activate_company_registration(user["id"], self.admin)
        self.assertNotIn("error", r1)
        self.assertNotIn("error", r2)
        self.assertIn("already", r2["message"].lower())
        self.assertEqual(self._partnership(user["id"]), "active_partner")

    def test_non_admin_cannot_activate(self):
        user = self._approved_inactive("p3b_co9")
        for actor in (self.company1, self.consultant,
                      {"role": "customer", "customer_id": self.customer["customer_id"]}):
            with self.assertRaises(auth.PermissionError_):
                auth.activate_company_registration(user["id"], actor)
        self.assertEqual(self._partnership(user["id"]), "pending_approval")

    def test_non_admin_cannot_list_admin_companies(self):
        with self.assertRaises(auth.PermissionError_):
            auth.list_admin_companies(self.company1)
        with self.assertRaises(auth.PermissionError_):
            auth.list_admin_companies(self.consultant)

    def test_demo_partner_status_preserved(self):
        # demo companies keep demo_partner - activation never downgrades them
        res = auth.activate_company_registration(self.company1["id"], self.admin)
        self.assertNotIn("error", res)
        self.assertIn("already", res["message"].lower())
        self.assertEqual(self._partnership(self.company1["id"]), "demo_partner")

    def test_activation_rejects_non_company_user(self):
        res = auth.activate_company_registration(self.customer["id"], self.admin)
        self.assertIn("error", res)


class TestAdminCompanyListing(Phase3BTestCase):
    def test_list_admin_companies_groups_correctly(self):
        pending = self._register_company(username="p3b_co10")
        inactive = self._approved_inactive("p3b_co11")
        rejected = self._register_company(username="p3b_co12")
        auth.reject_company_registration(rejected["id"], self.admin)
        rows = auth.list_admin_companies(self.admin)
        by_user = {r["user_id"]: r for r in rows}
        self.assertEqual(by_user[pending["id"]]["approval_status"], "pending")
        self.assertEqual(by_user[inactive["id"]]["partnership_status"], "pending_approval")
        self.assertEqual(by_user[rejected["id"]]["approval_status"], "rejected")
        # demo company present as active
        demo = [r for r in rows if r["username"] == "company_demo"]
        self.assertTrue(demo)
        self.assertEqual(demo[0]["partnership_status"], "demo_partner")


if __name__ == "__main__":
    unittest.main()
