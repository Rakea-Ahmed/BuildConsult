"""SQLite database layer for the AI Home Construction Consultant & Matching Agent.

Provides a reliable connection helper, schema initialisation and idempotent
seed data. All seed records are clearly fictional demonstration data.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "home_construction.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    phone TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    location TEXT,
    house_type TEXT,
    bedrooms INTEGER,
    bathrooms INTEGER,
    estimated_area_sqm REAL,
    budget REAL,
    land_owned INTEGER DEFAULT 0,
    requirements TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS construction_companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    location TEXT,
    services TEXT,
    experience_years INTEGER,
    description TEXT
);

CREATE TABLE IF NOT EXISTS cost_assumptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    location TEXT NOT NULL,
    house_type TEXT NOT NULL,
    cost_per_sqm REAL NOT NULL,
    source_note TEXT
);

CREATE TABLE IF NOT EXISTS company_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    company_id INTEGER NOT NULL REFERENCES construction_companies(id),
    proposed_price REAL,
    estimated_months INTEGER,
    included_scope TEXT,
    exclusions TEXT,
    status TEXT NOT NULL DEFAULT 'submitted'
);

CREATE TABLE IF NOT EXISTS consultant_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    consultant_name TEXT NOT NULL,
    review_notes TEXT,
    decision TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    pin TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('customer', 'consultant', 'company')),
    full_name TEXT,
    customer_id INTEGER REFERENCES customers(id),
    company_id INTEGER REFERENCES construction_companies(id),
    is_demo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    company_id INTEGER NOT NULL REFERENCES construction_companies(id),
    assigned_by TEXT,
    note TEXT,
    share_contact INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'assigned',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customer_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    company_id INTEGER NOT NULL REFERENCES construction_companies(id),
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS consultant_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    actor_name TEXT NOT NULL,
    action TEXT NOT NULL,
    details TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    title TEXT NOT NULL,
    project_id INTEGER REFERENCES project_requests(id),
    agent_state TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES chat_conversations(id),
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Phase 2 marketplace: versioned AI proposal comparisons. proposals_snapshot
-- is an immutable JSON copy of the EXACT proposal rows used, so later edits
-- to company_proposals never alter a saved report.
CREATE TABLE IF NOT EXISTS ai_comparisons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES project_requests(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    report_text TEXT NOT NULL,
    proposals_snapshot TEXT NOT NULL,
    proposal_ids TEXT NOT NULL,
    model TEXT,
    created_at TEXT NOT NULL
);

-- Phase 2 marketplace: minimal in-app notifications for customers/companies.
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT,
    project_id INTEGER REFERENCES project_requests(id),
    read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_bootstrap_state (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    secret_hash TEXT NOT NULL,
    initialized_at TEXT NOT NULL,
    consumed_at TEXT,
    consumed_by_user_id INTEGER REFERENCES users(id),
    consumed_username TEXT
);
"""

# Canonical project status workflow. Transitions are enforced in workflow.py;
# nothing advances automatically.
WORKFLOW_STATUSES = [
    "draft",
    "submitted",
    "under_review",
    "approved",
    "company_assigned",
    "proposals_received",
    "proposals_shared",
    "customer_selected",
    "introduced",
    "closed",
]
# Legacy/alternative statuses still recognised by the UI.
LEGACY_STATUSES = {"pending_review", "rejected"}

# Statuses used across the application
STATUS_DRAFT = "draft"
STATUS_PENDING_REVIEW = "pending_review"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"

# Phase 2 marketplace lifecycle: customer brief -> open to all eligible
# companies -> proposals arrive -> customer selects -> closed. No human
# consultant review or company assignment steps.
STATUS_OPEN_FOR_PROPOSALS = "open_for_proposals"
MARKETPLACE_STATUSES = [
    "draft",
    "open_for_proposals",
    "proposals_received",
    "customer_selected",
    "closed",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Return a configured SQLite connection with foreign keys enabled."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# Columns that may be missing in databases created by earlier versions.
# Added via ALTER TABLE so existing records are preserved.
COLUMN_MIGRATIONS = {
    "customers": {"created_at": "TEXT"},
    "users": {
        "password_hash": "TEXT",
        "email": "TEXT",
        "phone": "TEXT",
        # 'approved' for all pre-existing accounts; self-registered company
        # and consultant accounts start as 'pending' until an authorised
        # consultant approves them.
        "approval_status": "TEXT DEFAULT 'approved'",
        "professional_background": "TEXT",
        "consultancy_experience": "TEXT",
        # Internal platform-admin permission (NOT a marketplace role).
        # Used for approving company registrations in the new architecture.
        "is_admin": "INTEGER DEFAULT 0",
    },
    "project_requests": {
        "estimated_area_sqm": "REAL",
        "created_at": "TEXT",
    },
    "construction_companies": {
        "partnership_status": "TEXT DEFAULT 'prospect_not_contacted'",
        "is_demo": "INTEGER DEFAULT 0",
        "website": "TEXT",
        "source_note": "TEXT",
        "verification_status": "TEXT DEFAULT 'unverified'",
    },
    "company_proposals": {
        "proposal_notes": "TEXT",
        "visible_to_customer": "INTEGER DEFAULT 0",
        "submitted_by": "TEXT",
    },
}


def _migrate_columns(conn: sqlite3.Connection) -> None:
    """Add any missing columns to pre-existing tables (non-destructive)."""
    for table, columns in COLUMN_MIGRATIONS.items():
        existing = {
            row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        for column, col_type in columns.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def _migrate_constraints(conn: sqlite3.Connection) -> None:
    """Add indexes and conditional UNIQUE constraints (non-destructive).

    FK lookup indexes are always safe. UNIQUE indexes are created ONLY when
    no duplicate rows exist - duplicates are never deleted or merged; the
    constraint is simply skipped and reported so data stays untouched.
    CHECK constraints on status columns are intentionally NOT added here:
    SQLite cannot add them via ALTER TABLE and a table rebuild would risk
    existing records. Status validity is enforced at the application layer
    (workflow.py / tools) instead.
    """
    for stmt in (
        "CREATE INDEX IF NOT EXISTS idx_pr_customer ON project_requests(customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_pr_status ON project_requests(status)",
        "CREATE INDEX IF NOT EXISTS idx_cp_project ON company_proposals(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_cp_company ON company_proposals(company_id)",
        "CREATE INDEX IF NOT EXISTS idx_pa_project_company ON project_assignments(project_id, company_id)",
        "CREATE INDEX IF NOT EXISTS idx_pa_company ON project_assignments(company_id)",
        "CREATE INDEX IF NOT EXISTS idx_cr_project ON consultant_reviews(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_psh_project ON project_status_history(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_ca_project ON consultant_actions(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_cpref_project ON customer_preferences(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_users_customer ON users(customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_users_company ON users(company_id)",
        "CREATE INDEX IF NOT EXISTS idx_chatconv_customer ON chat_conversations(customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_chatmsg_conv ON chat_messages(conversation_id)",
        "CREATE INDEX IF NOT EXISTS idx_aic_project ON ai_comparisons(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_aic_customer ON ai_comparisons(customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_notif_unread ON notifications(user_id, read)",
    ):
        conn.execute(stmt)

    # UNIQUE(project_id, company_id) on proposals - one proposal per company
    # per project. Only when the existing data already satisfies it.
    dup = conn.execute(
        """SELECT project_id, company_id, COUNT(*) AS c
           FROM company_proposals GROUP BY project_id, company_id HAVING c > 1"""
    ).fetchall()
    if dup:
        print(f"[database] skipped UNIQUE(company_proposals project_id,company_id): "
              f"{len(dup)} duplicate group(s) exist - data preserved, constraint not applied")
    else:
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_proposal_project_company "
            "ON company_proposals(project_id, company_id)"
        )

    # UNIQUE(project_id, company_id) on customer preferences - one recorded
    # selection per company per project.
    dup = conn.execute(
        """SELECT project_id, company_id, COUNT(*) AS c
           FROM customer_preferences GROUP BY project_id, company_id HAVING c > 1"""
        ).fetchall()
    if dup:
        print(f"[database] skipped UNIQUE(customer_preferences project_id,company_id): "
              f"{len(dup)} duplicate group(s) exist - data preserved, constraint not applied")
    else:
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_pref_project_company "
            "ON customer_preferences(project_id, company_id)"
        )


def init_db(db_path: Path | str = DB_PATH) -> None:
    """Create tables if missing, migrate old schemas and seed demo data."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        # Explicit transaction: sqlite3 only auto-begins before DML, so
        # migration DDL and seeds are wrapped to guarantee atomicity.
        conn.execute("BEGIN")
        try:
            _migrate_columns(conn)
            _migrate_constraints(conn)
            _seed_if_empty(conn)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


def _seed_if_empty(conn: sqlite3.Connection) -> None:
    """Insert seed records only when the tables are empty."""
    now = utc_now()

    if conn.execute("SELECT COUNT(*) FROM construction_companies").fetchone()[0] == 0:
        companies = [
            (
                "Hargeisa Skyline Builders (DEMO)",
                "Hargeisa",
                "Residential construction, villa builds, interior fit-out",
                8,
                "FICTIONAL demonstration company. Specialises in modern villas "
                "and multi-storey homes in Hargeisa.",
            ),
            (
                "Awdal Homes Construction (DEMO)",
                "Hargeisa",
                "Houses, apartments, commercial fit-out",
                5,
                "FICTIONAL demonstration company. Mid-range residential builds "
                "with optional landscaping packages.",
            ),
            (
                "Somaliland Premier Contractors (DEMO)",
                "Hargeisa / Berbera",
                "Large residential projects, infrastructure, renovations",
                12,
                "FICTIONAL demonstration company. Experienced with larger "
                "budgets and phased construction schedules.",
            ),
        ]
        conn.executemany(
            """INSERT INTO construction_companies
               (company_name, location, services, experience_years, description)
               VALUES (?, ?, ?, ?, ?)""",
            companies,
        )

    if conn.execute("SELECT COUNT(*) FROM cost_assumptions").fetchone()[0] == 0:
        assumptions = [
            (
                "Hargeisa",
                "villa",
                450.0,
                "ILLUSTRATIVE estimate only - not a real market quotation. "
                "Based on typical regional residential build cost ranges.",
            ),
            (
                "Hargeisa",
                "house",
                350.0,
                "ILLUSTRATIVE estimate only - not a real market quotation.",
            ),
            (
                "Hargeisa",
                "apartment",
                400.0,
                "ILLUSTRATIVE estimate only - not a real market quotation.",
            ),
            (
                "Berbera",
                "villa",
                420.0,
                "ILLUSTRATIVE estimate only - not a real market quotation.",
            ),
            (
                "Berbera",
                "house",
                330.0,
                "ILLUSTRATIVE estimate only - not a real market quotation.",
            ),
        ]
        conn.executemany(
            """INSERT INTO cost_assumptions
               (location, house_type, cost_per_sqm, source_note)
               VALUES (?, ?, ?, ?)""",
            assumptions,
        )

    # Seed one clearly-labelled demonstration project with sample proposals
    # so the comparison UI works out of the box.
    if conn.execute("SELECT COUNT(*) FROM project_requests").fetchone()[0] == 0:
        cur = conn.execute(
            """INSERT INTO customers (full_name, phone, created_at)
               VALUES (?, ?, ?)""",
            ("Demo Customer", "+252-63-0000000", now),
        )
        customer_id = cur.lastrowid
        cur = conn.execute(
            """INSERT INTO project_requests
               (customer_id, location, house_type, bedrooms, bathrooms,
                estimated_area_sqm, budget, land_owned, requirements, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                customer_id,
                "Hargeisa",
                "villa",
                3,
                2,
                160.0,
                50000.0,
                1,
                "Modern 3-bedroom villa, open-plan living, parking for 2 cars. "
                "FICTIONAL demonstration project.",
                STATUS_APPROVED,
                now,
            ),
        )
        project_id = cur.lastrowid

        companies = conn.execute(
            "SELECT id, company_name FROM construction_companies ORDER BY id LIMIT 3"
        ).fetchall()
        if len(companies) < 3:
            return
        proposals = [
            (
                companies[0]["id"],
                68000.0,
                9,
                "Full construction, foundations, roofing, plumbing, electrical, "
                "internal finishes, 2-car garage shell",
                "Landscaping, external paving, furniture, connection fees to "
                "municipal utilities",
            ),
            (
                companies[1]["id"],
                59000.0,
                11,
                "Structure, roofing, basic plumbing and electrical, internal "
                "wall finishes",
                "Kitchen cabinetry, wardrobes, tiling upgrades, landscaping",
            ),
            (
                companies[2]["id"],
                74000.0,
                8,
                "Turnkey villa build including finishes, smart-home wiring "
                "rough-in, boundary wall",
                "Swimming pool, solar system, furniture",
            ),
        ]
        for company_id, price, months, included, excluded in proposals:
            conn.execute(
                """INSERT INTO company_proposals
                   (project_id, company_id, proposed_price, estimated_months,
                    included_scope, exclusions, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'submitted')""",
                (project_id, company_id, price, months, included, excluded),
            )

    # --- Portal seeds (all idempotent) -------------------------------------

    # Mark fictional demonstration companies so they are clearly separated
    # from real directory records.
    conn.execute(
        """UPDATE construction_companies
           SET is_demo = 1, partnership_status = 'demo_partner',
               verification_status = 'demo_account'
           WHERE is_demo = 0 AND (
               lower(COALESCE(description, '')) LIKE '%fictional%'
               OR company_name LIKE '%(DEMO)%'
           )"""
    )

    # Demo companies must be assignable: is_demo=1 implies demo_partner.
    # Idempotent - only touches demo rows still stuck as prospects.
    conn.execute(
        """UPDATE construction_companies
           SET partnership_status = 'demo_partner'
           WHERE is_demo = 1 AND partnership_status = 'prospect_not_contacted'"""
    )

    # Real Hargeisa construction businesses - PUBLIC DIRECTORY RECORDS ONLY.
    # These companies have NOT confirmed any partnership. No proposals or
    # quotations are ever created for them.
    real_companies = [
        (
            "Hill Development",
            "Hargeisa",
            "Real estate development and construction (public listing)",
            None,
            "Public website: https://hilldevelopment.io/ - listed as a "
            "construction business candidate. NOT contacted; no partnership "
            "confirmed. Do not treat as a platform partner.",
            "https://hilldevelopment.io/",
        ),
        (
            "Daryeel Construction",
            "Hargeisa",
            "Construction services (public listing)",
            None,
            "Public website: https://www.daryeel.com/ - listed as a "
            "construction business candidate. NOT contacted; no partnership "
            "confirmed. Do not treat as a platform partner.",
            "https://www.daryeel.com/",
        ),
        (
            "Sarmad Construction",
            "Hargeisa",
            "Construction services (public listing)",
            None,
            "Public website: https://sarmadconstruction.com/ - listed as a "
            "construction business candidate. NOT contacted; no partnership "
            "confirmed. Do not treat as a platform partner.",
            "https://sarmadconstruction.com/",
        ),
        (
            "Ocean Construction Company",
            "Hargeisa",
            "Construction and real estate services (public listing)",
            None,
            "Public website: https://oceanconstructionandrealestate.com/ - "
            "listed as a construction business candidate. NOT contacted; no "
            "partnership confirmed. Do not treat as a platform partner.",
            "https://oceanconstructionandrealestate.com/",
        ),
        (
            "somproperty",
            "Hargeisa",
            "Property and construction services (public listing)",
            None,
            "Public website: https://somproperty.com/ - listed as a "
            "construction business candidate. NOT contacted; no partnership "
            "confirmed. Do not treat as a platform partner.",
            "https://somproperty.com/",
        ),
    ]
    for name, loc, services, years, note, website in real_companies:
        exists = conn.execute(
            "SELECT id FROM construction_companies WHERE company_name = ?", (name,)
        ).fetchone()
        if exists is None:
            conn.execute(
                """INSERT INTO construction_companies
                   (company_name, location, services, experience_years,
                    description, partnership_status, is_demo, website,
                    source_note, verification_status)
                   VALUES (?, ?, ?, ?, ?, 'prospect_not_contacted', 0, ?, ?,
                           'unverified_public_listing')""",
                (name, loc, services, years, note, website, note),
            )

    # Demo user accounts (clearly labelled demonstration authentication).
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        demo_customer = conn.execute(
            "SELECT id FROM customers WHERE full_name = 'Demo Customer' ORDER BY id LIMIT 1"
        ).fetchone()
        customer_id = demo_customer["id"] if demo_customer else None
        if customer_id is None:
            cur = conn.execute(
                "INSERT INTO customers (full_name, phone, created_at) VALUES (?, ?, ?)",
                ("Demo Customer", "+252-63-0000000", now),
            )
            customer_id = cur.lastrowid

        demo_companies = conn.execute(
            "SELECT id FROM construction_companies WHERE is_demo = 1 ORDER BY id LIMIT 2"
        ).fetchall()

        users = [
            ("consultant_demo", "demo123", "consultant", "Demo Consultant", None, None),
            ("customer_demo", "demo123", "customer", "Demo Customer", customer_id, None),
        ]
        for uname, pin, role, fname, cid, coid in users:
            conn.execute(
                """INSERT INTO users
                   (username, pin, role, full_name, customer_id, company_id,
                    is_demo, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                (uname, pin, role, fname, cid, coid, now),
            )
        for i, row in enumerate(demo_companies):
            conn.execute(
                """INSERT INTO users
                   (username, pin, role, full_name, customer_id, company_id,
                    is_demo, created_at)
                   VALUES (?, ?, 'company', ?, NULL, ?, 1, ?)""",
                (
                    f"company_demo{i + 1}" if i else "company_demo",
                    "demo123",
                    f"Demo Company {i + 1}",
                    row["id"],
                    now,
                ),
            )

    # Ensure EVERY demo company has a demo login, even in databases seeded
    # before all demo companies existed. Idempotent: inserts only missing
    # company_demoN accounts, linked to the Nth demo company by id order.
    demo_cos = conn.execute(
        "SELECT id, company_name FROM construction_companies WHERE is_demo = 1 ORDER BY id"
    ).fetchall()
    for i, co in enumerate(demo_cos):
        uname = "company_demo" if i == 0 else f"company_demo{i + 1}"
        exists = conn.execute(
            "SELECT id, company_id FROM users WHERE username = ?", (uname,)
        ).fetchone()
        if exists is None:
            conn.execute(
                """INSERT INTO users
                   (username, pin, role, full_name, customer_id, company_id,
                    is_demo, created_at)
                   VALUES (?, 'demo123', 'company', ?, NULL, ?, 1, ?)""",
                (uname, co["company_name"], co["id"], now),
            )
        elif exists["company_id"] != co["id"]:
            conn.execute(
                "UPDATE users SET company_id = ? WHERE username = ?",
                (co["id"], uname),
            )

    # Ensure the seeded demo project has a company assignment and that its
    # existing fictional proposals are visible to the demo customer.
    if conn.execute("SELECT COUNT(*) FROM project_assignments").fetchone()[0] == 0:
        demo_project = conn.execute(
            """SELECT p.id FROM project_requests p
               JOIN company_proposals cp ON cp.project_id = p.id
               GROUP BY p.id LIMIT 1"""
        ).fetchone()
        if demo_project is not None:
            first_prop = conn.execute(
                "SELECT company_id FROM company_proposals WHERE project_id = ? ORDER BY id LIMIT 1",
                (demo_project["id"],),
            ).fetchone()
            if first_prop is not None:
                conn.execute(
                    """INSERT INTO project_assignments
                       (project_id, company_id, assigned_by, note, share_contact,
                        status, created_at)
                       VALUES (?, ?, 'system-seed',
                               'Demo assignment for the seeded demonstration project',
                               1, 'assigned', ?)""",
                    (demo_project["id"], first_prop["company_id"], now),
                )
    # Share already-approved projects' proposals with their customers (demo).
    conn.execute(
        """UPDATE company_proposals SET visible_to_customer = 1, status = 'shared'
           WHERE visible_to_customer = 0 AND project_id IN (
               SELECT id FROM project_requests
               WHERE status IN ('approved', 'proposals_shared',
                                'customer_selected', 'introduced', 'closed')
           )"""
    )
    # Correction: a proposal may only be customer-visible while its company
    # holds an ACTIVE assignment. Legacy/seed rows that violate this are
    # hidden again (records preserved - nothing is deleted). The consultant
    # can re-share them after assigning the company.
    conn.execute(
        """UPDATE company_proposals SET visible_to_customer = 0
           WHERE visible_to_customer = 1
             AND NOT EXISTS (
                 SELECT 1 FROM project_assignments a
                 WHERE a.project_id = company_proposals.project_id
                   AND a.company_id = company_proposals.company_id
                   AND a.status = 'assigned'
             )"""
    )


def init_db_safe(db_path: Path | str = DB_PATH) -> None:
    """Initialise the database, logging but not raising on failure."""
    try:
        init_db(db_path)
    except Exception as exc:  # pragma: no cover - defensive
        print(f"[database] init_db failed: {exc}")


# Ensure the database exists when this module is imported.
init_db_safe()
