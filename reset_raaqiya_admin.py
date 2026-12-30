r"""Owner-controlled local password/admin reset for the existing raaqiya account.

Usage:
    .\.venv\Scripts\python.exe reset_raaqiya_admin.py

The new password is entered through a hidden prompt and is never accepted
as a command-line argument or printed.
"""

import getpass

import auth
import database

TARGET_USERNAME = "raaqiya"


def reset_raaqiya(new_password: str) -> dict:
    """Reset only raaqiya's password hash and is_admin permission."""
    new_password = new_password or ""
    if len(new_password) < 6:
        raise auth.AuthError("New password must be at least 6 characters.")

    conn = database.get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (TARGET_USERNAME,),
        ).fetchall()
        if len(rows) != 1:
            raise auth.AuthError(
                "The existing raaqiya account was not found exactly once."
            )
        row = dict(rows[0])
        if row.get("role") != "customer":
            raise auth.AuthError("The raaqiya account is not a customer account.")
        if row.get("is_demo") != 0:
            raise auth.AuthError("The raaqiya account is not a real account.")
        if row.get("approval_status") != "approved":
            raise auth.AuthError("The raaqiya account is not approved.")
        if row.get("customer_id") is None:
            raise auth.AuthError("The raaqiya account has no customer record.")
        if row.get("is_admin") != 1:
            admin_count = conn.execute(
                "SELECT COUNT(*) FROM users WHERE is_admin = 1"
            ).fetchone()[0]
            if admin_count:
                raise auth.AuthError(
                    "Another administrator already exists. raaqiya was not changed."
                )

        conn.execute(
            """UPDATE users
               SET pin = '', password_hash = ?, is_admin = 1,
                   approval_status = 'approved'
               WHERE id = ? AND username = ?""",
            (auth._hash_password(new_password), row["id"], TARGET_USERNAME),
        )
        conn.commit()
        return {
            "id": row["id"],
            "username": row["username"],
            "role": row["role"],
            "customer_id": row["customer_id"],
            "is_admin": 1,
            "message": "raaqiya password reset and administrator permission set.",
        }
    except auth.AuthError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise auth.AuthError(f"raaqiya reset failed: {exc}")
    finally:
        conn.close()


def main() -> None:
    password = getpass.getpass("New password for raaqiya (6+ characters): ")
    confirm = getpass.getpass("Confirm new password: ")
    if password != confirm:
        print("Reset rejected: password confirmation did not match.")
        raise SystemExit(1)
    try:
        result = reset_raaqiya(password)
    except auth.AuthError as exc:
        print(f"Reset rejected: {exc}")
        raise SystemExit(1)
    print(
        f"{result['username']} password updated and administrator permission set."
    )


if __name__ == "__main__":
    main()
