# Phase 8 — Administrator Landing Access and Existing Account Restoration

## Files modified in this task

- `app.py`
- `tests/test_login_flow.py`

## Implemented

- Added Administration portal card alongside Customer and Company.
- Administration card has its own sign-in flow.
- Added “Already have an account? Sign in”.
- Existing-account button opens Customer/Company sign-in chooser.
- Customer and Company registration/login remain available.
- Administration sign-in is sign-in only.
- No public administrator registration added.
- Administration sign-in accepts an existing customer-role or company-role admin account.
- Administration sign-in rejects:
  - Non-admin customers
  - Non-admin companies
  - Pending/rejected accounts
  - Consultant accounts
- Valid admin sign-in sets `admin_mode=True`.
- Admin mode opens Administration sidebar and defaults to Admin approvals.
- Admin panel remains protected by authoritative database `require_admin`.
- Session refresh re-reads database user state on reruns.
- Stale session admin permission cannot bypass database authorization.
- Existing customer/company sign-in remains unchanged.

## Current database inspection

Current database contains:

- 10 users
- 0 users with `is_admin=1`
- 0 admin-like usernames
- 0 bootstrap state rows
- No existing administrator account

Current real users include:

- `raaqiya`
- `Hafuus`
- `uibuilders`
- `somproperty`
- `hayati`

None currently has `is_admin=1`.

If your existing account is one of these users, it is not currently an administrator.

No account was created or promoted.

## Remaining account-access issue

The current database has no administrator account.

Therefore:

- Administration sign-in is available.
- Administration sign-in currently rejects every existing account because none has `is_admin=1`.
- A valid administrator UI sign-in cannot be tested against the current database.
- Existing customer/company accounts continue to sign in normally.
- No account credentials were changed.
- No bootstrap account was created.
- No existing customer/company was promoted.

If your administrator account exists in a separate backup, its backup path is required for inspection. The current database does not contain it.

## Tests

Login flow tests:

```text
Ran 14 tests in 18.064s
OK
```

Admin authorization/bootstrap tests:

```text
Ran 14 tests in 20.785s
OK
```

Targeted login/portal/comparison UI tests:

```text
Ran 44 tests in 27.983s
OK
```

Complete suite:

```text
Ran 259 tests in 123.132s
OK
```

- 259 passed
- 0 failures
- 0 errors

The current database remains unchanged at 0 administrators and 0 bootstrap rows.
