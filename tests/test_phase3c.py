"""Phase 3C tests: customer AI comparison UI + tightened authorization.

Backend: comparison engine is reused unchanged except authorization is now
customer-owner-only. UI: AppTest verifies the section renders in the real
customer portal.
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


class Phase3CTestCase(unittest.TestCase):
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
        assert all([self.consultant, self.customer, self.company1, self.company2])

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()

    def _new_project(self):
        return customer_tools.create_project_brief(
            full_name="P3C Customer", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="test", customer_id=self.customer["customer_id"],
        )["project_id"]

    def _open_project(self):
        pid = self._new_project()
        res = workflow.customer_submit_project(pid, self.customer)
        assert res["status"] == "open_for_proposals"
        return pid

    def _submit(self, company, pid, price=48000, months=9):
        return workflow.company_submit_proposal(
            pid, company, price, months, "full build", "landscaping")

    def _count(self, pid):
        conn = database.get_connection()
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM ai_comparisons WHERE project_id=?", (pid,)
            ).fetchone()[0]
        finally:
            conn.close()


class TestComparisonAuthorization(Phase3CTestCase):
    def test_owner_can_generate_list_get(self):
        pid = self._open_project()
        self._submit(self.company1, pid)
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertNotIn("error", res)
        self.assertEqual(len(comparison.list_comparisons(pid, self.customer)), 1)
        comp = comparison.get_comparison(res["comparison_id"], self.customer)
        self.assertEqual(comp["project_id"], pid)

    def test_company_cannot_generate_list_or_get(self):
        pid = self._open_project()
        self._submit(self.company1, pid)
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        for fn in (
            lambda: comparison.generate_comparison(pid, self.company1, client=_ok_client()),
            lambda: comparison.list_comparisons(pid, self.company1),
            lambda: comparison.get_comparison(res["comparison_id"], self.company1),
        ):
            with self.assertRaises(auth.PermissionError_):
                fn()

    def test_consultant_cannot_generate_list_or_get(self):
        pid = self._open_project()
        self._submit(self.company1, pid)
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        for fn in (
            lambda: comparison.generate_comparison(pid, self.consultant, client=_ok_client()),
            lambda: comparison.list_comparisons(pid, self.consultant),
            lambda: comparison.get_comparison(res["comparison_id"], self.consultant),
        ):
            with self.assertRaises(auth.PermissionError_):
                fn()

    def test_other_customer_cannot_access(self):
        pid = self._open_project()
        self._submit(self.company1, pid)
        res = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        other = customer_tools.create_project_brief(
            full_name="Other", phone="", location="Berbera",
            house_type="house", bedrooms=2, bathrooms=1,
            estimated_area_sqm=100.0, budget=30000.0,
            land_owned=False, requirements="",
        )
        other_actor = {"role": "customer", "customer_id": other["customer_id"],
                       "username": "other"}
        for fn in (
            lambda: comparison.generate_comparison(pid, other_actor, client=_ok_client()),
            lambda: comparison.list_comparisons(pid, other_actor),
            lambda: comparison.get_comparison(res["comparison_id"], other_actor),
        ):
            with self.assertRaises(auth.PermissionError_):
                fn()

    def test_invalid_project_rejected(self):
        with self.assertRaises(auth.PermissionError_):
            comparison.generate_comparison(999999, self.customer, client=_ok_client())
        with self.assertRaises(auth.PermissionError_):
            comparison.list_comparisons(999999, self.customer)


class TestComparisonImmutability(Phase3CTestCase):
    def test_new_proposals_create_separate_immutable_reports(self):
        pid = self._open_project()
        self._submit(self.company1, pid, 48000, 9)
        r1 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        old = comparison.get_comparison(r1["comparison_id"], self.customer)
        # new proposal arrives -> customer may generate again
        self._submit(self.company2, pid, 55000, 10)
        r2 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        self.assertNotEqual(r1["comparison_id"], r2["comparison_id"])
        self.assertEqual(r2["proposal_count"], 2)
        # old report untouched
        old2 = comparison.get_comparison(r1["comparison_id"], self.customer)
        self.assertEqual(old2["report_text"], old["report_text"])
        self.assertEqual(len(old2["proposals_snapshot"]["proposals"]), 1)
        # history newest-first, both preserved
        history = comparison.list_comparisons(pid, self.customer)
        self.assertEqual([h["id"] for h in history], [r2["comparison_id"], r1["comparison_id"]])

    def test_generation_error_preserves_previous_reports(self):
        pid = self._open_project()
        self._submit(self.company1, pid)
        r1 = comparison.generate_comparison(pid, self.customer, client=_ok_client())
        bad = SimpleNamespace(
            messages=SimpleNamespace(
                create=lambda **kw: SimpleNamespace(
                    content=[SimpleNamespace(type="text", text="no sections")])))
        res = comparison.generate_comparison(pid, self.customer, client=bad)
        self.assertIn("error", res)
        self.assertEqual(self._count(pid), 1)
        self.assertEqual(
            comparison.get_comparison(r1["comparison_id"], self.customer)["report_text"],
            comparison.get_comparison(r1["comparison_id"], self.customer)["report_text"])


class TestComparisonUI(unittest.TestCase):
    """AppTest against the real app: the section renders for a customer."""

    APP = Path(__file__).resolve().parent.parent / "app.py"

    def _login_customer(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(self.APP), default_timeout=60)
        at.run()
        assert not at.exception
        at.button(key="role_customer").click().run()
        at.text_input[0].set_value("customer_demo")
        at.text_input[1].set_value("demo123")
        at.button(key="FormSubmitter:login_form-Sign in").click().run()
        assert at.session_state.get("user", {}).get("role") == "customer"
        return at

    def test_comparison_section_renders_on_proposals_page(self):
        at = self._login_customer()
        # navigate to Proposals & Decision via the sidebar radio
        at.radio[0].set_value("Proposals & Decision").run()
        assert not at.exception
        text = " ".join(m.value for m in at.markdown) + " ".join(
            s.value for s in at.subheader) + " ".join(t.value for t in at.title)
        self.assertIn("AI Proposal Comparison", text)


if __name__ == "__main__":
    unittest.main()
