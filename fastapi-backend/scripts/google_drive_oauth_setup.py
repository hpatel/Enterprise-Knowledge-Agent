"""Google Drive OAuth setup helper.

Walks you through obtaining a refresh token for the Google Drive connector
(OAuth 2.0 user consent flow — alternative to service account keys).

Steps:
1. Create OAuth credentials in Google Cloud Console:
   - APIs & Services → Credentials → Create Credentials → OAuth client ID
   - Application type: "Desktop app"
   - Save the client_id and client_secret.
   - Add the redirect URI printed below as an Authorized redirect URI.
2. Run: python scripts/google_drive_oauth_setup.py --client-id XXX --client-secret YYY
3. Open the printed URL in your browser, sign in, and allow access.
   (A "This site can't be reached" page after granting is expected — copy the
   FULL address-bar URL from that page.)
4. Paste the full URL back into the terminal.
5. Copy the printed refresh_token into your connector config JSON.

Works in headless environments (WSL2/SSH) — no browser auto-open required.

Requires: pip install google-auth-oauthlib
"""

import argparse
import sys
from urllib.parse import parse_qs, urlparse

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
REDIRECT_URI = "http://localhost:9000/"


def main() -> int:
    """Run the OAuth setup flow and print a refresh token."""
    parser = argparse.ArgumentParser(description="Get a Google Drive refresh token.")
    parser.add_argument("--client-id", required=True, help="OAuth client ID")
    parser.add_argument("--client-secret", required=True, help="OAuth client secret")
    args = parser.parse_args()

    print(f"Add this as an Authorized redirect URI in Google Cloud Console: {REDIRECT_URI}")
    print()

    # Build the flow. We do NOT call run_local_server() because it needs to
    # auto-open a browser (fails on WSL2/headless). Instead we print the URL
    # and exchange the code manually.
    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": args.client_id,
                "client_secret": args.client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [REDIRECT_URI],
            }
        },
        scopes=SCOPES,
    )
    flow.redirect_uri = REDIRECT_URI

    # access_type=offline + prompt=consent guarantees a refresh token.
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        prompt="consent",
        include_granted_scopes="true",
    )

    print("=" * 72)
    print("Open this URL in your browser and sign in:")
    print()
    print(auth_url)
    print()
    print('After you allow access your browser should show a page like')
    print(f'"This site can\'t be reached" at {REDIRECT_URI} — that is NORMAL.')
    print("Copy the FULL URL from the address bar and paste it below.")
    print("=" * 72)
    print()

    try:
        pasted = input("Paste the full redirect URL (or just the code) here: ").strip()

        # Accept either the full redirect URL or just the code.
        if pasted.startswith("http://") or pasted.startswith("https://"):
            query = parse_qs(urlparse(pasted).query)
            code = (query.get("code") or [""])[0]
        else:
            code = pasted

        if not code:
            print(
                "FAIL: Could not find a 'code' parameter in what you pasted. "
                "Make sure you copy the entire URL from the address bar."
            )
            return 1

        flow.fetch_token(code=code)
        credentials = flow.credentials
    except Exception as exc:  # noqa: BLE001 - surface setup errors
        print(f"FAIL: OAuth flow error: {exc}")
        return 1

    if not credentials.refresh_token:
        print(
            "FAIL: No refresh token returned. Re-run with prompt='consent' "
            "or check the client is a Desktop app type."
        )
        return 1

    print("\nSuccess! Store these in the connector config:\n")
    print("config:")
    print('  "folder_id": "<shared folder id>"')
    print(f'  "client_id": "{args.client_id}"')
    print(f'  "client_secret": "{args.client_secret}"')
    print(f'  "refresh_token": "{credentials.refresh_token}"')
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
