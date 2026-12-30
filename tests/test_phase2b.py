"""Phase 2b tests: marketplace permissions & company opportunities.

New rules under test:
- Active companies (approved + active_partner/demo_partner) see ALL projects
  with status open_for_proposals / proposals_received - no assignment needed.
- Pending or inactive companies see no opportunities.
- Customers see ALL proposals on their own projects (no sharing gate).
- Customers never see other customers' projects/proposals.
- Companies manage only their own proposals.
- Consultant legacy access is preserved.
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


class Phase2BTestCase(unittest.TestCase):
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

    def _new_project(self, customer_id=None, **over):
        kwargs = dict(
            full_name="P2B Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="test requirements", customer_id=customer_id,
        )
        kwargs.update(over)
        return customer_tools.create_project_brief(**kwargs)["project_id"]

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()

    def _set_partnership(self, company_id, status):
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE construction_companies SET partnership_status=? WHERE id=?",
                (status, company_id),
            )
            conn.commit()
        finally:
            conn.close()

    def _insert_proposal(self, pid, company_id, price=50000.0, visible=0):
        conn = database.get_connection()
        try:
            cur = conn.execute(
                """INSERT INTO company_proposals
                   (project_id, company_id, proposed_price, estimated_months,
                    included_scope, exclusions, visible_to_customer, status)
                   VALUES (?, ?, ?, 9, 'scope', 'excl', ?, 'submitted')""",
                (pid, company_id, price, visible),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def _company_actor(self, company_id, approval="approved"):
        return {"role": "company", "company_id": company_id,
                "username": "co", "approval_status": approval}


class TestCompanyOpportunities(Phase2BTestCase):
    def test_active_company_sees_all_open_projects(self):
        p1 = self._new_project(customer_id=self.customer["customer_id"])
        p2 = self._new_project(customer_id=self.customer["customer_id"])
        p3 = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(p1, "open_for_proposals")
        self._set_status(p2, "proposals_received")
        self._set_status(p3, "draft")  # not open -> invisible
        seen = {p["id"] for p in auth.list_projects_for_actor(self.company1)}
        self.assertIn(p1, seen)
        self.assertIn(p2, seen)
        self.assertNotIn(p3, seen)
        # direct access works too
        auth.require_project_access(self.company1, p1)
        with self.assertRaises(auth.PermissionError_):
            auth.require_project_access(self.company1, p3)

    def test_pending_company_sees_nothing(self):
        user = auth.register_company(
            company_name="Pending Co", contact_name="Pending Person", email="p@co.so",
            phone="+252-63-0000000", location="Hargeisa", description="d",
            business_details="b", username="pending_co", password="secret123",
        )
        self.assertEqual(user["approval_status"], "pending")
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "open_for_proposals")
        self.assertEqual(auth.list_projects_for_actor(user), [])
        with self.assertRaises(auth.PermissionError_):
            auth.require_project_access(user, pid)

    def test_inactive_company_sees_nothing(self):
        # Approved login but partnership not active
        conn = database.get_connection()
        try:
            cid = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 0 LIMIT 1"
            ).fetchone()["id"]
        finally:
            conn.close()
        actor = self._company_actor(cid)
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "open_for_proposals")
        self.assertEqual(auth.list_projects_for_actor(actor), [])
        with self.assertRaises(auth.PermissionError_):
            auth.require_project_access(actor, pid)
        # declined partnership also inactive
        self._set_partnership(cid, "declined")
        self.assertEqual(auth.list_projects_for_actor(actor), [])
        # active_partner becomes eligible
        self._set_partnership(cid, "active_partner")
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(actor)})

    def test_closed_and_selected_projects_hidden(self):
        for status in ("closed", "customer_selected", "introduced",
                       "approved", "company_assigned", "proposals_shared",
                       "submitted", "under_review", "rejected"):
            pid = self._new_project(customer_id=self.customer["customer_id"])
            self._set_status(pid, status)
            self.assertNotIn(
                pid, {p["id"] for p in auth.list_projects_for_actor(self.company1)},
                f"status {status} should not be visible",
            )
            with self.assertRaises(auth.PermissionError_, msg=status):
                auth.require_project_access(self.company1, pid)

    def test_no_assignment_required(self):
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "open_for_proposals")
        # No project_assignments row exists at all
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM project_assignments WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 0)
        auth.require_project_access(self.company1, pid)


class TestProposalVisibility(Phase2BTestCase):
    def test_customer_sees_all_proposals_on_own_project(self):
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "open_for_proposals")
        cid2 = self.company1["company_id"]
        conn = database.get_connection()
        try:
            cid3 = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 1 AND id != ? LIMIT 1",
                (cid2,),
            ).fetchone()["id"]
        finally:
            conn.close()
        # one shared, one NOT shared - customer must see both
        self._insert_proposal(pid, cid2, visible=1)
        self._insert_proposal(pid, cid3, visible=0)
        visible = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual({p["company_id"] for p in visible}, {cid2, cid3})

    def test_customer_cannot_see_other_customers_proposals(self):
        # Project belonging to a different customer
        other = customer_tools.create_project_brief(
            full_name="Other", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        pid = other["project_id"]
        self._insert_proposal(pid, self.company1["company_id"], visible=1)
        self.assertEqual(auth.list_visible_proposals(self.customer, pid), [])
        with self.assertRaises(auth.PermissionError_):
            auth.require_proposal_access(
                self.customer,
                auth.list_visible_proposals(
                    {"role": "consultant", "username": "c"}, pid)[0]["id"],
            )

    def test_company_manages_only_own_proposals(self):
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "open_for_proposals")
        cid2 = self.company1["company_id"]
        conn = database.get_connection()
        try:
            cid3 = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 1 AND id != ? LIMIT 1",
                (cid2,),
            ).fetchone()["id"]
        finally:
            conn.close()
        own_prop = self._insert_proposal(pid, cid2)
        other_prop = self._insert_proposal(pid, cid3)
        actor2 = self._company_actor(cid2)
        actor3 = self._company_actor(cid3)
        # each company sees only its own proposal
        self.assertEqual(
            {p["id"] for p in auth.list_visible_proposals(actor2, pid)}, {own_prop})
        self.assertEqual(
            {p["id"] for p in auth.list_visible_proposals(actor3, pid)}, {other_prop})
        # cannot access the other's proposal directly
        with self.assertRaises(auth.PermissionError_):
            auth.require_proposal_access(actor2, other_prop)
        auth.require_proposal_access(actor2, own_prop)

    def test_company_keeps_readonly_outcome_access_after_close(self):
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "open_for_proposals")
        prop = self._insert_proposal(pid, self.company1["company_id"])
        actor = self._company_actor(self.company1["company_id"])
        auth.require_proposal_access(actor, prop)
        self._set_status(pid, "closed")
        # Read-only outcome access is retained so the company can see the
        # customer's decision; the opportunities feed still excludes it.
        auth.require_proposal_access(actor, prop)
        self.assertNotIn(pid, {p["id"] for p in auth.list_projects_for_actor(actor)})
        # ...but no new proposals can be submitted on a closed project.
        res = workflow.company_submit_proposal(
            pid, actor, 1.0, 1, "x", "y")
        self.assertIn("error", res)
        # customer retains access to their own project's proposals
        auth.require_proposal_access(self.customer, prop)


class TestLegacyCompatibility(Phase2BTestCase):
    def test_consultant_still_sees_everything(self):
        pid = self._new_project(customer_id=self.customer["customer_id"])
        self._set_status(pid, "closed")
        prop = self._insert_proposal(pid, self.company1["company_id"])
        auth.require_project_access(self.consultant, pid)
        auth.require_proposal_access(self.consultant, prop)
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.consultant)})
        self.assertEqual(len(auth.list_visible_proposals(self.consultant, pid)), 1)

    def test_consultant_records_and_assignments_intact(self):
        pid = self._new_project(customer_id=self.customer["customer_id"])
        workflow.customer_submit_project(pid, self.customer)
        self._set_status(pid, "submitted")  # legacy review status
        res = workflow.consultant_approve_brief(pid, self.consultant, "ok")
        self.assertEqual(res["status"], "approved")
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM consultant_reviews WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 1)

    def test_pending_approval_still_blocked(self):
        user = auth.register_consultant(
            full_name="Pending Cons", email="pc@x.so", phone="+252-63-1111111",
            professional_background="bg", consultancy_experience="exp",
            username="pending_cons", password="secret123",
        )
        self.assertEqual(user["approval_status"], "pending")
        with self.assertRaises(auth.PermissionError_):
            auth.require_role(user, "consultant")


if __name__ == "__main__":
    unittest.main()
