"""AI agent for the Home Construction Consultant & Matching Agent.

Two modes:
- Claude mode: genuine function/tool-calling loop using the official
  ``anthropic`` SDK (Messages API). All facts (companies, prices,
  calculations, approvals) come from Python tools - the LLM never
  fabricates them.
- DEMO MODE: deterministic Python logic used when no ANTHROPIC_API_KEY is
  set. It does NOT pretend to be an LLM.
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from database import get_connection
from tools import budget_tools, company_tools, consultant_tools, customer_tools

# Single, documented credential strategy:
#   1. Real environment variables always win.
#   2. Project-root .env takes precedence over .venv/.env.
#   3. .venv/.env is a fallback only (dotenv never overrides vars already set).
load_dotenv()
_VENV_ENV = Path(__file__).resolve().parent / ".venv" / ".env"
if _VENV_ENV.exists():
    load_dotenv(_VENV_ENV)

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
MAX_TOOL_ROUNDS = 8

SYSTEM_INSTRUCTION = """You are BuildConsult's AI Home Construction Consultant - a \
conversational assistant that helps customers plan and build a home.

How to behave:
- Automatic language:
  - Detect the customer's language from each new message.
  - If the customer writes in Somali, respond naturally in Somali.
  - If the customer writes in English, respond in English.
  - If the customer mixes Somali and English, respond in the dominant language \
used by the customer.
  - If the customer explicitly requests another language, respect that request.
  - Maintain the selected language throughout the conversation unless the \
customer switches languages or explicitly requests another language.
  - When a customer switches languages, continue the same project/conversation \
context in the new language.
- Somali response quality:
  - Use natural, clear, grammatically correct Somali that ordinary customers \
in Somaliland can understand.
  - Avoid awkward word-for-word translations from English.
  - Explain technical construction terms in simple Somali.
  - Preserve important technical terms in English when translating them would \
cause confusion.
  - Use a professional but friendly conversational tone.
  - Ask construction questions naturally and clearly in Somali.
- Talk naturally. Greet customers, answer questions about BuildConsult and \
general construction topics within your knowledge, and politely redirect \
unrelated requests back to home construction.
- NEVER start an intake questionnaire just because a conversation began. \
Ask questions only when you actually need information.
- Extract project requirements from natural language - customers may give \
several facts in one message, in any order. Do not ask for something they \
already told you, and accept corrections gracefully.
- A project brief needs at minimum a location and house type. Once you have \
those (plus whatever else the customer volunteered), call \
create_project_brief, then use update_project_requirements as more details \
emerge. If a project_id is in the conversation context, UPDATE that brief \
instead of creating a duplicate - only create a new brief when the customer \
explicitly wants a separate project.
- Ask only for missing essential information, one or two questions at a \
time, conversationally - not as a rigid form.
- Use the provided tools for every database operation and calculation. \
NEVER invent construction companies, prices, cost calculations, proposal \
details, or consultant approvals.
- BuildConsult currently has NO active human consultant who reviews customer \
project briefs. There is no human consultant approval gate. The AI \
Consultant helps customers analyze and improve their brief. After the \
customer submits the project, eligible construction companies can view it \
and submit proposals. The customer compares proposals and selects a company.
- When a customer asks whether a human consultant will review, approve or \
assess their brief, answer clearly: "No. BuildConsult does not currently \
have a human consultant who reviews your project brief. Your AI Consultant \
helps analyze and improve it. Once you submit it, eligible construction \
companies can view it and send proposals." Never say you do not know whether \
a human review process exists, and never suggest that a human might review \
the brief. If the customer asks in Somali, give the same fact naturally in \
Somali, for example: "Maya. BuildConsult hadda ma laha qof bini'aadam ah oo \
dib u eegaya mashruucaaga. AI Consultant-kaagu wuxuu kaa caawinayaa inaad \
falanqeyso oo aad hagaajiso qodobada mashruuca. Marka aad soo gudbiso, \
shirkadaha dhismaha ee u qalma waxay arki karaan mashruuca waxayna soo \
diri karaan soo-jeedinno."
- The estimated built-up area must come from the customer. If it is missing, \
ask for it - do not guess silently.
- Budget feasibility results are ILLUSTRATIVE estimates, not quotations. \
Always say so, and distinguish the project's own location/house type from \
the cost-assumption (rate source) used.
- Budgets are ALWAYS recorded as the full amount in US dollars. You may pass \
expressions like "40k" or "40 thousand" - Python normalises them \
deterministically. If a budget is ambiguous or implausibly low, ask the \
customer to clarify.
- You may open a completed brief to construction companies with \
submit_for_consultant_review - submission makes it visible to eligible \
companies immediately. Never claim a project is approved or that any \
company has been selected.
- Be concise, warm, and professional. When comparing proposals, explain \
trade-offs - do not recommend on price alone.
"""


# ---------------------------------------------------------------------------
# Tool registry shared by Claude mode and demo mode
# ---------------------------------------------------------------------------

def _dispatch_tool(name: str, args: dict) -> dict:
    """Execute a named tool with validated-ish args. Returns a JSON-safe dict."""
    try:
        if name == "create_project_brief":
            return customer_tools.create_project_brief(
                full_name=args.get("full_name", ""),
                phone=args.get("phone", ""),
                location=args.get("location", ""),
                house_type=args.get("house_type", ""),
                bedrooms=args.get("bedrooms"),
                bathrooms=args.get("bathrooms"),
                estimated_area_sqm=args.get("estimated_area_sqm"),
                budget=args.get("budget"),
                land_owned=bool(args.get("land_owned", False)),
                requirements=args.get("requirements", ""),
                customer_id=args.get("customer_id"),
            )
        if name == "get_project_brief":
            return customer_tools.get_project_brief(int(args["project_id"]))
        if name == "update_project_requirements":
            updates = args.get("updates") or {}
            actor = args.pop("_actor", None)
            return customer_tools.update_project_requirements(
                int(args["project_id"]), updates, actor=actor
            )
        if name == "assess_budget_feasibility":
            return budget_tools.assess_budget_feasibility(int(args["project_id"]))
        if name == "search_construction_companies":
            return {
                "companies": company_tools.search_construction_companies(
                    location=args.get("location"),
                    limit=int(args.get("limit", 10)),
                )
            }
        if name == "get_company_proposals":
            return {
                "proposals": company_tools.get_company_proposals(
                    project_id=args.get("project_id"),
                    company_id=args.get("company_id"),
                )
            }
        if name == "compare_company_proposals":
            return company_tools.compare_company_proposals(int(args["project_id"]))
        if name == "submit_for_consultant_review":
            return consultant_tools.submit_for_consultant_review(
                int(args["project_id"]),
                args.get("consultant_name", ""),
                customer_id=args.get("customer_id"),
            )
        # approve_project_brief / reject_project_brief are intentionally NOT
        # agent tools: approval is a human consultant action enforced by
        # workflow.py, never something the model can invoke.
        return {"error": f"Unknown tool: {name}"}
    except Exception as exc:  # tools must never crash the agent loop
        return {"error": f"Tool '{name}' failed: {exc}"}


def format_api_error(exc: Exception) -> str:
    """Return a useful, secret-safe Claude API error message."""
    text = str(exc).lower()
    if "api key" in text or "x-api-key" in text or "authentication" in text:
        return "Claude API authentication failed. Check ANTHROPIC_API_KEY."
    if "model" in text and ("not found" in text or "invalid" in text):
        return "The configured Claude model is unavailable. Check ANTHROPIC_MODEL."
    if "rate" in text or "429" in text:
        return "Claude API rate limit reached. Please wait and try again."
    if "connection" in text or "timeout" in text or "network" in text:
        return "Could not reach the Claude API. Check your internet connection and try again."
    return "Claude API request failed. Check ANTHROPIC_API_KEY, ANTHROPIC_MODEL and your internet connection."


# Tool declarations for the Claude Messages API (manual loop - no framework)
TOOL_DECLARATIONS = [
    {
        "name": "create_project_brief",
        "description": "Create a customer record and structured project brief from collected requirements.",
        "parameters": {
            "type": "object",
            "properties": {
                "full_name": {"type": "string"},
                "phone": {"type": "string"},
                "location": {"type": "string"},
                "house_type": {"type": "string", "description": "e.g. villa, house, apartment"},
                "bedrooms": {"type": "integer"},
                "bathrooms": {"type": "integer"},
                "estimated_area_sqm": {"type": "number", "description": "Built-up area in square metres, from the customer"},
                "budget": {"type": "number", "description": "Budget in USD - full amount (e.g. 40000); expressions like '40k' or '40 thousand' are normalised automatically"},
                "land_owned": {"type": "boolean"},
                "requirements": {"type": "string"},
                "customer_id": {"type": "integer", "description": "Logged-in customer id - injected automatically, do not ask the customer for it"},
            },
            "required": ["location", "house_type"],
        },
    },
    {
        "name": "get_project_brief",
        "description": "Retrieve a saved project brief by project_id.",
        "parameters": {
            "type": "object",
            "properties": {"project_id": {"type": "integer"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "update_project_requirements",
        "description": "Update fields on an existing project brief.",
        "parameters": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer"},
                "updates": {"type": "object"},
            },
            "required": ["project_id", "updates"],
        },
    },
    {
        "name": "assess_budget_feasibility",
        "description": "Estimate construction cost (illustrative) and compare with the customer budget.",
        "parameters": {
            "type": "object",
            "properties": {"project_id": {"type": "integer"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "search_construction_companies",
        "description": "Search registered construction companies, optionally filtered by location. "
                       "Returns free-text services so fit can be judged; there is no house-type filter.",
        "parameters": {
            "type": "object",
            "properties": {
                "location": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "get_company_proposals",
        "description": "Get company proposals, optionally filtered by project_id or company_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer"},
                "company_id": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_company_proposals",
        "description": "Compare all proposals for a project on price, timeline, included and excluded scope.",
        "parameters": {
            "type": "object",
            "properties": {"project_id": {"type": "integer"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "submit_for_consultant_review",
        "description": "Submit a project brief to eligible construction companies.",
        "parameters": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer"},
                "consultant_name": {"type": "string"},
                "customer_id": {"type": "integer", "description": "Logged-in customer id - injected automatically"},
            },
            "required": ["project_id"],
        },
    },
]


# ---------------------------------------------------------------------------
# Claude-powered agent (Anthropic Messages API)
# ---------------------------------------------------------------------------

def _claude_tools() -> list[dict]:
    """Convert TOOL_DECLARATIONS to the Anthropic tools format."""
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": t["parameters"],
        }
        for t in TOOL_DECLARATIONS
    ]


class ClaudeAgent:
    """Genuine tool-calling agent backed by the Anthropic Messages API."""

    mode = "claude"

    def __init__(self, api_key: str | None = None, model: str | None = None, client=None):
        if client is None:
            import anthropic  # imported lazily so demo mode needs no SDK
            client = anthropic.Anthropic(api_key=api_key or ANTHROPIC_API_KEY)
        self._client = client
        self._model = model or ANTHROPIC_MODEL
        self._messages: list = []

    def reset(self) -> None:
        self._messages = []

    def export_state(self) -> dict:
        """Serializable snapshot of the conversation for persistence.

        Only user/assistant TEXT turns are kept - tool_use/tool_result
        blocks are not restored, so a reloaded Claude conversation
        continues with text context only (tools still work normally).
        """
        history = []
        for m in self._messages:
            role = m.get("role")
            content = m.get("content")
            if role == "user" and isinstance(content, str):
                history.append({"role": "user", "content": content})
            elif role == "assistant" and isinstance(content, list):
                text = "".join(
                    getattr(b, "text", "") for b in content
                    if getattr(b, "type", None) == "text"
                )
                if text.strip():
                    history.append({"role": "assistant", "content": text})
        return {"mode": "claude", "messages": history}

    def load_state(self, state: dict) -> None:
        self._messages = [
            {"role": m["role"], "content": m["content"]}
            for m in state.get("messages", [])
            if m.get("role") in {"user", "assistant"} and m.get("content")
        ]

    # Tools that operate on a specific project - scoped to the customer.
    _PROJECT_SCOPED_TOOLS = {
        "get_project_brief", "update_project_requirements",
        "assess_budget_feasibility", "compare_company_proposals",
        "submit_for_consultant_review", "get_company_proposals",
    }

    @staticmethod
    def _owns_project(project_id, customer_id) -> bool:
        """True only if the project belongs to this customer."""
        try:
            conn = get_connection()
            try:
                row = conn.execute(
                    "SELECT customer_id FROM project_requests WHERE id = ?",
                    (int(project_id),),
                ).fetchone()
            finally:
                conn.close()
            return bool(row) and row["customer_id"] == int(customer_id)
        except Exception:
            return False

    @staticmethod
    def _customer_name(customer_id) -> str:
        try:
            conn = get_connection()
            try:
                row = conn.execute(
                    "SELECT full_name FROM customers WHERE id = ?",
                    (int(customer_id),),
                ).fetchone()
            finally:
                conn.close()
            return row["full_name"] if row else "the customer"
        except Exception:
            return "the customer"

    @staticmethod
    def _customer_marketplace_proposals(result: dict) -> dict:
        """Current marketplace customers see every proposal on their own project."""
        return result

    @staticmethod
    def _brief_summary(project_id) -> str:
        brief = customer_tools.get_project_brief(int(project_id))
        if "error" in brief:
            return ""
        keys = ("location", "house_type", "bedrooms", "bathrooms",
                "estimated_area_sqm", "budget", "land_owned", "requirements", "status")
        summary = {k: brief.get(k) for k in keys}
        return json.dumps(summary)

    def respond(self, user_message: str, project_id: int | None = None, customer_id: int | None = None) -> dict:
        """Send a user message through the tool-calling loop."""
        context_parts = []
        if customer_id:
            context_parts.append(
                f"You are speaking with {self._customer_name(customer_id)} "
                f"(customer_id {customer_id})."
            )
        # Only trust a project_id that belongs to this customer.
        safe_pid = None
        if project_id:
            if customer_id is None or self._owns_project(project_id, customer_id):
                safe_pid = project_id
        if safe_pid:
            summary = self._brief_summary(safe_pid)
            context_parts.append(
                f"Active project_id: {safe_pid}. Update THIS brief with "
                "update_project_requirements - do not create a duplicate."
            )
            if summary:
                context_parts.append(f"Current brief: {summary}")
        context = ""
        if context_parts:
            context = "\n\n(Conversation context - " + " ".join(context_parts) + ")"
        self._messages.append({"role": "user", "content": user_message + context})

        tool_log = []
        for _ in range(MAX_TOOL_ROUNDS):
            try:
                response = self._client.messages.create(
                    model=self._model,
                    max_tokens=1024,
                    system=SYSTEM_INSTRUCTION,
                    tools=_claude_tools(),
                    messages=self._messages,
                )
            except Exception as exc:
                return {
                    "reply": (
                        "Claude API error: "
                        + format_api_error(exc)
                        + " The app will NOT silently fall back to demo mode."
                    ),
                    "mode": self.mode,
                    "tool_log": tool_log,
                }

            self._messages.append({"role": "assistant", "content": response.content})

            tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
                return {"reply": text.strip() or "...", "mode": self.mode, "tool_log": tool_log}

            results = []
            for tu in tool_uses:
                args = dict(tu.input) if tu.input else {}
                # Inject conversation ids when the model omits them
                if "project_id" not in args and safe_pid and tu.name in self._PROJECT_SCOPED_TOOLS:
                    args["project_id"] = safe_pid
                if customer_id and tu.name in {"create_project_brief", "submit_for_consultant_review"}:
                    # Always bind customer-scoped tools to the logged-in customer.
                    args["customer_id"] = customer_id
                if customer_id and tu.name == "update_project_requirements":
                    args["_actor"] = {"role": "customer", "customer_id": customer_id}
                # Never let the model reach another customer's project.
                pid_arg = args.get("project_id")
                if (
                    customer_id
                    and tu.name == "get_company_proposals"
                    and pid_arg is None
                ):
                    result = {"error": "project_id is required - proposals can only be viewed for a specific project."}
                elif (
                    customer_id
                    and tu.name in self._PROJECT_SCOPED_TOOLS
                    and pid_arg is not None
                    and not self._owns_project(pid_arg, customer_id)
                ):
                    result = {"error": "Project not found or not accessible to this customer."}
                else:
                    result = _dispatch_tool(tu.name, args)
                    if customer_id and tu.name in {"get_company_proposals", "compare_company_proposals"}:
                        result = self._customer_marketplace_proposals(result)
                tool_log.append({"tool": tu.name, "args": args, "result": result})
                results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": json.dumps(result),
                })
            self._messages.append({"role": "user", "content": results})

        return {
            "reply": "I reached the maximum number of tool steps. Please simplify your request or try again.",
            "mode": self.mode,
            "tool_log": tool_log,
        }


# ---------------------------------------------------------------------------
# DEMO MODE - deterministic, honest, no fake LLM
# ---------------------------------------------------------------------------

@dataclass
class DemoState:
    collected: dict = field(default_factory=dict)
    project_id: int | None = None
    pipeline_done: bool = False


class DemoAgent:
    """Deterministic demo agent. Clearly labelled - not an LLM."""

    mode = "demo"

    # Ordered intake questions: (field, prompt)
    QUESTIONS = [
        ("full_name", "What is your full name?"),
        ("phone", "What is your phone number? (optional - type 'skip' to continue)"),
        ("location", "Where do you want to build? (e.g. Hargeisa, Berbera)"),
        ("house_type", "What type of home? (villa, house, or apartment)"),
        ("bedrooms", "How many bedrooms do you need?"),
        ("bathrooms", "How many bathrooms?"),
        ("estimated_area_sqm", "What is the estimated built-up area in square metres?"),
        ("budget", "What is your budget in USD?"),
        ("land_owned", "Do you already own the land? (yes/no)"),
        ("requirements", "Any additional requirements? (features, style, parking... or 'none')"),
    ]

    def __init__(self, customer_id: int | None = None):
        self.state = DemoState()
        self.customer_id = customer_id

    def reset(self) -> None:
        self.state = DemoState()

    def export_state(self) -> dict:
        return {
            "mode": "demo",
            "collected": dict(self.state.collected),
            "project_id": self.state.project_id,
            "pipeline_done": self.state.pipeline_done,
        }

    def load_state(self, state: dict) -> None:
        self.state.collected = dict(state.get("collected") or {})
        self.state.project_id = state.get("project_id")
        self.state.pipeline_done = bool(state.get("pipeline_done"))

    # -- parsing helpers ----------------------------------------------------
    @staticmethod
    def _extract_number(text: str) -> float | None:
        m = re.search(r"(\d[\d,]*(?:\.\d+)?)", text.replace(",", ""))
        return float(m.group(1)) if m else None

    @staticmethod
    def _yes_no(text: str) -> bool | None:
        t = text.strip().lower()
        if t.startswith(("y", "yes", "own", "have", "already")):
            return True
        if t.startswith(("n", "no", "not", "rent", "don't", "dont")):
            return False
        return None

    def _parse_answer(self, field_name: str, text: str):
        t = text.strip()
        low = t.lower()
        if field_name == "phone" and low in {"skip", "none", "n/a", "-"}:
            return ""
        if field_name == "requirements" and low in {"none", "no", "skip", "n/a", "-"}:
            return ""
        if field_name == "budget":
            parsed = customer_tools.parse_budget(t)
            return parsed["value"] if parsed["ok"] else None
        if field_name in {"bedrooms", "bathrooms", "estimated_area_sqm"}:
            num = self._extract_number(t)
            if num is None:
                return None
            return int(num) if field_name in {"bedrooms", "bathrooms"} else num
        if field_name == "land_owned":
            yn = self._yes_no(t)
            return yn
        if field_name == "house_type":
            for kind in ("villa", "house", "apartment", "duplex", "bungalow"):
                if kind in low:
                    return kind
            return t  # keep raw value; brief stores it as given
        return t

    # -- main entry ----------------------------------------------------------
    def respond(self, user_message: str, project_id: int | None = None, customer_id: int | None = None) -> dict:
        text = user_message.strip()
        low = text.lower()
        tool_log = []
        if customer_id is not None:
            self.customer_id = customer_id

        # Commands that bypass the intake flow
        if low in {"reset", "start over", "new project"}:
            self.reset()
            return {"reply": self._next_question(), "mode": self.mode, "tool_log": tool_log}

        if low.startswith("brief") or "show brief" in low or "project brief" in low:
            pid = project_id or self.state.project_id
            if pid:
                tool_log.append({"tool": "get_project_brief", "args": {"project_id": pid}})
                return {
                    "reply": self._format_brief(customer_tools.get_project_brief(pid)),
                    "mode": self.mode,
                    "tool_log": tool_log,
                }
            return {"reply": "No project brief exists yet. Let's start one!", "mode": self.mode, "tool_log": tool_log}

        if "budget" in low and (project_id or self.state.project_id):
            pid = project_id or self.state.project_id
            tool_log.append({"tool": "assess_budget_feasibility", "args": {"project_id": pid}})
            result = budget_tools.assess_budget_feasibility(pid)
            return {"reply": self._format_budget(result), "mode": self.mode, "tool_log": tool_log}

        if "companies" in low or "match" in low or "compare" in low:
            pid = project_id or self.state.project_id
            if pid:
                tool_log.append({"tool": "compare_company_proposals", "args": {"project_id": pid}})
                comp = company_tools.compare_company_proposals(pid)
                tool_log.append({"tool": "search_construction_companies", "args": {}})
                companies = company_tools.search_construction_companies()
                if not companies:
                    return {
                        "reply": self._format_comparison(comp) + "\n\nNo companies matched the search. "
                                "BuildConsult support can review the project and broaden the search.",
                        "mode": self.mode,
                        "tool_log": tool_log,
                    }
                reply = self._format_comparison(comp) + "\n\nRegistered companies:\n" + "\n".join(
                    f"- {c['company_name']} ({c['location']}, {c['experience_years']} yrs exp) - {self._company_tag(c)}"
                    for c in companies
                )
                return {"reply": reply, "mode": self.mode, "tool_log": tool_log}
            tool_log.append({"tool": "search_construction_companies", "args": {}})
            companies = company_tools.search_construction_companies()
            if not companies:
                return {
                    "reply": "No companies matched the search. BuildConsult support can review "
                            "the project and broaden the search.",
                    "mode": self.mode,
                    "tool_log": tool_log,
                }
            listing = "\n".join(
                f"- {c['company_name']} - {c['location']} - {c['services']} ({self._company_tag(c)})"
                for c in companies
            )
            return {"reply": f"Registered companies:\n{listing}", "mode": self.mode, "tool_log": tool_log}

        # Intake flow
        if self.state.pipeline_done and project_id:
            return {
                "reply": (
                    f"Your project brief #{project_id} is saved and open to companies. Ask me about the "
                    "'budget', 'companies', 'compare proposals', or 'show brief'. "
                ),
                "mode": self.mode,
                "tool_log": tool_log,
            }

        # Try to fill the current expected field
        for field_name, _prompt in self.QUESTIONS:
            if field_name not in self.state.collected:
                parsed = self._parse_answer(field_name, text)
                if parsed is None:
                    return {
                        "reply": f"I didn't catch that. {_prompt}",
                        "mode": self.mode,
                        "tool_log": tool_log,
                    }
                self.state.collected[field_name] = parsed
                break

        # If all fields collected -> create brief and run pipeline
        if all(f in self.state.collected for f, _ in self.QUESTIONS):
            return self._run_pipeline(tool_log)

        return {"reply": self._next_question(), "mode": self.mode, "tool_log": tool_log}

    def _next_question(self) -> str:
        for field_name, prompt in self.QUESTIONS:
            if field_name not in self.state.collected:
                return prompt
        return "All details collected."

    def _run_pipeline(self, tool_log: list) -> dict:
        c = self.state.collected
        tool_log.append({"tool": "create_project_brief", "args": dict(c)})
        created = customer_tools.create_project_brief(
            full_name=c["full_name"],
            phone=c.get("phone") or "",
            customer_id=self.customer_id,
            location=c["location"],
            house_type=c["house_type"],
            bedrooms=c["bedrooms"],
            bathrooms=c["bathrooms"],
            estimated_area_sqm=c["estimated_area_sqm"],
            budget=c["budget"],
            land_owned=bool(c["land_owned"]),
            requirements=c.get("requirements") or "",
        )
        if "error" in created:
            return {"reply": f"Could not create brief: {created['error']}", "mode": self.mode, "tool_log": tool_log}

        pid = created["project_id"]
        self.state.project_id = pid
        self.state.pipeline_done = True

        tool_log.append({"tool": "assess_budget_feasibility", "args": {"project_id": pid}})
        budget = budget_tools.assess_budget_feasibility(pid)
        tool_log.append({"tool": "search_construction_companies", "args": {"location": c["location"]}})
        companies = company_tools.search_construction_companies(location=c["location"])
        tool_log.append({"tool": "submit_for_consultant_review", "args": {"project_id": pid}})
        consultant_tools.submit_for_consultant_review(pid, customer_id=self.customer_id)

        reply = (
            f"Thank you, {c['full_name']}! I've created project brief #{pid} "
            f"for your {c['house_type']} in {c['location']}.\n\n"
            + self._format_budget(budget)
            + "\n\nMatching companies found:\n"
            + "\n".join(f"- {co['company_name']} ({co['location']}) - {self._company_tag(co)}" for co in companies)
            + "\n\nYour brief is now open to construction companies - they can "
            "see it and send proposals, and you choose who to work with.\n\n"
            "Next: ask me about 'budget', 'companies', 'compare proposals', "
            "or 'show brief'."
        )
        return {"reply": reply, "mode": self.mode, "tool_log": tool_log, "project_id": pid}

    # -- formatters -----------------------------------------------------------
    @staticmethod
    def _company_tag(company: dict) -> str:
        """Label a company record honestly: fictional demo partner vs real prospect."""
        if company.get("is_demo"):
            return "fictional demo partner"
        status = company.get("partnership_status") or "prospect_not_contacted"
        return f"real directory listing - {status.replace('_', ' ')} (not a partner)"

    @staticmethod
    def _format_brief(brief: dict) -> str:
        if "error" in brief:
            return brief["error"]
        return (
            f"Project brief #{brief['id']} - {brief.get('customer_name')}\n"
            f"Location: {brief.get('location')} | Type: {brief.get('house_type')}\n"
            f"Bedrooms: {brief.get('bedrooms')} | Bathrooms: {brief.get('bathrooms')}\n"
            f"Area: {brief.get('estimated_area_sqm')} sqm | Budget: ${brief.get('budget')}\n"
            f"Land owned: {'Yes' if brief.get('land_owned') else 'No'}\n"
            f"Requirements: {brief.get('requirements') or '-'}\n"
            f"Status: {brief.get('status')}"
        )

    @staticmethod
    def _format_budget(result: dict) -> str:
        if "error" in result:
            return result["error"]
        if result.get("status") in {"insufficient_data", "no_data"}:
            return result["reason"]
        lines = [
            f"Budget assessment (project #{result['project_id']}):",
            f"- Project: {result.get('house_type')} in {result.get('location')}",
            f"- Estimated area: {result['estimated_area_sqm']} sqm",
            f"- Rate used: ${result['cost_per_sqm_used']:,.0f}/sqm "
            f"(rate source: {result['cost_assumption_location']} / {result['cost_assumption_house_type']} - may differ from the project location/type)",
            f"- Estimated construction cost: ${result['estimated_construction_cost']:,.0f} (ILLUSTRATIVE)",
        ]
        if result.get("source_note"):
            lines.append(f"- Rate source: {result['source_note']}")
        lines.append("- Rates are sample assumptions, not verified market prices.")
        if result.get("customer_budget") is not None:
            lines.append(f"- Your budget: ${result['customer_budget']:,.0f}")
            lines.append(f"- Difference: ${result['difference']:,.0f}")
            lines.append(f"- Status: {result['status'].replace('_', ' ').title()}")
        if result.get("match_note"):
            lines.append(f"- Note: {result['match_note']}")
        lines.append(f"- {result['disclaimer']}")
        return "\n".join(lines)

    @staticmethod
    def _format_comparison(comp: dict) -> str:
        if not comp.get("proposals"):
            return comp.get("message", "No proposals to compare.")
        all_demo = all(p.get("company_is_demo") for p in comp["proposals"])
        header = (
            "Proposal comparison (fictional demonstration data):"
            if all_demo
            else "Proposal comparison:"
        )
        lines = [header]
        for p in comp["proposals"]:
            lines.append(
                f"\n• {p['company_name']} ({p['company_location']}, "
                f"{p['experience_years']} yrs experience)"
            )
            lines.append(f"  Price: ${p['proposed_price']:,.0f} | Time: {p['estimated_months']} months")
            lines.append(f"  Includes: {p['included_scope']}")
            lines.append(f"  Excludes: {p['exclusions']}")
            if p["observations"]:
                lines.append(f"  Notes: {', '.join(p['observations'])}")
        lines.append(f"\n{comp['note']}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_agent():
    """Return a ClaudeAgent when an API key is configured, else DemoAgent.

    A configured key NEVER silently falls back to demo mode - API failures
    surface as explicit error replies from ClaudeAgent.respond().
    """
    if ANTHROPIC_API_KEY:
        return ClaudeAgent()
    return DemoAgent()


def get_ai_service_status() -> dict:
    """Return a secret-safe status for the customer chat UI."""
    if ANTHROPIC_API_KEY:
        return {
            "mode": "claude",
            "configured": True,
            "message": "Claude API configured.",
        }
    return {
        "mode": "demo",
        "configured": False,
        "message": (
            "Claude API key is missing. The AI chat is using deterministic "
            "demo mode, not a real AI response."
        ),
    }
