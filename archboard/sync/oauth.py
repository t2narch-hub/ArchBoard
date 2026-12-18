"""Google OAuth2 Desktop Flow manager supporting Advanced Protection-compatible `drive.file` scope."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from archboard.config import AppSettings, get_app_data_dir


SCOPE_DRIVE_FILE = ["https://www.googleapis.com/auth/drive.file"]
SCOPE_DRIVE_FULL = ["https://www.googleapis.com/auth/drive"]


class OAuthConfigurationError(RuntimeError):
    """Raised when client_secret.json is missing or invalid."""


class GoogleOAuthManager:
    """Handles OAuth2 login, token refresh, client_secret import, and sign-out."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self._creds: Credentials | None = None

    def active_scopes(self) -> list[str]:
        if self.settings.drive_scope_mode == "drive_full":
            return list(SCOPE_DRIVE_FULL)
        return list(SCOPE_DRIVE_FILE)

    def client_secret_path(self) -> Path | None:
        return self.settings.resolve_client_secret_path()

    def has_client_secret(self) -> bool:
        return self.client_secret_path() is not None

    def import_client_secret(self, src_path: Path) -> Path:
        """Validate and copy a Google Cloud Desktop OAuth `client_secret.json` into app data."""
        src = Path(src_path)
        raw = json.loads(src.read_text(encoding="utf-8"))
        section = raw.get("installed") or raw.get("web")
        if not isinstance(section, dict) or not section.get("client_id"):
            raise OAuthConfigurationError(
                "Invalid client_secret.json: missing 'installed.client_id' from Google Cloud Console."
            )
        dest = get_app_data_dir() / "client_secret.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        self.settings.client_secret_path = str(dest)
        self.settings.save()
        return dest

    def load_saved_credentials(self) -> Credentials | None:
        token_file = self.settings.token_path
        if not token_file.is_file():
            return None
        try:
            creds = Credentials.from_authorized_user_file(str(token_file), self.active_scopes())
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                self._save_credentials(creds)
            if creds and creds.valid:
                self._creds = creds
                return creds
        except Exception:
            return None
        return None

    def get_credentials(self) -> Credentials | None:
        if self._creds and self._creds.valid:
            return self._creds
        if self._creds and self._creds.expired and self._creds.refresh_token:
            try:
                self._creds.refresh(Request())
                self._save_credentials(self._creds)
                return self._creds
            except Exception:
                pass
        return self.load_saved_credentials()

    def is_signed_in(self) -> bool:
        return self.get_credentials() is not None

    def sign_in_interactive(self) -> Credentials:
        """Run Google OAuth2 local loopback browser sign-in flow."""
        secret_path = self.client_secret_path()
        if secret_path is None:
            raise OAuthConfigurationError(
                "client_secret.json not found. Please import it in Settings → Google Drive OAuth2."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), self.active_scopes())
        creds = flow.run_local_server(
            port=0,
            open_browser=True,
            success_message="ArchBoard connected to Google Drive! You can close this tab now.",
        )
        self._creds = creds
        self._save_credentials(creds)
        return creds

    def sign_out(self) -> None:
        self._creds = None
        token_file = self.settings.token_path
        if token_file.is_file():
            try:
                token_file.unlink()
            except Exception:
                pass

    def _save_credentials(self, creds: Credentials) -> None:
        token_file = self.settings.token_path
        token_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = token_file.with_suffix(".json.tmp")
        tmp.write_text(creds.to_json(), encoding="utf-8")
        tmp.replace(token_file)
