"""Project workflow engine: status transitions, assignments, proposals,
customer preferences and consultant actions.

Every function enforces role permissions via auth.py and records history.
Nothing advances a project automatically - each transition requires an
explicit, authorised action.
"""

from database import get_connection, utc_now
from auth import (
    PermissionError_,
    actor_label,
    can_view_project,
    get_project,
    get_proposal,
    list_projects_for_actor,
    require_project_access,
    require_role,
)

# Allowed forward transitions per action. 'rejected' is a terminal branch.
REVIEWABLE = {"draft", "submitted", "under_review", "pending_review"}
# Projects in these statuses may receive (additional) company assignments.
# Assignment stays open until the customer selects a company.
ASSIGNABLE = {"approved", "company_assigned", "proposals_received", "proposals_shared"}
# Projects that may receive company proposals. Legacy consultant-gated
# statuses remain accepted for historical rows; closed / customer_selected /
# introduced / rejected / draft are rejected.
PROPOSAL_STATUSES = {
    "open_for_proposals", "proposals_received",
    "company_assigned", "proposals_shared",
}
SHAREABLE_PROJECT_STATUSES = {"proposals_received", "company_assigned", "proposals_shared"}
SELECTABLE = {
    "open_for_proposals", "proposals_received",
    "proposals_shared", "company_assigned",
}


def _conn():
    return get_connection()


def _set_status(conn, project_id: int, new_status: str, actor: dict, note: str = "") -> None:
    row = conn.execute(
        "SELECT status FROM project_requests WHERE id = ?", (int(project_id),)
    ).fetchone()
    old = row["status"] if row else None
    conn.execute(
        "UPDATE project_requests SET status = ? WHERE id = ?",
        (new_status, int(project_id)),
    )
    conn.execute(
        """INSERT INTO project_status_history
           (project_id, from_status, to_status, actor, note, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (int(project_id), old, new_status, actor_label(actor), note, utc_now()),
    )


def _log_action(conn, project_id: int, actor: dict, action: str, details: str = "") -> None:
    conn.execute(
        """INSERT INTO consultant_actions
           (project_id, actor_name, action, details, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (int(project_id), actor_label(actor), action, details, utc_now()),
    )


def _get_project_row(conn, project_id: int):
    return conn.execute(
        "SELECT * FROM project_requests WHERE id = ?", (int(project_id),)
    ).fetchone()


# ---------------------------------------------------------------------------
# Customer actions
# ---------------------------------------------------------------------------

def customer_submit_project(project_id: int, actor: dict) -> dict:
    """Customer submits their own completed brief.

    Marketplace rule: a successful submission opens the project to all
    eligible companies immediately (open_for_proposals). No consultant
    review or approval step. Incomplete briefs (missing location or house
    type) cannot enter the marketplace.
    """
    require_role(actor, "customer")
    project = require_project_access(actor, project_id)
    if project["status"] not in {"draft", "pending_review", "rejected"}:
        return {"error": f"Cannot submit a project in status '{project['status']}'."}
    if not (project.get("location") or "").strip() or not (project.get("house_type") or "").strip():
        return {"error": "Project brief is incomplete - location and house type are required before submitting."}
    conn = _conn()
    try:
        _set_status(conn, project_id, "open_for_proposals", actor, "Customer submitted request - open to companies")
        conn.commit()
        return {"project_id": project_id, "status": "open_for_proposals",
                "message": "Request submitted - construction companies can now see your project and send proposals."}
    finally:
        conn.close()


def customer_set_preference(project_id: int, actor: dict, company_id: int, note: str = "") -> dict:
    """Customer records which company they prefer (not a binding contract)."""
    require_role(actor, "customer")
    project = require_project_access(actor, project_id)
    if project["status"] not in SELECTABLE:
        return {"error": f"Cannot record a preference while status is '{project['status']}'."}
    conn = _conn()
    try:
        # Marketplace rule: the customer may select any company that has
        # submitted a proposal for this project. No consultant sharing or
        # assignment is required.
        prop = conn.execute(
            """SELECT id FROM company_proposals
               WHERE project_id = ? AND company_id = ?""",
            (int(project_id), int(company_id)),
        ).fetchone()
        if prop is None:
            return {"error": "That company has not submitted a proposal for this project."}
        conn.execute(
            """INSERT INTO customer_preferences
               (project_id, customer_id, company_id, note, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (int(project_id), actor["customer_id"], int(company_id), note, utc_now()),
        )
        # Outcome tracking: mark the selected proposal and close out the
        # others - all in the same transaction as the selection itself.
        conn.execute(
            """UPDATE company_proposals SET status = 'selected'
               WHERE project_id = ? AND company_id = ?""",
            (int(project_id), int(company_id)),
        )
        conn.execute(
            """UPDATE company_proposals SET status = 'not_selected'
               WHERE project_id = ? AND company_id != ?
                 AND status IN ('submitted', 'shared')""",
            (int(project_id), int(company_id)),
        )
        # Notifications - no confidential data in any message.
        sel_name = conn.execute(
            "SELECT company_name FROM construction_companies WHERE id = ?",
            (int(company_id),),
        ).fetchone()
        sel_name = sel_name["company_name"] if sel_name else f"company #{company_id}"
        _notify_role(
            conn, "company", company_id, "proposal_selected",
            "Your proposal was selected",
            f"The customer selected {sel_name} for their project. "
            "Customer contact details are now available on your My Proposals page.",
            project_id,
        )
        _notify_role(
            conn, "company", company_id, "contact_available",
            "Customer contact information available",
            "The customer selected your company - their contact details "
            "are now visible on your My Proposals page.",
            project_id,
        )
        for row in conn.execute(
            """SELECT DISTINCT company_id FROM company_proposals
               WHERE project_id = ? AND company_id != ?""",
            (int(project_id), int(company_id)),
        ).fetchall():
            _notify_role(
                conn, "company", row["company_id"], "proposal_not_selected",
                "Proposal outcome",
                "The customer selected a different company for this project. "
                "Thank you for your proposal.",
                project_id,
            )
        _notify_role(
            conn, "customer", project["customer_id"], "selection_confirmed",
            "Selection confirmed",
            f"You selected {sel_name}. They can now see your contact details "
            "and will reach out to arrange the next steps.",
            project_id,
        )
        _set_status(conn, project_id, "customer_selected", actor,
                    f"Customer prefers company #{company_id}" + (f": {note}" if note else ""))
        conn.commit()
        return {"project_id": project_id, "status": "customer_selected",
                "message": "Your selection has been recorded. The company will contact you directly to arrange the next steps."}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Consultant actions
# ---------------------------------------------------------------------------

def consultant_start_review(project_id: int, actor: dict) -> dict:
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] not in {"submitted", "pending_review"}:
            return {"error": f"Cannot start review from status '{project['status']}'."}
        _set_status(conn, project_id, "under_review", actor, "Consultant opened review")
        _log_action(conn, project_id, actor, "start_review")
        conn.commit()
        return {"project_id": project_id, "status": "under_review"}
    finally:
        conn.close()


def consultant_approve_brief(project_id: int, actor: dict, notes: str = "") -> dict:
    """Human consultant approves the brief. Recorded in consultant_reviews."""
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] == "approved":
            return {"error": "Project is already approved - duplicate approvals are not recorded."}
        if project["status"] not in REVIEWABLE | {"approved"}:
            return {"error": f"Cannot approve from status '{project['status']}'."}
        conn.execute(
            """INSERT INTO consultant_reviews
               (project_id, consultant_name, review_notes, decision, reviewed_at)
               VALUES (?, ?, ?, 'approved', ?)""",
            (int(project_id), actor_label(actor), notes, utc_now()),
        )
        _set_status(conn, project_id, "approved", actor, notes or "Brief approved")
        _log_action(conn, project_id, actor, "approve_brief", notes)
        conn.commit()
        return {"project_id": project_id, "status": "approved",
                "message": "Brief approved. You may now assign a construction company."}
    finally:
        conn.close()


def consultant_reject_brief(project_id: int, actor: dict, notes: str = "") -> dict:
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] not in REVIEWABLE:
            return {"error": f"Cannot reject from status '{project['status']}'."}
        conn.execute(
            """INSERT INTO consultant_reviews
               (project_id, consultant_name, review_notes, decision, reviewed_at)
               VALUES (?, ?, ?, 'rejected', ?)""",
            (int(project_id), actor_label(actor), notes, utc_now()),
        )
        _set_status(conn, project_id, "rejected", actor, notes or "Brief rejected")
        _log_action(conn, project_id, actor, "reject_brief", notes)
        conn.commit()
        return {"project_id": project_id, "status": "rejected",
                "message": "Brief rejected. The customer may revise and resubmit."}
    finally:
        conn.close()


def consultant_assign_company(
    project_id: int, actor: dict, company_id: int, note: str = "", share_contact: bool = False
) -> dict:
    """Assign a company to an approved project.

    Only demo partners or companies with partnership_status='active_partner'
    may be assigned - real prospects that have not agreed cannot receive
    customer projects.
    """
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] not in ASSIGNABLE:
            return {"error": (
                f"Cannot assign companies while status is '{project['status']}' "
                "(assignments close once the customer selects a company)."
            )}
        company = conn.execute(
            "SELECT * FROM construction_companies WHERE id = ?", (int(company_id),)
        ).fetchone()
        if company is None:
            return {"error": "Company not found."}
        if company["partnership_status"] not in ("demo_partner", "active_partner"):
            return {
                "error": (
                    f"{company['company_name']} is '{company['partnership_status']}' - "
                    "only demo partners or active partners can receive assignments. "
                    "Contact and onboard the company first."
                )
            }
        existing = conn.execute(
            """SELECT id FROM project_assignments
               WHERE project_id = ? AND company_id = ? AND status = 'assigned'""",
            (int(project_id), int(company_id)),
        ).fetchone()
        if existing:
            return {"error": "That company is already assigned to this project."}
        conn.execute(
            """INSERT INTO project_assignments
               (project_id, company_id, assigned_by, note, share_contact,
                status, created_at)
               VALUES (?, ?, ?, ?, ?, 'assigned', ?)""",
            (int(project_id), int(company_id), actor_label(actor), note,
             1 if share_contact else 0, utc_now()),
        )
        # Only the first assignment advances the project to 'company_assigned';
        # later assignments keep the current status (e.g. proposals_received).
        if project["status"] == "approved":
            _set_status(conn, project_id, "company_assigned", actor,
                        f"Assigned {company['company_name']}" + (f": {note}" if note else ""))
        _log_action(conn, project_id, actor, "assign_company",
                    f"company_id={company_id} {company['company_name']}")
        conn.commit()
        return {"project_id": project_id, "status": project["status"] if project["status"] != "approved" else "company_assigned",
                "company": company["company_name"],
                "message": f"{company['company_name']} assigned. They can now see the brief and submit a proposal."}
    finally:
        conn.close()


def consultant_revoke_assignment(
    project_id: int, company_id: int, actor: dict, note: str = ""
) -> dict:
    """Revoke a company's active assignment without deleting history.

    The assignment row is kept with status='revoked'; the company immediately
    loses project access, proposal visibility and submission ability because
    every access check filters on status='assigned'. Existing quotations and
    assignment history are preserved.
    """
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] in {"closed", "customer_selected", "introduced"}:
            return {"error": (
                f"Cannot revoke assignments while status is '{project['status']}'."
            )}
        row = conn.execute(
            """SELECT a.id, a.status, co.company_name FROM project_assignments a
               JOIN construction_companies co ON co.id = a.company_id
               WHERE a.project_id = ? AND a.company_id = ?""",
            (int(project_id), int(company_id)),
        ).fetchone()
        if row is None:
            return {"error": "That company has no assignment record for this project."}
        if row["status"] != "assigned":
            return {"error": f"Assignment is already '{row['status']}' - nothing to revoke."}
        conn.execute(
            "UPDATE project_assignments SET status = 'revoked' WHERE id = ?",
            (row["id"],),
        )
        _set_status(conn, project_id, project["status"], actor,
                    f"Revoked assignment for {row['company_name']}" + (f": {note}" if note else ""))
        _log_action(conn, project_id, actor, "revoke_assignment",
                    f"company_id={company_id} {row['company_name']}" + (f" {note}" if note else ""))
        conn.commit()
        return {"project_id": project_id, "status": project["status"],
                "company": row["company_name"],
                "message": f"{row['company_name']}'s assignment revoked. They can no longer access this project."}
    finally:
        conn.close()


def consultant_share_proposal(project_id: int, proposal_id: int, actor: dict) -> dict:
    """Make a company proposal visible to the customer."""
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] not in SHAREABLE_PROJECT_STATUSES:
            return {"error": f"Cannot share proposals while status is '{project['status']}'."}
        prop = conn.execute(
            "SELECT * FROM company_proposals WHERE id = ? AND project_id = ?",
            (int(proposal_id), int(project_id)),
        ).fetchone()
        if prop is None:
            return {"error": "Proposal not found for this project."}
        # Only proposals from actively assigned companies may be shared.
        assignment = conn.execute(
            """SELECT id FROM project_assignments
               WHERE project_id = ? AND company_id = ? AND status = 'assigned'""",
            (int(project_id), prop["company_id"]),
        ).fetchone()
        if assignment is None:
            return {"error": (
                "That company's proposal cannot be shared - the company has no "
                "active assignment to this project. Assign the company first."
            )}
        conn.execute(
            "UPDATE company_proposals SET visible_to_customer = 1, status = 'shared' WHERE id = ?",
            (int(proposal_id),),
        )
        if project["status"] != "proposals_shared":
            _set_status(conn, project_id, "proposals_shared", actor,
                        f"Proposal #{proposal_id} shared with customer")
        _log_action(conn, project_id, actor, "share_proposal", f"proposal_id={proposal_id}")
        conn.commit()
        return {"project_id": project_id, "status": "proposals_shared",
                "message": "Proposal is now visible to the customer."}
    finally:
        conn.close()


def consultant_record_introduction(project_id: int, actor: dict, note: str = "") -> dict:
    """Record that the customer was introduced to the selected company."""
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] != "customer_selected":
            return {"error": f"Customer must select a company first (current: '{project['status']}')."}
        # Resolve which company the customer selected (latest preference wins).
        pref = conn.execute(
            """SELECT cp.company_id, co.company_name FROM customer_preferences cp
               JOIN construction_companies co ON co.id = cp.company_id
               WHERE cp.project_id = ? ORDER BY cp.id DESC LIMIT 1""",
            (int(project_id),),
        ).fetchone()
        company_label = pref["company_name"] if pref else "the selected company"
        detail = f"Customer introduced to {company_label}" + (f": {note}" if note else "")
        _set_status(conn, project_id, "introduced", actor, detail)
        _log_action(conn, project_id, actor, "record_introduction",
                    (f"company_id={pref['company_id']} " if pref else "") + note)
        conn.commit()
        return {"project_id": project_id, "status": "introduced",
                "company": company_label,
                "message": f"Introduction to {company_label} recorded. The customer will contract directly with the company."}
    finally:
        conn.close()


# Statuses from which a project may NOT be closed. 'rejected' briefs must be
# revised and resubmitted, not closed; 'draft' was never submitted; 'closed'
# is terminal.
NON_CLOSABLE = {"draft", "rejected", "closed"}


def consultant_close_project(project_id: int, actor: dict, note: str = "") -> dict:
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] in NON_CLOSABLE:
            return {"error": (
                f"Cannot close a project in status '{project['status']}'. "
                "Rejected briefs must be revised and resubmitted; drafts were "
                "never submitted; closed projects are terminal."
            )}
        _set_status(conn, project_id, "closed", actor, note or "Project closed")
        _log_action(conn, project_id, actor, "close_project", note)
        conn.commit()
        return {"project_id": project_id, "status": "closed",
                "message": "Project closed."}
    finally:
        conn.close()


def consultant_update_partnership(company_id: int, actor: dict, status: str) -> dict:
    """Consultant updates a company's partnership status after contact."""
    require_role(actor, "consultant")
    allowed = {"prospect_not_contacted", "contacted", "active_partner", "declined"}
    if status not in allowed:
        return {"error": f"status must be one of {sorted(allowed)}"}
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT id, company_name FROM construction_companies WHERE id = ?",
            (int(company_id),),
        ).fetchone()
        if row is None:
            return {"error": "Company not found."}
        conn.execute(
            "UPDATE construction_companies SET partnership_status = ? WHERE id = ?",
            (status, int(company_id)),
        )
        conn.commit()
        return {"company_id": int(company_id), "partnership_status": status,
                "message": f"{row['company_name']} partnership status -> {status}."}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Notifications (Major Phase 2)
# ---------------------------------------------------------------------------

def _notify(conn, user_id, ntype: str, title: str, message: str,
            project_id: int | None = None) -> None:
    """Insert one notification. Messages must never contain confidential
    data (no prices, contact details or other companies' information)."""
    conn.execute(
        """INSERT INTO notifications
           (user_id, type, title, message, project_id, read, created_at)
           VALUES (?, ?, ?, ?, ?, 0, ?)""",
        (int(user_id), ntype, title, message, project_id, utc_now()),
    )


def _customer_user_ids(conn, customer_id) -> list[int]:
    return [r["id"] for r in conn.execute(
        """SELECT id FROM users
           WHERE customer_id = ? AND approval_status = 'approved'""",
        (int(customer_id),),
    ).fetchall()]


def _company_user_ids(conn, company_id) -> list[int]:
    return [r["id"] for r in conn.execute(
        """SELECT id FROM users
           WHERE company_id = ? AND approval_status = 'approved'""",
        (int(company_id),),
    ).fetchall()]


def _notify_role(conn, role: str, entity_id, ntype: str, title: str,
                 message: str, project_id: int | None = None) -> None:
    ids = (_customer_user_ids(conn, entity_id) if role == "customer"
           else _company_user_ids(conn, entity_id))
    for uid in ids:
        _notify(conn, uid, ntype, title, message, project_id)


def list_notifications(actor: dict) -> list[dict]:
    """The actor's own notifications, newest first."""
    require_role(actor, "customer", "company")
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT * FROM notifications WHERE user_id = ?
               ORDER BY id DESC LIMIT 100""",
            (actor["id"],),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def unread_notification_count(actor: dict) -> int:
    require_role(actor, "customer", "company")
    conn = _conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND read = 0",
            (actor["id"],),
        ).fetchone()[0]
    finally:
        conn.close()


def mark_notification_read(notification_id: int, actor: dict) -> dict:
    """Mark one of the actor's OWN notifications as read."""
    require_role(actor, "customer", "company")
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT id, user_id FROM notifications WHERE id = ?",
            (int(notification_id),),
        ).fetchone()
        if row is None or row["user_id"] != actor["id"]:
            return {"error": "Notification not found."}
        conn.execute("UPDATE notifications SET read = 1 WHERE id = ?",
                     (int(notification_id),))
        conn.commit()
        return {"message": "Marked as read."}
    finally:
        conn.close()


def mark_all_notifications_read(actor: dict) -> dict:
    require_role(actor, "customer", "company")
    conn = _conn()
    try:
        conn.execute("UPDATE notifications SET read = 1 WHERE user_id = ?",
                     (actor["id"],))
        conn.commit()
        return {"message": "All notifications marked as read."}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Company actions
# ---------------------------------------------------------------------------

def company_submit_proposal(
    project_id: int,
    actor: dict,
    proposed_price: float,
    estimated_months: int,
    included_scope: str,
    exclusions: str,
    proposal_notes: str = "",
) -> dict:
    """A company submits (or updates) its proposal for an open project.

    Marketplace rule: any approved, active company may bid on projects that
    are open for proposals - no assignment, consultant approval or sharing
    step. Proposals are visible to the customer immediately
    (visible_to_customer = 1). One proposal per company per project; a
    resubmission updates the existing row.
    """
    require_role(actor, "company")
    require_project_access(actor, project_id)  # enforces active + open project
    conn = _conn()
    try:
        project = _get_project_row(conn, project_id)
        if project["status"] not in PROPOSAL_STATUSES:
            return {"error": f"Project is not accepting proposals (status: '{project['status']}')."}
        if proposed_price is None or float(proposed_price) <= 0:
            return {"error": "proposed_price must be a positive number."}
        if estimated_months is None or int(estimated_months) <= 0:
            return {"error": "estimated_months must be a positive number."}
        if not (included_scope or "").strip():
            return {"error": "included_scope is required."}
        existing = conn.execute(
            """SELECT id FROM company_proposals
               WHERE project_id = ? AND company_id = ?""",
            (int(project_id), actor["company_id"]),
        ).fetchone()
        is_new = existing is None
        if existing:
            conn.execute(
                """UPDATE company_proposals
                   SET proposed_price = ?, estimated_months = ?,
                       included_scope = ?, exclusions = ?, proposal_notes = ?,
                       submitted_by = ?, status = 'submitted',
                       visible_to_customer = 1
                   WHERE id = ?""",
                (float(proposed_price), int(estimated_months), included_scope,
                 exclusions, proposal_notes, actor_label(actor), existing["id"]),
            )
            proposal_id = existing["id"]
        else:
            cur = conn.execute(
                """INSERT INTO company_proposals
                   (project_id, company_id, proposed_price, estimated_months,
                    included_scope, exclusions, proposal_notes, submitted_by,
                    visible_to_customer, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 'submitted')""",
                (int(project_id), actor["company_id"], float(proposed_price),
                 int(estimated_months), included_scope, exclusions,
                 proposal_notes, actor_label(actor)),
            )
            proposal_id = cur.lastrowid
        if project["status"] == "open_for_proposals":
            _set_status(conn, project_id, "proposals_received", actor,
                        "First proposal received")
        if is_new:
            # Notify the customer once per NEW proposal (updates are silent).
            _notify_role(
                conn, "customer", project["customer_id"], "new_proposal",
                "New proposal received",
                "A construction company submitted a proposal for your project. "
                "Open Proposals & Decision to review it.",
                project_id,
            )
        _log_action(conn, project_id, actor, "submit_proposal",
                    f"proposal_id={proposal_id} price={proposed_price}")
        conn.commit()
        return {"project_id": project_id, "proposal_id": proposal_id,
                "status": "submitted",
                "message": "Proposal submitted - the customer can now view it on their project."}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Read helpers for portals (permission-checked)
# ---------------------------------------------------------------------------

def get_status_history(project_id: int, actor: dict) -> list[dict]:
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT * FROM project_status_history
               WHERE project_id = ? ORDER BY id""",
            (int(project_id),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_assignments(project_id: int, actor: dict) -> list[dict]:
    """Consultants see all; companies see only their own assignment."""
    require_role(actor, "consultant", "company")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        sql = """SELECT a.*, co.company_name, co.is_demo, co.partnership_status
                 FROM project_assignments a
                 JOIN construction_companies co ON co.id = a.company_id
                 WHERE a.project_id = ? ORDER BY a.id"""
        params = [int(project_id)]
        if actor["role"] == "company":
            sql += " AND a.company_id = ?"
            params.append(actor["company_id"])
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_customer_assigned_companies(actor: dict) -> list[dict]:
    """Companies actively assigned to the authenticated customer's projects.

    Read-only. Scoped strictly by the actor's customer_id - a customer can
    never see assignments belonging to another customer. Only public company
    directory fields are returned (no contact details exist on companies;
    customer contact is never exposed here).
    """
    require_role(actor, "customer")
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT a.id AS assignment_id, a.status AS assignment_status,
                      a.created_at AS assigned_at,
                      co.id AS company_id, co.company_name, co.location,
                      co.services, co.is_demo,
                      p.id AS project_id, p.house_type, p.location AS project_location,
                      p.status AS project_status
               FROM project_assignments a
               JOIN construction_companies co ON co.id = a.company_id
               JOIN project_requests p ON p.id = a.project_id
               JOIN customers c ON c.id = p.customer_id
               WHERE c.id = ? AND a.status = 'assigned'
               ORDER BY a.id""",
            (actor.get("customer_id"),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_preferences(project_id: int, actor: dict) -> list[dict]:
    """Consultants see all; the owning customer sees their own."""
    project = require_project_access(actor, project_id)
    conn = _conn()
    try:
        if actor["role"] == "customer":
            rows = conn.execute(
                """SELECT cp.*, co.company_name FROM customer_preferences cp
                   JOIN construction_companies co ON co.id = cp.company_id
                   WHERE cp.project_id = ? AND cp.customer_id = ?
                   ORDER BY cp.id DESC""",
                (int(project_id), actor["customer_id"]),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT cp.*, co.company_name FROM customer_preferences cp
                   JOIN construction_companies co ON co.id = cp.company_id
                   WHERE cp.project_id = ? ORDER BY cp.id DESC""",
                (int(project_id),),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_project_reviews(project_id: int, actor: dict) -> list[dict]:
    """Human consultant review decisions for a project.

    Read-only. Customers see reviews only for their own projects (enforced
    by require_project_access); consultants see all. Nobody can modify
    decisions or notes through this path.
    """
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT id, project_id, consultant_name, review_notes, decision,
                      reviewed_at
               FROM consultant_reviews WHERE project_id = ? ORDER BY id""",
            (int(project_id),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_consultant_actions(project_id: int, actor: dict) -> list[dict]:
    """Consultant-only audit trail."""
    require_role(actor, "consultant")
    require_project_access(actor, project_id)
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT * FROM consultant_actions WHERE project_id = ? ORDER BY id""",
            (int(project_id),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_all_companies(actor: dict) -> list[dict]:
    """Consultant directory of all companies (demo + real prospects)."""
    require_role(actor, "consultant")
    conn = _conn()
    try:
        rows = conn.execute("SELECT * FROM construction_companies ORDER BY is_demo DESC, id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_company_profile(actor: dict) -> dict | None:
    """A company user sees only its own profile."""
    require_role(actor, "company")
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT * FROM construction_companies WHERE id = ?", (actor["company_id"],)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_company_profile(
    actor: dict,
    description: str | None = None,
    location: str | None = None,
    services: str | None = None,
    experience_years: int | None = None,
    website: str | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
) -> dict:
    """A company edits its own public profile and contact details.

    Only fields explicitly passed (non-None) are updated. Company name,
    partnership status and approval status are NEVER editable here -
    those are admin-controlled.
    """
    require_role(actor, "company")
    conn = _conn()
    try:
        sets, params = [], []
        for col, val in (
            ("description", description), ("location", location),
            ("services", services), ("website", website),
        ):
            if val is not None:
                sets.append(f"{col} = ?")
                params.append(str(val).strip())
        if experience_years is not None:
            sets.append("experience_years = ?")
            params.append(int(experience_years))
        if sets:
            params.append(actor["company_id"])
            conn.execute(
                f"UPDATE construction_companies SET {', '.join(sets)} WHERE id = ?",
                params,
            )
        if contact_email is not None or contact_phone is not None:
            usets, uparams = [], []
            if contact_email is not None:
                usets.append("email = ?")
                uparams.append(str(contact_email).strip() or None)
            if contact_phone is not None:
                usets.append("phone = ?")
                uparams.append(str(contact_phone).strip() or None)
            uparams.append(actor["id"])
            conn.execute(
                f"UPDATE users SET {', '.join(usets)} WHERE id = ?", uparams)
        conn.commit()
        return {"message": "Company profile updated."}
    finally:
        conn.close()


def get_selected_customer_contact(project_id: int, actor: dict) -> dict:
    """Customer contact details - ONLY for the company the customer selected.

    Returns {"shared": False} for everyone else: non-selected companies,
    other customers, consultants and anonymous actors. Never exposes data
    before selection; handles missing phone safely.
    """
    require_role(actor, "company")
    project = require_project_access(actor, project_id)
    if project.get("status") not in {"customer_selected", "introduced", "closed"}:
        return {"shared": False}
    conn = _conn()
    try:
        pref = conn.execute(
            """SELECT company_id FROM customer_preferences
               WHERE project_id = ? ORDER BY id DESC LIMIT 1""",
            (int(project_id),),
        ).fetchone()
        if pref is None or pref["company_id"] != actor.get("company_id"):
            return {"shared": False}
        proposal = conn.execute(
            """SELECT id FROM company_proposals
               WHERE project_id = ? AND company_id = ? LIMIT 1""",
            (int(project_id), int(actor["company_id"])),
        ).fetchone()
        if proposal is None:
            return {"shared": False}
        row = conn.execute(
            """SELECT c.full_name, c.phone FROM project_requests p
               JOIN customers c ON c.id = p.customer_id WHERE p.id = ?""",
            (int(project_id),),
        ).fetchone()
        if row is None:
            return {"shared": False}
        return {
            "shared": True,
            "full_name": row["full_name"],
            "phone": (row["phone"] or "").strip() or None,
            "project_status": project.get("status"),
        }
    finally:
        conn.close()


def list_company_proposal_projects(actor: dict) -> list[dict]:
    """Every project the actor's company has proposed on, with the outcome.

    Companies see ONLY their own proposals - never competitors' details.
    Includes closed/selected projects so companies can track outcomes.
    """
    require_role(actor, "company")
    conn = _conn()
    try:
        rows = conn.execute(
            """SELECT p.id AS project_id, p.house_type, p.location,
                      p.status AS project_status, p.budget,
                      cp.id AS proposal_id, cp.proposed_price,
                      cp.estimated_months, cp.included_scope, cp.exclusions,
                      cp.proposal_notes, cp.status AS proposal_status,
                      cp.visible_to_customer, cp.submitted_by
               FROM company_proposals cp
               JOIN project_requests p ON p.id = cp.project_id
               WHERE cp.company_id = ?
               ORDER BY p.id DESC, cp.id DESC""",
            (actor["company_id"],),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
