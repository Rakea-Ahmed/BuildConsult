"""Phase 3 final tests: company & consultant registration, pending-approval
authorization, and clean AI chat rendering (no avatars / sender labels)."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth
import database
import workflow

PATCHED = (auth, workflow)

COMPANY_KW = dict(
    company_name="Test Builders Ltd",
    contact_name="Ahmed Omar",
    email="ahmed@testbuilders.so",
    phone="+252-63-1234567",
    location="Hargeisa, 26 June District",
    description="Residential construction company.",
    business_details="Villas, apartments, fit-out.",
    username="testbuilders",
    password="secret123",
)

CONSULTANT_KW = dict(
    full_name="Fartun Hassan",
    email="fartun@example.so",
    phone="+252-65-7654321",
    professional_background="Civil engineer, 10 years site management.",
    consultancy_experience="Managed 15 residential projects in Hargeisa.",
    username="fartun_c",
    password="secret123",
)


class Phase3FinalTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        self._orig = {m: m.get_connection for m in PATCHED}
        for m in PATCHED:
            m.get_connection = database.get_connection
        self.demo_consultant = auth.authenticate("consultant_demo", "demo123")
        self.demo_company = auth.authenticate("company_demo", "demo123")
        assert self.demo_consultant and self.demo_company

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()

    def _company_user(self, **over):
        kw = dict(COMPANY_KW)
        kw.update(over)
        return auth.register_company(**kw)

    def _consultant_user(self, **over):
        kw = dict(CONSULTANT_KW)
        kw.update(over)
        return auth.register_consultant(**kw)


class TestCompanyRegistration(Phase3FinalTestCase):
    def test_valid_registration(self):
        user = self._company_user()
        self.assertEqual(user["role"], "company")
        self.assertEqual(user["approval_status"], "pending")
        self.assertEqual(user["is_demo"], 0)
        self.assertIsNotNone(user["company_id"])
        # Company record is pending, NOT an approved partner
        conn = database.get_connection(self.db_path)
        try:
            co = conn.execute(
                "SELECT * FROM construction_companies WHERE id = ?",
                (user["company_id"],),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(co["partnership_status"], "pending_approval")
        self.assertEqual(co["verification_status"], "pending_review")
        self.assertEqual(co["is_demo"], 0)
        # Can sign in with the password
        self.assertIsNotNone(auth.authenticate("testbuilders", "secret123"))

    def test_password_hashed(self):
        self._company_user()
        conn = database.get_connection(self.db_path)
        try:
            row = conn.execute(
                "SELECT pin, password_hash FROM users WHERE username = 'testbuilders'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["pin"], "")
        self.assertTrue(row["password_hash"].startswith("pbkdf2$"))
        self.assertNotIn("secret123", row["password_hash"])

    def test_missing_required_fields(self):
        for field in ("company_name", "contact_name", "location",
                      "description", "business_details"):
            with self.assertRaises(auth.AuthError, msg=field):
                self._company_user(**{field: ""})

    def test_invalid_email_and_phone(self):
        with self.assertRaises(auth.AuthError):
            self._company_user(email="not-an-email")
        with self.assertRaises(auth.AuthError):
            self._company_user(phone="abc")

    def test_duplicate_username(self):
        self._company_user()
        with self.assertRaises(auth.AuthError):
            self._company_user(username="testbuilders",
                               company_name="Other Builders")

    def test_duplicate_company_name(self):
        self._company_user()
        with self.assertRaises(auth.AuthError):
            self._company_user(username="otheruser",
                               company_name="test builders ltd")  # case-insensitive

    def test_weak_password(self):
        with self.assertRaises(auth.AuthError):
            self._company_user(password="123")


class TestConsultantRegistration(Phase3FinalTestCase):
    def test_valid_registration(self):
        user = self._consultant_user()
        self.assertEqual(user["role"], "consultant")
        self.assertEqual(user["approval_status"], "pending")
        self.assertIsNone(user["customer_id"])
        self.assertIsNone(user["company_id"])
        conn = database.get_connection(self.db_path)
        try:
            row = conn.execute(
                "SELECT professional_background, consultancy_experience "
                "FROM users WHERE username = 'fartun_c'"
            ).fetchone()
        finally:
            conn.close()
        self.assertIn("Civil engineer", row["professional_background"])
        self.assertIn("15 residential", row["consultancy_experience"])
        self.assertIsNotNone(auth.authenticate("fartun_c", "secret123"))

    def test_missing_required_fields(self):
        for field in ("full_name", "professional_background",
                      "consultancy_experience"):
            with self.assertRaises(auth.AuthError, msg=field):
                self._consultant_user(**{field: ""})

    def test_invalid_email_and_phone(self):
        with self.assertRaises(auth.AuthError):
            self._consultant_user(email="bad")
        with self.assertRaises(auth.AuthError):
            self._consultant_user(phone="!!")

    def test_duplicate_username(self):
        self._consultant_user()
        with self.assertRaises(auth.AuthError):
            self._consultant_user(username="fartun_c")

    def test_password_hashed(self):
        self._consultant_user()
        conn = database.get_connection(self.db_path)
        try:
            row = conn.execute(
                "SELECT password_hash FROM users WHERE username = 'fartun_c'"
            ).fetchone()
        finally:
            conn.close()
        self.assertTrue(row["password_hash"].startswith("pbkdf2$"))


class TestPendingAuthorization(Phase3FinalTestCase):
    def test_pending_consultant_blocked_everywhere(self):
        user = self._consultant_user()
        # require_role blocks pending accounts
        with self.assertRaises(auth.PermissionError_):
            auth.require_role(user, "consultant")
        # Project visibility denied
        project = {"id": 1, "customer_id": 1}
        self.assertFalse(auth.can_view_project(user, project))
        # Cannot list pending registrations or approve
        with self.assertRaises(auth.PermissionError_):
            auth.list_pending_registrations(user)
        with self.assertRaises(auth.PermissionError_):
            auth.approve_registration(user["id"], user)
        # Workflow-level consultant actions blocked
        with self.assertRaises(auth.PermissionError_):
            workflow.list_all_companies(user)

    def test_pending_company_blocked(self):
        user = self._company_user()
        with self.assertRaises(auth.PermissionError_):
            auth.require_role(user, "company")
        with self.assertRaises(auth.PermissionError_):
            workflow.get_company_profile(user)
        project = {"id": 1, "customer_id": 1}
        self.assertFalse(auth.can_view_project(user, project))

    def test_customer_cannot_approve(self):
        customer = auth.register_customer("Cust", "cust_approve", "password1")
        pending = self._consultant_user()
        with self.assertRaises(auth.PermissionError_):
            auth.approve_registration(pending["id"], customer)
        # Still pending
        self.assertEqual(auth.get_user(pending["id"])["approval_status"], "pending")

    def test_pending_consultant_cannot_approve_others(self):
        pending = self._consultant_user()
        other = self._company_user(username="co_pending")
        with self.assertRaises(auth.PermissionError_):
            auth.approve_registration(other["id"], pending)

    def test_approved_consultant_can_approve(self):
        pending_co = self._company_user()
        pending_cons = self._consultant_user(username="cons_pending2")
        res = auth.approve_registration(pending_co["id"], self.demo_consultant)
        self.assertNotIn("error", res)
        self.assertEqual(auth.get_user(pending_co["id"])["approval_status"], "approved")
        res = auth.approve_registration(pending_cons["id"], self.demo_consultant)
        self.assertNotIn("error", res)
        self.assertEqual(auth.get_user(pending_cons["id"])["approval_status"], "approved")
        # Approved consultant can now use consultant features
        auth.require_role(auth.get_user(pending_cons["id"]), "consultant")
        # Approved company can use company role checks
        auth.require_role(auth.get_user(pending_co["id"]), "company")

    def test_approval_does_not_make_company_partner(self):
        user = self._company_user()
        auth.approve_registration(user["id"], self.demo_consultant)
        conn = database.get_connection(self.db_path)
        try:
            co = conn.execute(
                "SELECT partnership_status FROM construction_companies WHERE id = ?",
                (user["company_id"],),
            ).fetchone()
        finally:
            conn.close()
        # Login approved but partnership still pending - cannot be assigned
        self.assertEqual(co["partnership_status"], "pending_approval")
        project = {"id": 1, "status": "approved"}
        # consultant_assign_company would reject non-partner companies;
        # verify the partnership gate directly
        self.assertNotIn(co["partnership_status"], ("demo_partner", "active_partner"))

    def test_list_pending_registrations(self):
        self._company_user()
        self._consultant_user()
        pending = auth.list_pending_registrations(self.demo_consultant)
        self.assertEqual(len(pending), 2)
        roles = {p["role"] for p in pending}
        self.assertEqual(roles, {"company", "consultant"})
        # Demo accounts are not pending
        self.assertNotIn("company_demo", [p["username"] for p in pending])

    def test_demo_accounts_still_approved(self):
        for demo in (self.demo_consultant, self.demo_company):
            self.assertEqual(demo["approval_status"], "approved")
            auth.require_role(demo, demo["role"])

    def test_cannot_self_approve_via_role_selection(self):
        # Registering as consultant does not grant consultant privileges
        user = self._consultant_user()
        self.assertEqual(user["role"], "consultant")
        self.assertEqual(user["approval_status"], "pending")
        with self.assertRaises(auth.PermissionError_):
            auth.require_role(user, "consultant")


class TestChatRendering(unittest.TestCase):
    """AI chat must render without avatars or sender labels."""

    def test_no_msg_tags_in_chat_source(self):
        import portal_customer
        import inspect
        src = inspect.getsource(portal_customer)
        self.assertNotIn("msg_tag", src)

    def test_msg_tag_helper_still_exists_but_unused(self):
        import theme
        self.assertTrue(hasattr(theme, "msg_tag"))


if __name__ == "__main__":
    unittest.main()
