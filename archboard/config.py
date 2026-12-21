"""Application configuration, paths, recent boards, and settings persistence."""

from __future__ import annotations

import json
import os
import platform
import socket
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


def get_app_data_dir() -> Path:
    """Return persistent user data directory (%LOCALAPPDATA%/ArchBoard on Windows)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        root = Path(base) / "ArchBoard"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support" / "ArchBoard"
    else:
        xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        root = Path(xdg) / "ArchBoard"
    root.mkdir(parents=True, exist_ok=True)
    return root


def get_resource_path(relative_path: str) -> Path:
    """Resolve bundled asset paths cleanly for both dev runs and PyInstaller onefile."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative_path


def get_machine_name() -> str:
    try:
        return socket.gethostname() or platform.node() or "Windows-PC"
    except Exception:
        return "Windows-PC"


@dataclass
class RecentBoardEntry:
    name: str
    source: str  # "local" or "drive"
    local_path: str
    drive_folder_id: str = ""
    drive_parent_name: str = ""
    last_opened: str = ""
    thumbnail_path: str = ""


@dataclass
class PinnedDriveFolder:
    folder_id: str
    name: str
    is_shared: bool = False


@dataclass
class AppSettings:
    language: str = "en"  # "en" (default) or "vi"
    theme: str = "light"  # "light" or "dark"
    default_canvas_bg: str = "dot_grid"  # plain, dot_grid, square_grid, warm_paper, dark_blueprint
    auto_sync_enabled: bool = True
    auto_sync_debounce_sec: int = 5
    auto_check_updates: bool = True
    default_drive_root_name: str = "ArchBoard"
    drive_scope_mode: str = "drive_file"  # "drive_file" (Advanced Protection compatible) or "drive_full"
    client_secret_path: str = ""
    last_local_dir: str = ""
    recent_boards: list[dict[str, Any]] = field(default_factory=list)
    pinned_drive_folders: list[dict[str, Any]] = field(default_factory=list)
    window_geometry: list[int] = field(default_factory=list)

    @property
    def cache_dir(self) -> Path:
        p = get_app_data_dir() / "cache"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def local_boards_dir(self) -> Path:
        p = get_app_data_dir() / "boards"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def token_path(self) -> Path:
        return get_app_data_dir() / "google_token.json"

    @property
    def settings_path(self) -> Path:
        return get_app_data_dir() / "settings.json"

    def resolve_client_secret_path(self) -> Path | None:
        """Locate client_secret.json in priority order:
        1. User-configured path in settings
        2. App data directory (client_secret.json)
        3. Executable directory (portable override next to ArchBoard.exe)
        4. Bundled inside PyInstaller resources (assets/client_secret.json)
        """
        candidates: list[Path] = []
        if self.client_secret_path:
            candidates.append(Path(self.client_secret_path))
        candidates.append(get_app_data_dir() / "client_secret.json")
        if getattr(sys, "frozen", False):
            candidates.append(Path(sys.executable).resolve().parent / "client_secret.json")
        candidates.append(get_resource_path("assets/client_secret.json"))
        candidates.append(get_resource_path("client_secret.json"))
        for c in candidates:
            if c.is_file():
                return c
        return None

    def save(self) -> None:
        path = self.settings_path
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    @classmethod
    def load(cls) -> "AppSettings":
        inst = cls()
        path = inst.settings_path
        if not path.is_file():
            return inst
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
            filtered = {k: v for k, v in data.items() if k in valid_keys}
            return cls(**filtered)
        except Exception:
            return inst

    def add_recent_board(self, entry: RecentBoardEntry, max_items: int = 24) -> None:
        key = (entry.source, entry.drive_folder_id or entry.local_path)
        items = [
            r for r in self.recent_boards
            if (r.get("source"), r.get("drive_folder_id") or r.get("local_path")) != key
        ]
        items.insert(0, asdict(entry))
        self.recent_boards = items[:max_items]
        self.save()

    def remove_recent_board(self, source: str, path_or_id: str) -> None:
        norm = str(path_or_id)
        self.recent_boards = [
            r for r in self.recent_boards
            if not (
                (source == "drive" and r.get("drive_folder_id") == norm)
                or (source == "local" and r.get("local_path") == norm)
            )
        ]
        self.save()

    def add_pinned_folder(self, folder: PinnedDriveFolder) -> None:
        items = [p for p in self.pinned_drive_folders if p.get("folder_id") != folder.folder_id]
        items.insert(0, asdict(folder))
        self.pinned_drive_folders = items[:20]
        self.save()

    def remove_pinned_folder(self, folder_id: str) -> None:
        self.pinned_drive_folders = [
            p for p in self.pinned_drive_folders if p.get("folder_id") != folder_id
        ]
        self.save()
