# BuildConsult Development Checkpoint Report

Checkpoint date: 2026-12-30  
Inspection performed from the current project directory without modifying project files.

## Executive summary

The current project is a working Streamlit/SQLite BuildConsult marketplace with:

- Customer and company portals
- Real customer/company registration with password hashing
- Demo accounts
- Customer project briefs
- Open-for-proposals marketplace
- Direct company proposal submission/update
- Customer proposal comparison and selection
- AI chat and AI proposal comparison
- Persistent chat conversations
- PDF/DOCX attachment import
- Admin company approval/activation functions and panel
- Preserved legacy consultant workflow code and historical data

The current architecture differs materially from the README and from the earlier “three portals” description.

The current app has:

- Customer portal
- Company portal
- Internal admin permission
- No active consultant portal
- No consultant login
- No consultant signup in the app
- Preserved consultant workflow functions for historical compatibility/tests

The current project virtualenv full test suite passes:

- **241 tests passed**
- **0 failures**
- **0 errors**
- Runtime: 147.696 seconds

The earlier reported **232 tests passed** is stale relative to the current test files and current code.

---

# 1. Project structure

Current project files include:

- `app.py` — login shell, customer/company dispatch, registration, pending screen, admin page dispatch
- `auth.py` — authentication, registration, permissions, admin functions
- `database.py` — schema, runtime migrations, seeds
- `workflow.py` — project workflow, proposals, preferences, notifications
- `portal_customer.py` — customer portal
- `portal_company.py` — company portal
- `portal_consultant.py` — retired consultant portal, preserved
- `admin_panel.py` — internal company approval/activation panel
- `agent.py` — Claude tool-calling agent and deterministic demo agent
- `comparison.py` — AI proposal comparison generator
- `conversations.py` — persistent customer chat storage
- `file_import.py` — PDF/DOCX extraction
- `theme.py` — Streamlit UI theme
- `tools/` — customer, budget, company and consultant tools
- `tests/` — current test suite
- `data/home_construction.db` — current database
- `data/home_construction.db.bak-pre-phase3` — project-contained pre-phase3 backup
- `.venv/` — project virtualenv
- `.env` — local environment configuration
- `.env.example` — environment template
- `requirements.txt` — Python dependencies

The project also contains `__pycache__` directories and a `.venv`, but no `.git` directory.

---

# 2. Existing documentation

The only substantial project documentation is `README.md`.

The README is materially stale.

It describes:

- Three portals
- An active consultant dashboard
- Consultant review and approval
- Consultant assignment
- Consultant sharing
- Assigned-opportunities company workflow
- Customer shared proposals
- `submitted → under_review → approved → company_assigned ...`

The current app instead has:

- Two active portals
- Consultant portal retired
- Customer submission opens project directly to companies
- Company sees all open projects
- Company submits proposals directly
- Customer sees all proposals on own project
- Customer selects a company directly
- Admin internal permission manages company registrations
- Historical consultant functions preserved

The README security notes also no longer fully describe the current architecture.

The README test structure is stale:

- It says `test_mvp.py (15)` and `test_portals.py (10)`
- Current test suite contains 241 tests across 14 test modules
- Current test suite includes registration, admin activation, AI comparison, chat persistence, file import, login flow, and other phases

The current app module docstring says authentication is “DEMO-ONLY,” but real customer/company registration now stores PBKDF2-SHA256 password hashes.

The customer portal home text says a human consultant reviews every brief, but current customer submission opens the project directly to companies.

The app About page still describes consultant review, assignment, proposal sharing and introductions, while the current app has no consultant portal.

The agent tool declaration says `submit_for_consultant_review` submits for human consultant review, while actual behavior opens the project to companies.

---

# 3. Database schema and migrations

The current database is SQLite 3.50.4.

The actual database contains 15 application tables:

- `users`
- `customers`
- `project_requests`
- `construction_companies`
- `cost_assumptions`
- `company_proposals`
- `consultant_reviews`
- `project_assignments`
- `project_status_history`
- `customer_preferences`
- `consultant_actions`
- `chat_conversations`
- `chat_messages`
- `ai_comparisons`
- `notifications`

There is also SQLite’s internal `sqlite_sequence`.

## Schema characteristics

The schema is defined in `database.py`, not in separate migration files.

Migrations are runtime ALTER-table migrations:

- Missing columns are added with `ALTER TABLE`
- Existing records are preserved
- Indexes are created
- Conditional UNIQUE indexes are created when duplicate data permits
- Status CHECK constraints are intentionally not added
- Status validity remains application-layer enforced

The current database has indexes for:

- Project/customer lookup
- Project status
- Proposal project/company lookup
- Assignment lookup
- Consultant review/action lookup
- Preferences
- Users customer/company lookup
- Chat conversation/message lookup
- Comparison lookup
- Notification lookup

Conditional UNIQUE indexes exist on:

- `company_proposals(project_id, company_id)`
- `customer_preferences(project_id, company_id)`

The current database schema also has a UNIQUE constraint on `users.username`.

## Actual current database contents

The current database contains:

- 7 users
- 9 construction companies
- 16 project requests
- 5 company proposals
- 17 chat conversations
- 36 chat messages
- 4 customers
- 2 cost assumptions
- 2 customer preferences
- 31 status history records
- 28 consultant actions
- 7 consultant reviews
- 7 project assignments
- 0 AI comparisons
- 0 notifications

Current users:

- `consultant_demo` — consultant, demo, approved
- `customer_demo` — customer, demo, approved
- `company_demo` — company, demo, approved
- `company_demo2` — company, demo, approved
- `company_demo3` — company, demo, approved
- `raaqiya` — real customer, approved
- `uibuilders` — real company, approved

Current company records:

- 3 fictional demo companies
- 5 real public directory listings
- 1 real self-registered company (`UI Builders`)

Current `UI Builders` state:

- User approval: `approved`
- Company partnership: `pending_approval`
- Verification: `pending_review`

That means the current database has an approved company account whose company is not marketplace-active.

There is **no user with `is_admin=1`** in the current database.

The current database therefore has:

- No accessible admin account
- No admin panel access
- An approved company that has not been activated
- Public real listings that remain prospects

The project-contained backup `home_construction.db.bak-pre-phase3` was not compared with the current database.

The separate backup copy mentioned by the user was not inspected because its path was not provided.

---

# 4. Authentication and authorization

## Authentication

`auth.py` supports:

- Demo account login using legacy plaintext `pin`
- Real customer registration
- Real company registration
- PBKDF2-SHA256 password hashing
- Username validation
- Email validation
- Phone validation
- Password minimum length
- Duplicate username checks
- Duplicate company-name checks

Demo accounts use plaintext PINs for demonstration compatibility.

Real registered users have `password_hash`.

The current app login screen supports:

- Customer sign-in
- Company sign-in
- Customer registration
- Company registration
- Demo account defaults

The current app does not support:

- Consultant sign-in
- Consultant registration
- Admin registration
- Admin bootstrap

Consultant credentials entered in the current app are rejected as “account type no longer available.”

## Authorization

Authorization is enforced in Python in:

- `auth.py`
- `workflow.py`
- Some tool functions

The current permission model has:

- `customer`
- `company`
- `consultant` legacy role
- Internal `is_admin` flag

The current app has no active consultant role.

The current app’s internal admin permission is `users.is_admin`.

The current code explicitly says admin is never granted automatically and must be assigned directly in the database by the owner.

## Pending company approval

Company registration creates:

- A construction company row
- `partnership_status='pending_approval'`
- A user row
- `approval_status='pending'`

The new company account cannot access the company portal until approval.

The current app displays a pending approval screen after registration.

## Admin approval and activation

Current admin functions:

- `list_pending_company_registrations`
- `approve_company_registration`
- `reject_company_registration`
- `activate_company_registration`
- `list_admin_companies`
- `admin_marketplace_summary`

Approval behavior:

- Sets user approval to `approved`
- Sets company partnership to `active_partner`
- Atomically commits both changes

Explicit activation behavior:

- Approved but inactive company
- Sets partnership to `active_partner`
- Idempotent for active/demo partners
- Rejects pending/rejected accounts

Current tests cover these functions.

## Current admin blocker

The current database has no `is_admin=1` user.

The current app has no admin registration flow.

The current app has no owner-only admin bootstrap UI or CLI.

Therefore, in the current database:

- The admin panel is inaccessible
- `UI Builders` cannot be activated through the app
- A user must manually update `users.is_admin` in SQLite

This is a real operational blocker.

---

# 5. Customer and company workflows

## Customer workflow

Current customer behavior:

- Customer registers or uses demo account
- Customer creates project manually or through AI chat
- Customer edits draft project
- Customer submits project
- Submission sets status `open_for_proposals`
- Project becomes visible to all active companies
- Customer receives proposals
- Customer sees all proposals on own project
- Customer compares proposals
- Customer selects a company
- Selection sets status `customer_selected`
- Selected company gets customer contact details
- Customer can view journey/status history
- Customer can view notifications

Current customer submission does **not**:

- Require consultant review
- Require consultant approval
- Require company assignment
- Require proposal sharing

## Company workflow

Current company behavior:

- Company registers or uses demo account
- Pending company cannot access portal
- Approved/active company sees all open projects
- Company views shared project brief
- Company submits proposal directly
- Company updates own proposal
- Company sees own proposals only
- Company sees outcome for own proposal
- Selected company sees customer contact
- Non-selected company does not see customer contact
- Company profile can be edited
- Company cannot see competitors’ proposals

Current company workflow does **not**:

- Require assignment
- Require consultant sharing
- Require consultant approval
- Require consultant to open project

## Current status model

The database workflow constants include:

- `draft`
- `submitted`
- `under_review`
- `approved`
- `company_assigned`
- `proposals_received`
- `proposals_shared`
- `customer_selected`
- `introduced`
- `closed`

The current marketplace status model uses:

- `draft`
- `open_for_proposals`
- `proposals_received`
- `customer_selected`
- `closed`

Legacy statuses remain recognized:

- `pending_review`
- `rejected`

The current customer submission sets:

`draft/pending_review/rejected → open_for_proposals`

The current project status is not automatically advanced by a background process.

## Current project visibility

Active companies see projects where status is:

- `open_for_proposals`
- `proposals_received`

Companies that submitted proposals retain read-only outcome access for:

- `customer_selected`
- `introduced`
- `closed`

A company that did not submit a proposal cannot view an outcome project.

---

# 6. Proposal submission and comparison

## Proposal submission

`workflow.py` implements direct proposal submission.

Company proposal submission:

- Requires company role
- Requires project visibility
- Requires active company partnership
- Requires project accepting proposals
- Requires positive price
- Requires positive completion months
- Requires included scope
- Creates or updates one proposal per project/company
- Sets `visible_to_customer=1`
- Sets status `submitted`
- Sets project `open_for_proposals` to `proposals_received`
- Notifies customer for new proposal
- Logs action

Proposal updates update the existing row rather than creating duplicates.

Current project statuses accepting proposals:

- `open_for_proposals`
- `proposals_received`
- `company_assigned`
- `proposals_shared`

Legacy consultant-gated statuses remain accepted for historical compatibility.

## Customer proposal visibility

Customers see all proposals on their own project.

There is no consultant-sharing gate in the current marketplace.

A customer cannot see proposals on another customer’s project.

## Customer selection

Customer selection:

- Requires customer role
- Requires own project
- Requires project status selectable
- Requires company has submitted proposal
- Inserts customer preference
- Marks selected proposal `selected`
- Marks other submitted/shared proposals `not_selected`
- Notifies companies
- Notifies customer
- Sets project `customer_selected`

Current selection status is terminal for selection behavior.

A second selection is blocked because `customer_selected` is not selectable.

## AI comparison

`comparison.py` implements a dedicated one-shot comparison engine.

It:

- Requires customer-owner access
- Reads every proposal on the project
- Builds a project brief snapshot
- Builds a proposal snapshot
- Computes deterministic facts in Python
- Sends brief/proposals/facts to Claude
- Validates required report sections
- Persists immutable report
- Saves proposal IDs
- Saves model name
- Returns clear error on API failure
- Saves nothing on Claude failure

Comparison reports are stored in `ai_comparisons`.

Current database has 0 AI comparisons.

Current tests cover:

- Owner access
- Cross-customer denial
- Company denial
- Consultant denial
- Snapshot immutability
- Recomparison
- Error handling
- Required section validation
- Deterministic facts
- Missing-information detection

Live Claude API calls are not validated by the test suite.

---

# 7. AI integration

## AI chat agent

`agent.py` supports:

- Claude Messages API tool-calling mode
- Deterministic demo mode when no API key is configured
- Conversation memory
- Project brief creation/update
- Budget feasibility
- Company search
- Proposal retrieval/comparison
- Project submission
- Session isolation
- Agent state persistence

The agent uses Python tools for database operations and calculations.

The model does not directly write database rows.

Current tool registry includes:

- `create_project_brief`
- `get_project_brief`
- `update_project_requirements`
- `assess_budget_feasibility`
- `search_construction_companies`
- `get_company_proposals`
- `compare_company_proposals`
- `submit_for_consultant_review`

The `submit_for_consultant_review` tool actual behavior is:

- Validate project/customer
- Delegate to `workflow.customer_submit_project`
- Open project to companies

Its name and declaration are legacy.

The agent system instruction says submission opens to companies.

The tool declaration says submission is for human consultant review.

This inconsistency can cause model behavior or user-facing claims to conflict.

## Demo agent

When no API key is configured, agent mode is deterministic demo mode.

It does not pretend to be an LLM.

Current tests cover demo behavior.

## AI comparison

The comparison engine uses Claude once per comparison.

It uses deterministic Python facts and validates response sections.

Current live API behavior is not tested.

## Live API configuration

The project contains `.env` and `.env.example`.

The `.env` file exists, but its contents were not displayed.

The test suite uses mocked clients.

No live Anthropic API request was made during this inspection.

---

# 8. Admin functionality

## Current admin code

`admin_panel.py` displays:

- Pending company registrations
- Approved but inactive companies
- Active companies
- Rejected registrations

Actions:

- Approve & activate
- Reject
- Activate company

The panel is visible only if the authenticated session has `is_admin=1`.

## Current admin architecture

Admin is an internal permission, not a marketplace role.

The current code says:

- Admin must be assigned directly in database
- Registration never grants admin
- Admin can approve/reject/activate company registrations
- Admin can see marketplace summary

## Current admin tests

Current tests cover:

- Non-admin denial
- Admin approval
- Admin rejection
- Admin activation
- Pending/rejected activation denial
- Idempotent activation
- Demo partner preservation
- Admin company listing
- No automatic admin promotion
- Admin status from user record

## Current admin gap

The current database has no `is_admin=1` account.

The app has no admin registration flow.

The app has no admin bootstrap flow.

The current database cannot access the admin panel through the app.

The current `UI Builders` approved account remains inactive.

The current project’s “Admin registration and activation subphase completed” report cannot be verified from the current database because no admin account exists.

The separate backup copy was not available for comparison.

---

# 9. Existing tests and current test results

## Current full-suite result

Command used with project virtualenv:

```powershell
& ".venv\Scripts\python.exe" -m unittest discover -s tests -v
```

Result:

```text
Ran 241 tests in 147.696s

OK
```

Therefore:

- **241 tests passed**
- **0 failures**
- **0 errors**

The current virtualenv contains required dependencies.

## System Python result

A first run using system `python` produced:

```text
Ran 159 tests
FAILED (errors=41)
```

The errors were environment errors:

- `ModuleNotFoundError: No module named 'dotenv'`
- `ModuleNotFoundError: No module named 'streamlit'`
- `ModuleNotFoundError: No module named 'pypdf'`

This run is not a code failure result.

The project virtualenv full suite passes.

## Test coverage

Current tests cover:

- Claude tool-calling behavior
- Demo agent behavior
- Database initialization
- Runtime migrations
- Budget calculations
- Project brief creation/update
- Customer authorization
- Company authorization
- Proposal submission/update
- Proposal visibility
- Customer selection
- Consultant legacy workflow compatibility
- Marketplace open-project behavior
- Admin approval/rejection
- Explicit activation
- Customer registration
- Company registration
- Consultant registration compatibility
- Pending authorization
- Password hashing
- Chat persistence
- Cross-customer isolation
- AI comparison generation
- Snapshot immutability
- Comparison authorization
- File import
- Login flow
- Portal behavior
- Legacy consultant workflow
- Consultant portal retirement
- Current two-portal app behavior

## Previous 232 test report

The earlier **232 tests passed** report is stale.

Current test files and current code produce **241 passing tests** in the project virtualenv.

---

# 10. Git status and uncommitted changes

The current project directory is not a Git repository.

`git status` failed with:

```text
fatal: not a git repository (or any of the parent directories): .git
```

`git rev-parse --show-toplevel` also failed.

Therefore:

- Git status cannot be established
- Branch cannot be established
- Commit history cannot be established
- Uncommitted changes cannot be identified
- Diff cannot be established
- A separate backup copy cannot be compared
- The exact Git checkpoint cannot be established

The current project directory has no `.git` directory.

The environment context also stated that the current working directory is not a Git repository.

The project-contained `home_construction.db.bak-pre-phase3` is a database backup, not a Git backup.

---

# What is completed

## Core architecture

- Streamlit application shell
- Customer portal
- Company portal
- SQLite database
- Runtime schema initialization
- Runtime column migrations
- Idempotent seeds
- Python-level authorization
- Session-based Streamlit authentication
- Demo account compatibility
- Real account registration
- Password hashing
- Persistent chat storage
- Notification tables
- Status history
- Consultant action audit records

## Customer marketplace

- Manual project creation
- AI-assisted project creation
- Project brief update
- Budget feasibility
- Customer project list
- Customer project visibility
- Customer submission
- Open-for-proposals transition
- Proposal viewing
- Proposal comparison
- Company selection
- Customer contact sharing after selection
- Journey/status history
- Notifications
- Assigned companies page
- Persistent AI chat
- PDF/DOCX attachment import

## Company marketplace

- Company registration
- Pending approval
- Approved/active company access
- Open-project opportunity feed
- Project brief viewing
- Proposal submission
- Proposal update
- Own-proposal visibility
- Outcome visibility
- Selected-company contact access
- Company profile editing
- Notifications
- Active partnership guard
- Inactive/pending company denial

## Proposal and selection workflow

- Direct proposal submission
- One proposal per project/company
- Proposal resubmission updates existing row
- Customer sees all proposals
- Customer selects company with proposal
- Selected proposal status
- Other proposals not-selected
- Customer preference record
- Selection notification
- Project status customer-selected
- Selected company contact access
- Non-selected company contact denial

## AI

- Claude tool-calling agent
- Deterministic demo agent
- Tool schemas
- Tool dispatch
- Project ID injection
- Customer ID binding
- Conversation memory
- Agent state persistence
- AI proposal comparison
- Deterministic fact computation
- Required section validation
- Immutable comparison snapshots
- Clear API failure errors
- Live API not validated

## Admin

- Internal `is_admin` permission
- Admin company listing
- Pending company list
- Approve & activate
- Reject
- Explicit activation
- Idempotent activation
- Non-admin denial
- Admin panel
- Admin tests

## Legacy consultant compatibility

- Consultant tables preserved
- Consultant historical rows preserved
- Consultant workflow functions preserved
- Consultant tools preserved
- Consultant portal file preserved
- Legacy tests pass
- Consultant account still exists
- Consultant cannot log into current app
- Consultant cannot reach current portal
- Consultant is not admin

---

# What is partially completed

## Admin subphase

Code and tests are completed.

Operational current database is not.

Current database has:

- No `is_admin=1` user
- No accessible admin account
- No admin registration UI
- No admin bootstrap UI/CLI
- Approved company `UI Builders` remains inactive

## Real company onboarding

Current public real listings are public directory records only.

They have:

- `partnership_status='prospect_not_contacted'`
- `verification_status='unverified_public_listing'`
- No login
- No proposals
- No marketplace activity

Current app has no consultant portal to onboard them.

Current admin panel only manages self-registered company accounts.

There is no current app flow to convert a real public listing into an active marketplace company.

## Marketplace UI/documentation reconciliation

The code is mostly current marketplace architecture.

The UI and documentation still contain consultant assumptions:

- README says three portals
- README says consultant review
- README says assigned opportunities
- README says consultant-shared proposals
- Customer home says human consultant reviews every brief
- App About page says consultant coordinates
- Company overview says assigned projects
- Agent tool declaration says human consultant review
- Legacy tool naming/docs remain

## AI live validation

Current tests mock Claude responses.

No live API call was made.

Live behavior of:

- Chat agent
- Tool calling
- Model name
- API key
- Proposal comparison

has not been verified in this inspection.

## File import dependency

PDF extraction requires `pypdf`.

`pypdf` is installed in the project virtualenv.

`pypdf` is absent from `requirements.txt`.

A fresh install from requirements will not reliably support PDF extraction.

## Current database state

Current database has:

- 16 projects
- 5 proposals
- 0 comparisons
- 0 notifications
- 17 conversations
- 36 chat messages
- 1 approved-but-inactive real company
- No admin

The current database is not a clean demo-only database.

It contains real registered customer/company records and historical project data.

---

# What remains

The project has no explicit current roadmap document, so the remaining list below is inferred from current code, current database, stale docs, and current architecture.

## 1. Restore or create current admin access

The current database has no admin account.

The current app has no admin registration flow.

The current app has no admin bootstrap flow.

The current database cannot access the admin panel through the app.

The current `UI Builders` approved company remains inactive.

A secure owner-only admin bootstrap or explicit direct-SQL admin assignment procedure is required.

## 2. Reconcile consultant-era UI and documentation

Remove or update:

- README three-portal description
- README consultant review workflow
- README assigned-opportunity workflow
- README shared-proposal workflow
- Customer home consultant review text
- App About consultant coordination text
- Company overview assigned-project text
- Agent tool declaration human-review text
- Legacy tool naming/docs

The current architecture is:

- Customer submits
- Project opens to companies
- Company submits proposal
- Customer sees all proposals
- Customer selects company

## 3. Onboard real public listings

Current public real listings cannot become active marketplace companies through current app.

A current architecture needs:

- Real company claim/registration
- Verification
- Admin approval
- Partnership activation
- Login
- Marketplace visibility
- Proposal capability

The current app only supports self-registration and admin approval.

## 4. Verify live Claude integration

Run a live API validation for:

- Chat agent
- Tool calling
- Project creation/update
- Budget tools
- Proposal comparison
- Comparison report generation
- Model name
- API key loading

No live API call was made during inspection.

## 5. Add pypdf to requirements

Current virtualenv has pypdf.

Fresh install from requirements does not.

PDF attachment import will fail without pypdf.

## 6. Decide consultant legacy handling

Current consultant code remains preserved for tests and historical compatibility.

The current app has no consultant portal.

A decision is needed on:

- Keep legacy code indefinitely
- Archive it
- Remove it after migration
- Keep historical data only
- Keep workflow functions for compatibility

## 7. Reconcile current database with demo/reset strategy

Current database contains real registered records and historical projects.

A clean demo reset or production migration strategy is not documented.

Current database backup is pre-phase3.

No explicit production migration process exists.

---

# Bugs and security issues found

## 1. Arbitrary consultant-name approval/rejection bypass

`tools/consultant_tools.py` implements:

- `approve_project_brief`
- `reject_project_brief`

These functions accept an arbitrary `consultant_name` string.

They create a fabricated actor dict:

```python
{
    "role": "consultant",
    "username": consultant_name,
    "full_name": consultant_name,
}
```

Then call workflow approval/rejection.

`workflow.require_role` checks actor role and approval status, but does not verify that the actor corresponds to a real authenticated user.

Therefore any Python caller that imports this module can pass any name and approve/reject a project.

The current app does not expose these functions.

The agent does not declare approval/rejection tools.

But the module remains callable from Python.

This is a security boundary issue.

## 2. Current database has no admin account

The current database has no `is_admin=1` user.

The current app has no admin registration or bootstrap.

The current app admin panel is inaccessible.

`UI Builders` remains approved but inactive.

This is an operational blocker.

## 3. Admin permission does not check approval status

`require_admin(actor)` only checks `is_admin(actor)`.

`is_admin(actor)` only checks actor `is_admin`.

It does not check:

- `approval_status='pending'`
- `approval_status='rejected'`

If a user is both `is_admin=1` and pending/rejected, admin functions remain available.

The current database has no such user, but the guard is incomplete.

## 4. Stale consultant assumptions in current user-facing UI

Current customer home says a human consultant reviews every brief.

Current app About page says consultant coordinates.

Current company overview says assigned projects.

Current agent tool declaration says human consultant review.

Current actual behavior is direct open marketplace.

This can cause:

- Incorrect customer expectations
- Incorrect company expectations
- Incorrect AI claims
- Incorrect model tool selection
- Incorrect documentation

## 5. README is materially stale

README says:

- Three portals
- Active consultant
- Consultant review
- Consultant assignment
- Shared proposals
- Assigned opportunities
- 15 MVP tests / 10 portal tests

Current app has:

- Two active portals
- Retired consultant portal
- Direct open marketplace
- Direct proposals
- Direct selection
- 241 tests

## 6. Requirements missing pypdf

Current virtualenv has pypdf.

Requirements does not.

Fresh installation from requirements cannot guarantee PDF extraction.

DOCX extraction works with stdlib.

PDF extraction will fail if pypdf is absent.

## 7. Real public listings cannot be onboarded through current app

Current real public listings remain prospects.

Current app has no consultant portal.

Current admin panel only manages self-registered company accounts.

There is no current app flow to:

- Claim a public listing
- Verify it
- Convert it to active partner
- Give it login
- Allow proposals

## 8. Admin session flag may become stale

The app stores `is_admin` in Streamlit session state from authentication.

If the database flag is changed after login:

- Existing session still carries old `is_admin`
- `require_admin` uses session actor dict
- It does not re-read database

This is standard session staleness.

In a direct-SQL owner architecture, flag removal should ideally revoke admin access on next login or session refresh.

Current app does not re-read admin status.

## 9. Agent tool name and declaration mismatch

The tool is named `submit_for_consultant_review`.

The actual behavior opens project to companies.

The tool declaration says human consultant review.

The system instruction says open to companies.

The model sees both.

This is a behavior ambiguity.

---

# Actual test results

## Project virtualenv

```text
Ran 241 tests in 147.696s

OK
```

- 241 passed
- 0 failed
- 0 errors

## System Python

```text
Ran 159 tests
FAILED (errors=41)
```

Errors were missing dependencies:

- python-dotenv
- streamlit
- pypdf

This was not the project virtualenv.

The project virtualenv contains all required dependencies and the full suite passes.

---

# Single best next implementation task

## Restore/verify current admin access and implement a secure owner-only admin bootstrap

The current database has no `is_admin=1` account.

The current app has no admin registration or bootstrap.

The current app admin panel is inaccessible.

The current `UI Builders` approved company is inactive.

The current project cannot currently use its admin approval/activation subphase through the app.

The single best next task is:

1. Verify whether the separate backup copy contains an admin account.
2. If it does, determine whether that account should be restored to the current database.
3. If it does not, implement a secure owner-only admin bootstrap mechanism.
4. Ensure exactly one current user has `is_admin=1`.
5. Verify the current app can sign in as that admin.
6. Verify the admin panel can approve/activate `UI Builders`.
7. Add approval-status checks to `require_admin`.
8. Document the bootstrap procedure.

A secure bootstrap should not automatically promote registration accounts.

It should be owner-controlled, one-time, and auditable.

Until current admin access is restored or verified, the current admin subphase is code-complete but operationally blocked.

No files were changed during this inspection.
