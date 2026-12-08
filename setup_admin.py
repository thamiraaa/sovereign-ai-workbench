#!/usr/bin/env python3
"""
SOVEREIGN AI - Initial Administrator Setup

This script sets up the first administrator account.
Run this once after initial installation.

Usage:
    python setup_admin.py
"""

import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from backend.auth import Role, create_user, ensure_admin_exists
from backend.utils import get_logger

_log = get_logger(__name__)


def _prompt_password(prompt: str) -> str:
    """
    Read a password from the terminal while echoing '*' per character on Windows
    interactive consoles so users get immediate typing feedback.
    Falls back to stdlib getpass on non-Windows or non-TTY streams.
    """
    if os.name == "nt" and sys.stdin.isatty():
        import msvcrt

        sys.stdout.write(prompt)
        sys.stdout.flush()
        chars: list[str] = []
        while True:
            ch = msvcrt.getwch()
            if ch in ("\r", "\n"):
                sys.stdout.write("\n")
                sys.stdout.flush()
                return "".join(chars)
            if ch == "\x03":  # Ctrl+C
                sys.stdout.write("\n")
                raise KeyboardInterrupt
            if ch in ("\x08", "\x7f"):  # Backspace
                if chars:
                    chars.pop()
                    sys.stdout.write("\b \b")
                    sys.stdout.flush()
                continue
            if ch in ("\x00", "\xe0"):  # Extended key prefix (arrows/Fn)
                msvcrt.getwch()
                continue
            chars.append(ch)
            sys.stdout.write("*")
            sys.stdout.flush()
    return getpass.getpass(prompt)


def main():
    print("""
    ═══════════════════════════════════════════════════════════════════════════
    SOVEREIGN AI - INITIAL ADMINISTRATOR SETUP
    ═══════════════════════════════════════════════════════════════════════════

    This script will create the first administrator account.
    """)

    if ensure_admin_exists():
        print("ℹ [INFO] An administrator account already exists.")
        return 0

    # Prompt for username
    while True:
        username = input("Enter administrator username (3-50 characters, alphanumeric + underscore): ").strip()
        if len(username) < 3:
            print("✗ [ERROR] Username must be at least 3 characters")
            continue
        if len(username) > 50:
            print("✗ [ERROR] Username must be 50 characters or less")
            continue
        if not username.replace("_", "").isalnum():
            print("✗ [ERROR] Username must be alphanumeric (and underscore)")
            continue
        break

    # Prompt for password
    print("\nPassword requirements:")
    print("  • Minimum 12 characters")
    print("  • Mix of uppercase, lowercase, numbers, and symbols")
    print("  • Characters will appear as '*' as you type")
    print()

    while True:
        password1 = _prompt_password("Enter password: ")
        if len(password1) < 12:
            print("✗ [ERROR] Password must be at least 12 characters")
            continue

        password2 = _prompt_password("Confirm password: ")
        if password1 != password2:
            print("✗ [ERROR] Passwords do not match")
            continue

        break

    print(f"\nCreating administrator '{username}'...")
    success = create_user(username, password1, Role.ADMINISTRATOR)

    if success:
        print(f"""
        ✓ [SUCCESS] Administrator account created!

        Username: {username}
        Role:     Administrator

        You can now log in to SOVEREIGN AI with these credentials.
        """)
        return 0

    print("""
        ✗ [ERROR] Failed to create administrator account.

        Possible causes:
        • User already exists
        • Database error
        • Invalid configuration

        Please check the logs and try again.
        """)
    return 1


if __name__ == "__main__":
    sys.exit(main())
