"""Phase 3 tests: customer registration, password hashing, chat persistence."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth
import conversations
import database
from agent import DemoAgent
from tools import customer_tools

PATCHED = (auth, conversations, customer_tools)


class Phase3TestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        database.init_db(self.db_path)
        self._orig_get = database.get_connection
        database.get_connection = lambda db_path=self.db_path: self._orig_get(db_path)
        self._orig = {m: m.get_connection for m in PATCHED}
        for m in PATCHED:
            m.get_connection = database.get_connection
        self.demo_customer = auth.authenticate("customer_demo", "demo123")
        assert self.demo_customer

    def tearDown(self):
        database.get_connection = self._orig_get
        for m, orig in self._orig.items():
            m.get_connection = orig
        self.tmp.cleanup()


class TestRegistration(Phase3TestCase):
    def test_register_and_login(self):
        user = auth.register_customer("Amina Ali", "amina_1", "secret123")
        self.assertEqual(user["role"], "customer")
        self.assertEqual(user["username"], "amina_1")
        self.assertEqual(user["is_demo"], 0)
        self.assertIsNotNone(user["customer_id"])
        # Can log in with the password
        again = auth.authenticate("amina_1", "secret123")
        self.assertIsNotNone(again)
        # Wrong password rejected
        self.assertIsNone(authenticate_wrong := auth.authenticate("amina_1", "wrong"))
        self.assertIsNone(authenticate_wrong)

    def test_password_is_hashed_not_plaintext(self):
        auth.register_customer("Test User", "hashcheck", "mypassword")
        conn = database.get_connection(self.db_path)
        try:
            row = conn.execute(
                "SELECT pin, password_hash FROM users WHERE username = 'hashcheck'"
            ).fetchone()
        finally:
            conn.close()
        self.assertNotEqual(row["pin"], "mypassword")
        self.assertTrue(row["password_hash"].startswith("pbkdf2$"))
        self.assertNotIn("mypassword", row["password_hash"])

    def test_existing_customer_ai_phone_is_saved_without_overwrite(self):
        user = auth.register_customer("Existing Customer", "existing_c", "password1")
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE customers SET phone='' WHERE id=?",
                (user["customer_id"],),
            )
            conn.commit()
        finally:
            conn.close()
        customer_tools.create_project_brief(
            full_name="AI Name", phone="+252-63-9999999",
            location="Hargeisa", house_type="villa",
            bedrooms=3, bathrooms=2, estimated_area_sqm=150.0,
            budget=50000.0, land_owned=True, requirements="",
            customer_id=user["customer_id"],
        )
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT full_name, phone FROM customers WHERE id=?",
                (user["customer_id"],),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["full_name"], "Existing Customer")
        self.assertEqual(row["phone"], "+252-63-9999999")
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE customers SET phone='+252-63-1111111' WHERE id=?",
                (user["customer_id"],),
            )
            conn.commit()
        finally:
            conn.close()
        customer_tools.create_project_brief(
            full_name="AI Other Name", phone="+252-63-2222222",
            location="Berbera", house_type="house",
            bedrooms=2, bathrooms=1, estimated_area_sqm=100.0,
            budget=30000.0, land_owned=False, requirements="",
            customer_id=user["customer_id"],
        )
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT full_name, phone FROM customers WHERE id=?",
                (user["customer_id"],),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["full_name"], "Existing Customer")
        self.assertEqual(row["phone"], "+252-63-1111111")

    def test_duplicate_username_rejected(self):
        auth.register_customer("First", "dup_user", "password1")
        with self.assertRaises(auth.AuthError):
            auth.register_customer("Second", "dup_user", "password2")

    def test_weak_password_rejected(self):
        with self.assertRaises(auth.AuthError):
            auth.register_customer("Weak", "weakuser", "123")

    def test_demo_login_still_works(self):
        # Legacy plaintext PIN path must remain functional
        self.assertIsNotNone(auth.authenticate("customer_demo", "demo123"))
        self.assertIsNone(auth.authenticate("customer_demo", "wrong"))


class TestConversations(Phase3TestCase):
    def setUp(self):
        super().setUp()
        self.cid = self.demo_customer["customer_id"]
        self.other = auth.register_customer("Other", "other_user", "password1")

    def test_create_and_list(self):
        conv = conversations.create_conversation(self.cid)
        conversations.append_message(conv["id"], self.cid, "user", "I want a villa")
        convos = conversations.list_conversations(self.cid)
        self.assertEqual(len(convos), 1)
        self.assertIn("villa", convos[0]["title"])

    def test_messages_roundtrip(self):
        conv = conversations.create_conversation(self.cid)
        conversations.append_message(conv["id"], self.cid, "user", "hello")
        conversations.append_message(conv["id"], self.cid, "assistant", "hi there")
        loaded = conversations.get_conversation(conv["id"], self.cid)
        self.assertEqual(len(loaded["messages"]), 2)
        self.assertEqual(loaded["messages"][0]["role"], "user")
        self.assertEqual(loaded["messages"][1]["content"], "hi there")

    def test_cross_customer_isolation(self):
        conv = conversations.create_conversation(self.cid)
        conversations.append_message(conv["id"], self.cid, "user", "private")
        # Other customer cannot read it
        self.assertIsNone(
            conversations.get_conversation(conv["id"], self.other["customer_id"])
        )
        # Other customer cannot append to it
        conversations.append_message(conv["id"], self.other["customer_id"], "user", "hack")
        loaded = conversations.get_conversation(conv["id"], self.cid)
        self.assertEqual(len(loaded["messages"]), 1)
        # Other customer's list is empty
        self.assertEqual(conversations.list_conversations(self.other["customer_id"]), [])

    def test_agent_state_roundtrip(self):
        project_id = customer_tools.create_project_brief(
            full_name="Conv Test", phone="", location="Hargeisa",
            house_type="villa", bedrooms=3, bathrooms=2,
            estimated_area_sqm=150.0, budget=50000.0, land_owned=True,
            requirements="", customer_id=self.cid,
        )["project_id"]
        agent = DemoAgent(customer_id=self.cid)
        agent.state.collected["location"] = "Hargeisa"
        agent.state.project_id = project_id
        agent.state.pipeline_done = True
        conv = conversations.create_conversation(self.cid)
        conversations.save_agent_state(conv["id"], self.cid, agent.export_state(), project_id)
        loaded = conversations.get_conversation(conv["id"], self.cid)
        state = json.loads(loaded["agent_state"])
        agent2 = DemoAgent()
        agent2.load_state(state)
        self.assertEqual(agent2.state.collected["location"], "Hargeisa")
        self.assertEqual(agent2.state.project_id, project_id)
        self.assertTrue(agent2.state.pipeline_done)
        self.assertEqual(loaded["project_id"], project_id)

    def test_project_id_fk_safety(self):
        # A non-existent project id must not violate the FK constraint.
        conv = conversations.create_conversation(self.cid)
        conversations.save_agent_state(conv["id"], self.cid, {"mode": "demo"}, 999999)
        loaded = conversations.get_conversation(conv["id"], self.cid)
        self.assertIsNone(loaded["project_id"])


if __name__ == "__main__":
    unittest.main()
