"""Mock-based tests for the Claude (Anthropic) agent - no network calls."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent


def _block(type_, **kw):
    return SimpleNamespace(type=type_, **kw)


def _response(*blocks):
    return SimpleNamespace(content=list(blocks))


class FakeMessages:
    """Returns queued responses; records calls."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClient:
    def __init__(self, responses):
        self.messages = FakeMessages(responses)


class TestClaudeAgent(unittest.TestCase):
    def _agent(self, responses):
        return agent.ClaudeAgent(client=FakeClient(responses))

    def test_tool_schemas_match_declarations(self):
        tools = agent._claude_tools()
        self.assertEqual(len(tools), len(agent.TOOL_DECLARATIONS))
        for t, decl in zip(tools, agent.TOOL_DECLARATIONS):
            self.assertEqual(t["name"], decl["name"])
            self.assertEqual(t["description"], decl["description"])
            self.assertEqual(t["input_schema"], decl["parameters"])
        # approval tools must never be exposed to the model
        names = {t["name"] for t in tools}
        self.assertNotIn("approve_project_brief", names)
        self.assertNotIn("reject_project_brief", names)

    def test_text_response(self):
        ag = self._agent([_response(_block("text", text="Hello there"))])
        res = ag.respond("hi")
        self.assertEqual(res["mode"], "claude")
        self.assertEqual(res["reply"], "Hello there")
        self.assertEqual(res["tool_log"], [])

    def test_tool_use_loop(self):
        ag = self._agent([
            _response(_block("tool_use", id="t1", name="search_construction_companies",
                             input={"location": "Hargeisa"})),
            _response(_block("text", text="Here are the companies.")),
        ])
        with mock.patch.object(agent, "_dispatch_tool", return_value={"companies": []}) as disp:
            res = ag.respond("show companies")
        self.assertEqual(res["reply"], "Here are the companies.")
        disp.assert_called_once_with("search_construction_companies", {"location": "Hargeisa"})
        self.assertEqual(res["tool_log"][0]["tool"], "search_construction_companies")
        # history: user, assistant(tool_use), user(tool_result)
        roles = [m["role"] for m in ag._messages]
        self.assertEqual(roles, ["user", "assistant", "user", "assistant"])
        tr = ag._messages[2]["content"][0]
        self.assertEqual(tr["type"], "tool_result")
        self.assertEqual(tr["tool_use_id"], "t1")

    def test_multiple_tool_calls_one_response(self):
        ag = self._agent([
            _response(
                _block("tool_use", id="t1", name="search_construction_companies", input={}),
                _block("tool_use", id="t2", name="get_company_proposals", input={}),
            ),
            _response(_block("text", text="done")),
        ])
        with mock.patch.object(agent, "_dispatch_tool", return_value={"ok": True}):
            res = ag.respond("companies and proposals")
        self.assertEqual(res["reply"], "done")
        self.assertEqual(len(res["tool_log"]), 2)
        results = ag._messages[2]["content"]
        self.assertEqual([r["tool_use_id"] for r in results], ["t1", "t2"])

    def test_project_id_injection(self):
        ag = self._agent([
            _response(_block("tool_use", id="t1", name="get_project_brief", input={})),
            _response(_block("text", text="brief")),
        ])
        with mock.patch.object(agent, "_dispatch_tool", return_value={"id": 5}) as disp:
            ag.respond("show brief", project_id=5)
        disp.assert_called_once_with("get_project_brief", {"project_id": 5})

    def test_api_error_is_explicit(self):
        ag = self._agent([RuntimeError("invalid x-api-key")])
        res = ag.respond("hi")
        self.assertEqual(res["mode"], "claude")
        self.assertIn("Claude API error", res["reply"])
        self.assertIn("authentication failed", res["reply"])
        self.assertIn("NOT silently fall back", res["reply"])

    def test_missing_key_status_is_explicit(self):
        with mock.patch.object(agent, "ANTHROPIC_API_KEY", ""):
            status = agent.get_ai_service_status()
        self.assertEqual(status["mode"], "demo")
        self.assertFalse(status["configured"])
        self.assertIn("API key is missing", status["message"])
        self.assertIn("demo mode", status["message"])

    def test_reset_clears_history(self):
        ag = self._agent([_response(_block("text", text="hi"))])
        ag.respond("one")
        ag.reset()
        self.assertEqual(ag._messages, [])

    def test_greeting_produces_no_tool_calls(self):
        """A greeting must be answered conversationally, not start intake."""
        ag = self._agent([_response(_block("text", text="Hello! How can I help you plan your home?"))])
        res = ag.respond("hi")
        self.assertEqual(res["tool_log"], [])
        self.assertIn("Hello", res["reply"])
        # no tool_result was ever appended to history
        self.assertFalse(any(
            isinstance(m.get("content"), list)
            and any(getattr(b, "type", None) == "tool_result" for b in m["content"])
            for m in ag._messages
        ))

    def test_system_instruction_is_conversational(self):
        low = agent.SYSTEM_INSTRUCTION.lower()
        self.assertIn("greet", low)
        self.assertIn("never start an intake questionnaire", low)
        self.assertIn("any order", low)
        self.assertIn("creating a duplicate", low)

    def test_system_instruction_answers_human_review_clearly(self):
        low = agent.SYSTEM_INSTRUCTION.lower()
        self.assertIn("no active human consultant", low)
        self.assertIn("no human consultant approval gate", low)
        self.assertIn("ai consultant helps customers analyze and improve", low)
        self.assertIn("eligible construction companies can view it", low)
        self.assertIn("customer compares proposals and selects a company", low)
        self.assertIn("never say you do not know whether", low)
        self.assertIn("never suggest that a human might review", low)
        self.assertIn("buildconsult does not currently have a human consultant", low)

    def test_system_instruction_supports_somali_and_english(self):
        low = agent.SYSTEM_INSTRUCTION.lower()
        self.assertIn("if the customer writes in somali, respond naturally in somali", low)
        self.assertIn("if the customer writes in english, respond in english", low)
        self.assertIn("dominant language", low)
        self.assertIn("explicitly requests another language", low)
        self.assertIn("maintain the selected language", low)
        self.assertIn("customer switches languages", low)
        self.assertIn("ordinary customers in somaliland", low)
        self.assertIn("avoid awkward word-for-word translations", low)
        self.assertIn("preserve important technical terms in english", low)
        self.assertIn("if the customer asks in somali", low)
        self.assertIn("maya. buildconsult hadda ma laha", low)

    def test_language_switch_preserves_conversation_history(self):
        ag = self._agent([
            _response(_block("text", text="Hubaal, waxaan kaa caawinayaa.")),
            _response(_block("text", text="Yes, I can continue in English.")),
        ])
        ag.respond("Waxaan rabaa inaan dhisto guri dabaq ah Hargeysa.")
        ag.respond("Now continue in English.")
        second_call_messages = ag._client.messages.calls[1]["messages"]
        self.assertIn("Waxaan rabaa inaan dhisto guri dabaq ah Hargeysa.",
                      second_call_messages[0]["content"])
        self.assertIn("Hubaal, waxaan kaa caawinayaa.",
                      second_call_messages[1]["content"][0].text)
        self.assertIn("Now continue in English.",
                      second_call_messages[2]["content"])

    def test_max_tool_rounds_is_safe(self):
        ag = self._agent([
            _response(_block("tool_use", id=f"t{i}", name="search_construction_companies", input={}))
            for i in range(agent.MAX_TOOL_ROUNDS + 2)
        ])
        with mock.patch.object(agent, "_dispatch_tool", return_value={"companies": []}):
            res = ag.respond("companies")
        self.assertIn("maximum number of tool steps", res["reply"])
        self.assertEqual(len(res["tool_log"]), agent.MAX_TOOL_ROUNDS)

    def test_sessions_are_isolated(self):
        ag1 = self._agent([_response(_block("text", text="reply one"))])
        ag2 = self._agent([_response(_block("text", text="reply two"))])
        ag1.respond("hello from session 1")
        ag2.respond("hello from session 2")
        self.assertNotEqual(ag1._messages, ag2._messages)
        self.assertIn("session 1", ag1._messages[0]["content"])
        self.assertIn("session 2", ag2._messages[0]["content"])

    def test_create_brief_customer_id_is_forced(self):
        """The model cannot bind a new brief to a different customer."""
        ag = self._agent([
            _response(_block("tool_use", id="t1", name="create_project_brief",
                             input={"location": "Hargeisa", "house_type": "villa",
                                    "customer_id": 999})),
            _response(_block("text", text="created")),
        ])
        with mock.patch.object(agent, "_dispatch_tool", return_value={"project_id": 1}) as disp, \
             mock.patch.object(agent.ClaudeAgent, "_customer_name", return_value="Amina"):
            ag.respond("build a villa", customer_id=7)
        disp.assert_called_once()
        self.assertEqual(disp.call_args[0][1]["customer_id"], 7)


class TestGetAgent(unittest.TestCase):
    def test_no_key_returns_demo(self):
        with mock.patch.object(agent, "ANTHROPIC_API_KEY", ""):
            self.assertIsInstance(agent.get_agent(), agent.DemoAgent)

    def test_key_returns_claude(self):
        with mock.patch.object(agent, "ANTHROPIC_API_KEY", "test-key"):
            self.assertIsInstance(agent.get_agent(), agent.ClaudeAgent)


if __name__ == "__main__":
    unittest.main()
