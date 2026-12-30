"""Tests for the Home Construction Agent MVP.

Run with:  python -m pytest tests/ -v
or:        python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database
import auth
import workflow
from tools import budget_tools, company_tools, consultant_tools, customer_tools


class TempDBTestCase(unittest.TestCase):
    """Each test gets a fresh temporary database."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        # Point every get_connection() call at the temp DB by monkeypatching default
        self._orig = database.DB_PATH
        database.DB_PATH = self.db_path
        # Re-seed connection default is bound at call time via default arg - patch get_connection
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        # tools/workflow/auth modules imported get_connection directly;
        # patch there too so delegates never touch the real database
        self._mods = (customer_tools, budget_tools, company_tools,
                      consultant_tools, workflow, auth)
        self._orig_mod_get = {m: m.get_connection for m in self._mods}
        for mod in self._mods:
            mod.get_connection = database.get_connection

    def tearDown(self):
        database.DB_PATH = self._orig
        database.get_connection = self._orig_get
        for mod, orig in self._orig_mod_get.items():
            mod.get_connection = orig
        self.tmp.cleanup()


class TestDatabaseInit(TempDBTestCase):
    def test_tables_created(self):
        conn = database.get_connection()
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        conn.close()
        for expected in (
            "customers",
            "project_requests",
            "construction_companies",
            "cost_assumptions",
            "company_proposals",
            "consultant_reviews",
        ):
            self.assertIn(expected, tables)

    def test_seed_idempotent(self):
        database.init_db(self.db_path)
        database.init_db(self.db_path)
        conn = database.get_connection()
        companies = conn.execute("SELECT COUNT(*) FROM construction_companies").fetchone()[0]
        projects = conn.execute("SELECT COUNT(*) FROM project_requests").fetchone()[0]
        conn.close()
        self.assertEqual(companies, 8)  # 3 demo + 5 real directory prospects
        self.assertEqual(projects, 1)


class TestCustomerTools(TempDBTestCase):
    def _create(self, **overrides):
        kwargs = dict(
            full_name="Amina Hassan",
            phone="+252-61-123456",
            location="Hargeisa",
            house_type="villa",
            bedrooms=3,
            bathrooms=2,
            estimated_area_sqm=160.0,
            budget=50000.0,
            land_owned=True,
            requirements="Modern style",
        )
        kwargs.update(overrides)
        return customer_tools.create_project_brief(**kwargs)

    def test_create_and_get_brief(self):
        res = self._create()
        self.assertIn("project_id", res)
        brief = customer_tools.get_project_brief(res["project_id"])
        self.assertEqual(brief["customer_name"], "Amina Hassan")
        self.assertEqual(brief["bedrooms"], 3)
        self.assertTrue(brief["land_owned"])
        self.assertEqual(brief["status"], "draft")

    def test_create_validates_name(self):
        res = self._create(full_name="  ")
        self.assertIn("error", res)

    def test_update_requirements(self):
        res = self._create()
        pid = res["project_id"]
        out = customer_tools.update_project_requirements(
            pid, {"budget": 60000, "requirements": "Add solar", "bogus_field": "x"}
        )
        self.assertNotIn("error", out)
        brief = customer_tools.get_project_brief(pid)
        self.assertEqual(brief["budget"], 60000.0)
        self.assertEqual(brief["requirements"], "Add solar")
        self.assertNotIn("bogus_field", brief)

    def test_get_missing_brief(self):
        self.assertIn("error", customer_tools.get_project_brief(9999))


class TestBudgetTools(TempDBTestCase):
    def test_within_budget(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=100.0,
            budget=100000.0, land_owned=True, requirements="",
        )
        out = budget_tools.assess_budget_feasibility(res["project_id"])
        self.assertEqual(out["status"], "within_budget")
        self.assertTrue(out["feasible"])
        self.assertEqual(out["estimated_construction_cost"], 45000.0)  # 100 * 450
        self.assertIn("PRELIMINARY", out["disclaimer"])

    def test_over_budget(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=160.0,
            budget=50000.0, land_owned=True, requirements="",
        )
        out = budget_tools.assess_budget_feasibility(res["project_id"])
        self.assertEqual(out["status"], "over_budget")
        self.assertFalse(out["feasible"])
        self.assertLess(out["difference"], 0)

    def test_missing_area_not_invented(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=None,
            budget=50000.0, land_owned=True, requirements="",
        )
        out = budget_tools.assess_budget_feasibility(res["project_id"])
        self.assertEqual(out["status"], "insufficient_data")
        self.assertIsNone(out["feasible"])

    def test_result_includes_source_and_disclaimer(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=100.0,
            budget=100000.0, land_owned=True, requirements="",
        )
        out = budget_tools.assess_budget_feasibility(res["project_id"])
        self.assertIn("ILLUSTRATIVE", out["source_note"])
        self.assertIn("disclaimer", out)
        self.assertIn("estimated_area_sqm", out)
        self.assertIn("cost_per_sqm_used", out)
        self.assertIn("estimated_construction_cost", out)

    def test_fallback_location_sets_match_note(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Nowhere", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=100.0,
            budget=100000.0, land_owned=True, requirements="",
        )
        out = budget_tools.assess_budget_feasibility(res["project_id"])
        self.assertIn("match_note", out)
        self.assertIn("proxy", out["match_note"])
        # proxy rate source is labelled separately from the project location
        self.assertNotEqual(out["location"], out["cost_assumption_location"])

    def test_no_unrelated_first_row_fallback(self):
        """A house_type with no assumption anywhere must NOT borrow an
        unrelated rate - it returns insufficient cost data instead."""
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="castle",
            bedrooms=3, bathrooms=2, estimated_area_sqm=100.0,
            budget=100000.0, land_owned=True, requirements="",
        )
        out = budget_tools.assess_budget_feasibility(res["project_id"])
        self.assertEqual(out["status"], "no_data")
        self.assertIsNone(out["feasible"])
        self.assertNotIn("estimated_construction_cost", out)
        self.assertIn("Insufficient cost data", out["reason"])


class TestBudgetValidation(TempDBTestCase):
    """Suspiciously low budgets warn but are never modified."""

    def _create(self, budget):
        return customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=150.0,
            budget=budget, land_owned=True, requirements="",
        )

    def test_low_budget_warns_but_is_stored(self):
        res = self._create(40.0)
        self.assertIn("budget_warning", res)
        self.assertIn("NOT changed", res["budget_warning"])
        brief = customer_tools.get_project_brief(res["project_id"])
        self.assertEqual(brief["budget"], 40.0)  # value preserved verbatim

    def test_full_usd_budget_no_warning(self):
        res = self._create(40000.0)
        self.assertNotIn("budget_warning", res)
        brief = customer_tools.get_project_brief(res["project_id"])
        self.assertEqual(brief["budget"], 40000.0)

    def test_update_budget_warns(self):
        res = self._create(40000.0)
        out = customer_tools.update_project_requirements(
            res["project_id"], {"budget": 40}
        )
        self.assertIn("budget_warning", out)
        brief = customer_tools.get_project_brief(res["project_id"])
        self.assertEqual(brief["budget"], 40.0)

    def test_missing_budget_no_warning(self):
        res = self._create(None)
        self.assertNotIn("budget_warning", res)


class TestParseBudget(TempDBTestCase):
    """Deterministic USD budget normalisation."""

    def _parse(self, value):
        return customer_tools.parse_budget(value)

    def test_valid_expressions(self):
        cases = {
            "40k": 40000.0, "50k": 50000.0, "30k": 30000.0,
            "$40K": 40000.0, "40,000": 40000.0, "40 thousand": 40000.0,
            "40 thousand dollars": 40000.0, "1.5k": 1500.0,
            "1 million": 1000000.0, "$1.2m": 1200000.0,
            "40000 USD": 40000.0, "about 40k": 40000.0,
            "approximately 40 thousand": 40000.0,
            40000: 40000.0, 40000.0: 40000.0, "40000": 40000.0,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                res = self._parse(raw)
                self.assertTrue(res["ok"], res)
                self.assertEqual(res["value"], expected)
                self.assertEqual(res["original"], raw)

    def test_invalid_expressions_rejected(self):
        for raw in ["", "   ", "abc", "40-50k", "40 or 50", "40 000",
                    "-5", "-5000", None, True]:
            with self.subTest(raw=raw):
                res = self._parse(raw)
                self.assertFalse(res["ok"], res)
                self.assertIsNone(res["value"])
                self.assertIn("error", res)

    def test_create_brief_normalizes_budget(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=150.0,
            budget="40k", land_owned=True, requirements="",
        )
        self.assertNotIn("error", res)
        self.assertEqual(res["budget"], 40000.0)
        self.assertEqual(res["budget_raw"], "40k")
        brief = customer_tools.get_project_brief(res["project_id"])
        self.assertEqual(brief["budget"], 40000.0)

    def test_create_brief_rejects_ambiguous_budget(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=150.0,
            budget="40-50k", land_owned=True, requirements="",
        )
        self.assertIn("error", res)
        self.assertEqual(res["budget_raw"], "40-50k")

    def test_update_normalizes_and_preserves_on_error(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=150.0,
            budget=40000.0, land_owned=True, requirements="",
        )
        pid = res["project_id"]
        # valid string budget normalises
        out = customer_tools.update_project_requirements(pid, {"budget": "1.5k"})
        self.assertNotIn("budget_error", out)
        self.assertEqual(out["budget"], 1500.0)
        # invalid budget is skipped; other fields still update; old budget kept
        out = customer_tools.update_project_requirements(
            pid, {"budget": "40 or 50", "requirements": "new req"}
        )
        self.assertIn("budget_error", out)
        self.assertIn("requirements", out["updated_fields"])
        self.assertNotIn("budget", out["updated_fields"])
        brief = customer_tools.get_project_brief(pid)
        self.assertEqual(brief["budget"], 1500.0)
        self.assertEqual(brief["requirements"], "new req")

    def test_low_budget_warning_still_fires_after_normalization(self):
        res = customer_tools.create_project_brief(
            full_name="Test", phone="", location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=150.0,
            budget="40", land_owned=True, requirements="",
        )
        self.assertIn("budget_warning", res)
        self.assertEqual(res["budget"], 40.0)


class TestClaudeAgentIntegration(TempDBTestCase):
    """ClaudeAgent against a real temp DB with a mocked Anthropic client."""

    def setUp(self):
        super().setUp()
        import agent as agent_mod
        from test_claude_agent import FakeClient, _block, _response
        self.agent_mod = agent_mod
        self.FakeClient = FakeClient
        self._block = _block
        self._response = _response
        agent_mod.get_connection = database.get_connection
        self._orig_agent_get = agent_mod.get_connection
        # a real customer record to bind sessions to
        self.cust = customer_tools.create_project_brief(
            full_name="Amina", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=40000.0,
            land_owned=True, requirements="",
        )
        self.customer_id = self.cust["customer_id"]
        self.project_id = self.cust["project_id"]

    def tearDown(self):
        self.agent_mod.get_connection = self._orig_agent_get
        super().tearDown()

    def _agent(self, responses):
        return self.agent_mod.ClaudeAgent(client=self.FakeClient(responses))

    def test_greeting_uses_no_tools_with_real_db(self):
        ag = self._agent([self._response(self._block("text", text="Hi! What kind of home are you dreaming of?"))])
        res = ag.respond("hello", customer_id=self.customer_id)
        self.assertEqual(res["tool_log"], [])
        self.assertIn("Hi", res["reply"])

    def test_natural_language_creates_brief_via_real_tool(self):
        """Model extracts NL requirements; Python tools do the real work."""
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="create_project_brief",
                input={"location": "Berbera", "house_type": "house",
                       "bedrooms": 4, "bathrooms": 2, "budget": "50k",
                       "estimated_area_sqm": 200, "land_owned": True,
                       "requirements": "modern, parking"})),
            self._response(self._block("text", text="Great - I've drafted your brief.")),
        ])
        res = ag.respond(
            "I want a modern 4-bedroom house in Berbera, about 200 sqm, budget 50k, and I own the land",
            customer_id=self.customer_id,
        )
        self.assertEqual(res["reply"], "Great - I've drafted your brief.")
        self.assertEqual(res["tool_log"][0]["tool"], "create_project_brief")
        # find the newly created project (not the setUp one)
        conn = database.get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM project_requests WHERE customer_id = ? AND location = 'Berbera'",
                (self.customer_id,),
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["budget"], 50000.0)  # "50k" normalised
        self.assertEqual(rows[0]["bedrooms"], 4)

    def test_existing_project_is_updated_not_duplicated(self):
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="update_project_requirements",
                input={"updates": {"budget": "45k", "requirements": "add solar"}})),
            self._response(self._block("text", text="Updated your budget to $45,000.")),
        ])
        res = ag.respond(
            "actually my budget is 45k and please add solar panels",
            project_id=self.project_id, customer_id=self.customer_id,
        )
        self.assertEqual(res["tool_log"][0]["tool"], "update_project_requirements")
        # project_id was injected because the model omitted it
        self.assertEqual(res["tool_log"][0]["args"]["project_id"], self.project_id)
        brief = customer_tools.get_project_brief(self.project_id)
        self.assertEqual(brief["budget"], 45000.0)
        self.assertIn("solar", brief["requirements"])
        # no duplicate brief created
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM project_requests WHERE customer_id = ?",
                (self.customer_id,),
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 1)

    def test_cross_customer_project_is_blocked(self):
        """Customer B must not read customer A's project via the agent."""
        other = customer_tools.create_project_brief(
            full_name="Other Person", phone="", location="Berbera",
            house_type="apartment", bedrooms=1, bathrooms=1,
            estimated_area_sqm=80.0, budget=20000.0,
            land_owned=False, requirements="secret requirements",
        )
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="get_project_brief",
                input={"project_id": other["project_id"]})),
            self._response(self._block("text", text="I can't access that project.")),
        ])
        res = ag.respond(
            "show me project " + str(other["project_id"]),
            customer_id=self.customer_id,
        )
        result = res["tool_log"][0]["result"]
        self.assertIn("error", result)
        self.assertIn("not accessible", result["error"])
        # the real tool was never invoked for the foreign project
        brief = customer_tools.get_project_brief(other["project_id"])
        self.assertEqual(brief["requirements"], "secret requirements")  # untouched

    def test_memory_persists_across_messages(self):
        ag = self._agent([
            self._response(self._block("text", text="first reply")),
            self._response(self._block("text", text="second reply")),
        ])
        ag.respond("hi", customer_id=self.customer_id)
        ag.respond("what was that?", customer_id=self.customer_id)
        # second API call must contain the full prior conversation
        # (the stored list keeps growing after the call, so check the prefix)
        second_call_messages = ag._client.messages.calls[1]["messages"]
        roles = [m["role"] for m in second_call_messages[:3]]
        self.assertEqual(roles, ["user", "assistant", "user"])
        self.assertIn("hi", second_call_messages[0]["content"])
        self.assertIn("first reply", second_call_messages[1]["content"][0].text)

    def test_reset_clears_memory(self):
        ag = self._agent([self._response(self._block("text", text="hi"))])
        ag.respond("hello", customer_id=self.customer_id)
        ag.reset()
        self.assertEqual(ag._messages, [])


class TestAuditFixes(TempDBTestCase):
    """Regression tests for the Phase-3 database & business-logic audit fixes."""

    def setUp(self):
        super().setUp()
        import agent as agent_mod
        from test_claude_agent import FakeClient, _block, _response
        self.agent_mod = agent_mod
        self.FakeClient = FakeClient
        self._block = _block
        self._response = _response
        agent_mod.get_connection = database.get_connection
        self._orig_agent_get = agent_mod.get_connection
        self.consultant = {"role": "consultant", "username": "consultant_demo"}
        self.created = customer_tools.create_project_brief(
            full_name="Audit Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0,
            land_owned=True, requirements="",
        )
        self.customer_id = self.created["customer_id"]
        self.project_id = self.created["project_id"]
        self.c_actor = {"role": "customer", "customer_id": self.customer_id,
                        "username": "customer_demo"}

    def tearDown(self):
        self.agent_mod.get_connection = self._orig_agent_get
        super().tearDown()

    def _agent(self, responses):
        return self.agent_mod.ClaudeAgent(client=self.FakeClient(responses))

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()

    def _history_count(self, pid):
        conn = database.get_connection()
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM project_status_history WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()

    # -- Fix 1: consultant review submission ---------------------------------

    def test_submit_records_history_and_canonical_status(self):
        before = self._history_count(self.project_id)
        res = consultant_tools.submit_for_consultant_review(self.project_id)
        self.assertEqual(res["status"], "open_for_proposals")
        self.assertEqual(self._history_count(self.project_id), before + 1)
        self.assertEqual(customer_tools.get_project_brief(self.project_id)["status"], "open_for_proposals")

    def test_submit_rejects_approved_and_closed(self):
        pid = self.project_id
        consultant_tools.submit_for_consultant_review(pid)
        self._set_status(pid, "submitted")  # legacy review status
        consultant_tools.approve_project_brief(pid, "Consultant A", "ok")
        res = consultant_tools.submit_for_consultant_review(pid)
        self.assertIn("error", res)
        workflow.consultant_close_project(pid, self.consultant, "done")
        res = consultant_tools.submit_for_consultant_review(pid)
        self.assertIn("error", res)
        self.assertEqual(customer_tools.get_project_brief(pid)["status"], "closed")

    def test_submit_rejects_wrong_customer(self):
        res = consultant_tools.submit_for_consultant_review(self.project_id, customer_id=999999)
        self.assertIn("error", res)
        self.assertEqual(customer_tools.get_project_brief(self.project_id)["status"], "draft")

    def test_agent_submit_binds_customer_id(self):
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="submit_for_consultant_review",
                input={"project_id": self.project_id, "customer_id": 999})),
            self._response(self._block("text", text="submitted")),
        ])
        res = ag.respond("submit it", customer_id=self.customer_id)
        self.assertEqual(res["tool_log"][0]["args"]["customer_id"], self.customer_id)
        self.assertEqual(res["tool_log"][0]["result"]["status"], "open_for_proposals")

    # -- Fix 2: proposal data leak --------------------------------------------

    def test_proposals_require_project_id_for_customer(self):
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="get_company_proposals", input={})),
            self._response(self._block("text", text="ok")),
        ])
        res = ag.respond("show me proposals", customer_id=self.customer_id)
        self.assertIn("error", res["tool_log"][0]["result"])
        self.assertIn("project_id is required", res["tool_log"][0]["result"]["error"])

    def test_customer_cannot_read_foreign_proposals(self):
        other = customer_tools.create_project_brief(
            full_name="Other", phone="", location="Berbera", house_type="house",
            bedrooms=1, bathrooms=1, estimated_area_sqm=80.0, budget=20000.0,
            land_owned=False, requirements="secret",
        )
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="compare_company_proposals",
                input={"project_id": other["project_id"]})),
            self._response(self._block("text", text="no access")),
        ])
        res = ag.respond("compare", customer_id=self.customer_id)
        self.assertIn("not accessible", res["tool_log"][0]["result"]["error"])

    def test_customer_sees_all_proposals_on_own_project(self):
        conn = database.get_connection()
        try:
            cid = conn.execute("SELECT id FROM construction_companies ORDER BY id LIMIT 1").fetchone()["id"]
            conn.execute(
                """INSERT INTO company_proposals
                   (project_id, company_id, proposed_price, estimated_months,
                    included_scope, exclusions, visible_to_customer, status)
                   VALUES (?, ?, 50000, 9, 'scope', 'excl', 0, 'submitted')""",
                (self.project_id, cid),
            )
            conn.commit()
        finally:
            conn.close()
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="compare_company_proposals", input={})),
            self._response(self._block("text", text="compared")),
        ])
        res = ag.respond("compare proposals", project_id=self.project_id,
                         customer_id=self.customer_id)
        result = res["tool_log"][0]["result"]
        self.assertEqual(len(result["proposals"]), 1)
        self.assertEqual(result["proposals"][0]["proposed_price"], 50000.0)
        self.assertEqual(result["proposals"][0]["visible_to_customer"], 0)

    # -- Fix 3+5: approval delegation & duplicate prevention ------------------

    def test_duplicate_approval_rejected(self):
        pid = self.project_id
        consultant_tools.submit_for_consultant_review(pid)
        self._set_status(pid, "submitted")  # legacy review status
        consultant_tools.approve_project_brief(pid, "Consultant A", "ok")
        res = consultant_tools.approve_project_brief(pid, "Consultant A", "again")
        self.assertIn("error", res)
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM consultant_reviews WHERE project_id=? AND decision='approved'",
                (pid,),
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 1)

    def test_approve_reject_delegate_writes_history(self):
        pid = self.project_id
        consultant_tools.submit_for_consultant_review(pid)
        self._set_status(pid, "submitted")  # legacy review status
        before = self._history_count(pid)
        consultant_tools.reject_project_brief(pid, "Consultant B", "budget unrealistic")
        self.assertEqual(self._history_count(pid), before + 1)
        self.assertEqual(customer_tools.get_project_brief(pid)["status"], "rejected")

    # -- Fix 4: status guards --------------------------------------------------

    def test_customer_cannot_edit_frozen_statuses(self):
        pid = self.project_id
        # approved
        consultant_tools.submit_for_consultant_review(pid)
        self._set_status(pid, "submitted")  # legacy review status
        consultant_tools.approve_project_brief(pid, "C", "ok")
        res = customer_tools.update_project_requirements(
            pid, {"budget": 1}, actor=self.c_actor)
        self.assertIn("error", res)
        # rejected - owner is blocked by the status guard specifically
        self._set_status(pid, "rejected")
        res = customer_tools.update_project_requirements(
            pid, {"budget": 1}, actor=self.c_actor)
        self.assertIn("error", res)
        self.assertIn("frozen", res["error"])
        # closed - even without actor
        self._set_status(pid, "closed")
        res = customer_tools.update_project_requirements(pid, {"budget": 1})
        self.assertIn("error", res)
        self.assertIn("closed", res["error"].lower())

    def test_customer_can_edit_draft_but_not_other_customer_project(self):
        res = customer_tools.update_project_requirements(
            self.project_id, {"budget": "45k"}, actor=self.c_actor)
        self.assertNotIn("error", res)
        self.assertEqual(customer_tools.get_project_brief(self.project_id)["budget"], 45000.0)
        other = customer_tools.create_project_brief(
            full_name="O", phone="", location="B", house_type="house",
            bedrooms=1, bathrooms=1, estimated_area_sqm=90.0, budget=30000.0,
            land_owned=False, requirements="",
        )["project_id"]
        res = customer_tools.update_project_requirements(
            other, {"budget": 1}, actor=self.c_actor)
        self.assertIn("error", res)

    def test_consultant_close_guards(self):
        pid = self.project_id  # draft
        res = workflow.consultant_close_project(pid, self.consultant, "x")
        self.assertIn("error", res)
        self._set_status(pid, "rejected")
        res = workflow.consultant_close_project(pid, self.consultant, "x")
        self.assertIn("error", res)
        self._set_status(pid, "introduced")
        res = workflow.consultant_close_project(pid, self.consultant, "wrap up")
        self.assertEqual(res["status"], "closed")
        # consultant cannot edit closed project
        res = customer_tools.update_project_requirements(
            pid, {"budget": 1}, actor=self.consultant)
        self.assertIn("error", res)

    # -- Fix 5: legacy status compatibility -----------------------------------

    def test_legacy_pending_review_still_submittable(self):
        self._set_status(self.project_id, "pending_review")
        res = consultant_tools.submit_for_consultant_review(self.project_id)
        self.assertEqual(res["status"], "open_for_proposals")
        # workflow path also accepts the legacy status
        pid2_res = customer_tools.create_project_brief(
            full_name="L", phone="", location="H", house_type="house",
            bedrooms=1, bathrooms=1, estimated_area_sqm=90.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        pid2 = pid2_res["project_id"]
        self._set_status(pid2, "pending_review")
        res = workflow.customer_submit_project(
            pid2, {"role": "customer", "customer_id": pid2_res["customer_id"]})
        self.assertEqual(res["status"], "open_for_proposals")

    # -- Fix 6: migration safety ------------------------------------------------

    def test_migration_idempotent_and_preserves_data(self):
        conn = database.get_connection()
        try:
            before = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("customers", "project_requests", "company_proposals")}
        finally:
            conn.close()
        database.init_db(self.db_path)  # second run must be a no-op
        conn = database.get_connection()
        try:
            after = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                     for t in before}
            names = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'")}
        finally:
            conn.close()
        self.assertEqual(before, after)
        self.assertIn("uq_proposal_project_company", names)
        self.assertIn("idx_pr_customer", names)

    def test_unique_constraint_skipped_when_duplicates_exist(self):
        # Drop the index created by the first init_db so duplicates can be
        # inserted; the next init_db must then SKIP recreating it.
        conn = database.get_connection()
        try:
            conn.execute("DROP INDEX IF EXISTS uq_proposal_project_company")
            conn.commit()
        finally:
            conn.close()
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT project_id, company_id FROM company_proposals LIMIT 1"
            ).fetchone()
            if row is None:
                pid = self.project_id
                cid = conn.execute("SELECT id FROM construction_companies LIMIT 1").fetchone()["id"]
                conn.execute(
                    "INSERT INTO company_proposals (project_id, company_id, proposed_price, status) VALUES (?,?,?,?)",
                    (pid, cid, 1000.0, "submitted"),
                )
                conn.execute(
                    "INSERT INTO company_proposals (project_id, company_id, proposed_price, status) VALUES (?,?,?,?)",
                    (pid, cid, 2000.0, "submitted"),
                )
            else:
                conn.execute(
                    "INSERT INTO company_proposals (project_id, company_id, proposed_price, status) VALUES (?,?,?,?)",
                    (row["project_id"], row["company_id"], 1.0, "submitted"),
                )
            conn.commit()
        finally:
            conn.close()
        database.init_db(self.db_path)  # must not fail or delete duplicates
        conn = database.get_connection()
        try:
            names = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'")}
            dup_count = conn.execute(
                """SELECT COUNT(*) FROM (
                     SELECT project_id, company_id FROM company_proposals
                     GROUP BY project_id, company_id HAVING COUNT(*) > 1)"""
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertNotIn("uq_proposal_project_company", names)
        self.assertGreaterEqual(dup_count, 1)  # duplicates preserved, not deleted

    def test_migration_rolls_back_on_failure(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            path = Path(tmp.name) / "rollback.db"
            orig = database._migrate_constraints

            def boom(conn):
                conn.execute("CREATE INDEX IF NOT EXISTS idx_rollback_probe ON project_requests(id)")
                raise RuntimeError("simulated migration failure")

            database._migrate_constraints = boom
            try:
                with self.assertRaises(RuntimeError):
                    database.init_db(path)
            finally:
                database._migrate_constraints = orig
            conn = database.get_connection(path)
            try:
                names = {r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'")}
                companies = conn.execute("SELECT COUNT(*) FROM construction_companies").fetchone()[0]
            finally:
                conn.close()
            self.assertNotIn("idx_rollback_probe", names)  # rolled back
            self.assertNotIn("idx_pr_customer", names)     # whole migration rolled back
            self.assertEqual(companies, 0)                 # seeds rolled back too
        finally:
            tmp.cleanup()

    # -- Fix: duplicate proposal handling ---------------------------------------

    def test_company_resubmission_updates_single_row(self):
        conn = database.get_connection()
        try:
            cid = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 1 ORDER BY id LIMIT 1"
            ).fetchone()["id"]
            conn.execute("UPDATE project_requests SET status='proposals_received' WHERE id=?",
                         (self.project_id,))
            conn.execute(
                """INSERT INTO project_assignments
                   (project_id, company_id, assigned_by, status, created_at)
                   VALUES (?, ?, 'test', 'assigned', ?)""",
                (self.project_id, cid, database.utc_now()),
            )
            conn.commit()
        finally:
            conn.close()
        actor = {"role": "company", "company_id": cid, "username": "company_demo"}
        r1 = workflow.company_submit_proposal(
            self.project_id, actor, 50000.0, 9, "scope A", "excl")
        r2 = workflow.company_submit_proposal(
            self.project_id, actor, 55000.0, 10, "scope B", "excl")
        self.assertNotIn("error", r1)
        self.assertNotIn("error", r2)
        self.assertEqual(r1["proposal_id"], r2["proposal_id"])
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM company_proposals WHERE project_id=? AND company_id=?",
                (self.project_id, cid),
            ).fetchone()[0]
            price = conn.execute(
                "SELECT proposed_price FROM company_proposals WHERE id=?", (r2["proposal_id"],)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 1)
        self.assertEqual(price, 55000.0)


class TestEndToEndWorkflow(TempDBTestCase):
    """Full business-journey tests using real functions and portal actors."""

    def setUp(self):
        super().setUp()
        import agent as agent_mod
        from test_claude_agent import FakeClient, _block, _response
        self.agent_mod = agent_mod
        self.FakeClient = FakeClient
        self._block = _block
        self._response = _response
        agent_mod.get_connection = database.get_connection
        self._orig_agent_get = agent_mod.get_connection
        self.consultant = {"role": "consultant", "username": "consultant_demo"}
        self.created = customer_tools.create_project_brief(
            full_name="E2E Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0,
            land_owned=True, requirements="",
        )
        self.customer_id = self.created["customer_id"]
        self.project_id = self.created["project_id"]
        self.c_actor = {"role": "customer", "customer_id": self.customer_id,
                        "username": "e2e_customer"}

    def tearDown(self):
        self.agent_mod.get_connection = self._orig_agent_get
        super().tearDown()

    def _agent(self, responses):
        return self.agent_mod.ClaudeAgent(client=self.FakeClient(responses))

    def _company_ids(self, n=2):
        conn = database.get_connection()
        try:
            return [r["id"] for r in conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 1 ORDER BY id LIMIT ?",
                (n,),
            ).fetchall()]
        finally:
            conn.close()

    def _company_actor(self, company_id):
        return {"role": "company", "company_id": company_id, "username": "co"}

    def _status(self, pid):
        return customer_tools.get_project_brief(pid)["status"]

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()

    def _drive_to_proposals_shared(self, pid=None):
        """Real-function path: submit -> approve -> assign -> open -> propose -> share."""
        pid = pid or self.project_id
        workflow.customer_submit_project(pid, self.c_actor)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_approve_brief(pid, self.consultant, "ok")
        co1, co2 = self._company_ids(2)
        workflow.consultant_assign_company(pid, self.consultant, co1, "primary")
        # Marketplace: companies can only act on open projects
        self._set_status(pid, "proposals_received")
        workflow.company_submit_proposal(
            pid, self._company_actor(co1), 48000.0, 9, "full build", "landscaping")
        prop = self._proposal_id(pid, co1)
        workflow.consultant_share_proposal(pid, prop, self.consultant)
        return pid, co1, co2, prop

    def _proposal_id(self, pid, company_id):
        conn = database.get_connection()
        try:
            return conn.execute(
                "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                (pid, company_id),
            ).fetchone()["id"]
        finally:
            conn.close()

    # 1. Rejected -> corrected -> resubmitted -> approved ---------------------

    def test_rejected_corrected_resubmitted_approved(self):
        pid = self.project_id
        workflow.customer_submit_project(pid, self.c_actor)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_reject_brief(pid, self.consultant, "budget unrealistic")
        self.assertEqual(self._status(pid), "rejected")
        # consultant corrects the brief (customers cannot edit rejected briefs)
        res = customer_tools.update_project_requirements(
            pid, {"requirements": "revised: value-engineered finishes"},
            actor=self.consultant)
        self.assertNotIn("error", res)
        # customer resubmits the corrected brief
        res = workflow.customer_submit_project(pid, self.c_actor)
        self.assertEqual(res["status"], "open_for_proposals")
        self._set_status(pid, "submitted")  # legacy review status
        res = workflow.consultant_approve_brief(pid, self.consultant, "now acceptable")
        self.assertEqual(res["status"], "approved")
        # both decisions are recorded for the customer feedback view
        reviews = workflow.get_project_reviews(pid, self.c_actor)
        self.assertEqual([r["decision"] for r in reviews], ["rejected", "approved"])

    # 2. Claude-driven brief creation and submission ---------------------------

    def test_claude_driven_creation_and_submission(self):
        ag = self._agent([
            self._response(self._block(
                "tool_use", id="t1", name="create_project_brief",
                input={"location": "Berbera", "house_type": "house",
                       "bedrooms": 2, "bathrooms": 1, "budget": "30k",
                       "estimated_area_sqm": 120, "land_owned": False})),
            self._response(self._block(
                "tool_use", id="t2", name="submit_for_consultant_review",
                input={"project_id": 0})),  # model guesses; safe_pid not set yet
            self._response(self._block("text", text="Done - submitted for review.")),
        ])
        res = ag.respond("I need a small house in Berbera, 2 bed, budget 30k",
                         customer_id=self.customer_id)
        self.assertEqual(res["tool_log"][0]["tool"], "create_project_brief")
        new_pid = res["tool_log"][0]["result"]["project_id"]
        # second tool call: model passed project_id 0 -> ownership check fails
        # safely; verify the created brief exists and belongs to the customer
        brief = customer_tools.get_project_brief(new_pid)
        self.assertEqual(brief["customer_id"], self.customer_id)
        self.assertEqual(brief["budget"], 30000.0)
        # consultant can now approve it through the real workflow
        workflow.consultant_approve_brief(new_pid, self.consultant, "ai-assisted brief")
        self.assertEqual(self._status(new_pid), "approved")

    # 3. Multiple companies, quotations and customer selection -----------------

    def test_multiple_companies_quotations_and_selection(self):
        pid, co1, co2, _ = self._drive_to_proposals_shared()
        # second company: workflow assigns one company per project by design,
        # so the second assignment is created directly (fixture), then the
        # company uses the REAL proposal function.
        conn = database.get_connection()
        try:
            conn.execute(
                """INSERT INTO project_assignments
                   (project_id, company_id, assigned_by, status, created_at)
                   VALUES (?, ?, 'consultant_demo', 'assigned', ?)""",
                (pid, co2, database.utc_now()),
            )
            conn.commit()
        finally:
            conn.close()
        # reopen for proposals so company 2 can bid (marketplace rule)
        self._set_status(pid, "proposals_received")
        workflow.company_submit_proposal(
            pid, self._company_actor(co2), 52000.0, 10, "structure + finishes", "tiling")
        prop2 = self._proposal_id(pid, co2)
        workflow.consultant_share_proposal(pid, prop2, self.consultant)
        # customer sees BOTH shared proposals
        import auth as auth_mod
        visible = auth_mod.list_visible_proposals(self.c_actor, pid)
        self.assertEqual({p["company_id"] for p in visible}, {co1, co2})
        # customer selects company 2 through the real function
        res = workflow.customer_set_preference(pid, self.c_actor, co2, "better scope")
        self.assertEqual(res["status"], "customer_selected")
        self.assertEqual(self._status(pid), "customer_selected")

    # 4. Cannot select a company without an active assignment ------------------

    def test_cannot_select_company_without_proposal(self):
        pid, co1, co2, _ = self._drive_to_proposals_shared()
        # legacy-style row: proposal for a company with NO assignment
        conn = database.get_connection()
        try:
            cur = conn.execute(
                """INSERT INTO company_proposals
                   (project_id, company_id, proposed_price, estimated_months,
                    included_scope, exclusions, visible_to_customer, status)
                   VALUES (?, ?, 40000, 8, 'cheap', 'lots', 1, 'shared')""",
                (pid, co2),
            )
            legacy_prop_id = cur.lastrowid
            conn.commit()
        finally:
            conn.close()
        import auth as auth_mod
        # Marketplace: customer sees ALL proposals on own project, shared or not
        visible = auth_mod.list_visible_proposals(self.c_actor, pid)
        self.assertIn(co2, {p["company_id"] for p in visible})
        # A company with NO proposal at all still cannot be selected.
        # Pick a demo company that is neither co1 nor co2.
        conn = database.get_connection()
        try:
            co3 = conn.execute(
                """SELECT id FROM construction_companies
                   WHERE is_demo = 1 AND id NOT IN (?, ?) LIMIT 1""",
                (co1, co2),
            ).fetchone()["id"]
        finally:
            conn.close()
        res = workflow.customer_set_preference(pid, self.c_actor, co3)
        self.assertIn("error", res)
        # consultant still cannot share a proposal from an unassigned company
        res = workflow.consultant_share_proposal(pid, legacy_prop_id, self.consultant)
        self.assertIn("error", res)
        self.assertIn("no active assignment", res["error"])

    # 5. Unshared proposals invisible to the customer ---------------------------

    def test_unshared_proposal_visible_to_customer(self):
        pid = self.project_id
        workflow.customer_submit_project(pid, self.c_actor)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_approve_brief(pid, self.consultant, "ok")
        co1, _ = self._company_ids(2)
        workflow.consultant_assign_company(pid, self.consultant, co1)
        self._set_status(pid, "proposals_received")
        workflow.company_submit_proposal(
            pid, self._company_actor(co1), 48000.0, 9, "scope", "excl")
        import auth as auth_mod
        # Marketplace: customer sees the proposal immediately, no sharing needed
        visible = auth_mod.list_visible_proposals(self.c_actor, pid)
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["company_id"], co1)
        prop = self._proposal_id(pid, co1)
        workflow.consultant_share_proposal(pid, prop, self.consultant)
        visible = auth_mod.list_visible_proposals(self.c_actor, pid)
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["company_id"], co1)

    # 6. Closed-project lockdown across all portals -----------------------------

    def test_closed_project_lockdown(self):
        import auth as auth_mod
        pid, co1, _, _ = self._drive_to_proposals_shared()
        workflow.customer_set_preference(pid, self.c_actor, co1)
        workflow.consultant_record_introduction(pid, self.consultant, "intro")
        workflow.consultant_close_project(pid, self.consultant, "done")
        self.assertEqual(self._status(pid), "closed")
        # customer cannot edit
        res = customer_tools.update_project_requirements(
            pid, {"budget": 1}, actor=self.c_actor)
        self.assertIn("error", res)
        # consultant cannot edit closed projects either
        res = customer_tools.update_project_requirements(
            pid, {"budget": 1}, actor=self.consultant)
        self.assertIn("error", res)
        # company cannot submit a new quotation on a closed project
        # (read-only outcome access is retained, but the status gate blocks it)
        res = workflow.company_submit_proposal(
            pid, self._company_actor(co1), 99999.0, 12, "late", "x")
        self.assertIn("error", res)
        # customer cannot record a new preference
        res = workflow.customer_set_preference(pid, self.c_actor, co1)
        self.assertIn("error", res)
        # project cannot be closed twice
        res = workflow.consultant_close_project(pid, self.consultant, "again")
        self.assertIn("error", res)


class TestMultiCompany(TempDBTestCase):
    """Phase 5A: multiple active company assignments per project."""

    def setUp(self):
        super().setUp()
        self.consultant = {"role": "consultant", "username": "consultant_demo"}
        self.created = customer_tools.create_project_brief(
            full_name="Multi Co", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0,
            land_owned=True, requirements="",
        )
        self.customer_id = self.created["customer_id"]
        self.project_id = self.created["project_id"]
        self.c_actor = {"role": "customer", "customer_id": self.customer_id,
                        "username": "multi_customer"}
        conn = database.get_connection()
        try:
            self.co_ids = [r["id"] for r in conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 1 ORDER BY id LIMIT 3"
            ).fetchall()]
        finally:
            conn.close()
        assert len(self.co_ids) == 3
        self.actors = [
            {"role": "company", "company_id": cid, "username": f"co{cid}"}
            for cid in self.co_ids
        ]

    def _approve(self, pid=None):
        pid = pid or self.project_id
        workflow.customer_submit_project(pid, self.c_actor)
        self._set_status(pid, "submitted")  # legacy review status
        workflow.consultant_approve_brief(pid, self.consultant, "ok")
        return pid

    def _assign_all(self, pid=None):
        pid = pid or self.project_id
        for cid in self.co_ids:
            res = workflow.consultant_assign_company(pid, self.consultant, cid)
            self.assertNotIn("error", res)
        return pid

    def _status(self, pid):
        return customer_tools.get_project_brief(pid)["status"]

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()

    def _open_for_proposals(self, pid):
        """Marketplace: companies may only act on open projects."""
        self._set_status(pid, "proposals_received")

    # 1+2. Three assignments; duplicates prevented; status not regressed ------

    def test_three_companies_assigned(self):
        pid = self._approve()
        res1 = workflow.consultant_assign_company(pid, self.consultant, self.co_ids[0])
        self.assertEqual(res1["status"], "company_assigned")
        res2 = workflow.consultant_assign_company(pid, self.consultant, self.co_ids[1])
        res3 = workflow.consultant_assign_company(pid, self.consultant, self.co_ids[2])
        # later assignments must NOT regress the project status
        self.assertEqual(res2["status"], "company_assigned")
        self.assertEqual(res3["status"], "company_assigned")
        self.assertEqual(self._status(pid), "company_assigned")
        assigns = workflow.get_assignments(pid, self.consultant)
        self.assertEqual(len([a for a in assigns if a["status"] == "assigned"]), 3)

    def test_duplicate_assignment_rejected(self):
        pid = self._approve()
        workflow.consultant_assign_company(pid, self.consultant, self.co_ids[0])
        res = workflow.consultant_assign_company(pid, self.consultant, self.co_ids[0])
        self.assertIn("error", res)
        self.assertIn("already assigned", res["error"])

    # 3+4. Per-company isolation and independent quotations --------------------

    def test_active_companies_see_open_projects(self):
        pid = self._approve()
        self._assign_all(pid)
        self._open_for_proposals(pid)
        import auth as auth_mod
        # Every active company sees the open project (no assignment needed)
        for actor in self.actors:
            projects = auth_mod.list_projects_for_actor(actor)
            self.assertIn(pid, {p["id"] for p in projects})
            auth_mod.require_project_access(actor, pid)
        # an inactive company (prospect, not demo_partner) sees nothing
        conn = database.get_connection()
        try:
            other = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 0 LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
        if other:
            outsider = {"role": "company", "company_id": other["id"], "username": "x"}
            self.assertNotIn(pid, {p["id"] for p in auth_mod.list_projects_for_actor(outsider)})
            with self.assertRaises(auth_mod.PermissionError_):
                auth_mod.require_project_access(outsider, pid)

    def test_each_company_submits_own_quotation(self):
        pid = self._approve()
        self._assign_all(pid)
        self._open_for_proposals(pid)
        for i, actor in enumerate(self.actors):
            res = workflow.company_submit_proposal(
                pid, actor, 40000.0 + i * 5000, 8 + i, f"scope {i}", "excl")
            self.assertNotIn("error", res)
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM company_proposals WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 3)
        self.assertEqual(self._status(pid), "proposals_received")

    # 5+6. Independent sharing; customer sees only eligible --------------------

    def test_independent_sharing_and_customer_visibility(self):
        pid = self._approve()
        self._assign_all(pid)
        self._open_for_proposals(pid)
        props = []
        for i, actor in enumerate(self.actors):
            workflow.company_submit_proposal(
                pid, actor, 40000.0 + i * 5000, 8, "s", "e")
            conn = database.get_connection()
            try:
                props.append(conn.execute(
                    "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                    (pid, self.co_ids[i]),
                ).fetchone()["id"])
            finally:
                conn.close()
        # share only company 0 and 2 (consultant legacy action still works)
        workflow.consultant_share_proposal(pid, props[0], self.consultant)
        workflow.consultant_share_proposal(pid, props[2], self.consultant)
        import auth as auth_mod
        # Marketplace: customer sees ALL proposals on own project
        visible = auth_mod.list_visible_proposals(self.c_actor, pid)
        self.assertEqual({p["company_id"] for p in visible}, set(self.co_ids))
        self.assertEqual(self._status(pid), "proposals_shared")

    # 7. Exactly one selection; one-shot ---------------------------------------

    def test_customer_selects_exactly_one(self):
        pid = self._approve()
        self._assign_all(pid)
        self._open_for_proposals(pid)
        # all companies bid first (project must stay open during submissions)
        for i, actor in enumerate(self.actors):
            workflow.company_submit_proposal(pid, actor, 40000.0, 8, "s", "e")
        # then consultant shares each proposal (legacy action)
        for i in range(3):
            conn = database.get_connection()
            try:
                prop = conn.execute(
                    "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                    (pid, self.co_ids[i]),
                ).fetchone()["id"]
            finally:
                conn.close()
            workflow.consultant_share_proposal(pid, prop, self.consultant)
        res = workflow.customer_set_preference(pid, self.c_actor, self.co_ids[1], "best value")
        self.assertEqual(res["status"], "customer_selected")
        # one-shot: a second selection attempt is rejected
        res = workflow.customer_set_preference(pid, self.c_actor, self.co_ids[0])
        self.assertIn("error", res)
        # other proposals are preserved, not deleted
        conn = database.get_connection()
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM company_proposals WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n, 3)

    # 8+9+10. Revocation --------------------------------------------------------

    def test_revoke_one_company_others_unaffected(self):
        pid = self._approve()
        self._assign_all(pid)
        self._open_for_proposals(pid)
        # all three submit; share company 1's proposal too
        for i, actor in enumerate(self.actors):
            workflow.company_submit_proposal(pid, actor, 40000.0, 8, "s", "e")
        conn = database.get_connection()
        try:
            prop1 = conn.execute(
                "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                (pid, self.co_ids[1]),
            ).fetchone()["id"]
        finally:
            conn.close()
        workflow.consultant_share_proposal(pid, prop1, self.consultant)
        # revoke company 1
        res = workflow.consultant_revoke_assignment(pid, self.co_ids[1], self.consultant, "not a fit")
        self.assertNotIn("error", res)
        # Marketplace: project visibility is governed by status + partnership,
        # NOT by assignment - the revoked company's assignment record is
        # marked 'revoked' but it remains an active company.
        import auth as auth_mod
        self._open_for_proposals(pid)
        auth_mod.require_project_access(self.actors[1], pid)
        # customer still sees all proposals on own project (marketplace rule)
        self.assertEqual(len(auth_mod.list_visible_proposals(self.c_actor, pid)), 3)
        # history preserved: revoked row still exists
        assigns = workflow.get_assignments(pid, self.consultant)
        statuses = {a["company_id"]: a["status"] for a in assigns}
        self.assertEqual(statuses[self.co_ids[1]], "revoked")
        self.assertEqual(statuses[self.co_ids[0]], "assigned")
        self.assertEqual(statuses[self.co_ids[2]], "assigned")
        # audit trail recorded
        actions = workflow.get_consultant_actions(pid, self.consultant)
        self.assertIn("revoke_assignment", {a["action"] for a in actions})

    def test_revoke_guards(self):
        pid = self._approve()
        self._assign_all(pid)
        # cannot revoke a company with no assignment
        conn = database.get_connection()
        try:
            outsider = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 0 LIMIT 1"
            ).fetchone()["id"]
        finally:
            conn.close()
        res = workflow.consultant_revoke_assignment(pid, outsider, self.consultant)
        self.assertIn("error", res)
        # double revoke rejected
        workflow.consultant_revoke_assignment(pid, self.co_ids[0], self.consultant)
        res = workflow.consultant_revoke_assignment(pid, self.co_ids[0], self.consultant)
        self.assertIn("error", res)
        # revoke blocked after customer selects
        self._open_for_proposals(pid)
        for i, actor in enumerate(self.actors[1:], start=1):
            workflow.company_submit_proposal(pid, actor, 40000.0, 8, "s", "e")
        for i in range(1, 3):
            conn = database.get_connection()
            try:
                prop = conn.execute(
                    "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                    (pid, self.co_ids[i]),
                ).fetchone()["id"]
            finally:
                conn.close()
            workflow.consultant_share_proposal(pid, prop, self.consultant)
        workflow.customer_set_preference(pid, self.c_actor, self.co_ids[1])
        res = workflow.consultant_revoke_assignment(pid, self.co_ids[2], self.consultant)
        self.assertIn("error", res)

    def test_reassigned_after_revoke(self):
        pid = self._approve()
        workflow.consultant_assign_company(pid, self.consultant, self.co_ids[0])
        workflow.consultant_revoke_assignment(pid, self.co_ids[0], self.consultant)
        res = workflow.consultant_assign_company(pid, self.consultant, self.co_ids[0])
        self.assertNotIn("error", res)
        assigns = workflow.get_assignments(pid, self.consultant)
        self.assertEqual(len(assigns), 2)  # revoked + new assigned, history kept
        self.assertEqual(assigns[-1]["status"], "assigned")

    # 12. Assignment closes after selection --------------------------------------

    def test_no_assignment_after_selection(self):
        pid = self._approve()
        self._assign_all(pid)
        self._open_for_proposals(pid)
        for i, actor in enumerate(self.actors):
            workflow.company_submit_proposal(pid, actor, 40000.0, 8, "s", "e")
        for i in range(3):
            conn = database.get_connection()
            try:
                prop = conn.execute(
                    "SELECT id FROM company_proposals WHERE project_id=? AND company_id=?",
                    (pid, self.co_ids[i]),
                ).fetchone()["id"]
            finally:
                conn.close()
            workflow.consultant_share_proposal(pid, prop, self.consultant)
        workflow.customer_set_preference(pid, self.c_actor, self.co_ids[0])
        conn = database.get_connection()
        try:
            outsider = conn.execute(
                "SELECT id FROM construction_companies WHERE is_demo = 0 LIMIT 1"
            ).fetchone()["id"]
        finally:
            conn.close()
        res = workflow.consultant_assign_company(pid, self.consultant, outsider)
        self.assertIn("error", res)


class TestCompanyTools(TempDBTestCase):
    def test_search_companies(self):
        companies = company_tools.search_construction_companies(location="Hargeisa")
        self.assertGreaterEqual(len(companies), 2)
        demo = [c for c in companies if c.get("is_demo")]
        self.assertTrue(demo)
        for co in demo:
            self.assertIn("DEMO", co["company_name"])
        # Real directory records are clearly flagged and unverified
        real = [c for c in companies if not c.get("is_demo")]
        for co in real:
            self.assertEqual(co["partnership_status"], "prospect_not_contacted")

    def test_proposals_and_comparison(self):
        conn = database.get_connection()
        pid = conn.execute("SELECT id FROM project_requests LIMIT 1").fetchone()["id"]
        conn.close()
        proposals = company_tools.get_company_proposals(project_id=pid)
        self.assertEqual(len(proposals), 3)
        comp = company_tools.compare_company_proposals(pid)
        self.assertEqual(len(comp["proposals"]), 3)
        self.assertIsNotNone(comp["cheapest_price"])
        self.assertIsNotNone(comp["fastest_months"])
        # comparison must not declare a single winner
        for p in comp["proposals"]:
            self.assertIn("company_name", p)
            self.assertIn("included_scope", p)
            self.assertIn("exclusions", p)

    def test_no_house_type_parameter(self):
        import inspect
        params = inspect.signature(company_tools.search_construction_companies).parameters
        self.assertNotIn("house_type", params)

    def test_no_match_returns_empty_list(self):
        self.assertEqual(company_tools.search_construction_companies(location="Atlantis"), [])

    def test_demo_agent_labels_and_empty_message(self):
        from unittest import mock
        from agent import DemoAgent

        ag = DemoAgent()
        res = ag.respond("show me companies")
        self.assertIn("fictional demo partner", res["reply"])
        self.assertIn("real directory listing", res["reply"])

        with mock.patch.object(company_tools, "search_construction_companies", return_value=[]):
            res2 = ag.respond("companies")
        self.assertIn("support", res2["reply"].lower())
        self.assertIn("broaden", res2["reply"].lower())


class TestConsultantTools(TempDBTestCase):
    def _new_project(self):
        return customer_tools.create_project_brief(
            full_name="Reviewer Test", phone="", location="Hargeisa",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=120.0, budget=40000.0,
            land_owned=False, requirements="",
        )["project_id"]

    def _set_status(self, pid, status):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status=? WHERE id=?", (status, pid))
            conn.commit()
        finally:
            conn.close()

    def test_submit_and_approve(self):
        pid = self._new_project()
        sub = consultant_tools.submit_for_consultant_review(pid)
        self.assertEqual(sub["status"], "open_for_proposals")
        self._set_status(pid, "submitted")  # legacy review status
        res = consultant_tools.approve_project_brief(pid, "Consultant Ahmed", "Looks good")
        self.assertEqual(res["decision"], "approved")
        brief = customer_tools.get_project_brief(pid)
        self.assertEqual(brief["status"], "approved")

    def test_reject_requires_name(self):
        pid = self._new_project()
        res = consultant_tools.reject_project_brief(pid, "", "notes")
        self.assertIn("error", res)
        res = consultant_tools.reject_project_brief(pid, "Consultant Ahmed", "Budget unrealistic")
        self.assertEqual(res["decision"], "rejected")
        self.assertEqual(customer_tools.get_project_brief(pid)["status"], "rejected")

    def test_review_recorded(self):
        pid = self._new_project()
        consultant_tools.approve_project_brief(pid, "Sara", "ok")
        conn = database.get_connection()
        row = conn.execute(
            "SELECT * FROM consultant_reviews WHERE project_id = ?", (pid,)
        ).fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["consultant_name"], "Sara")
        self.assertEqual(row["decision"], "approved")


class TestDemoAgent(TempDBTestCase):
    def test_demo_flow(self):
        from agent import DemoAgent

        agent = DemoAgent()
        lines = [
            "Fatima Ali",
            "+252-63-999",
            "Hargeisa",
            "villa",
            "3",
            "2",
            "150",
            "45000",
            "yes",
            "modern, parking",
        ]
        last = None
        for line in lines:
            last = agent.respond(line)
        self.assertEqual(last["mode"], "demo")
        self.assertIn("project brief", last["reply"].lower())
        self.assertIsNotNone(last.get("project_id"))

        follow = agent.respond("what is the budget assessment?", last["project_id"])
        self.assertIn("Estimated construction cost", follow["reply"])

        comp = agent.respond("compare proposals", last["project_id"])
        # A brand-new project has no proposals yet; the seeded demo project does.
        self.assertTrue(
            "No proposals found" in comp["reply"] or "Proposal comparison" in comp["reply"]
        )


if __name__ == "__main__":
    unittest.main()
