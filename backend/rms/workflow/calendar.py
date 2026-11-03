import json
import logging
import os
import threading
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from rms.config import Settings
from rms.workflow.lifecycle import interview_start

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


class CalendarNotConnectedError(RuntimeError):
    pass


class GoogleCalendar:
    """Google Calendar + Meet invites via the recruiter's OAuth consent; token kept on disk."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._pending_flows: dict[str, Flow] = {}
        self._lock = threading.Lock()

    @property
    def client_configured(self) -> bool:
        return self._settings.google_client_secrets_file.exists()

    def save_client_secrets(self, raw: bytes) -> None:
        try:
            config = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("The file is not valid JSON.") from exc
        if not ({"installed", "web"} & config.keys()):
            raise ValueError("Upload the OAuth client JSON downloaded from Google Cloud (Desktop or Web client).")
        self._write_private(self._settings.google_client_secrets_file, json.dumps(config))

    def status(self) -> dict:
        connected = False
        if self._settings.google_token_file.exists():
            try:
                connected = self._credentials() is not None
            except Exception as exc:
                logger.warning("Stored Google token is unusable: %s", exc)
        return {
            "client_configured": self.client_configured,
            "connected": connected,
            "redirect_uri": self._settings.google_redirect_uri,
        }

    def authorization_url(self) -> str:
        if not self.client_configured:
            raise CalendarNotConnectedError("Upload the Google OAuth client JSON first.")
        flow = Flow.from_client_secrets_file(
            str(self._settings.google_client_secrets_file), scopes=SCOPES, redirect_uri=self._settings.google_redirect_uri
        )
        url, state = flow.authorization_url(access_type="offline", prompt="consent")
        with self._lock:
            # The same Flow must finish the exchange: it holds the PKCE code verifier.
            self._pending_flows[state] = flow
        return url

    def complete_authorization(self, callback_url: str) -> None:
        state = parse_qs(urlparse(callback_url).query).get("state", [None])[0]
        with self._lock:
            flow = self._pending_flows.pop(state, None)
        if flow is None:
            raise ValueError("Unknown or expired authorization request. Click 'Connect Google Calendar' again.")

        insecure_ok = urlparse(self._settings.google_redirect_uri).hostname in ("localhost", "127.0.0.1")
        previous = os.environ.get("OAUTHLIB_INSECURE_TRANSPORT")
        try:
            if insecure_ok:
                # oauthlib rejects http:// callbacks; allowed for localhost development only.
                os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
            flow.fetch_token(authorization_response=callback_url)
        finally:
            if previous is None:
                os.environ.pop("OAUTHLIB_INSECURE_TRANSPORT", None)
            else:
                os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = previous
        self._write_private(self._settings.google_token_file, flow.credentials.to_json())

    def disconnect(self) -> None:
        self._settings.google_token_file.unlink(missing_ok=True)

    def _credentials(self) -> Credentials | None:
        token_file = self._settings.google_token_file
        if not token_file.exists():
            return None
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        if not creds.valid:
            if not (creds.expired and creds.refresh_token):
                return None
            creds.refresh(Request())
            self._write_private(token_file, creds.to_json())
        return creds

    def _service(self):
        creds = self._credentials()
        if creds is None:
            raise CalendarNotConnectedError("Google Calendar is not connected. Connect it on the Settings page.")
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def ensure_connected(self) -> None:
        self._service()

    def send_invite(self, details: dict, event_id: str, tz: ZoneInfo) -> dict:
        service = self._service()
        start = interview_start(details, tz)
        event = {
            "id": event_id,
            "summary": f"{details['interview_round']} | {details['candidate_name']}",
            "description": "Recruiter-approved interview invitation",
            "start": {"dateTime": start.isoformat(), "timeZone": tz.key},
            "end": {"dateTime": (start + timedelta(minutes=details["duration_minutes"])).isoformat(), "timeZone": tz.key},
            "attendees": [{"email": e} for e in [details["candidate_email"], *details["panel_emails"]]],
            "conferenceData": {"createRequest": {"requestId": event_id, "conferenceSolutionKey": {"type": "hangoutsMeet"}}},
        }
        try:
            created = service.events().insert(
                calendarId="primary", body=event, conferenceDataVersion=1, sendUpdates="all"
            ).execute()
        except HttpError as error:
            if error.resp.status != 409:
                raise
            # The event already exists from an earlier attempt: reuse it, never send twice.
            created = service.events().get(calendarId="primary", eventId=event_id).execute()

        for _ in range(5):
            if created.get("hangoutLink"):
                break
            if created.get("conferenceData", {}).get("createRequest", {}).get("status", {}).get("statusCode") == "failure":
                break
            time.sleep(2)
            created = service.events().get(calendarId="primary", eventId=event_id).execute()

        return {
            "event_id": created["id"],
            "meet_link": created.get("hangoutLink"),
            "calendar_link": created.get("htmlLink"),
            "notification": "Requested for candidate and panel (verify delivery)",
        }

    @staticmethod
    def _write_private(path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(content, encoding="utf-8")
        os.chmod(temp, 0o600)
        temp.replace(path)
