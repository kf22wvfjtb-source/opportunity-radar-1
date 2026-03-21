#!/usr/bin/env python3
"""One-time Jike QR code authentication helper.

Usage:
    pip install "jike-skill[qr]"
    python scripts/jike_auth.py

Scan the QR code with the Jike app, then copy the printed
refresh token into your .env file as JIKE_REFRESH_TOKEN.
"""


def main() -> None:
    try:
        from jike import authenticate
    except ImportError:
        print("Error: jike-skill not installed.")
        print('Run: pip install "jike-skill[qr]"')
        raise SystemExit(1)

    print("Scanning QR code for Jike authentication...")
    token = authenticate()
    print(f"\nAdd this to your .env file:\nJIKE_REFRESH_TOKEN={token}")


if __name__ == "__main__":
    main()
