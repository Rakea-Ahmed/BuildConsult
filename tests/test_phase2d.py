"""Phase 2d tests: BuildConsult AI comparison engine.

Claude is mocked - no network calls. Covers ownership, snapshots,
immutability, deterministic facts, validation, persistence and errors.
"""

import json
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


def _report():
    """A minimal valid Claude report containing every required section."""
    return "\n".join([
        "# Executive Summary",
        "Proposal ids 1 and 2 compared.",
        "## Original Customer Requirements",
        "Villa in Hargeisa, 3 bed, budget 50000.",
        "## Side-by-Side Proposal Comparison",
        "| Proposal | Price | Months |",
        "## Budget Analysis",
        "Proposal 1 is within budget; proposal 2 exceeds it.",
        "## Land Suitability Analysis",
        "No land details supplied - missing information.",
        "## Construction Scope Comparison",
        "Scope differs between proposals.",
        "## Timeline Comparison",
        "9 vs 12 months.",
        "## Strengths of Each Proposal",
        "Each has trade-offs.",
        "## Weaknesses and Limitations",
        "Missing materials specs.",
        "## Missing Information and Risks",
        "Land and materials unspecified.",
        "## Questions the Customer Should Ask",
        "Ask about materials and land.",
        "## Final Neutral Summary",
        "The customer decides; no winner is declared.",
    ])


class FakeMessages:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._response


class FakeClient:
    def __init__(self, response=None, error=None):
        self.messages = FakeMessages(response, error)


def _ok_client(text=None):
    return FakeClient(SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text or _report())]))


class Phase2DTestCase(unittest.TestCase):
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

    def _new_project(self, budget=50000.0):
        res = customer_tools.create_project_brief(
            full_name="P2D Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=budget, land_owned=True,
            requirements="modern finishes", customer_id=self.customer["customer_id"],
        )
        pid = res["project_id"]
        conn = database.get_connection()
        try:
            conn.execute("UPDATE project_requests SET status='open_for_proposals' WHERE id=?", (pid,))
            conn.commit()
        finally:
            conn.close()
        return pid

    def _submit(self, actor, pid, price, months=9, scope="full build", excl="landscaping"):
        return workflow.company_submit_proposal(
            pid, actor, price, months, scope, excl, "demo notes")

    def _count_comparisons(self, pid):
        conn = database.get_connection()
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM ai_comparisons WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()


class TestComparisonGeneration(Phase2DTestCase):
    def test_generates_and_persists_comparison(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        self._submit(self.company2, pid, 62000, 12)
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertNotIn("error", res)
        self.assertEqual(res["proposal_count"], 2)
        self.assertEqual(self._count_comparisons(pid), 1)
        saved = comparison.get_comparison(res["comparison_id"], self.customer)
        self.assertEqual(saved["project_id"], pid)
        self.assertEqual(saved["customer_id"], self.customer["customer_id"])
        self.assertIn("Executive Summary", saved["report_text"])
        self.assertEqual(len(saved["proposal_ids"]), 2)

    def test_snapshot_contains_complete_proposal_and_brief(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9, "turnkey villa", "pool")
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        saved = comparison.get_comparison(res["comparison_id"], self.customer)
        snap = saved["proposals_snapshot"]
        # original brief preserved
        self.assertEqual(snap["project_brief"]["id"], pid)
        self.assertEqual(snap["project_brief"]["budget"], 50000.0)
        self.assertEqual(snap["project_brief"]["house_type"], "villa")
        # complete proposal fields preserved
        p = snap["proposals"][0]
        for field in ("proposal_id", "company_id", "company_name",
                      "proposed_price", "estimated_months", "included_scope",
                      "exclusions", "proposal_notes", "status"):
            self.assertIn(field, p)
        self.assertEqual(p["included_scope"], "turnkey villa")
        self.assertEqual(p["proposal_notes"], "demo notes")
        # deterministic facts included
        self.assertIn("deterministic_facts", snap)

    def test_budget_facts_computed_deterministically(self):
        pid = self._new_project(budget=50000.0)
        self._submit(self.company1, pid, 48000, 9)   # within budget
        self._submit(self.company2, pid, 62000, 12)  # over budget
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        saved = comparison.get_comparison(res["comparison_id"], self.customer)
        facts = saved["proposals_snapshot"]["deterministic_facts"]
        self.assertEqual(len(facts["within_budget"]), 1)
        self.assertEqual(len(facts["over_budget"]), 1)
        self.assertEqual(facts["over_budget"][0]["difference_vs_budget"], 12000.0)
        self.assertIn("price_spread", facts)
        self.assertIn("cheapest_proposal_id", facts)
        self.assertIn("fastest_proposal_id", facts)

    def test_missing_information_detected(self):
        pid = self._new_project()
        # proposal with no notes and no exclusions content beyond default
        self._submit(self.company1, pid, 48000, 9, "scope only", "")
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        saved = comparison.get_comparison(res["comparison_id"], self.customer)
        facts = saved["proposals_snapshot"]["deterministic_facts"]
        # exclusions empty string counts as missing
        self.assertTrue(facts["missing_fields_by_proposal"])


class TestImmutabilityAndHistory(Phase2DTestCase):
    def test_previous_comparison_immutable_after_proposal_edit(self):
        pid = self._new_project()
        sub = self._submit(self.company1, pid, 48000, 9)
        r1 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        old = comparison.get_comparison(r1["comparison_id"], self.customer)
        old_price = old["proposals_snapshot"]["proposals"][0]["proposed_price"]
        # company edits its proposal
        workflow.company_submit_proposal(
            pid, self.company1, 99999.0, 9, "changed scope", "changed excl")
        # old report unchanged
        old2 = comparison.get_comparison(r1["comparison_id"], self.customer)
        self.assertEqual(
            old2["proposals_snapshot"]["proposals"][0]["proposed_price"], old_price)
        self.assertEqual(old2["report_text"], old["report_text"])
        # new comparison reflects the edit
        r2 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        new = comparison.get_comparison(r2["comparison_id"], self.customer)
        self.assertEqual(
            new["proposals_snapshot"]["proposals"][0]["proposed_price"], 99999.0)
        self.assertNotEqual(r1["comparison_id"], r2["comparison_id"])
        self.assertEqual(self._count_comparisons(pid), 2)

    def test_recomparison_after_new_proposal(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        r1 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertEqual(r1["proposal_count"], 1)
        self._submit(self.company2, pid, 55000, 10)
        r2 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertEqual(r2["proposal_count"], 2)
        self.assertEqual(self._count_comparisons(pid), 2)
        # history lists both, newest first
        history = comparison.list_comparisons(pid, self.customer)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["id"], r2["comparison_id"])
        self.assertEqual(history[1]["id"], r1["comparison_id"])

    def test_no_stale_reuse_each_call_is_fresh(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        comparison.generate_comparison(pid, self.customer, client=_ok_client())
        comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertEqual(self._count_comparisons(pid), 2)


class TestAccessControl(Phase2DTestCase):
    def test_other_customer_cannot_generate(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        other = customer_tools.create_project_brief(
            full_name="Other", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        other_actor = {"role": "customer", "customer_id": other["customer_id"],
                       "username": "other"}
        with self.assertRaises(auth.PermissionError_):
            comparison.generate_comparison(pid, other_actor, client=_ok_client())
        self.assertEqual(self._count_comparisons(pid), 0)

    def test_no_proposals_returns_error(self):
        pid = self._new_project()
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertIn("error", res)
        self.assertEqual(self._count_comparisons(pid), 0)

    def test_cross_customer_cannot_read_comparison(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        other = customer_tools.create_project_brief(
            full_name="Other2", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        other_actor = {"role": "customer", "customer_id": other["customer_id"],
                       "username": "other2"}
        with self.assertRaises(auth.PermissionError_):
            comparison.get_comparison(res["comparison_id"], other_actor)
        with self.assertRaises(auth.PermissionError_):
            comparison.list_comparisons(pid, other_actor)

    def test_consultant_cannot_generate_or_read(self):
        # Phase 3C: comparisons are customer-only; consultant access removed.
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        with self.assertRaises(auth.PermissionError_):
            comparison.generate_comparison(pid, self.consultant, client=_ok_client())
        self.assertEqual(self._count_comparisons(pid), 0)
        # even a report generated by the customer is invisible to consultants
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        with self.assertRaises(auth.PermissionError_):
            comparison.get_comparison(res["comparison_id"], self.consultant)
        with self.assertRaises(auth.PermissionError_):
            comparison.list_comparisons(pid, self.consultant)


class TestAIValidationAndErrors(Phase2DTestCase):
    def test_comparison_requests_enough_output_tokens(self):
        client = _ok_client()
        comparison._call_claude("test prompt", client=client)
        self.assertGreaterEqual(client.messages.calls[0]["max_tokens"], 8192)

    def test_invalid_response_not_saved(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        bad = FakeClient(SimpleNamespace(
            content=[SimpleNamespace(type="text", text="This report lacks sections.")]))
        res = comparison.generate_comparison(pid, self.customer, client=bad)
        self.assertIn("error", res)
        self.assertIn("validation", res["error"])
        self.assertEqual(self._count_comparisons(pid), 0)

    def test_empty_response_not_saved(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        empty = FakeClient(SimpleNamespace(
            content=[SimpleNamespace(type="text", text="   ")]))
        res = comparison.generate_comparison(pid, self.customer, client=empty)
        self.assertIn("error", res)
        self.assertEqual(self._count_comparisons(pid), 0)

    def test_api_failure_returns_error_and_saves_nothing(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        failing = FakeClient(error=RuntimeError("connection refused"))
        res = comparison.generate_comparison(pid, self.customer, client=failing)
        self.assertIn("error", res)
        self.assertIn("Claude API request failed", res["error"])
        self.assertIn("Could not reach", res["error"])
        self.assertEqual(self._count_comparisons(pid), 0)

    def test_missing_api_key_returns_clear_error(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9)
        old_key = comparison.agent.ANTHROPIC_API_KEY
        comparison.agent.ANTHROPIC_API_KEY = ""
        try:
            res = comparison.generate_comparison(pid, self.customer)  # no client
        finally:
            comparison.agent.ANTHROPIC_API_KEY = old_key
        self.assertIn("error", res)
        self.assertIn("ANTHROPIC_API_KEY", res["error"])
        self.assertEqual(self._count_comparisons(pid), 0)

    def test_prompt_contains_brief_proposals_and_facts(self):
        pid = self._new_project()
        self._submit(self.company1, pid, 48000, 9, "turnkey villa", "pool")
        client = _ok_client()
        comparison.generate_comparison(pid, self.customer, client=client)
        prompt = client.messages.calls[0]["messages"][0]["content"]
        self.assertIn("Hargeisa", prompt)
        self.assertIn("turnkey villa", prompt)
        self.assertIn("deterministic facts", prompt.lower())
        system = client.messages.calls[0]["system"]
        self.assertIn("Do not declare a winning company", system)
        self.assertIn("COMPANY CLAIMS", system)


if __name__ == "__main__":
    unittest.main()
