"""Consultant review tools.

IMPORTANT: only a human consultant may approve or reject a project brief.
These functions are thin, guarded delegates to the authoritative workflow
engine (workflow.py) - they never bypass status-transition rules, never
skip project_status_history, and never auto-approve anything.
"""

from database import get_connection

import workflow


def _customer_actor(conn, customer_id: int) -> dict:
    """Build the best available customer actor for audit/history records."""
    row = conn.execute(
        "SELECT username FROM users WHERE customer_id = ? AND role = 'customer' ORDER BY id LIMIT 1",
        (int(customer_id),),
    ).fetchone()
    return {
        "role": "customer",
        "customer_id": int(customer_id),
        "username": row["username"] if row else f"customer_{int(customer_id)}",
    }


def submit_for_consultant_review(project_id: int, consultant_name: str = "", customer_id: int | None = None) -> dict:
    """Submit a project brief (legacy name - now opens it to companies).

    Delegates to workflow.customer_submit_project so the transition is
    validated and recorded in project_status_history. A successful
    submission sets the project to 'open_for_proposals' - visible to all
    eligible companies immediately, with no consultant review step.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, customer_id FROM project_requests WHERE id = ?",
            (int(project_id),),
        ).fetchone()
        if row is None:
            return {"error": f"Project {project_id} not found."}
        if customer_id is not None and int(customer_id) != row["customer_id"]:
            return {"error": "Project not found or not accessible to this customer."}
        actor = _customer_actor(conn, row["customer_id"])
    finally:
        conn.close()
    return workflow.customer_submit_project(int(project_id), actor)


def _record_decision(project_id: int, consultant_name: str, review_notes: str, decision: str) -> dict:
    """Guarded delegate to the workflow engine's human review functions."""
    if decision not in {"approved", "rejected"}:
        return {"error": "decision must be one of ['approved', 'rejected']."}
    if not consultant_name or not str(consultant_name).strip():
        return {"error": "consultant_name is required - a human must take responsibility."}

    actor = {
        "role": "consultant",
        "username": consultant_name.strip(),
        "full_name": consultant_name.strip(),
    }
    if decision == "approved":
        res = workflow.consultant_approve_brief(int(project_id), actor, review_notes or "")
    else:
        res = workflow.consultant_reject_brief(int(project_id), actor, review_notes or "")
    if "error" in res:
        return res
    return {
        "project_id": int(project_id),
        "decision": decision,
        "status": res.get("status"),
        "consultant_name": consultant_name.strip(),
        "message": res.get("message", f"Project {project_id} marked as {decision}."),
    }


def approve_project_brief(project_id: int, consultant_name: str, review_notes: str = "") -> dict:
    """Record a human consultant's approval via the workflow engine."""
    return _record_decision(project_id, consultant_name, review_notes, "approved")


def reject_project_brief(project_id: int, consultant_name: str, review_notes: str = "") -> dict:
    """Record a human consultant's rejection via the workflow engine."""
    return _record_decision(project_id, consultant_name, review_notes, "rejected")
