# Phase 4 — Admin Access Recovery and Secure Bootstrap

## Inspection Report

No database, source, configuration or backup files were modified during this inspection.

### Current database admin state

The current database was inspected read-only.

Verified state:

- 7 users
- 0 users with `is_admin=1`
- 0 pending admins
- 0 rejected admins
- 0 approved admins
- 2 real approved users:
  - `raaqiya` — customer, `is_demo=0`, `approval_status='approved'`, `is_admin=0`
  - `uibuilders` — company, `is_demo=0`, `approval_status='approved'`, `is_admin=0`
- `uibuilders` company:
  - `company_id=9`
  - company name `UI Builders`
  - `partnership_status='pending_approval'`
- SQLite integrity check: `ok`
- Current `users` schema contains:
  - `approval_status`
  - `is_admin`
  - `password_hash`
  - `pin`
  - `role`
  - `customer_id`
  - `company_id`
  - `is_demo`

The current database therefore has:

- No accessible administrator account
- No admin panel access through the app
- No current admin user that can approve or activate `UI Builders`
- One approved real company that remains inactive
- Two real approved users that could be considered bootstrap targets

### Current admin schema and authentication implementation

`auth.py` currently contains:

- `is_admin(actor)`
- `require_admin(actor)`
- `list_pending_company_registrations(actor)`
- `approve_company_registration(user_id, actor)`
- `reject_company_registration(user_id, actor)`
- `activate_company_registration(user_id, actor)`
- `list_admin_companies(actor)`
- `admin_marketplace_summary(actor)`
- `get_user(user_id)`
- `authenticate(username, pin)`

Current behavior:

- `is_admin(actor)` checks only `actor.get("is_admin")`
- `require_admin(actor)` checks only `is_admin(actor)`
- `require_admin` does not query the database
- `require_admin` does not check `approval_status`
- `require_admin` does not verify that actor ID exists
- `require_admin` does not verify that database `is_admin` remains `1`
- `get_user(user_id)` reads authoritative database state
- `authenticate` reads the database and returns the current database row
- Existing admin functionality tests create admins by directly executing:
  - `UPDATE users SET is_admin=1 WHERE id=?`
- Existing tests then use `auth.get_user(...)` to obtain the admin actor

Current app behavior:

- Authentication stores `is_admin` in `st.session_state["user"]`
- `_session_user()` copies `is_admin` into session state
- `_shell()` decides whether to show `"Admin approvals"` by checking session `is_admin`
- `main()` checks session `approval_status`
- The app does not refresh current database state on every rerun
- The app does not re-read `is_admin` from the database before showing the admin page
- The app does not re-read approval status from the database before determining pending/rejected state

This means:

- A stale session can continue showing an admin page after database `is_admin` is revoked
- A stale session can continue carrying `is_admin=1`
- `require_admin` trusts that stale actor dict
- A database admin can be revoked but existing Streamlit sessions will not automatically reflect it
- A database admin can be granted after login but the session may not reflect it until re-login
- A pending/rejected account carrying `is_admin=1` is currently allowed by `require_admin`

### Current admin panel

`admin_panel.py` displays:

- Pending company registrations
- Approved but inactive companies
- Active companies
- Rejected registrations

Available actions:

- Approve & activate
- Reject
- Activate company

The panel is currently visible only when session `is_admin` is truthy.

The panel calls existing admin functions, but those functions depend on `require_admin`, which currently trusts the actor dict.

### Current database migration behavior

`database.py` has runtime column migrations.

`is_admin` is migrated as:

```text
is_admin INTEGER DEFAULT 0
```

`approval_status` is migrated as:

```text
approval_status TEXT DEFAULT 'approved'
```

Current database already has both columns.

No bootstrap state table exists.

No bootstrap secret/hash state exists.

No bootstrap marker exists.

No one-time bootstrap guard exists.

### Existing test compatibility

Existing admin tests currently:

- Create admin users by direct SQL `is_admin=1`
- Use `auth.get_user(...)` to obtain a fresh actor
- Use `auth.is_admin(...)`
- Use `auth.require_admin(...)`
- Use admin approval/rejection/activation functions

The proposed authoritative `require_admin` change must preserve these tests.

Existing tests expect a direct SQL manual admin designation to remain valid.

A new authoritative `require_admin` implementation can preserve this by querying database state by actor ID.

---

# Backup Findings

## Project-contained backup

Available file:

```text
data\home_construction.db.bak-pre-phase3
```

Verified state:

- 12 tables
- `users` table exists
- No `is_admin` column
- No `approval_status` column
- No password hash column
- Old users schema columns:
  - `id`
  - `username`
  - `pin`
  - `role`
  - `full_name`
  - `customer_id`
  - `company_id`
  - `is_demo`
  - `created_at`
- Old backup contains 5 demo users:
  - `consultant_demo`
  - `customer_demo`
  - `company_demo`
  - `company_demo2`
  - `company_demo3`
- No admin-like username
- No admin-like full name
- No `is_admin` permission can exist because the column is absent

Conclusion:

- This backup cannot contain a current administrator permission.
- It may contain an old username named “admin,” but the old schema has no admin permission field.
- It cannot be used as a current admin account source without a schema and account migration.

## Separate backup copy mentioned by the user

The separate backup copy path was not provided.

Desktop search found:

- The current project
- The project-contained pre-phase3 database backup
- Unrelated GuriGate SQL backups
- Other unrelated database files

No separate BuildConsult backup folder or BuildConsult database backup was identified on Desktop.

A broad whole-user-folder search was started but stopped because it was too broad and was still traversing unrelated files.

Conclusion:

- The separate backup copy could not be inspected.
- Its path must be provided before its administrator state can be determined.
- No automatic restore or overwrite is proposed.

---

# Proposed Secure Bootstrap Design

## Design choice

Use an owner-controlled local CLI bootstrap command that promotes one existing approved real account to `is_admin=1`.

It should not:

- Create a public admin registration page
- Automatically promote ordinary registrations
- Hardcode credentials
- Create an admin role
- Print passwords or secrets
- Restore or overwrite database records
- Reuse the bootstrap after an administrator exists
- Allow a demo account to become admin
- Allow pending/rejected accounts to become admin
- Allow consultant accounts to become admin

## Why promote an existing account?

The current architecture has:

- Internal `is_admin` permission
- No `admin` marketplace role
- `users.role` CHECK constrained to:
  - `customer`
  - `consultant`
  - `company`

An admin permission can be attached to an existing customer or company account.

Promoting an existing real account:

- Preserves all existing records
- Avoids creating a fake customer or company row
- Avoids creating a new password
- Avoids creating a new marketplace identity
- Uses the current architecture
- Allows the owner to choose an existing real account

Current viable targets:

- `raaqiya` — real customer
- `uibuilders` — real company

The owner should choose one target.

## Bootstrap state table

Add a single-row table:

```text
admin_bootstrap_state
```

Suggested columns:

- `id INTEGER PRIMARY KEY CHECK(id=1)`
- `secret_hash TEXT NOT NULL`
- `initialized_at TEXT NOT NULL`
- `consumed_at TEXT`
- `consumed_by_user_id INTEGER REFERENCES users(id)`
- `consumed_username TEXT`

The table should contain at most one row with `id=1`.

The secret hash should use PBKDF2-SHA256 with a random salt.

The secret itself should never be stored.

## Initialization

A local CLI command:

```text
python bootstrap_admin.py --initialize
```

Behavior:

1. Ensure the database table exists.
2. Reject initialization if the state row already exists.
3. Prompt for a bootstrap secret with hidden input.
4. Prompt again for confirmation.
5. Reject mismatched entries.
6. Generate random salt.
7. Hash the secret using PBKDF2-SHA256.
8. Insert the single state row.
9. Do not print the secret.
10. Do not print the hash.
11. Do not write the secret to a file.

The owner controls the secret.

The secret should be kept in a secure password manager or otherwise protected.

## Bootstrap execution

A local CLI command:

```text
python bootstrap_admin.py --username <existing_username>
```

Behavior:

1. Ensure the database table exists.
2. Prompt for the bootstrap secret with hidden input.
3. Read the state row.
4. Reject if state row does not exist.
5. Reject if state row is already consumed.
6. Reject if any current user has `is_admin=1`.
7. Reject if secret hash mismatch.
8. Verify target user exists.
9. Verify target user:
   - `is_demo=0`
   - `approval_status='approved'`
   - role is `customer` or `company`
   - `is_admin=0`
10. Begin atomic transaction.
11. Set target `is_admin=1`.
12. Mark state row consumed.
13. Store consumed user ID and username.
14. Commit.
15. Return a generic success message.

No password or secret is printed.

## Repeat attempt protection

A repeat bootstrap attempt is blocked by:

- `consumed_at IS NOT NULL`
- Existing admin count greater than zero
- Existing target `is_admin=1`
- Single-row state table

A repeat initialization is blocked by existing state row.

A repeat bootstrap with the same secret is blocked by consumed state.

A different secret is blocked by hash mismatch.

## Existing admin protection

Before bootstrap:

```text
SELECT COUNT(*) FROM users WHERE is_admin=1
```

If count greater than zero:

- Reject bootstrap
- Do not create a second admin
- Do not consume state

This protects against multiple administrators created through the bootstrap mechanism.

The mechanism is intentionally one-time.

## Target restrictions

The target account must:

- Exist
- Be a real account (`is_demo=0`)
- Be approved (`approval_status='approved'`)
- Have role `customer` or `company`
- Not already be admin

The target account should not be:

- Pending
- Rejected
- Demo
- Consultant
- Missing
- Already admin

A company account may have `partnership_status='pending_approval'`.

That does not prevent it from being an admin account, but its company portal may still have no marketplace opportunities.

For the current database:

- `raaqiya` is a real approved customer candidate
- `uibuilders` is a real approved company candidate

The owner should choose one.

## No public admin registration

The bootstrap exists only as a local CLI command.

It must not:

- Add a Streamlit admin signup form
- Add a public admin registration page
- Add a “create admin” button
- Accept admin registration from ordinary users
- Use role selection to become admin

## Ordinary registration protection

Current registration functions already set:

- Customer `is_admin=0`
- Company `is_admin=0`
- Consultant `is_admin=0`

The bootstrap must not modify registration functions.

Ordinary registration must never set `is_admin=1`.

Tests should explicitly verify this.

---

# Authoritative Admin Authorization

## `is_admin(actor)`

Keep the current pure actor check for compatibility.

It may continue to return:

```python
bool(actor and actor.get("is_admin"))
```

This is useful for tests and UI checks.

It should not be the final security boundary.

## `require_admin(actor)`

Change `require_admin` to query authoritative database state.

Suggested behavior:

1. Reject if actor is missing.
2. Reject if actor has no numeric `id`.
3. Query database user by actor ID.
4. Reject if user is missing.
5. Reject if `is_admin != 1`.
6. Reject if `approval_status != 'approved'`.
7. Reject if role is not `customer` or `company`.
8. Allow.

The database row is authoritative.

The actor dict is not trusted for:

- `is_admin`
- `approval_status`
- role
- username

Actor ID is used only to locate the authoritative database row.

A bare actor dict with `is_admin=1` but no ID should be rejected.

A stale actor dict with `is_admin=1` but database `is_admin=0` should be rejected.

A stale actor dict with `is_admin=0` but database `is_admin=1` should be allowed by `require_admin`, because database state is authoritative.

A pending/rejected database admin should be rejected.

A missing database user should be rejected.

## App session refresh

The app should refresh the current session user against database state on each rerun.

Suggested flow:

1. If session has user ID:
2. Query `users` by ID.
3. If missing:
   - Clear session user
   - Return to login
4. Update session:
   - `role`
   - `full_name`
   - `customer_id`
   - `company_id`
   - `is_demo`
   - `approval_status`
   - `is_admin`
5. If approval status pending/rejected:
   - Show pending screen
6. If role not in active portals:
   - Show blocked screen
7. If current database `is_admin=1`:
   - Show admin page option
8. If current database `is_admin=0`:
   - Remove admin page option

This solves stale session UI state.

`require_admin` remains the final security boundary for admin actions.

Even if the UI session is stale:

- A stale `is_admin=1` actor cannot perform admin actions after DB revocation
- A stale `is_admin=0` actor cannot perform admin actions unless DB state grants admin
- Pending/rejected admin database rows cannot perform admin actions

---

# Security Considerations

## Secret handling

- Bootstrap secret entered through hidden terminal input
- Secret never printed
- Secret never written to database
- Secret hash stored in database
- Random salt used
- PBKDF2-SHA256 used
- Secret should be kept in a password manager or secure owner-controlled storage
- No secret should be committed to source control
- No secret should be placed in `.env` unless owner explicitly chooses secure local storage

## Password handling

- Existing account password remains unchanged
- Bootstrap does not ask for an existing password
- Bootstrap does not print an existing password
- Bootstrap does not reset an existing password
- Bootstrap does not create a new password

## Database owner authority

A database owner with direct SQLite access can always bypass application guards.

This is unavoidable.

The bootstrap mechanism protects ordinary application users and ordinary registrations.

It does not protect against a malicious owner with direct database access.

## Direct SQL fallback

A direct SQL owner action can always set `is_admin=1`.

The proposed CLI does not remove that ability.

If the separate backup contains an admin account:

- It should be inspected read-only
- It should not be restored automatically
- Any recovery should be an explicit owner decision
- A safe merge should preserve current customer/company/proposal/conversation/history records
- Password hashes and secrets should not be printed

## Existing admin count

The bootstrap should reject if any current user already has `is_admin=1`.

This prevents a second administrator from being created through bootstrap.

A direct SQL owner can still create another admin.

## Consumed state

The state row should remain consumed permanently.

The CLI should not reset it.

A direct SQL owner could manually reset it, but that is outside ordinary application security.

## Pending/rejected accounts

A database user with:

- `is_admin=1`
- `approval_status='pending'`
- `approval_status='rejected'`

must be rejected by `require_admin`.

The bootstrap target must be approved.

## Demo accounts

Bootstrap must reject demo accounts.

The current database demo accounts should not become admin.

## Consultant accounts

Current app has no consultant portal.

A consultant account should not become admin through bootstrap.

The target role must be customer or company.

---

# Comprehensive Test Plan

## Bootstrap tests

Add focused tests for:

- Initialization creates state row
- Initialization cannot repeat
- Secret mismatch rejects
- Secret hash stored
- Secret not stored in plaintext
- Bootstrap target missing rejected
- Bootstrap target pending rejected
- Bootstrap target rejected account rejected
- Bootstrap target demo rejected
- Bootstrap target consultant rejected
- Bootstrap target customer approved succeeds
- Bootstrap target company approved succeeds
- Existing admin blocks bootstrap
- Existing admin pending/rejected also blocks bootstrap
- Repeat bootstrap blocked
- Repeat initialization blocked
- Consumed state remains consumed
- Successful bootstrap sets `is_admin=1`
- Successful bootstrap sets consumed state
- Successful bootstrap stores consumed user ID
- Successful bootstrap stores consumed username
- Successful bootstrap preserves existing customer/company records
- Successful bootstrap preserves proposals/conversations/history
- Failed bootstrap does not consume state
- Failed bootstrap does not set `is_admin`
- Secret mismatch does not consume state
- Ordinary registration remains `is_admin=0`
- Existing admin functionality remains available

## Authoritative authorization tests

Add tests for:

- `require_admin` allows approved database admin
- `require_admin` rejects actor with no ID
- `require_admin` rejects actor dict `is_admin=1` when database row `is_admin=0`
- `require_admin` allows actor dict `is_admin=0` when database row `is_admin=1`
- `require_admin` rejects database pending admin
- `require_admin` rejects database rejected admin
- `require_admin` rejects missing database user
- `require_admin` rejects database consultant admin
- `require_admin` rejects database role unknown
- `require_admin` allows database customer admin
- `require_admin` allows database company admin
- `is_admin(actor)` remains pure actor check
- Existing direct SQL admin designation tests still pass

## Session refresh tests

Add tests for:

- Session stale `is_admin=1`, database revoked -> session refresh sets `is_admin=0`
- Session stale `is_admin=0`, database granted -> session refresh sets `is_admin=1`
- Session database approval pending -> pending screen
- Session database approval rejected -> pending/rejected screen
- Session database user deleted -> login screen
- Admin page absent after database revocation
- Admin page present after database grant
- `require_admin` blocks stale session action after revocation

## Existing admin functionality tests

Preserve current tests for:

- Admin can list pending companies
- Admin can approve pending company
- Admin can reject pending company
- Admin can activate approved inactive company
- Non-admin denied
- Pending/rejected company activation denied
- Repeated activation safe
- Demo partner status preserved
- Admin company listing
- Existing direct SQL admin designation
- Existing admin status from user record

---

# Implementation Plan

After approval:

1. Add `admin_bootstrap_state` table to `database.py` schema.
2. Add migration-safe creation behavior.
3. Add bootstrap secret hashing helpers to a dedicated CLI module.
4. Add local `bootstrap_admin.py` CLI.
5. Implement hidden secret prompts.
6. Implement `--initialize`.
7. Implement `--username`.
8. Implement target restrictions.
9. Implement existing admin count guard.
10. Implement consumed-state guard.
11. Implement atomic promotion transaction.
12. Strengthen `require_admin` to query database state.
13. Add `refresh_session_user` or equivalent authoritative session refresh.
14. Update app main/session flow to refresh database state.
15. Update `_shell()` to use refreshed authoritative `is_admin`.
16. Add bootstrap tests.
17. Add authoritative authorization tests.
18. Add session refresh tests.
19. Preserve existing admin functionality tests.
20. Run targeted tests.
21. Run full 241-test suite.
22. Add `ADMIN_BOOTSTRAP.md`.
23. Document:
   - Owner setup
   - Secret initialization
   - Target account selection
   - Bootstrap execution
   - Repeat attempt behavior
   - Recovery limitations
   - Current database target choices
   - Direct SQL fallback warning
24. After approval, run bootstrap CLI against current database only if owner selects a target.
25. Verify current app sign-in as selected admin.
26. Verify admin panel can activate `UI Builders`.
27. Verify existing records remain intact.

---

# Proposed Current Database Recovery

The current database has no admin.

The proposed owner-controlled bootstrap can promote:

- `raaqiya` — real customer
- `uibuilders` — real company

The owner should choose one.

A safe recovery sequence would be:

1. Inspect separate backup if path is provided.
2. Determine whether backup contains a current admin account.
3. Do not restore automatically.
4. If backup contains a usable admin, compare account state and schema.
5. Decide whether a safe account merge is appropriate.
6. Otherwise, initialize bootstrap state.
7. Promote one existing real approved account.
8. Sign in as that account.
9. Verify admin panel.
10. Activate `UI Builders`.

The current database should not be reset.

Existing customers, companies, proposals, conversations and historical records should remain untouched.

---

# Approval Needed

The inspection is complete.

The proposed design is:

- Owner-controlled local CLI
- One-time state row
- Hidden bootstrap secret
- PBKDF2-SHA256 secret hash
- Existing approved real customer/company target
- Existing admin count guard
- Consumed-state guard
- Atomic promotion
- Authoritative database `require_admin`
- Pending/rejected account rejection
- Session refresh from database
- No public registration
- No hardcoded credentials
- No ordinary registration promotion
- No automatic backup restore

Please approve this design before I modify files or the database.

The separate backup copy path is still required to complete backup administrator-state inspection.
