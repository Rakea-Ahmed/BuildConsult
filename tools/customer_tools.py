"""Customer / project-brief tools.

All functions use parameterized SQL and return plain dicts so they can be
safely serialised and handed back to the LLM as tool results.
"""

import re

from database import STATUS_DRAFT, get_connection, utc_now

EDITABLE_FIELDS = {
    "location",
    "house_type",
    "bedrooms",
    "bathrooms",
    "estimated_area_sqm",
    "budget",
    "land_owned",
    "requirements",
}

# Statuses in which a CUSTOMER may still edit their brief. Approved, rejected
# and closed projects are frozen for customers; consultants may edit anything
# except closed projects (enforced below).
CUSTOMER_EDITABLE_STATUSES = {"draft", "submitted", "under_review", "pending_review"}

# Below this USD amount a "full construction project" budget is almost
# certainly a unit error (e.g. 40 instead of 40000). Warn, never modify.
LOW_BUDGET_THRESHOLD = 1000.0

# Deterministic USD budget normalisation. Accepts ints/floats and common
# string expressions ("40k", "$40,000", "40 thousand", "1.5k", "$1.2m",
# "1 million", "40000 USD", "about 40k"). Ambiguous input is rejected so the
# customer can be asked to clarify - the parser never guesses.
_BUDGET_HEDGE = re.compile(r"^(?:about|approximately|approx\.?|around|roughly|~)\s+", re.IGNORECASE)
_BUDGET_MULTIPLIERS = {
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
}
_BUDGET_NUMBER = re.compile(r"^(\d+(?:\.\d+)?)\s*([kKmM]|thousand|million)?$")


def parse_budget(value):
    """Normalise a budget expression to a full USD float.

    Returns {"ok", "value", "original", "error"}. ``value`` is None when
    ``ok`` is False. Numeric input is never multiplied; only explicit
    magnitude suffixes/words are.
    """
    original = value

    def _fail(msg):
        return {"ok": False, "value": None, "original": original, "error": msg}

    if value is None or (isinstance(value, str) and not value.strip()):
        return _fail("Budget is empty.")
    if isinstance(value, bool):
        return _fail(f"Could not understand budget '{value}'.")
    if isinstance(value, (int, float)):
        num = float(value)
        if num < 0:
            return _fail("Budget cannot be negative.")
        return {"ok": True, "value": num, "original": original, "error": None}

    s = str(value).strip()
    s = _BUDGET_HEDGE.sub("", s).strip()
    s = s.replace(",", "").replace("$", "")
    s = re.sub(r"\b(?:usd|dollars?|bucks?)\b", "", s, flags=re.IGNORECASE).strip()

    m = _BUDGET_NUMBER.match(s)
    if not m:
        return _fail(
            f"Could not understand budget '{value}'. Please state the full "
            "USD amount (e.g. 40000)."
        )
    num = float(m.group(1))
    suffix = (m.group(2) or "").lower()
    value_usd = num * _BUDGET_MULTIPLIERS.get(suffix, 1.0)
    if value_usd < 0:
        return _fail("Budget cannot be negative.")
    return {"ok": True, "value": value_usd, "original": original, "error": None}


def _budget_warning(budget) -> str | None:
    """Return a non-blocking warning for implausibly low budgets."""
    if budget is None:
        return None
    try:
        value = float(budget)
    except (TypeError, ValueError):
        return None
    if value < LOW_BUDGET_THRESHOLD:
        return (
            f"Budget ${value:,.0f} is suspiciously low for a construction "
            "project - it may be a unit error (e.g. 40 instead of 40000). "
            "Confirm the full USD amount with the customer. The recorded "
            "value was NOT changed."
        )
    return None


def _row_to_dict(row) -> dict:
    if row is None:
        return {}
    return dict(row)


def create_project_brief(
    full_name: str,
    phone: str,
    location: str,
    house_type: str,
    bedrooms: int,
    bathrooms: int,
    estimated_area_sqm: float,
    budget: float,
    land_owned: bool,
    requirements: str = "",
    customer_id: int | None = None,
) -> dict:
    """Create a customer record (unless customer_id given) and a project brief."""
    if customer_id is None and (not full_name or not str(full_name).strip()):
        return {"error": "full_name is required."}
    if bedrooms is not None and int(bedrooms) < 0:
        return {"error": "bedrooms cannot be negative."}
    if bathrooms is not None and int(bathrooms) < 0:
        return {"error": "bathrooms cannot be negative."}
    if estimated_area_sqm is not None and float(estimated_area_sqm) <= 0:
        return {"error": "estimated_area_sqm must be positive."}

    parsed_budget = parse_budget(budget) if budget is not None else {"ok": True, "value": None}
    if budget is not None and not parsed_budget["ok"]:
        return {"error": parsed_budget["error"], "budget_raw": budget}

    conn = get_connection()
    try:
        display_name = (full_name or "").strip()
        if customer_id is not None:
            existing = conn.execute(
                "SELECT id, full_name, phone FROM customers WHERE id = ?",
                (int(customer_id),),
            ).fetchone()
            if existing is None:
                return {"error": f"Customer {customer_id} not found."}
            customer_id = int(customer_id)
            display_name = (existing["full_name"] or "").strip() or display_name
            updates, params = [], []
            if not (existing["full_name"] or "").strip() and (full_name or "").strip():
                updates.append("full_name = ?")
                params.append(full_name.strip())
            if not (existing["phone"] or "").strip() and (phone or "").strip():
                updates.append("phone = ?")
                params.append(phone.strip())
            if updates:
                params.append(customer_id)
                conn.execute(
                    f"UPDATE customers SET {', '.join(updates)} WHERE id = ?",
                    params,
                )
        else:
            cur = conn.execute(
                "INSERT INTO customers (full_name, phone, created_at) VALUES (?, ?, ?)",
                (full_name.strip(), (phone or "").strip(), utc_now()),
            )
            customer_id = cur.lastrowid
        cur = conn.execute(
            """INSERT INTO project_requests
               (customer_id, location, house_type, bedrooms, bathrooms,
                estimated_area_sqm, budget, land_owned, requirements, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                customer_id,
                location,
                house_type,
                int(bedrooms) if bedrooms is not None else None,
                int(bathrooms) if bathrooms is not None else None,
                float(estimated_area_sqm) if estimated_area_sqm is not None else None,
                parsed_budget["value"],
                1 if land_owned else 0,
                requirements or "",
                STATUS_DRAFT,
                utc_now(),
            ),
        )
        project_id = cur.lastrowid
        conn.commit()
        result = {
            "customer_id": customer_id,
            "project_id": project_id,
            "status": STATUS_DRAFT,
            "message": f"Project brief #{project_id} created for {display_name}.",
        }
        warning = _budget_warning(parsed_budget["value"])
        if warning:
            result["budget_warning"] = warning
        if budget is not None:
            result["budget_raw"] = budget
            result["budget"] = parsed_budget["value"]
        return result
    finally:
        conn.close()


def get_project_brief(project_id: int) -> dict:
    """Fetch a project brief joined with customer info."""
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT p.*, c.full_name AS customer_name, c.phone AS customer_phone
               FROM project_requests p
               JOIN customers c ON c.id = p.customer_id
               WHERE p.id = ?""",
            (int(project_id),),
        ).fetchone()
        if row is None:
            return {"error": f"Project {project_id} not found."}
        brief = _row_to_dict(row)
        brief["land_owned"] = bool(brief.get("land_owned"))
        return brief
    finally:
        conn.close()


def update_project_requirements(project_id: int, updates: dict, actor: dict | None = None) -> dict:
    """Update allowed fields on an existing project brief.

    ``actor`` is optional but recommended: when supplied, role and ownership
    rules are enforced here (not just in the UI). Customers may only edit
    briefs in CUSTOMER_EDITABLE_STATUSES; consultants may edit any status
    except 'closed'. With no actor, only the 'closed' freeze is enforced.
    """
    if not isinstance(updates, dict) or not updates:
        return {"error": "No updates provided."}

    clean = {}
    budget_error = None
    budget_raw = None
    for key, value in updates.items():
        if key == "budget" and value is not None:
            parsed = parse_budget(value)
            if parsed["ok"]:
                clean[key] = parsed["value"]
                budget_raw = parsed["original"]
            else:
                # Skip only the invalid budget field; never erase a valid one.
                budget_error = parsed["error"]
        elif key in EDITABLE_FIELDS:
            if key == "land_owned":
                clean[key] = 1 if value else 0
            elif key in ("bedrooms", "bathrooms") and value is not None:
                clean[key] = int(value)
            elif key == "estimated_area_sqm" and value is not None:
                clean[key] = float(value)
            else:
                clean[key] = value
        # Unknown keys are silently ignored to avoid arbitrary column writes.

    if not clean:
        if budget_error:
            return {"error": budget_error}
        return {"error": "No valid fields to update."}

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, customer_id, status FROM project_requests WHERE id = ?",
            (int(project_id),),
        ).fetchone()
        if row is None:
            return {"error": f"Project {project_id} not found."}

        status = row["status"]
        if actor is not None:
            role = actor.get("role")
            if role == "customer":
                if actor.get("customer_id") != row["customer_id"]:
                    return {"error": "You do not have access to this project."}
                if status not in CUSTOMER_EDITABLE_STATUSES:
                    return {"error": (
                        f"Cannot modify a project in status '{status}'. "
                        "Approved, rejected and closed briefs are frozen for customers."
                    )}
            elif role == "consultant":
                if status == "closed":
                    return {"error": "Closed projects cannot be modified."}
            else:
                return {"error": "Unsupported actor role for brief updates."}
        elif status == "closed":
            return {"error": "Closed projects cannot be modified."}

        set_clause = ", ".join(f"{k} = ?" for k in clean)
        conn.execute(
            f"UPDATE project_requests SET {set_clause} WHERE id = ?",
            (*clean.values(), int(project_id)),
        )
        conn.commit()
        result = {
            "project_id": int(project_id),
            "updated_fields": list(clean.keys()),
            "message": f"Project {project_id} updated.",
        }
        if "budget" in clean:
            warning = _budget_warning(clean["budget"])
            if warning:
                result["budget_warning"] = warning
            result["budget_raw"] = budget_raw
            result["budget"] = clean["budget"]
        if budget_error:
            result["budget_error"] = budget_error
        return result
    finally:
        conn.close()
