"""Phase 2c tests: direct proposal submission & customer selection.

Marketplace rules under test:
- Companies submit proposals on open projects with NO assignment and NO
  consultant sharing; proposals are customer-visible immediately.
- Customers see complete proposals and select a company directly.
- Selection requires an existing proposal; closed/selected projects reject
  new proposals; isolation between customers and competing companies holds.
- Legacy consultant functions/tables remain intact.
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


class Phase2CTestCase(unittest.TestCase):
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
        self.company2 = auth.authenticate("company_demo2", "demo123")
        assert self.consultant and self.customer and self.company1 and self.company2

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()

    # -- helpers -------------------------------------------------------------

    def _new_project(self, status="open_for_proposals", customer_id=None):
        if customer_id is None:
            customer_id = self.customer["customer_id"]
        res = customer_tools.create_project_brief(
            full_name="P2C Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="test requirements", customer_id=customer_id,
        )
        pid = res["project_id"]
        if status != "draft":
            conn = database.get_connection()
            try:
                conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
                conn.commit()
            finally:
                conn.close()
        return pid

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()

    def _proposal_count(self, pid):
        conn = database.get_connection()
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM company_proposals WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()

    def _submit(self, actor, pid, price=50000.0, months=9, scope="full build", excl="landscaping"):
        return workflow.company_submit_proposal(
            pid, actor, price, months, scope, excl, "notes")


class TestDirectSubmission(Phase2CTestCase):
    def test_submit_without_assignment_visible_immediately(self):
        pid = self._new_project()
        # No project_assignments row exists
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM project_assignments WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 0)
        res = self._submit(self.company1, pid)
        self.assertNotIn("error", res)
        # visible_to_customer = 1 and customer sees it immediately
        prop = auth.get_proposal(res["proposal_id"])
        self.assertEqual(prop["visible_to_customer"], 1)
        visible = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["id"], res["proposal_id"])
        # open_for_proposals advanced to proposals_received
        self.assertEqual(
            customer_tools.get_project_brief(pid)["status"], "proposals_received")

    def test_multiple_companies_submit_to_one_project(self):
        pid = self._new_project()
        r1 = self._submit(self.company1, pid, 50000, 9, "scope A", "excl A")
        r2 = self._submit(self.company2, pid, 62000, 12, "scope B", "excl B")
        self.assertNotIn("error", r1)
        self.assertNotIn("error", r2)
        self.assertEqual(self._proposal_count(pid), 2)
        visible = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual({p["company_id"] for p in visible},
                         {self.company1["company_id"], self.company2["company_id"]})

    def test_customer_views_complete_proposal(self):
        pid = self._new_project()
        res = self._submit(self.company1, pid, 55555.0, 10, "turnkey build", "pool")
        prop = auth.get_proposal(res["proposal_id"])
        self.assertEqual(prop["proposed_price"], 55555.0)
        self.assertEqual(prop["estimated_months"], 10)
        self.assertEqual(prop["included_scope"], "turnkey build")
        self.assertEqual(prop["exclusions"], "pool")
        self.assertEqual(prop["proposal_notes"], "notes")
        conn = database.get_connection()
        try:
            expected_name = conn.execute(
                "SELECT company_name FROM construction_companies WHERE id=?",
                (self.company1["company_id"],),
            ).fetchone()["company_name"]
        finally:
            conn.close()
        self.assertEqual(prop["company_name"], expected_name)

    def test_resubmission_updates_single_row_and_stays_visible(self):
        pid = self._new_project()
        r1 = self._submit(self.company1, pid, 50000, 9, "scope A", "excl")
        r2 = self._submit(self.company1, pid, 48000, 8, "scope B", "excl")
        self.assertEqual(r1["proposal_id"], r2["proposal_id"])
        self.assertEqual(self._proposal_count(pid), 1)
        prop = auth.get_proposal(r2["proposal_id"])
        self.assertEqual(prop["proposed_price"], 48000.0)
        self.assertEqual(prop["visible_to_customer"], 1)

    def test_validation_rejects_bad_input(self):
        pid = self._new_project()
        for kwargs in (
            dict(price=0, months=9, scope="s", excl="e"),
            dict(price=50000, months=0, scope="s", excl="e"),
            dict(price=50000, months=9, scope="  ", excl="e"),
        ):
            res = self._submit(self.company1, pid, **kwargs)
            self.assertIn("error", res)
        self.assertEqual(self._proposal_count(pid), 0)

    def test_closed_and_selected_projects_reject_proposals(self):
        # Companies cannot even view these projects (no proposal yet), so
        # access is denied before the status gate.
        for status in ("closed", "customer_selected", "introduced", "rejected", "draft"):
            pid = self._new_project(status=status)
            with self.assertRaises(auth.PermissionError_, msg=status):
                self._submit(self.company1, pid)
        # A company WITH a proposal keeps read-only outcome access but the
        # status gate still rejects new submissions.
        pid = self._new_project(status="open_for_proposals")
        self._submit(self.company1, pid)
        self._set_status(pid, "customer_selected")
        res = self._submit(self.company1, pid, 1.0, 1, "late", "x")
        self.assertIn("error", res)


class TestCustomerSelection(Phase2CTestCase):
    def test_customer_selects_company_with_proposal(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        self._submit(self.company2, pid, 60000, 10, "scope B", "excl B")
        res = workflow.customer_set_preference(
            pid, self.customer, self.company2["company_id"], "better value")
        self.assertEqual(res["status"], "customer_selected")
        self.assertEqual(
            customer_tools.get_project_brief(pid)["status"], "customer_selected")
        # original proposals preserved
        self.assertEqual(self._proposal_count(pid), 2)
        # selection recorded
        prefs = workflow.get_preferences(pid, self.customer)
        self.assertEqual(prefs[-1]["company_id"], self.company2["company_id"])
        # one-shot: second selection rejected
        res = workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])
        self.assertIn("error", res)

    def test_customer_cannot_select_company_without_proposal(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        # company2 has NOT proposed on this project
        res = workflow.customer_set_preference(pid, self.customer, self.company2["company_id"])
        self.assertIn("error", res)
        self.assertEqual(
            customer_tools.get_project_brief(pid)["status"], "proposals_received")

    def test_selection_blocked_after_closure(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        self._set_status(pid, "closed")
        res = workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])
        self.assertIn("error", res)

    def test_other_customer_cannot_select_or_view(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        other = customer_tools.create_project_brief(
            full_name="Other", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        other_actor = {"role": "customer", "customer_id": other["customer_id"],
                       "username": "other"}
        self.assertEqual(auth.list_visible_proposals(other_actor, pid), [])
        with self.assertRaises(auth.PermissionError_):
            workflow.customer_set_preference(pid, other_actor, self.company1["company_id"])


class TestCompanyOutcomeVisibility(Phase2CTestCase):
    def _prop_id(self, pid, actor):
        conn = database.get_connection()
        try:
            return conn.execute(
                "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                (pid, actor["company_id"]),
            ).fetchone()["id"]
        finally:
            conn.close()

    def test_selected_company_sees_outcome_others_do_not(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        self._submit(self.company2, pid, 60000, 10, "scope B", "excl B")
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])
        # selected company keeps read-only access to its own proposal
        auth.require_proposal_access(self.company1, self._prop_id(pid, self.company1))
        # non-selected company also keeps read access to ITS OWN proposal
        auth.require_proposal_access(self.company2, self._prop_id(pid, self.company2))
        # but neither can see the other's proposal
        with self.assertRaises(auth.PermissionError_):
            auth.require_proposal_access(self.company1, self._prop_id(pid, self.company2))
        with self.assertRaises(auth.PermissionError_):
            auth.require_proposal_access(self.company2, self._prop_id(pid, self.company1))
        # neither can submit new proposals after selection
        for actor in (self.company1, self.company2):
            res = self._submit(actor, pid, 1.0, 1, "late", "x")
            self.assertIn("error", res)


class TestCustomerContactSharing(Phase2CTestCase):
    def _set_customer_phone(self, phone):
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE customers SET phone=? WHERE id=?",
                (phone, self.customer["customer_id"]),
            )
            conn.commit()
        finally:
            conn.close()

    def test_selected_company_gets_contact_non_selected_does_not(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        r2 = self._submit(self.company2, pid, 60000, 10, "scope B", "excl B")
        self._set_customer_phone("+252-63-1111111")
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])

        selected = workflow.get_selected_customer_contact(pid, self.company1)
        self.assertTrue(selected["shared"])
        self.assertEqual(selected["full_name"], "Demo Customer")
        self.assertEqual(selected["phone"], "+252-63-1111111")

        non_selected = workflow.get_selected_customer_contact(pid, self.company2)
        self.assertFalse(non_selected["shared"])
        self.assertNotIn("full_name", non_selected)
        self.assertNotIn("phone", non_selected)
        # Proposal ID is known, but it does not grant contact access.
        self.assertFalse(
            workflow.get_selected_customer_contact(pid, self.company2)["shared"]
        )
        self.assertIsNotNone(r2["proposal_id"])

    def test_unaccepted_project_never_shares_contact(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        contact = workflow.get_selected_customer_contact(pid, self.company1)
        self.assertFalse(contact["shared"])

    def test_missing_phone_is_graceful(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        self._set_customer_phone("")
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])
        contact = workflow.get_selected_customer_contact(pid, self.company1)
        self.assertTrue(contact["shared"])
        self.assertEqual(contact["full_name"], "Demo Customer")
        self.assertIsNone(contact["phone"])

    def test_unauthorized_customer_cannot_get_contact(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])
        with self.assertRaises(auth.PermissionError_):
            workflow.get_selected_customer_contact(pid, self.customer)

    def test_historical_shared_proposal_status_still_shares_selected_contact(self):
        pid = self._new_project()
        self._submit(self.company1, pid)
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"])
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE company_proposals SET status='shared' "
                "WHERE project_id=? AND company_id=?",
                (pid, self.company1["company_id"]),
            )
            conn.commit()
        finally:
            conn.close()
        contact = workflow.get_selected_customer_contact(pid, self.company1)
        self.assertTrue(contact["shared"])

class TestLegacyCompatibility(Phase2CTestCase):
    def test_consultant_functions_and_records_intact(self):
        pid = self._new_project(status="submitted")
        res = workflow.consultant_approve_brief(pid, self.consultant, "ok")
        self.assertEqual(res["status"], "approved")
        # legacy assignment + share flow still works on legacy statuses
        res = workflow.consultant_assign_company(pid, self.consultant, self.company1["company_id"])
        self.assertNotIn("error", res)
        self._set_status(pid, "proposals_received")
        sub = self._submit(self.company1, pid)
        share = workflow.consultant_share_proposal(pid, sub["proposal_id"], self.consultant)
        self.assertNotIn("error", share)
        # consultant still sees everything
        auth.require_project_access(self.consultant, pid)
        auth.require_proposal_access(self.consultant, sub["proposal_id"])
        # review + action records exist
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM consultant_reviews WHERE project_id=?", (pid,)
            ).fetchone()[0]
            a = conn.execute(
                "SELECT COUNT(*) FROM consultant_actions WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertGreaterEqual(n, 1)
        self.assertGreaterEqual(a, 1)

    def test_pending_company_cannot_submit(self):
        user = auth.register_company(
            company_name="Pending Co", contact_name="Pending Person",
            email="p2c@co.so", phone="+252-63-0000001", location="Hargeisa",
            description="d", business_details="b",
            username="pending_p2c", password="secret123",
        )
        pid = self._new_project()
        with self.assertRaises(auth.PermissionError_):
            self._submit(user, pid)


if __name__ == "__main__":
    unittest.main()
