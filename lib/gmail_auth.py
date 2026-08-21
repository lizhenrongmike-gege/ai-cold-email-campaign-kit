"""Gmail draft delivery for lizhenrong1718@gmail.com — DRAFT creation only, never send.

One-time setup: put an OAuth client at $GMAIL_OAUTH_CLIENT, then run `python -m lib.gmail_auth` and
authorize as lizhenrong1718@gmail.com. That mints $GMAIL_TOKEN_PATH used by gmail_drafter().
"""
import base64
import os

from dotenv import load_dotenv

load_dotenv()   # so `python -m lib.gmail_auth` and gmail_drafter() read GMAIL_* from .env

# gmail.compose is the minimal scope that permits draft creation. This module never calls send().
SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def _service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(os.environ["GMAIL_TOKEN_PATH"], SCOPES)
    return build("gmail", "v1", credentials=creds)


def gmail_drafter():
    svc = _service()

    def _drafter(mime_bytes):
        raw = base64.urlsafe_b64encode(mime_bytes).decode()
        svc.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()

    return _drafter


def main():
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(os.environ["GMAIL_OAUTH_CLIENT"], SCOPES)
    creds = flow.run_local_server(port=0)
    with open(os.environ["GMAIL_TOKEN_PATH"], "w") as f:
        f.write(creds.to_json())
    print(f"Saved Gmail token -> {os.environ['GMAIL_TOKEN_PATH']} (authorize as lizhenrong1718@gmail.com)")


if __name__ == "__main__":
    main()
