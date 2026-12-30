"""Owner-controlled one-time administrator bootstrap CLI.

Usage:
    python bootstrap_admin.py --initialize
    python bootstrap_admin.py --create --username <username>

The bootstrap secret and administrator password are entered through hidden
prompts. They are never accepted as command-line arguments or printed.
"""

import argparse
import getpass

import auth
import database


def _confirm(value: str, label: str) -> str:
    if not value:
        raise auth.AuthError(f"{label} cannot be empty.")
    confirm = getpass.getpass(f"Confirm {label.lower()}: ")
    if value != confirm:
        raise auth.AuthError(f"{label} confirmation did not match.")
    return value


def initialize() -> None:
    secret = _confirm(
        getpass.getpass("Bootstrap secret (12+ characters): "),
        "Bootstrap secret",
    )
    result = auth.initialize_admin_bootstrap(secret)
    print(result["message"])


def create(username: str) -> None:
    secret = getpass.getpass("Bootstrap secret: ")
    full_name = input("Administrator full name: ").strip()
    password = _confirm(
        getpass.getpass("Administrator password (6+ characters): "),
        "Administrator password",
    )
    user = auth.create_bootstrap_admin(
        username=username,
        password=password,
        full_name=full_name,
        secret=secret,
    )
    print(
        f"Administrator account '{user['username']}' created. "
        "Sign in through Administrator sign-in."
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--initialize", action="store_true")
    group.add_argument("--create", action="store_true")
    parser.add_argument("--username")
    args = parser.parse_args()
    database.init_db()
    try:
        if args.initialize:
            if args.username:
                parser.error("--username is only valid with --create")
            initialize()
        else:
            if not args.username:
                parser.error("--create requires --username")
            create(args.username)
    except auth.AuthError as exc:
        print(f"Bootstrap rejected: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
