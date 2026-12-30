r"""Local hidden-prompt verification for the existing raaqiya administrator.

Usage:
    .\.venv\Scripts\python.exe verify_raaqiya_admin.py

The password is entered through a hidden prompt and never printed.
"""

import getpass

import auth


def main() -> None:
    password = getpass.getpass("Password for raaqiya: ")
    user = auth.authenticate("raaqiya", password)
    if user is None:
        print("Verification failed: raaqiya authentication rejected.")
        raise SystemExit(1)
    if (
        user.get("role") != "customer"
        or user.get("is_admin") != 1
        or user.get("approval_status") != "approved"
    ):
        print("Verification failed: raaqiya is not an approved administrator.")
        raise SystemExit(1)
    try:
        auth.require_admin(user)
        companies = auth.list_admin_companies(user)
    except auth.PermissionError_ as exc:
        print(f"Verification failed: {exc}")
        raise SystemExit(1)
    print(
        "Verification succeeded: raaqiya authenticated, is an approved "
        f"administrator, and can list {len(companies)} company account(s)."
    )


if __name__ == "__main__":
    main()
