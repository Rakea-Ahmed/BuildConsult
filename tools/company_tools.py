"""Company search, proposal retrieval and comparison tools."""

from database import get_connection


def search_construction_companies(
    location: str | None = None,
    limit: int = 10,
) -> list[dict]:
    """Search registered construction companies.

    Filters by location substring when provided (matched against the
    company's location AND its free-text services field).

    LIMITATION: there is deliberately NO house_type filter. The services
    column is free text - only some demo records mention "villa"/"residential"
    and real directory listings say only "construction services", so a
    house-type match would silently exclude or mislabel companies. Fit for
    a given house type must be judged by the consultant from the services
    text returned here.
    """
    conn = get_connection()
    try:
        sql = "SELECT * FROM construction_companies WHERE 1=1"
        params: list = []
        if location:
            sql += " AND (LOWER(location) LIKE LOWER(?) OR LOWER(services) LIKE LOWER(?))"
            params.extend([f"%{location}%", f"%{location}%"])
        sql += " ORDER BY experience_years DESC, id LIMIT ?"
        params.append(int(limit))
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_company_proposals(project_id: int | None = None, company_id: int | None = None) -> list[dict]:
    """Return proposals, optionally filtered by project and/or company."""
    conn = get_connection()
    try:
        sql = """
            SELECT cp.*, co.company_name, co.location AS company_location,
                   co.experience_years, co.is_demo AS company_is_demo,
                   co.partnership_status AS company_partnership_status,
                   p.location AS project_location,
                   p.house_type, p.bedrooms, p.budget AS project_budget
            FROM company_proposals cp
            JOIN construction_companies co ON co.id = cp.company_id
            JOIN project_requests p ON p.id = cp.project_id
            WHERE 1=1
        """
        params: list = []
        if project_id is not None:
            sql += " AND cp.project_id = ?"
            params.append(int(project_id))
        if company_id is not None:
            sql += " AND cp.company_id = ?"
            params.append(int(company_id))
        sql += " ORDER BY cp.proposed_price ASC"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def compare_company_proposals(project_id: int) -> dict:
    """Compare all proposals for a project across price, time, scope.

    The comparison deliberately does NOT pick a winner on price alone - it
    returns structured data plus qualitative notes so a human can decide.
    """
    proposals = get_company_proposals(project_id=project_id)
    if not proposals:
        return {
            "project_id": int(project_id),
            "proposals": [],
            "message": "No proposals found for this project.",
        }

    prices = [p["proposed_price"] for p in proposals if p.get("proposed_price") is not None]
    cheapest = min(prices) if prices else None
    fastest = min(
        (p["estimated_months"] for p in proposals if p.get("estimated_months") is not None),
        default=None,
    )

    comparison = []
    for p in proposals:
        notes = []
        if cheapest is not None and p.get("proposed_price") == cheapest:
            notes.append("Lowest price")
        if fastest is not None and p.get("estimated_months") == fastest:
            notes.append("Fastest timeline")
        included = (p.get("included_scope") or "").lower()
        excluded = (p.get("exclusions") or "").lower()
        if "turnkey" in included:
            notes.append("Turnkey scope")
        if "landscap" in excluded or "paving" in excluded:
            notes.append("External works excluded - check site costs")
        comparison.append(
            {
                "proposal_id": p["id"],
                "company_name": p["company_name"],
                "company_location": p["company_location"],
                "company_is_demo": p.get("company_is_demo"),
                "experience_years": p["experience_years"],
                "proposed_price": p["proposed_price"],
                "estimated_months": p["estimated_months"],
                "included_scope": p.get("included_scope"),
                "exclusions": p.get("exclusions"),
                "status": p.get("status"),
                "visible_to_customer": p.get("visible_to_customer"),
                "observations": notes,
            }
        )

    all_demo = all(p.get("company_is_demo") for p in comparison)
    data_note = (
        "All proposals are fictional demonstration data."
        if all_demo
        else "Proposals come from recorded submissions; verify company status before relying on them."
    )
    return {
        "project_id": int(project_id),
        "proposals": comparison,
        "cheapest_price": cheapest,
        "fastest_months": fastest,
        "note": (
            "Comparison shows trade-offs only. Price is not the only factor - "
            "review included/excluded scope and timelines before deciding. "
            + data_note
        ),
    }
