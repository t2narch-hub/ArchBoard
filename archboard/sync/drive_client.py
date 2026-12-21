"""Google Drive API v3 client for browsing folders/boards and syncing board packages."""

from __future__ import annotations

import io
import json
import mimetypes
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaInMemoryUpload, MediaIoBaseDownload

from archboard.core.asset_store import AssetStore
from archboard.core.models import BoardDocument, utc_now_iso
from archboard.core.package_io import (
    BOARD_FOLDER_SUFFIX,
    BOARD_JSON_NAME,
    THUMBNAIL_NAME,
    sanitize_filename,
)


FOLDER_MIME = "application/vnd.google-apps.folder"
LOCK_FILE_NAME = "lock.json"
LOCK_TTL_MINUTES = 15


@dataclass
class DriveEntry:
    file_id: str
    name: str
    mime_type: str
    modified_time: str = ""
    parents: list[str] | None = None
    is_board: bool = False

    @property
    def is_folder(self) -> bool:
        return self.mime_type == FOLDER_MIME

    @property
    def display_name(self) -> str:
        if self.name.endswith(BOARD_FOLDER_SUFFIX):
            return self.name[: -len(BOARD_FOLDER_SUFFIX)]
        return self.name


class DriveClient:
    """Thread-safe factory wrapper around Google Drive REST API v3."""

    def __init__(self, credentials: Any) -> None:
        self._credentials = credentials
        self._cred_lock = threading.RLock()
        self._user_email: str = ""
        self._display_name: str = ""

    def _service(self):
        # Serialize credential refresh & service build across threads because httplib2/Credentials are not thread-safe
        with self._cred_lock:
            if getattr(self._credentials, "expired", False) and getattr(self._credentials, "refresh_token", None):
                try:
                    from google.auth.transport.requests import Request

                    self._credentials.refresh(Request())
                except Exception:
                    pass
            return build("drive", "v3", credentials=self._credentials, cache_discovery=False)

    def get_user_info(self) -> dict[str, str]:
        if self._user_email:
            return {"email": self._user_email, "display_name": self._display_name}
        svc = self._service()
        about = svc.about().get(fields="user(emailAddress,displayName)").execute()
        user = about.get("user", {})
        self._user_email = user.get("emailAddress", "")
        self._display_name = user.get("displayName", self._user_email)
        return {"email": self._user_email, "display_name": self._display_name}

    def ensure_default_root_folder(self, folder_name: str = "ArchBoard") -> DriveEntry:
        svc = self._service()
        escaped = folder_name.replace("'", "\\'")
        q = (
            f"name = '{escaped}' and mimeType = '{FOLDER_MIME}' "
            f"and 'root' in parents and trashed = false"
        )
        res = svc.files().list(
            q=q,
            spaces="drive",
            fields="files(id, name, mimeType, modifiedTime, parents)",
            pageSize=5,
        ).execute()
        files = res.get("files", [])
        if files:
            f = files[0]
            return DriveEntry(
                file_id=f["id"],
                name=f["name"],
                mime_type=f["mimeType"],
                modified_time=f.get("modifiedTime", ""),
                parents=f.get("parents"),
                is_board=False,
            )
        return self.create_folder(folder_name, parent_id="root")

    def create_folder(self, name: str, parent_id: str = "root") -> DriveEntry:
        svc = self._service()
        meta: dict[str, Any] = {"name": name, "mimeType": FOLDER_MIME}
        if parent_id:
            meta["parents"] = [parent_id]
        created = svc.files().create(
            body=meta,
            fields="id, name, mimeType, modifiedTime, parents",
            supportsAllDrives=True,
        ).execute()
        return DriveEntry(
            file_id=created["id"],
            name=created["name"],
            mime_type=created["mimeType"],
            modified_time=created.get("modifiedTime", ""),
            parents=created.get("parents"),
            is_board=created["name"].endswith(BOARD_FOLDER_SUFFIX),
        )

    def create_board_folder(self, board_name: str, parent_id: str = "root") -> DriveEntry:
        safe = sanitize_filename(board_name)
        folder_name = safe if safe.endswith(BOARD_FOLDER_SUFFIX) else f"{safe}{BOARD_FOLDER_SUFFIX}"
        board_folder = self.create_folder(folder_name, parent_id=parent_id)
        board_folder.is_board = True
        self.ensure_child_folder(board_folder.file_id, "assets")
        return board_folder

    def rename_board_folder(self, board_folder_id: str, new_board_name: str) -> None:
        safe = sanitize_filename(new_board_name)
        folder_name = safe if safe.endswith(BOARD_FOLDER_SUFFIX) else f"{safe}{BOARD_FOLDER_SUFFIX}"
        self._service().files().update(
            fileId=board_folder_id,
            body={"name": folder_name},
            supportsAllDrives=True,
        ).execute()

    def trash_file(self, file_id: str) -> None:
        """Move a Drive file or board folder safely to Google Drive Trash."""
        self._service().files().update(
            fileId=file_id,
            body={"trashed": True},
            supportsAllDrives=True,
        ).execute()

    def ensure_child_folder(self, parent_id: str, child_name: str) -> str:
        svc = self._service()
        escaped = child_name.replace("'", "\\'")
        q = (
            f"name = '{escaped}' and mimeType = '{FOLDER_MIME}' "
            f"and '{parent_id}' in parents and trashed = false"
        )
        res = svc.files().list(
            q=q,
            fields="files(id)",
            pageSize=5,
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        ).execute()
        files = res.get("files", [])
        if files:
            return files[0]["id"]
        return self.create_folder(child_name, parent_id=parent_id).file_id

    def list_folder(
        self,
        folder_id: str = "root",
        shared_with_me: bool = False,
        search_text: str = "",
    ) -> list[DriveEntry]:
        """List folders and `.archboard` board folders in My Drive, a project folder, or Shared with Me."""
        svc = self._service()
        clauses = [f"mimeType = '{FOLDER_MIME}'", "trashed = false"]
        if search_text.strip():
            esc = search_text.strip().replace("'", "\\'")
            clauses.append(f"name contains '{esc}'")
        elif shared_with_me:
            clauses.append("sharedWithMe = true")
        else:
            clauses.append(f"'{folder_id}' in parents")

        res = svc.files().list(
            q=" and ".join(clauses),
            orderBy="modifiedTime desc",
            fields="files(id, name, mimeType, modifiedTime, parents)",
            pageSize=100,
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        ).execute()

        entries: list[DriveEntry] = []
        for f in res.get("files", []):
            name = f["name"]
            entries.append(
                DriveEntry(
                    file_id=f["id"],
                    name=name,
                    mime_type=f["mimeType"],
                    modified_time=f.get("modifiedTime", ""),
                    parents=f.get("parents"),
                    is_board=name.endswith(BOARD_FOLDER_SUFFIX),
                )
            )
        # Put boards first or sort folders nicely
        entries.sort(key=lambda e: (not e.is_board, e.name.lower()))
        return entries

    def _find_child_file(self, parent_id: str, filename: str) -> dict[str, Any] | None:
        svc = self._service()
        esc = filename.replace("'", "\\'")
        q = f"name = '{esc}' and '{parent_id}' in parents and trashed = false"
        res = svc.files().list(
            q=q,
            fields="files(id, name, modifiedTime, size)",
            pageSize=5,
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        ).execute()
        files = res.get("files", [])
        return files[0] if files else None

    def _download_bytes(self, file_id: str) -> bytes:
        svc = self._service()
        req = svc.files().get_media(fileId=file_id, supportsAllDrives=True)
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return buf.getvalue()

    def _download_to_file(self, file_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        svc = self._service()
        req = svc.files().get_media(fileId=file_id, supportsAllDrives=True)
        with tmp.open("wb") as fh:
            downloader = MediaIoBaseDownload(fh, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        tmp.replace(dest)
        return dest

    def get_remote_board_json(
        self, board_folder_id: str
    ) -> tuple[BoardDocument | None, str | None, str | None]:
        """Fetch `board.json` from Drive. Returns (BoardDocument, file_id, modifiedTime)."""
        info = self._find_child_file(board_folder_id, BOARD_JSON_NAME)
        if not info:
            return None, None, None
        raw = self._download_bytes(info["id"])
        doc = BoardDocument.from_dict(json.loads(raw.decode("utf-8")))
        return doc, info["id"], info.get("modifiedTime", "")

    def get_remote_board_modified_time(self, board_folder_id: str) -> tuple[str | None, str | None]:
        info = self._find_child_file(board_folder_id, BOARD_JSON_NAME)
        if not info:
            return None, None
        return info["id"], info.get("modifiedTime", "")

    def upload_board_json(
        self,
        board_folder_id: str,
        doc: BoardDocument,
        existing_file_id: str | None = None,
    ) -> tuple[str, str]:
        """Upload or update `board.json`. Returns (file_id, new_modified_time)."""
        svc = self._service()
        payload = json.dumps(doc.to_dict(), indent=2, ensure_ascii=False).encode("utf-8")
        media = MediaInMemoryUpload(payload, mimetype="application/json", resumable=False)

        if not existing_file_id:
            existing = self._find_child_file(board_folder_id, BOARD_JSON_NAME)
            if existing:
                existing_file_id = existing["id"]

        if existing_file_id:
            updated = svc.files().update(
                fileId=existing_file_id,
                media_body=media,
                fields="id, modifiedTime",
                supportsAllDrives=True,
            ).execute()
            return updated["id"], updated.get("modifiedTime", "")
        else:
            created = svc.files().create(
                body={"name": BOARD_JSON_NAME, "parents": [board_folder_id]},
                media_body=media,
                fields="id, modifiedTime",
                supportsAllDrives=True,
            ).execute()
            return created["id"], created.get("modifiedTime", "")

    def upload_thumbnail(self, board_folder_id: str, thumb_path: Path) -> None:
        if not thumb_path.is_file():
            return
        svc = self._service()
        media = MediaFileUpload(str(thumb_path), mimetype="image/png", resumable=False)
        existing = self._find_child_file(board_folder_id, THUMBNAIL_NAME)
        if existing:
            svc.files().update(
                fileId=existing["id"],
                media_body=media,
                supportsAllDrives=True,
            ).execute()
        else:
            svc.files().create(
                body={"name": THUMBNAIL_NAME, "parents": [board_folder_id]},
                media_body=media,
                supportsAllDrives=True,
            ).execute()

    def _list_remote_assets(self, board_folder_id: str) -> tuple[str, dict[str, dict[str, Any]]]:
        assets_folder_id = self.ensure_child_folder(board_folder_id, "assets")
        svc = self._service()
        res = svc.files().list(
            q=f"'{assets_folder_id}' in parents and trashed = false",
            fields="files(id, name, size)",
            pageSize=500,
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        ).execute()
        by_stem: dict[str, dict[str, Any]] = {}
        for f in res.get("files", []):
            stem = Path(f["name"]).stem
            by_stem[stem] = f
        return assets_folder_id, by_stem

    def sync_assets_up(
        self,
        board_folder_id: str,
        asset_store: AssetStore,
        referenced_hashes: set[str] | None = None,
    ) -> list[str]:
        """Upload only content-addressed assets that do not yet exist in remote `assets/`."""
        assets_folder_id, remote_map = self._list_remote_assets(board_folder_id)
        local_map = asset_store.list_assets()
        uploaded: list[str] = []
        svc = self._service()

        for digest, local_path in local_map.items():
            if referenced_hashes is not None and digest not in referenced_hashes:
                continue
            if digest in remote_map:
                continue
            mime, _ = mimetypes.guess_type(local_path.name)
            media = MediaFileUpload(
                str(local_path),
                mimetype=mime or "application/octet-stream",
                resumable=True,
            )
            svc.files().create(
                body={"name": local_path.name, "parents": [assets_folder_id]},
                media_body=media,
                fields="id",
                supportsAllDrives=True,
            ).execute()
            uploaded.append(digest)
        return uploaded

    def sync_assets_down(
        self,
        board_folder_id: str,
        asset_store: AssetStore,
        needed_hashes: set[str] | None = None,
    ) -> list[str]:
        """Download any remote assets missing from local `AssetStore`."""
        _, remote_map = self._list_remote_assets(board_folder_id)
        downloaded: list[str] = []
        for digest, f_info in remote_map.items():
            if needed_hashes is not None and digest not in needed_hashes:
                continue
            if asset_store.resolve(digest) is not None:
                continue
            dest = asset_store.assets_dir / f_info["name"]
            self._download_to_file(f_info["id"], dest)
            downloaded.append(digest)
        return downloaded

    def download_board_package(
        self, board_folder_id: str, local_cache_dir: Path
    ) -> tuple[BoardDocument, str | None, str | None]:
        """Sync down `board.json`, `thumbnail.png`, and referenced `assets/` into `local_cache_dir`."""
        local_cache_dir.mkdir(parents=True, exist_ok=True)
        store = AssetStore(local_cache_dir)
        doc, file_id, mod_time = self.get_remote_board_json(board_folder_id)
        if doc is None:
            doc = BoardDocument(name="New Drive Board")
        needed = doc.referenced_asset_hashes()
        if needed:
            self.sync_assets_down(board_folder_id, store, needed_hashes=needed)
        thumb_info = self._find_child_file(board_folder_id, THUMBNAIL_NAME)
        if thumb_info:
            try:
                self._download_to_file(thumb_info["id"], local_cache_dir / THUMBNAIL_NAME)
            except Exception:
                pass
        return doc, file_id, mod_time

    # ------------------------------------------------------------------
    # Soft-Lock Helpers (`lock.json`)
    # ------------------------------------------------------------------

    def read_lock(self, board_folder_id: str) -> dict[str, Any] | None:
        info = self._find_child_file(board_folder_id, LOCK_FILE_NAME)
        if not info:
            return None
        try:
            data = json.loads(self._download_bytes(info["id"]).decode("utf-8"))
            exp = data.get("expires_at", "")
            if exp:
                exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                if exp_dt < datetime.now(timezone.utc):
                    return None
            return data
        except Exception:
            return None

    def write_lock(self, board_folder_id: str, user_email: str, machine_name: str) -> None:
        now = datetime.now(timezone.utc)
        payload = {
            "user_email": user_email,
            "machine_name": machine_name,
            "updated_at": now.isoformat(timespec="seconds"),
            "expires_at": (now + timedelta(minutes=LOCK_TTL_MINUTES)).isoformat(timespec="seconds"),
        }
        raw = json.dumps(payload, indent=2).encode("utf-8")
        svc = self._service()
        media = MediaInMemoryUpload(raw, mimetype="application/json", resumable=False)
        existing = self._find_child_file(board_folder_id, LOCK_FILE_NAME)
        if existing:
            svc.files().update(fileId=existing["id"], media_body=media, supportsAllDrives=True).execute()
        else:
            svc.files().create(
                body={"name": LOCK_FILE_NAME, "parents": [board_folder_id]},
                media_body=media,
                supportsAllDrives=True,
            ).execute()

    def release_lock(self, board_folder_id: str, user_email: str, machine_name: str) -> None:
        info = self._find_child_file(board_folder_id, LOCK_FILE_NAME)
        if not info:
            return
        try:
            data = json.loads(self._download_bytes(info["id"]).decode("utf-8"))
            if data.get("user_email") == user_email and data.get("machine_name") == machine_name:
                self._service().files().delete(fileId=info["id"], supportsAllDrives=True).execute()
        except Exception:
            pass
