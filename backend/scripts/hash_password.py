"""
Generate PRO_PASSWORD_HASH and SESSION_SECRET for Finding Alpha Render/local environment variables.

Usage:
  python backend/scripts/hash_password.py
  python backend/scripts/hash_password.py --password "your-strong-password"
"""

from __future__ import annotations

import argparse
import getpass
import os
import secrets
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from services.auth import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate scrypt PRO_PASSWORD_HASH for Finding Alpha")
    parser.add_argument("--password", help="Plaintext password (omit to enter interactively via hidden prompt)")
    args = parser.parse_args()

    pw = args.password
    if not pw:
        pw1 = getpass.getpass("Choose Pro owner password: ")
        pw2 = getpass.getpass("Confirm Pro owner password: ")
        if pw1 != pw2:
            print("ERROR: Passwords do not match.", file=sys.stderr)
            sys.exit(1)
        pw = pw1

    if len(pw) < 10:
        print("WARNING: Choose a password of at least 10 characters for production security.", file=sys.stderr)

    pw_hash = hash_password(pw)
    session_secret = secrets.token_hex(32)

    print("\n=== Paste these into your Render Environment Variables (or local .env) ===")
    print(f"PRO_PASSWORD_HASH={pw_hash}")
    print(f"SESSION_SECRET={session_secret}")
    print("=========================================================================\n")


if __name__ == "__main__":
    main()
