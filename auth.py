"""Authentication and role-based permission enforcement.

DEMO AUTH ONLY for seeded accounts (plaintext PINs kept for compatibility).
Self-registered customer accounts store a PBKDF2-SHA256 password hash in
users.password_hash; demo accounts keep using the legacy pin column.
Every data-access decision is enforced here in Python, not merely hidden
in the UI.
"""

import hashlib
import hmac
import os
import re
import secrets

from database import get_connection, utc_now

ROLES = ("customer", "consultant", "company")

_PBKDF2_ITERATIONS = 200_000
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\s().\-]{6,19}$")


def _validate_contact_fields(email: str, phone: str) -> tuple[str, str]:
    """Normalise and validate email/phone. Returns (email, phone)."""
    email = (email or "").strip()
    phone = (phone or "").strip()
    if not _EMAIL_RE.match(email):
        raise AuthError("Please enter a valid email address.")
    if not _PHONE_RE.match(phone):
        raise AuthError("Please enter a valid phone number (digits, spaces, +, -, parentheses).")
    return email, phone


def _validate_credentials(username: str, password: str) -> None:
    if not _USERNAME_RE.match(username):
        raise AuthError("Username must be 3-30 characters: letters, numbers, dot, dash or underscore.")
    if len(password) < 6:
        raise AuthError("Password must be at least 6 characters.")


def _check_username_available(conn, username: str) -> None:
    exists = conn.execute(
        "SELECT id FROM users WHERE username = ?", (username,)
    ).fetchone()
    if exists:
        raise AuthError("That username is already taken. Try another.")


class PermissionError_(Exception):
    """Raised when an actor may not perform an action."""


class AuthError(Exception):
    """Raised for registration/validation failures with a user-safe message."""


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS
    )
    return f"pbkdf2${_PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iters, salt, hexhash = stored.split("$", 3)
        if scheme != "pbkdf2":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters)
        )
        return hmac.compare_digest(dk.hex(), hexhash)
    except Exception:
        return False


def authenticate(username: str, pin: str) -> dict | None:
    """Login. Demo accounts match the legacy plaintext pin; registered
    accounts verify against their PBKDF2 password hash."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            ((username or "").strip(),),
        ).fetchone()
        if row is None:
            return None
        user = dict(row)
        secret = (pin or "").strip()
        if user.get("password_hash"):
            if not _verify_password(secret, user["password_hash"]):
                return None
        elif not hmac.compare_digest(user.get("pin") or "", secret):
            return None
        return user
    finally:
        conn.close()


def initialize_admin_bootstrap(secret: str) -> dict:
    """Initialize the one-time administrator bootstrap secret.

    Stores only a PBKDF2-SHA256 hash. The secret itself is never stored.
    Initialization is rejected when any administrator already exists.
    """
    secret = secret or ""
    if len(secret) < 12:
        raise AuthError("Bootstrap secret must be at least 12 characters.")
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM admin_bootstrap_state WHERE id = 1"
        ).fetchone()
        if existing:
            raise AuthError("Administrator bootstrap has already been initialized.")
        admin_count = conn.execute(
            "SELECT COUNT(*) FROM users WHERE is_admin = 1"
        ).fetchone()[0]
        if admin_count:
            raise AuthError("An administrator already exists.")
        conn.execute(
            """INSERT INTO admin_bootstrap_state
               (id, secret_hash, initialized_at, consumed_at,
                consumed_by_user_id, consumed_username)
               VALUES (1, ?, ?, NULL, NULL, NULL)""",
            (_hash_password(secret), utc_now()),
        )
        conn.commit()
        return {"initialized": True, "message": "Administrator bootstrap initialized."}
    except AuthError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise AuthError(f"Bootstrap initialization failed: {exc}")
    finally:
        conn.close()


def create_bootstrap_admin(
    username: str,
    password: str,
    full_name: str,
    secret: str,
) -> dict:
    """Create the first administrator account through one-time bootstrap.

    Creates a dedicated real customer-role account with is_admin=1. It does
    not promote an existing customer or company account. The bootstrap secret
    must match the initialized hash and the state must not be consumed.
    """
    username = (username or "").strip()
    password = password or ""
    full_name = (full_name or "").strip()
    secret = secret or ""
    if len(full_name) < 2:
        raise AuthError("Please enter the administrator full name.")
    if len(secret) < 12:
        raise AuthError("Bootstrap secret must be at least 12 characters.")
    _validate_credentials(username, password)

    conn = get_connection()
    try:
        state = conn.execute(
            "SELECT secret_hash, consumed_at FROM admin_bootstrap_state WHERE id = 1"
        ).fetchone()
        if state is None:
            raise AuthError("Administrator bootstrap has not been initialized.")
        if state["consumed_at"]:
            raise AuthError("Administrator bootstrap has already been consumed.")
        admin_count = conn.execute(
            "SELECT COUNT(*) FROM users WHERE is_admin = 1"
        ).fetchone()[0]
        if admin_count:
            raise AuthError("An administrator already exists.")
        if not _verify_password(secret, state["secret_hash"]):
            raise AuthError("Bootstrap secret is incorrect.")
        _check_username_available(conn, username)

        now = utc_now()
        cur = conn.execute(
            "INSERT INTO customers (full_name, phone, created_at) VALUES (?, ?, ?)",
            (full_name, "", now),
        )
        customer_id = cur.lastrowid
        cur = conn.execute(
            """INSERT INTO users
               (username, pin, password_hash, role, full_name, customer_id,
                company_id, is_demo, approval_status, is_admin, created_at)
               VALUES (?, '', ?, 'customer', ?, ?, NULL, 0, 'approved', 1, ?)""",
            (username, _hash_password(password), full_name, customer_id, now),
        )
        user_id = cur.lastrowid
        conn.execute(
            """UPDATE admin_bootstrap_state
               SET consumed_at = ?, consumed_by_user_id = ?, consumed_username = ?
               WHERE id = 1""",
            (now, user_id, username),
        )
        conn.commit()
        user = authenticate(username, password)
        if user is None:
            raise AuthError("Administrator account created but authentication failed.")
        return user
    except AuthError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise AuthError(f"Administrator bootstrap failed: {exc}")
    finally:
        conn.close()


def register_customer(full_name: str, username: str, password: str) -> dict:
    """Create a real customer account: customers row + users row.

    Returns the new user dict. Raises AuthError with a safe message on
    validation or uniqueness failures. Passwords are hashed - never stored
    or logged in plaintext.
    """
    full_name = (full_name or "").strip()
    username = (username or "").strip()
    password = password or ""

    if len(full_name) < 2:
        raise AuthError("Please enter your full name.")
    if not _USERNAME_RE.match(username):
        raise AuthError("Username must be 3-30 characters: letters, numbers, dot, dash or underscore.")
    if len(password) < 6:
        raise AuthError("Password must be at least 6 characters.")

    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()
        if exists:
            raise AuthError("That username is already taken. Try another.")

        now = utc_now()
        cur = conn.execute(
            "INSERT INTO customers (full_name, phone, created_at) VALUES (?, ?, ?)",
            (full_name, "", now),
        )
        customer_id = cur.lastrowid
        conn.execute(
            """INSERT INTO users
               (username, pin, password_hash, role, full_name, customer_id,
                company_id, is_demo, created_at)
               VALUES (?, ?, ?, 'customer', ?, ?, NULL, 0, ?)""",
            (username, "", _hash_password(password), full_name, customer_id, now),
        )
        conn.commit()
        return authenticate(username, password)
    except AuthError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise AuthError(f"Registration failed: {exc}")
    finally:
        conn.close()


def register_company(
    company_name: str,
    contact_name: str,
    email: str,
    phone: str,
    location: str,
    description: str,
    business_details: str,
    username: str,
    password: str,
) -> dict:
    """Create a self-registered construction company.

    Creates a construction_companies row (partnership_status
    'pending_approval' - NOT an approved partner) plus a users row with
    approval_status 'pending'. The account cannot access the company portal
    until an authorised administrator approves it via approve_company_registration().
    """
    company_name = (company_name or "").strip()
    contact_name = (contact_name or "").strip()
    location = (location or "").strip()
    description = (description or "").strip()
    business_details = (business_details or "").strip()
    username = (username or "").strip()
    password = password or ""

    if len(company_name) < 2:
        raise AuthError("Please enter the company name.")
    if len(contact_name) < 2:
        raise AuthError("Please enter the contact person's full name.")
    if not location:
        raise AuthError("Please enter the business address / location.")
    if not description:
        raise AuthError("Please enter a company description.")
    if not business_details:
        raise AuthError("Please enter relevant business details / services.")
    email, phone = _validate_contact_fields(email, phone)
    _validate_credentials(username, password)

    conn = get_connection()
    try:
        dup = conn.execute(
            "SELECT id FROM construction_companies WHERE LOWER(company_name) = LOWER(?)",
            (company_name,),
        ).fetchone()
        if dup:
            raise AuthError("A company with that name is already registered.")
        _check_username_available(conn, username)

        now = utc_now()
        cur = conn.execute(
            """INSERT INTO construction_companies
               (company_name, location, services, experience_years, description,
                partnership_status, is_demo, website, source_note, verification_status)
               VALUES (?, ?, ?, NULL, ?, 'pending_approval', 0, NULL, ?, 'pending_review')""",
            (company_name, location, business_details, description,
             "Self-registered via BuildConsult platform"),
        )
        company_id = cur.lastrowid
        conn.execute(
            """INSERT INTO users
               (username, pin, password_hash, role, full_name, customer_id,
                company_id, is_demo, email, phone, approval_status, created_at)
               VALUES (?, '', ?, 'company', ?, NULL, ?, 0, ?, ?, 'pending', ?)""",
            (username, _hash_password(password), contact_name, company_id,
             email, phone, now),
        )
        conn.commit()
        return authenticate(username, password)
    except AuthError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise AuthError(f"Registration failed: {exc}")
    finally:
        conn.close()


def register_consultant(
    full_name: str,
    email: str,
    phone: str,
    professional_background: str,
    consultancy_experience: str,
    username: str,
    password: str,
) -> dict:
    """Create a self-registered human consultant account.

    The users row gets approval_status 'pending' - the account cannot access
    consultant features until an authorised consultant approves it via
    approve_registration(). This registers a human consultant, NOT the AI.
    """
    full_name = (full_name or "").strip()
    professional_background = (professional_background or "").strip()
    consultancy_experience = (consultancy_experience or "").strip()
    username = (username or "").strip()
    password = password or ""

    if len(full_name) < 2:
        raise AuthError("Please enter your full name.")
    if not professional_background:
        raise AuthError("Please enter your professional background.")
    if not consultancy_experience:
        raise AuthError("Please enter your construction / consultancy experience.")
    email, phone = _validate_contact_fields(email, phone)
    _validate_credentials(username, password)

    conn = get_connection()
    try:
        _check_username_available(conn, username)
        conn.execute(
            """INSERT INTO users
               (username, pin, password_hash, role, full_name, customer_id,
                company_id, is_demo, email, phone, approval_status,
                professional_background, consultancy_experience, created_at)
               VALUES (?, '', ?, 'consultant', ?, NULL, NULL, 0, ?, ?,
                       'pending', ?, ?, ?)""",
            (username, _hash_password(password), full_name, email, phone,
             professional_background, consultancy_experience, utc_now()),
        )
        conn.commit()
        return authenticate(username, password)
    except AuthError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise AuthError(f"Registration failed: {exc}")
    finally:
        conn.close()


def list_pending_registrations(actor: dict) -> list[dict]:
    """Pending company/consultant registrations awaiting approval.

    Restricted to approved consultant accounts.
    """
    require_role(actor, "consultant")
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT u.id, u.username, u.full_name, u.role, u.email, u.phone,
                      u.created_at, co.company_name
               FROM users u
               LEFT JOIN construction_companies co ON co.id = u.company_id
               WHERE u.approval_status = 'pending'
               ORDER BY u.id"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def approve_registration(user_id: int, actor: dict) -> dict:
    """Approve a pending company or consultant registration.

    Only an already-approved consultant account may approve. Approving the
    login does NOT make a company an active partner - partnership status is
    still managed separately via consultant_update_partnership().
    """
    require_role(actor, "consultant")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, username, role, approval_status FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if row is None:
            return {"error": "User not found."}
        if row["approval_status"] != "pending":
            return {"error": f"Account '{row['username']}' is not pending approval."}
        if row["role"] not in ("company", "consultant"):
            return {"error": "Only company and consultant registrations can be approved here."}
        conn.execute(
            "UPDATE users SET approval_status = 'approved' WHERE id = ?",
            (int(user_id),),
        )
        conn.commit()
        return {"user_id": int(user_id), "username": row["username"],
                "role": row["role"],
                "message": f"{row['username']} approved - they can now sign in."}
    finally:
        conn.close()


def get_user(user_id: int) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (int(user_id),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def require_role(actor: dict, *roles: str) -> None:
    if actor and actor.get("approval_status") in ("pending", "rejected"):
        raise PermissionError_("Your account is pending approval.")
    if not actor or actor.get("role") not in roles:
        raise PermissionError_(f"Requires role: {' or '.join(roles)}")


# ---------------------------------------------------------------------------
# Admin permission (users.is_admin - an internal flag, NOT a marketplace role)
# ---------------------------------------------------------------------------

def is_admin(actor: dict) -> bool:
    """True only when the authenticated user record carries is_admin=1.

    Admin is never granted automatically: registration never sets it, and
    it can only be assigned directly in the database by the owner.
    """
    return bool(actor and actor.get("is_admin"))


def require_admin(actor: dict) -> None:
    """Require current database administrator permission.

    The actor dict is used only for its user id. is_admin and approval_status
    are read from the authoritative users row on every call.
    """
    user_id = actor.get("id") if actor else None
    if user_id is None:
        raise PermissionError_("Administrator permission required.")
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        raise PermissionError_("Administrator permission required.")
    current = get_user(user_id)
    if (
        current is None
        or current.get("is_admin") != 1
        or current.get("approval_status") != "approved"
        or current.get("role") not in ("customer", "company")
    ):
        raise PermissionError_("Administrator permission required.")


def list_pending_company_registrations(actor: dict) -> list[dict]:
    """Pending COMPANY registrations awaiting admin approval.

    Admin-only. Consultant registrations are legacy and remain handled by
    the consultant approval path (list_pending_registrations).
    """
    require_admin(actor)
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT u.id, u.username, u.role, u.full_name, u.email, u.phone,
                      u.approval_status, u.created_at, co.company_name
               FROM users u
               LEFT JOIN construction_companies co ON co.id = u.company_id
               WHERE u.role = 'company' AND u.approval_status = 'pending'
               ORDER BY u.id"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def approve_company_registration(user_id: int, actor: dict) -> dict:
    """Admin approves a pending company registration.

    Atomically sets users.approval_status='approved' AND
    construction_companies.partnership_status='active_partner' in one
    transaction - the company becomes marketplace-active immediately,
    with no consultant or second activation step.
    """
    require_admin(actor)
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT u.id, u.username, u.role, u.approval_status, u.company_id
               FROM users u WHERE u.id = ?""",
            (int(user_id),),
        ).fetchone()
        if row is None:
            return {"error": "User not found."}
        if row["role"] != "company":
            return {"error": "Only company registrations can be approved here."}
        if row["approval_status"] != "pending":
            return {"error": f"Account '{row['username']}' is not pending approval."}
        conn.execute(
            "UPDATE users SET approval_status = 'approved' WHERE id = ?",
            (int(user_id),),
        )
        if row["company_id"] is not None:
            conn.execute(
                "UPDATE construction_companies SET partnership_status = 'active_partner' WHERE id = ?",
                (row["company_id"],),
            )
        conn.commit()
        return {"user_id": int(user_id), "approval_status": "approved",
                "partnership_status": "active_partner",
                "message": f"Company account '{row['username']}' approved and activated. It can now sign in and see open projects."}
    finally:
        conn.close()


def list_admin_companies(actor: dict) -> list[dict]:
    """All company accounts with approval + partnership status.

    Admin-only. Used by the admin panel to separate pending, approved-
    but-inactive, active and rejected companies.
    """
    require_admin(actor)
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT u.id AS user_id, u.username, u.approval_status, u.is_demo,
                      u.created_at, co.id AS company_id, co.company_name,
                      co.partnership_status, co.is_demo AS company_is_demo
               FROM users u
               JOIN construction_companies co ON co.id = u.company_id
               WHERE u.role = 'company'
               ORDER BY u.id"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def activate_company_registration(user_id: int, actor: dict) -> dict:
    """Admin explicitly activates an approved-but-inactive company.

    Sets partnership_status='active_partner' only when the account is an
    approved company that is not already active. Idempotent: repeating the
    call on an already-active company is a safe no-op.
    """
    require_admin(actor)
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT u.id, u.username, u.role, u.approval_status, u.company_id,
                      co.partnership_status
               FROM users u
               JOIN construction_companies co ON co.id = u.company_id
               WHERE u.id = ?""",
            (int(user_id),),
        ).fetchone()
        if row is None:
            return {"error": "User not found."}
        if row["role"] != "company":
            return {"error": "Only company accounts can be activated here."}
        if row["approval_status"] == "pending":
            return {"error": "Account is still pending approval - approve it first."}
        if row["approval_status"] == "rejected":
            return {"error": "Rejected accounts cannot be activated."}
        if row["partnership_status"] in ("active_partner", "demo_partner"):
            return {"user_id": int(user_id), "partnership_status": row["partnership_status"],
                    "message": f"'{row['username']}' is already an active partner - no change."}
        conn.execute(
            "UPDATE construction_companies SET partnership_status = 'active_partner' WHERE id = ?",
            (row["company_id"],),
        )
        conn.commit()
        return {"user_id": int(user_id), "partnership_status": "active_partner",
                "message": f"'{row['username']}' activated - the company can now see open projects."}
    finally:
        conn.close()


def reject_company_registration(user_id: int, actor: dict) -> dict:
    """Admin rejects a pending company registration.

    Sets approval_status='rejected' - the record is preserved and the
    account is blocked by the same guards as pending accounts.
    """
    require_admin(actor)
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, username, role, approval_status FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if row is None:
            return {"error": "User not found."}
        if row["role"] != "company":
            return {"error": "Only company registrations can be rejected here."}
        if row["approval_status"] != "pending":
            return {"error": f"Account '{row['username']}' is not pending approval."}
        conn.execute(
            "UPDATE users SET approval_status = 'rejected' WHERE id = ?",
            (int(user_id),),
        )
        conn.commit()
        return {"user_id": int(user_id), "approval_status": "rejected",
                "message": f"Company account '{row['username']}' rejected."}
    finally:
        conn.close()


def admin_marketplace_summary(actor: dict) -> dict:
    """Read-only marketplace activity counts for the admin panel.

    Admin-only. Aggregates project, proposal, company and notification
    counts - no personal data beyond what admins already manage.
    """
    require_admin(actor)
    conn = get_connection()
    try:
        def _count(sql, params=()):
            return conn.execute(sql, params).fetchone()[0]
        projects_by_status = {
            r["status"]: r["c"] for r in conn.execute(
                "SELECT status, COUNT(*) AS c FROM project_requests GROUP BY status"
            ).fetchall()
        }
        return {
            "projects_total": _count("SELECT COUNT(*) FROM project_requests"),
            "projects_by_status": projects_by_status,
            "proposals_total": _count("SELECT COUNT(*) FROM company_proposals"),
            "comparisons_total": _count("SELECT COUNT(*) FROM ai_comparisons"),
            "notifications_total": _count("SELECT COUNT(*) FROM notifications"),
            "notifications_unread": _count(
                "SELECT COUNT(*) FROM notifications WHERE read = 0"),
            "companies_by_partnership": {
                r["partnership_status"]: r["c"] for r in conn.execute(
                    "SELECT partnership_status, COUNT(*) AS c "
                    "FROM construction_companies GROUP BY partnership_status"
                ).fetchall()
            },
            "pending_registrations": _count(
                "SELECT COUNT(*) FROM users WHERE role='company' "
                "AND approval_status='pending'"),
        }
    finally:
        conn.close()


def actor_label(actor: dict) -> str:
    return actor.get("username") or actor.get("full_name") or "unknown"


# ---------------------------------------------------------------------------
# Project-level visibility
# ---------------------------------------------------------------------------

# Marketplace rule (Phase 2): companies see projects that are open to
# proposals. Legacy consultant-gated statuses remain valid for historical
# rows but are NOT visible to companies.
COMPANY_VISIBLE_PROJECT_STATUSES = {"open_for_proposals", "proposals_received"}

# Outcome statuses: a company that submitted a proposal keeps READ-ONLY
# access to the project so it can see the customer's decision. It cannot
# submit new proposals (enforced by workflow.PROPOSAL_STATUSES) and the
# opportunities feed never lists these projects.
COMPANY_OUTCOME_STATUSES = {"customer_selected", "introduced", "closed"}

# Partnership statuses that count as an "active" marketplace company.
# pending_approval / prospect_not_contacted / contacted / declined are not.
ACTIVE_PARTNERSHIP_STATUSES = {"active_partner", "demo_partner"}


def _company_is_active(company_id) -> bool:
    """A company is marketplace-active when its partnership_status is an
    active partner status. Pending/inactive companies see no opportunities."""
    if not company_id:
        return False
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT partnership_status FROM construction_companies WHERE id = ?",
            (int(company_id),),
        ).fetchone()
        return bool(row) and row["partnership_status"] in ACTIVE_PARTNERSHIP_STATUSES
    finally:
        conn.close()


def _company_has_proposal(project_id, company_id) -> bool:
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT id FROM company_proposals
               WHERE project_id = ? AND company_id = ? LIMIT 1""",
            (int(project_id), int(company_id)),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def get_project(project_id: int) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT p.*, c.full_name AS customer_name, c.phone AS customer_phone
               FROM project_requests p
               JOIN customers c ON c.id = p.customer_id
               WHERE p.id = ?""",
            (int(project_id),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _has_active_assignment(project_id: int, company_id: int) -> bool:
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT id FROM project_assignments
               WHERE project_id = ? AND company_id = ? AND status = 'assigned'""",
            (int(project_id), int(company_id)),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def can_view_project(actor: dict, project: dict) -> bool:
    """Central visibility rule for a project brief."""
    if not actor or not project:
        return False
    if actor.get("approval_status") in ("pending", "rejected"):
        return False
    role = actor.get("role")
    if role == "consultant":
        return True
    if role == "customer":
        return project.get("customer_id") == actor.get("customer_id")
    if role == "company":
        # Marketplace: any approved, active company may view projects that
        # are open for proposals. No assignment required. Companies that
        # submitted a proposal keep read-only access to the outcome.
        if not _company_is_active(actor.get("company_id")):
            return False
        status = project.get("status")
        if status in COMPANY_VISIBLE_PROJECT_STATUSES:
            return True
        if status in COMPANY_OUTCOME_STATUSES:
            return _company_has_proposal(project["id"], actor.get("company_id"))
        return False
    return False


def require_project_access(actor: dict, project_id: int) -> dict:
    """Fetch a project and enforce visibility. Returns the project dict."""
    project = get_project(project_id)
    if project is None:
        raise PermissionError_(f"Project {project_id} not found.")
    if not can_view_project(actor, project):
        raise PermissionError_("You do not have access to this project.")
    return project


def list_projects_for_actor(actor: dict) -> list[dict]:
    """Return only the projects the actor is allowed to see."""
    conn = get_connection()
    try:
        cols = """p.id, p.customer_id, p.location, p.house_type, p.bedrooms,
                  p.bathrooms, p.estimated_area_sqm,
                  p.budget, p.status, p.created_at, c.full_name AS customer_name"""
        if actor["role"] == "consultant":
            rows = conn.execute(
                f"""SELECT {cols}
                   FROM project_requests p JOIN customers c ON c.id = p.customer_id
                   ORDER BY p.id DESC"""
            ).fetchall()
        elif actor["role"] == "customer":
            rows = conn.execute(
                f"""SELECT {cols}
                   FROM project_requests p JOIN customers c ON c.id = p.customer_id
                   WHERE p.customer_id = ? ORDER BY p.id DESC""",
                (actor.get("customer_id"),),
            ).fetchall()
        elif actor["role"] == "company":
            # Marketplace opportunities: all open projects for active
            # companies. Inactive/pending companies see nothing.
            if not _company_is_active(actor.get("company_id")):
                return []
            rows = conn.execute(
                f"""SELECT {cols}
                   FROM project_requests p JOIN customers c ON c.id = p.customer_id
                   WHERE p.status IN ('open_for_proposals', 'proposals_received')
                   ORDER BY p.id DESC"""
            ).fetchall()
        else:
            return []
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Proposal-level visibility
# ---------------------------------------------------------------------------

def get_proposal(proposal_id: int) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT cp.*, co.company_name, co.is_demo AS company_is_demo,
                      p.customer_id AS project_customer_id,
                      p.status AS project_status
               FROM company_proposals cp
               JOIN construction_companies co ON co.id = cp.company_id
               JOIN project_requests p ON p.id = cp.project_id
               WHERE cp.id = ?""",
            (int(proposal_id),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def can_view_proposal(actor: dict, proposal: dict) -> bool:
    if not actor or not proposal:
        return False
    if actor.get("approval_status") in ("pending", "rejected"):
        return False
    role = actor.get("role")
    if role == "consultant":
        return True
    if role == "company":
        # A company sees ONLY its own proposals. Read access continues for
        # outcome statuses so the company can see the customer's decision;
        # new submissions are still blocked by the workflow status gate.
        return (
            proposal.get("company_id") == actor.get("company_id")
            and _company_is_active(actor.get("company_id"))
            and proposal.get("project_status")
            in (COMPANY_VISIBLE_PROJECT_STATUSES | COMPANY_OUTCOME_STATUSES)
        )
    if role == "customer":
        # Marketplace: customers see ALL proposals on their own projects -
        # no consultant sharing or assignment gate.
        return proposal.get("project_customer_id") == actor.get("customer_id")
    return False


def require_proposal_access(actor: dict, proposal_id: int) -> dict:
    proposal = get_proposal(proposal_id)
    if proposal is None:
        raise PermissionError_(f"Proposal {proposal_id} not found.")
    if not can_view_proposal(actor, proposal):
        raise PermissionError_("You do not have access to this proposal.")
    return proposal


def list_visible_proposals(actor: dict, project_id: int) -> list[dict]:
    """Proposals for a project filtered by the actor's permissions."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT cp.*, co.company_name, co.is_demo AS company_is_demo,
                      co.partnership_status, co.website,
                      p.customer_id AS project_customer_id,
                      p.status AS project_status
               FROM company_proposals cp
               JOIN construction_companies co ON co.id = cp.company_id
               JOIN project_requests p ON p.id = cp.project_id
               WHERE cp.project_id = ? ORDER BY cp.proposed_price ASC""",
            (int(project_id),),
        ).fetchall()
        proposals = [dict(r) for r in rows]
        return [p for p in proposals if can_view_proposal(actor, p)]
    finally:
        conn.close()
