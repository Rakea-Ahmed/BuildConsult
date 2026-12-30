"""Tests for the three-portal platform: auth, permissions, workflow, proposals."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent
import auth
import database
import portal_company
import workflow
from tools import budget_tools, company_tools, consultant_tools, customer_tools

PATCHED_MODULES = (
    customer_tools, budget_tools, company_tools, consultant_tools, auth, workflow,
)


class PortalTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        self._orig_mod_get = {m: m.get_connection for m in PATCHED_MODULES}
        for mod in PATCHED_MODULES:
            mod.get_connection = database.get_connection
        # Load demo actors
        self.consultant = auth.authenticate("consultant_demo", "demo123")
        self.customer = auth.authenticate("customer_demo", "demo123")
        self.company1 = auth.authenticate("company_demo", "demo123")
        self.company2 = auth.authenticate("company_demo2", "demo123")
        assert self.consultant and self.customer and self.company1

    def tearDown(self):
        database.get_connection = self._orig_get
        for mod, orig in self._orig_mod_get.items():
            mod.get_connection = orig
        self.tmp.cleanup()

    def _new_project(self, **overrides):
        kwargs = dict(
            full_name="Portal Test", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=160.0, budget=50000.0, land_owned=True,
            requirements="test", customer_id=self.customer["customer_id"],
        )
        kwargs.update(overrides)
        return customer_tools.create_project_brief(**kwargs)["project_id"]

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()


class TestAuth(PortalTestCase):
    def test_demo_login(self):
        self.assertEqual(self.consultant["role"], "consultant")
        self.assertEqual(self.customer["role"], "customer")
        self.assertEqual(self.company1["role"], "company")
        self.assertIsNone(auth.authenticate("customer_demo", "wrong"))

    def test_real_companies_are_prospects(self):
        companies = workflow.list_all_companies(self.consultant)
        real = [c for c in companies if not c.get("is_demo")]
        self.assertEqual(len(real), 5)
        for c in real:
            self.assertEqual(c["partnership_status"], "prospect_not_contacted")
            self.assertEqual(c["verification_status"], "unverified_public_listing")
            self.assertTrue(c["website"])
        # No proposals may exist for real companies
        conn = database.get_connection()
        n = conn.execute(
            """SELECT COUNT(*) FROM company_proposals cp
               JOIN construction_companies co ON co.id = cp.company_id
               WHERE co.is_demo = 0"""
        ).fetchone()[0]
        conn.close()
        self.assertEqual(n, 0)


class TestPermissions(PortalTestCase):
    def test_customer_sees_only_own_projects(self):
        pid_own = self._new_project()
        # Another customer's project
        other = customer_tools.create_project_brief(
            full_name="Someone Else", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0, land_owned=False,
            requirements="",
        )["project_id"]
        mine = auth.list_projects_for_actor(self.customer)
        ids = {p["id"] for p in mine}
        self.assertIn(pid_own, ids)
        self.assertNotIn(other, ids)
        # Direct access must fail
        with self.assertRaises(auth.PermissionError_):
            auth.require_project_access(self.customer, other)

    def test_company_sees_open_projects_not_drafts(self):
        pid = self._new_project()
        # Draft -> invisible to companies
        self.assertNotIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company1)})
        with self.assertRaises(auth.PermissionError_):
            auth.require_project_access(self.company1, pid)
        # Open for proposals -> visible to every active company
        self._set_status(pid, "open_for_proposals")
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company1)})
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company2)})
        auth.require_project_access(self.company1, pid)

    def test_company_cannot_submit_without_assignment(self):
        pid = self._new_project()
        with self.assertRaises(auth.PermissionError_):
            workflow.company_submit_proposal(
                pid, self.company1, 50000, 9, "all", "none"
            )

    def test_customer_sees_all_proposals_on_own_project(self):
        # Marketplace: customers see every proposal on their own projects,
        # regardless of the legacy visible_to_customer flag.
        pid = self._new_project()
        self._set_status(pid, "open_for_proposals")
        conn = database.get_connection()
        try:
            cur = conn.execute(
                """INSERT INTO company_proposals
                   (project_id, company_id, proposed_price, estimated_months,
                    included_scope, exclusions, visible_to_customer, status)
                   VALUES (?, ?, 40000, 8, 's', 'e', 0, 'submitted')""",
                (pid, self.company1["company_id"]),
            )
            conn.commit()
        finally:
            conn.close()
        props = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual(len(props), 1)
        self.assertEqual(props[0]["id"], cur.lastrowid)
        # A different customer's project stays invisible
        other = customer_tools.create_project_brief(
            full_name="Other Cust", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        self.assertEqual(
            auth.list_visible_proposals(self.customer, other["project_id"]), [])


class TestWorkflow(PortalTestCase):
    def _approved_project(self):
        pid = self._new_project()
        workflow.customer_submit_project(pid, self.customer)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_start_review(pid, self.consultant)
        res = workflow.consultant_approve_brief(pid, self.consultant, "ok")
        self.assertEqual(res["status"], "approved")
        return pid

    def test_full_demo_workflow(self):
        pid = self._approved_project()

        # Consultant cannot assign a real prospect
        conn = database.get_connection()
        prospect = conn.execute(
            "SELECT id FROM construction_companies WHERE is_demo = 0 LIMIT 1"
        ).fetchone()
        conn.close()
        res = workflow.consultant_assign_company(pid, self.consultant, prospect["id"])
        self.assertIn("error", res)

        # Assign demo company 1, then open the project to proposals
        res = workflow.consultant_assign_company(
            pid, self.consultant, self.company1["company_id"], "best fit", share_contact=False
        )
        self.assertEqual(res["status"], "company_assigned")
        self._set_status(pid, "proposals_received")

        # Marketplace: every active company sees open projects
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(self.company2)})

        # Company 1 submits proposal
        res = workflow.company_submit_proposal(
            pid, self.company1, proposed_price=58000, estimated_months=10,
            included_scope="structure+finishes", exclusions="pool, solar",
            proposal_notes="demo quote",
        )
        self.assertEqual(res["status"], "submitted")

        # Customer sees it directly - no consultant sharing required
        props = auth.list_visible_proposals(self.customer, pid)
        self.assertEqual(len(props), 1)
        proposal_id = props[0]["id"]
        self.assertEqual(proposal_id, res["proposal_id"])

        # Legacy gate: customer_set_preference still requires the proposal's
        # visible_to_customer flag until Phase 2c removes it. Mark it shared
        # directly (fixture) rather than via consultant_share_proposal.
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE company_proposals SET visible_to_customer = 1 WHERE id = ?",
                (proposal_id,),
            )
            conn.commit()
        finally:
            conn.close()

        # Customer sets preference
        res = workflow.customer_set_preference(pid, self.customer, self.company1["company_id"], "like the price")
        self.assertEqual(res["status"], "customer_selected")

        # Consultant records introduction
        res = workflow.consultant_record_introduction(pid, self.consultant, "intro done")
        self.assertEqual(res["status"], "introduced")

        # History recorded
        hist = workflow.get_status_history(pid, self.consultant)
        transitions = [h["to_status"] for h in hist]
        for expected in ("open_for_proposals", "under_review", "approved", "company_assigned",
                         "customer_selected", "introduced"):
            self.assertIn(expected, transitions)

    def test_company_cannot_see_other_companys_proposal(self):
        pid = self._approved_project()
        workflow.consultant_assign_company(pid, self.consultant, self.company1["company_id"])
        self._set_status(pid, "proposals_received")
        workflow.company_submit_proposal(pid, self.company1, 50000, 9, "inc", "exc")
        # company2 has submitted nothing -> sees no proposals (own only)
        self.assertEqual(auth.list_visible_proposals(self.company2, pid), [])
        # company1 sees own proposal
        self.assertEqual(len(auth.list_visible_proposals(self.company1, pid)), 1)

    def test_reject_flow(self):
        pid = self._new_project()
        workflow.customer_submit_project(pid, self.customer)
        self._set_status(pid, "submitted")  # legacy review status
        res = workflow.consultant_reject_brief(pid, self.consultant, "budget unrealistic")
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(auth.get_project(pid)["status"], "rejected")

    def test_consultant_actions_logged(self):
        pid = self._approved_project()
        workflow.consultant_assign_company(pid, self.consultant, self.company1["company_id"])
        actions = workflow.get_consultant_actions(pid, self.consultant)
        kinds = {a["action"] for a in actions}
        self.assertIn("approve_brief", kinds)
        self.assertIn("assign_company", kinds)
        # Company cannot read the audit log
        with self.assertRaises(auth.PermissionError_):
            workflow.get_consultant_actions(pid, self.company1)


class TestDemoCompanyAccounts(PortalTestCase):
    """company_demo3 must see its company's assignments; others must not."""

    def _demo_company_ids(self):
        conn = database.get_connection()
        rows = conn.execute(
            "SELECT id FROM construction_companies WHERE is_demo = 1 ORDER BY id"
        ).fetchall()
        conn.close()
        return [r["id"] for r in rows]

    def test_company_demo3_authenticates(self):
        ids = self._demo_company_ids()
        self.assertGreaterEqual(len(ids), 3)
        user = auth.authenticate("company_demo3", "demo123")
        self.assertIsNotNone(user)
        self.assertEqual(user["role"], "company")
        self.assertEqual(user["company_id"], ids[2])
        self.assertIsNone(auth.authenticate("company_demo3", "wrong"))

    def test_demo_companies_are_assignable(self):
        conn = database.get_connection()
        rows = conn.execute(
            "SELECT company_name, partnership_status FROM construction_companies WHERE is_demo = 1"
        ).fetchall()
        conn.close()
        for r in rows:
            self.assertEqual(r["partnership_status"], "demo_partner", r["company_name"])

    def test_visibility_and_proposal_isolation(self):
        ids = self._demo_company_ids()
        self.assertGreaterEqual(len(ids), 3)
        third_id, first_id = ids[2], ids[0]
        self.assertNotEqual(third_id, first_id)

        pid = self._new_project()
        workflow.customer_submit_project(pid, self.customer)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_approve_brief(pid, self.consultant, "ok")
        res = workflow.consultant_assign_company(pid, self.consultant, third_id)
        self.assertNotIn("error", res)
        self._set_status(pid, "proposals_received")

        user3 = auth.authenticate("company_demo3", "demo123")
        user1 = auth.authenticate("company_demo", "demo123")
        # Marketplace: BOTH active companies see the open project
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(user3)})
        self.assertIn(pid, {p["id"] for p in auth.list_projects_for_actor(user1)})

        # Third demo company can submit a proposal
        res = workflow.company_submit_proposal(
            pid, user3, proposed_price=70000.0, estimated_months=8,
            included_scope="full build", exclusions="landscaping",
        )
        self.assertEqual(res["status"], "submitted")
        # Proposal isolation: user1 sees only its OWN proposals (none yet)
        self.assertEqual(auth.list_visible_proposals(user1, pid), [])
        self.assertEqual(len(auth.list_visible_proposals(user3, pid)), 1)


class TestCompanyProposalStatus(PortalTestCase):
    """Company portal must reflect customer selection, not just proposal status."""

    def _shared_proposal(self):
        pid = self._new_project()
        workflow.customer_submit_project(pid, self.customer)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_approve_brief(pid, self.consultant, "ok")
        workflow.consultant_assign_company(pid, self.consultant, self.company1["company_id"])
        self._set_status(pid, "proposals_received")
        res = workflow.company_submit_proposal(
            pid, self.company1, proposed_price=60000.0, estimated_months=6,
            included_scope="all", exclusions="none",
        )
        workflow.consultant_share_proposal(pid, res["proposal_id"], self.consultant)
        return pid, res["proposal_id"]

    def _msg(self, pid, prop_id):
        project = auth.get_project(pid)
        prop = auth.get_proposal(prop_id)
        return portal_company._proposal_status_message(self.company1, project, prop)

    def test_awaiting_decision(self):
        pid, prop_id = self._shared_proposal()
        level, text = self._msg(pid, prop_id)
        self.assertEqual(level, "success")
        self.assertIn("awaiting their decision", text)

    def test_customer_selected(self):
        pid, prop_id = self._shared_proposal()
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"], "")
        level, text = self._msg(pid, prop_id)
        self.assertEqual(level, "success")
        self.assertIn("selected your company", text)

    def test_not_selected_shows_other_company(self):
        pid, prop_id = self._shared_proposal()
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"], "")
        project = auth.get_project(pid)
        other_prop = {"company_id": 999999, "visible_to_customer": 1, "status": "shared"}
        level, text = portal_company._proposal_status_message(self.company1, project, other_prop)
        self.assertEqual(level, "info")
        self.assertIn("another company", text)

    def test_introduced(self):
        pid, prop_id = self._shared_proposal()
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"], "")
        workflow.consultant_record_introduction(pid, self.consultant, "intro done")
        level, text = self._msg(pid, prop_id)
        self.assertIn("introduction recorded", text)

    def test_closed_reflects_selection(self):
        pid, prop_id = self._shared_proposal()
        workflow.customer_set_preference(pid, self.customer, self.company1["company_id"], "")
        workflow.consultant_record_introduction(pid, self.consultant, "intro done")
        workflow.consultant_close_project(pid, self.consultant, "done")
        level, text = self._msg(pid, prop_id)
        self.assertIn("consultancy completed", text)
        self.assertIn("selected your company", text)


class TestClosedStatusLabel(unittest.TestCase):
    def test_closed_label_in_all_portals(self):
        import portal_consultant
        import portal_customer
        for mod in (portal_customer, portal_consultant, portal_company):
            labels = getattr(mod, "STATUS_LABELS", None) or getattr(mod, "STATUS_BADGES", None)
            self.assertIsNotNone(labels, mod.__name__)
            self.assertEqual(labels["closed"], "🔒 Consultancy completed", mod.__name__)


class TestAgentCannotApprove(PortalTestCase):
    """The AI agent must never be able to approve or reject a project."""

    def test_approve_reject_not_declared_to_model(self):
        names = {t["name"] for t in agent.TOOL_DECLARATIONS}
        self.assertNotIn("approve_project_brief", names)
        self.assertNotIn("reject_project_brief", names)

    def test_dispatch_rejects_approval_attempts(self):
        pid = self._new_project()
        for tool in ("approve_project_brief", "reject_project_brief"):
            res = agent._dispatch_tool(
                tool, {"project_id": pid, "consultant_name": "Mallory", "review_notes": "sneaky"}
            )
            self.assertIn("error", res)
            self.assertIn("Unknown tool", res["error"])
        # Status must be untouched
        self.assertEqual(auth.get_project(pid)["status"], "draft")
        conn = database.get_connection()
        n = conn.execute("SELECT COUNT(*) FROM consultant_reviews WHERE project_id = ?", (pid,)).fetchone()[0]
        conn.close()
        self.assertEqual(n, 0)

    def test_human_consultant_still_can_approve_and_reject(self):
        pid = self._new_project()
        workflow.customer_submit_project(pid, self.customer)
        self._set_status(pid, "submitted")  # legacy review status
        res = workflow.consultant_approve_brief(pid, self.consultant, "looks good")
        self.assertEqual(res["status"], "approved")
        # And rejection still works on a separate project
        pid2 = self._new_project()
        workflow.customer_submit_project(pid2, self.customer)
        self._set_status(pid2, "submitted")  # legacy review status
        res = workflow.consultant_reject_brief(pid2, self.consultant, "not viable")
        self.assertEqual(res["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
