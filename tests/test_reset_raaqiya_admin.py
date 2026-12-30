"""Tests for the local raaqiya password/admin reset command."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth
import database
import reset_raaqiya_admin


class ResetRaaqiyaTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        self._orig_auth_get = auth.get_connection
        auth.get_connection = database.get_connection
        conn = database.get_connection()
        try:
            cur = conn.execute(
                "INSERT INTO customers (full_name, phone, created_at) VALUES (?, ?, ?)",
                ("Raaqiya Test", "", "2026-12-30T00:00:00+00:00"),
            )
            customer_id = cur.lastrowid
            conn.execute(
                """INSERT INTO users
                   (username, pin, password_hash, role, full_name, customer_id,
                    company_id, is_demo, approval_status, is_admin, created_at)
                   VALUES (?, '', ?, 'customer', ?, ?, NULL, 0, 'approved', 0, ?)""",
                ("raaqiya", auth._hash_password("old-password"),
                 "Raaqiya Test", customer_id, "2026-12-30T00:00:00+00:00"),
            )
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        auth.get_connection = self._orig_auth_get
        database.get_connection = self._orig_get
        self.tmp.cleanup()

    def test_reset_changes_only_password_and_admin(self):
        conn = database.get_connection()
        try:
            original = dict(conn.execute(
                "SELECT * FROM users WHERE username='raaqiya'"
            ).fetchone())
        finally:
            conn.close()
        result = reset_raaqiya_admin.reset_raaqiya("new-password")
        self.assertEqual(result["username"], "raaqiya")
        self.assertEqual(result["is_admin"], 1)
        self.assertIsNotNone(auth.authenticate("raaqiya", "new-password"))
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT id, username, role, customer_id, company_id, is_demo,"
                " approval_status, is_admin, pin, password_hash"
                " FROM users WHERE username='raaqiya'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["id"], original["id"])
        self.assertEqual(row["username"], "raaqiya")
        self.assertEqual(row["role"], "customer")
        self.assertEqual(row["customer_id"], original["customer_id"])
        self.assertIsNone(row["company_id"])
        self.assertEqual(row["is_demo"], 0)
        self.assertEqual(row["approval_status"], "approved")
        self.assertEqual(row["is_admin"], 1)
        self.assertEqual(row["pin"], "")
        self.assertTrue(row["password_hash"].startswith("pbkdf2$"))
        self.assertNotIn("new-password", row["password_hash"])

    def test_another_admin_blocks_reset(self):
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE users SET is_admin=1 WHERE username='customer_demo'"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(auth.AuthError):
            reset_raaqiya_admin.reset_raaqiya("new-password")
