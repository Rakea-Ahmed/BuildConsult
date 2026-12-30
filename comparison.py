"""BuildConsult AI proposal comparison engine (Phase 2d).

A dedicated, one-shot comparison generator - separate from the
conversational agent. The customer explicitly triggers it for one of their
own projects; the engine snapshots the project brief and ALL current
proposals, computes deterministic facts in Python, asks Claude for the
explanatory analysis, validates the response, and persists an immutable
report in ``ai_comparisons``.

Rules enforced here:
- Only the project-owning customer may generate/view comparisons
  (Phase 3C: consultant access removed - consultants are not marketplace
  participants; historical records are unaffected).
- Proposal IDs are never accepted from the caller - the engine always reads
  every proposal belonging to the verified project.
- Snapshots are immutable: editing company_proposals never alters saved
  reports; a new comparison is a new row.
- No winner is ever selected; the customer decides.
- Claude failures return a clear error and save NOTHING.
"""

import json

from database import get_connection, utc_now
from auth import PermissionError_, require_project_access, require_role
import agent

# Required report sections (validated case-insensitively before saving).
REQUIRED_SECTIONS = [
    "executive summary",
    "customer requirements",
    "side-by-side",
    "budget analysis",
    "land suitability",
    "construction scope",
    "timeline",
    "strengths",
    "weaknesses",
    "missing information",
    "questions",
    "final neutral summary",
]

COMPARISON_SYSTEM = """You are BuildConsult's proposal comparison analyst. You
receive a customer's original project brief, every construction company
proposal submitted for it, and deterministic facts computed by Python
(budget differences, price spread, missing fields).

Produce a Markdown report with EXACTLY these section headings, in order:
1. Executive Summary
2. Original Customer Requirements
3. Side-by-Side Proposal Comparison
4. Budget Analysis
5. Land Suitability Analysis
6. Construction Scope Comparison
7. Timeline Comparison
8. Strengths of Each Proposal
9. Weaknesses and Limitations
10. Missing Information and Risks
11. Questions the Customer Should Ask
12. Final Neutral Summary

Rules:
- Reference each company by name AND proposal id.
- Separate VERIFIED FACTS (the deterministic facts provided, and fields
  literally present in the proposals) from COMPANY CLAIMS (anything a
  company asserts about itself, its land, materials, licences or quality)
  and from MISSING INFORMATION. Never present a company claim as verified.
- Never invent proposal details, prices, land listings or credentials.
- Do not declare a winning company or a single "best" choice - present
  trade-offs neutrally; the customer decides.
- Do not invent numerical scores. Only use numbers present in the input.
- Explain what you observed, which proposal field supports it, why it
  matters to the customer, and what is missing.
"""


class ComparisonError(Exception):
    """Raised when a comparison cannot be produced (bad input or AI failure)."""


def _conn():
    return get_connection()


def _fetch_brief(conn, project_id: int) -> dict:
    row = conn.execute(
        """SELECT p.*, c.full_name AS customer_name
           FROM project_requests p JOIN customers c ON c.id = p.customer_id
           WHERE p.id = ?""",
        (int(project_id),),
    ).fetchone()
    if row is None:
        raise ComparisonError(f"Project {project_id} not found.")
    brief = dict(row)
    brief["land_owned"] = bool(brief.get("land_owned"))
    return brief


def _fetch_proposals(conn, project_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT cp.id AS proposal_id, cp.project_id, cp.company_id,
                  cp.proposed_price, cp.estimated_months, cp.included_scope,
                  cp.exclusions, cp.proposal_notes, cp.status,
                  cp.visible_to_customer, cp.submitted_by,
                  co.company_name, co.location AS company_location,
                  co.services AS company_services, co.experience_years,
                  co.is_demo AS company_is_demo,
                  co.partnership_status AS company_partnership_status
           FROM company_proposals cp
           JOIN construction_companies co ON co.id = cp.company_id
           WHERE cp.project_id = ?
           ORDER BY cp.id""",
        (int(project_id),),
    ).fetchall()
    return [dict(r) for r in rows]


def _deterministic_facts(brief: dict, proposals: list[dict]) -> dict:
    """Python-computed facts - the only numbers the report may rely on."""
    budget = brief.get("budget")
    facts = {"proposal_count": len(proposals), "budget": budget}
    priced = [p for p in proposals if p.get("proposed_price") is not None]
    if priced:
        prices = [float(p["proposed_price"]) for p in priced]
        facts["price_spread"] = max(prices) - min(prices)
        facts["cheapest_proposal_id"] = min(
            priced, key=lambda p: float(p["proposed_price"]))["proposal_id"]
    timed = [p for p in proposals if p.get("estimated_months") is not None]
    if timed:
        facts["fastest_proposal_id"] = min(
            timed, key=lambda p: int(p["estimated_months"]))["proposal_id"]
    if budget is not None:
        within, over = [], []
        for p in priced:
            diff = float(p["proposed_price"]) - float(budget)
            entry = {
                "proposal_id": p["proposal_id"],
                "company_name": p["company_name"],
                "quoted_price": float(p["proposed_price"]),
                "difference_vs_budget": diff,
            }
            (within if diff <= 0 else over).append(entry)
        facts["within_budget"] = within
        facts["over_budget"] = over
    missing = {}
    for p in proposals:
        gaps = [f for f in ("proposed_price", "estimated_months",
                            "included_scope", "exclusions", "proposal_notes")
                if p.get(f) in (None, "")]
        if gaps:
            missing[p["proposal_id"]] = gaps
    facts["missing_fields_by_proposal"] = missing
    return facts


def _build_prompt(brief: dict, proposals: list[dict], facts: dict) -> str:
    brief_view = {k: brief.get(k) for k in (
        "id", "location", "house_type", "bedrooms", "bathrooms",
        "estimated_area_sqm", "budget", "land_owned", "requirements", "status",
    )}
    return (
        "PROJECT BRIEF (original customer requirements):\n"
        + json.dumps(brief_view, indent=2, default=str)
        + "\n\nPROPOSALS (complete submitted data):\n"
        + json.dumps(proposals, indent=2, default=str)
        + "\n\nDETERMINISTIC FACTS (computed by Python - the only verified "
          "numbers; treat everything else as company claims or missing data):\n"
        + json.dumps(facts, indent=2, default=str)
        + "\n\nWrite the comparison report now."
    )


def _call_claude(prompt: str, client=None) -> tuple[str, str]:
    """Call Claude once. Returns (report_text, model). Raises ComparisonError."""
    if client is None:
        if not agent.ANTHROPIC_API_KEY:
            raise ComparisonError(
                "ANTHROPIC_API_KEY is not configured - the AI comparison "
                "engine is unavailable."
            )
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=agent.ANTHROPIC_API_KEY)
        except Exception as exc:
            raise ComparisonError(f"Claude client unavailable: {exc}") from exc
    try:
        response = client.messages.create(
            model=agent.ANTHROPIC_MODEL,
            max_tokens=8192,
            system=COMPARISON_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        raise ComparisonError(
            f"Claude API request failed: {agent.format_api_error(exc)}"
        ) from exc
    text = "".join(
        getattr(b, "text", "") for b in getattr(response, "content", [])
        if getattr(b, "type", None) == "text"
    ).strip()
    if not text:
        raise ComparisonError("Claude returned an empty comparison report.")
    low = text.lower()
    missing = [s for s in REQUIRED_SECTIONS if s not in low]
    if missing:
        raise ComparisonError(
            "Claude response failed validation - missing sections: "
            + ", ".join(missing)
        )
    return text, agent.ANTHROPIC_MODEL


def generate_comparison(project_id: int, actor: dict, client=None) -> dict:
    """Generate and persist an AI comparison for the actor's own project.

    ``client`` may be injected for tests (anything with
    ``messages.create`` returning ``content`` blocks).
    """
    require_role(actor, "customer")
    project = require_project_access(actor, project_id)
    conn = _conn()
    try:
        brief = _fetch_brief(conn, project["id"])
        proposals = _fetch_proposals(conn, project["id"])
    finally:
        conn.close()
    if not proposals:
        return {"error": "No proposals have been submitted for this project yet."}

    facts = _deterministic_facts(brief, proposals)
    snapshot = {
        "project_brief": {k: brief.get(k) for k in (
            "id", "customer_id", "location", "house_type", "bedrooms",
            "bathrooms", "estimated_area_sqm", "budget", "land_owned",
            "requirements", "status", "created_at",
        )},
        "proposals": proposals,
        "deterministic_facts": facts,
    }
    try:
        report_text, model = _call_claude(_build_prompt(brief, proposals, facts), client)
    except ComparisonError as exc:
        return {"error": str(exc)}

    conn = _conn()
    try:
        cur = conn.execute(
            """INSERT INTO ai_comparisons
               (project_id, customer_id, report_text, proposals_snapshot,
                proposal_ids, model, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                int(project["id"]), int(project["customer_id"]), report_text,
                json.dumps(snapshot, default=str),
                json.dumps([p["proposal_id"] for p in proposals]),
                model, utc_now(),
            ),
        )
        conn.commit()
        comparison_id = cur.lastrowid
    finally:
        conn.close()
    return {
        "comparison_id": comparison_id,
        "project_id": int(project["id"]),
        "proposal_count": len(proposals),
        "model": model,
        "report_text": report_text,
        "message": "Comparison generated and saved. It will not change if proposals are edited later.",
    }


def list_comparisons(project_id: int, actor: dict) -> list[dict]:
    """Comparison history metadata - project-owning customer only."""
    require_role(actor, "customer")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT id, project_id, customer_id, proposal_ids, model, created_at
               FROM ai_comparisons WHERE project_id = ? ORDER BY id DESC""",
            (int(project_id),),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["proposal_ids"] = json.loads(d["proposal_ids"])
            except Exception:
                pass
            out.append(d)
        return out
    finally:
        conn.close()


def get_comparison(comparison_id: int, actor: dict) -> dict:
    """Fetch one saved comparison - project-owning customer only."""
    require_role(actor, "customer")
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT * FROM ai_comparisons WHERE id = ?", (int(comparison_id),)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise PermissionError_(f"Comparison {comparison_id} not found.")
    comp = dict(row)
    require_project_access(actor, comp["project_id"])
    for key in ("proposals_snapshot", "proposal_ids"):
        try:
            comp[key] = json.loads(comp[key])
        except Exception:
            pass
    return comp
