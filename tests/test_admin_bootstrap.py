"""Tests for one-time administrator bootstrap and authoritative authorization."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth
import database
import workflow

PATCHED = (auth, workflow)


class AdminBootstrapTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        self._orig = {m: m.get_connection for m in PATCHED}
        for m in PATCHED:
            m.get_connection = database.get_connection

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()

    def _initialize(self, secret="owner-bootstrap-secret"):
        return auth.initialize_admin_bootstrap(secret)

    def _create(self, username="first_admin", password="admin-password",
                full_name="First Administrator",
                secret="owner-bootstrap-secret"):
        return auth.create_bootstrap_admin(
            username=username,
            password=password,
            full_name=full_name,
            secret=secret,
        )

    def _set_admin_status(self, user_id, is_admin=1, approval_status="approved"):
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE users SET is_admin=?, approval_status=? WHERE id=?",
                (is_admin, approval_status, user_id),
            )
            conn.commit()
        finally:
            conn.close()


class TestBootstrap(AdminBootstrapTestCase):
    def test_create_admin_authentication_and_hash(self):
        self._initialize()
        user = self._create()
        self.assertEqual(user["role"], "customer")
        self.assertEqual(user["is_admin"], 1)
        self.assertEqual(user["approval_status"], "approved")
        self.assertEqual(user["is_demo"], 0)
        self.assertIsNotNone(user["customer_id"])
        self.assertIsNotNone(auth.authenticate("first_admin", "admin-password"))
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT pin, password_hash FROM users WHERE username='first_admin'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["pin"], "")
        self.assertTrue(row["password_hash"].startswith("pbkdf2$"))
        self.assertNotIn("admin-password", row["password_hash"])

    def test_second_bootstrap_attempt_rejected(self):
        self._initialize()
        self._create()
        with self.assertRaises(auth.AuthError):
            self._create(username="second_admin")

    def test_second_initialization_rejected(self):
        self._initialize()
        with self.assertRaises(auth.AuthError):
            self._initialize()

    def test_secret_mismatch_does_not_consume(self):
        self._initialize()
        with self.assertRaises(auth.AuthError):
            self._create(secret="wrong-bootstrap-secret")
        user = self._create()
        self.assertEqual(user["username"], "first_admin")

    def test_existing_admin_blocks_bootstrap(self):
        self._initialize()
        demo = auth.authenticate("customer_demo", "demo123")
        self._set_admin_status(demo["id"])
        with self.assertRaises(auth.AuthError):
            self._create()

    def test_ordinary_registration_not_admin(self):
        user = auth.register_customer("Normal Customer", "normal_c", "password1")
        self.assertEqual(user["is_admin"], 0)
        self.assertEqual(user["approval_status"], "approved")


class TestAuthoritativeAdminAuthorization(AdminBootstrapTestCase):
    def setUp(self):
        super().setUp()
        self._initialize()
        self.admin = self._create()
        self.customer = auth.authenticate("customer_demo", "demo123")
        self.company = auth.authenticate("company_demo", "demo123")

    def test_admin_allowed(self):
        auth.require_admin(self.admin)

    def test_customer_and_company_denied(self):
        for actor in (self.customer, self.company):
            with self.assertRaises(auth.PermissionError_):
                auth.require_admin(actor)

    def test_stale_is_admin_actor_denied(self):
        stale = dict(self.customer)
        stale["is_admin"] = 1
        with self.assertRaises(auth.PermissionError_):
            auth.require_admin(stale)

    def test_database_admin_allowed_when_actor_flag_stale(self):
        stale = dict(self.admin)
        stale["is_admin"] = 0
        auth.require_admin(stale)

    def test_pending_or_rejected_admin_denied(self):
        for status in ("pending", "rejected"):
            self._set_admin_status(self.admin["id"], approval_status=status)
            with self.assertRaises(auth.PermissionError_):
                auth.require_admin(self.admin)
        self._set_admin_status(self.admin["id"], approval_status="approved")

    def test_database_admin_revocation_denied(self):
        self._set_admin_status(self.admin["id"], is_admin=0)
        with self.assertRaises(auth.PermissionError_):
            auth.require_admin(self.admin)


class TestExistingCompanyAdminFunctions(AdminBootstrapTestCase):
    def setUp(self):
        super().setUp()
        self._initialize()
        self.admin = self._create()
        self.pending = auth.register_company(
            company_name="Pending Admin Test Co",
            contact_name="Test Contact",
            email="pending@example.so",
            phone="+252-63-1234567",
            location="Hargeisa",
            description="Test company",
            business_details="Construction",
            username="pending_admin_test",
            password="secret123",
        )

    def test_admin_can_approve_and_activate_pending_company(self):
        res = auth.approve_company_registration(self.pending["id"], self.admin)
        self.assertNotIn("error", res)
        user = auth.get_user(self.pending["id"])
        self.assertEqual(user["approval_status"], "approved")
        conn = database.get_connection()
        try:
            status = conn.execute(
                "SELECT partnership_status FROM construction_companies WHERE id=?",
                (user["company_id"],),
            ).fetchone()["partnership_status"]
        finally:
            conn.close()
        self.assertEqual(status, "active_partner")

    def test_admin_can_reject_pending_company(self):
        res = auth.reject_company_registration(self.pending["id"], self.admin)
        self.assertNotIn("error", res)
        self.assertEqual(auth.get_user(self.pending["id"])["approval_status"], "rejected")
