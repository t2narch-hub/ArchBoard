"""Offline-first background Sync Manager with 5s debounce, soft-lock, and conflict resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal

from archboard.config import get_machine_name
from archboard.core.asset_store import AssetStore
from archboard.core.models import BoardDocument
from archboard.core.package_io import (
    THUMBNAIL_NAME,
    load_base_snapshot,
    load_sync_meta,
    save_base_snapshot,
    save_board_package,
    save_conflict_copy,
    save_sync_meta,
)
from archboard.sync.drive_client import DriveClient
from archboard.sync.merge import three_way_merge


class _SyncWorkerSignals(QObject):
    synced = Signal(str, str)  # board_file_id, new_modified_time
    conflict = Signal(object, object, object, str, str)  # local_doc, remote_doc, base_doc, remote_file_id, remote_mod_time
    lock_detected = Signal(dict)
    error = Signal(str)


class _SyncPushTask(QRunnable):
    def __init__(
        self,
        client: DriveClient,
        board_folder_id: str,
        board_dir: Path,
        local_doc: BoardDocument,
        last_known_mod_time: str,
        remote_file_id: str,
        force_overwrite: bool,
        signals: _SyncWorkerSignals,
    ) -> None:
        super().__init__()
        self.client = client
        self.board_folder_id = board_folder_id
        self.board_dir = board_dir
        self.local_doc = local_doc
        self.last_known_mod_time = last_known_mod_time
        self.remote_file_id = remote_file_id
        self.force_overwrite = force_overwrite
        self.signals = signals

    def run(self) -> None:
        try:
            store = AssetStore(self.board_dir)
            # 1. Check remote modifiedTime to detect concurrent edits from other machines
            cur_file_id, cur_mod_time = self.client.get_remote_board_modified_time(self.board_folder_id)
            if (
                not self.force_overwrite
                and cur_mod_time
                and self.last_known_mod_time
                and cur_mod_time != self.last_known_mod_time
            ):
                remote_doc, r_fid, r_mod = self.client.get_remote_board_json(self.board_folder_id)
                if remote_doc is not None:
                    base_doc = load_base_snapshot(self.board_dir)
                    try:
                        self.signals.conflict.emit(
                            self.local_doc, remote_doc, base_doc, r_fid or "", r_mod or ""
                        )
                    except RuntimeError:
                        pass
                    return

            # 2. Upload any new SHA-256 assets first so remote references never dangle
            self.client.sync_assets_up(
                self.board_folder_id,
                store,
                referenced_hashes=self.local_doc.referenced_asset_hashes(),
            )

            # 3. Upload lightweight board.json & thumbnail
            fid, new_mod = self.client.upload_board_json(
                self.board_folder_id,
                self.local_doc,
                existing_file_id=cur_file_id or self.remote_file_id or None,
            )
            thumb = self.board_dir / THUMBNAIL_NAME
            if thumb.is_file():
                try:
                    self.client.upload_thumbnail(self.board_folder_id, thumb)
                except Exception:
                    pass

            # Refresh soft-lock heartbeat
            try:
                user = self.client.get_user_info()
                self.client.write_lock(self.board_folder_id, user.get("email", ""), get_machine_name())
            except Exception:
                pass

            save_base_snapshot(self.board_dir, self.local_doc)
            save_sync_meta(
                self.board_dir,
                {
                    "drive_folder_id": self.board_folder_id,
                    "board_file_id": fid,
                    "last_modified_time": new_mod,
                },
            )
            try:
                self.signals.synced.emit(fid, new_mod)
            except RuntimeError:
                pass
        except Exception as exc:
            try:
                self.signals.error.emit(str(exc))
            except RuntimeError:
                pass


class BoardSyncController(QObject):
    """Per-board offline-first sync orchestrator (local save + debounced Drive push + merge)."""

    status_changed = Signal(str, str)  # status_code, detail_text
    conflict_detected = Signal(object, object, object, str, str)  # local, remote, base, fid, mod
    document_replaced = Signal(object)  # BoardDocument (after smart merge or remote pull)
    lock_warning = Signal(dict)

    def __init__(
        self,
        board_dir: Path,
        doc_provider: Callable[[], BoardDocument],
        drive_client: DriveClient | None = None,
        drive_folder_id: str = "",
        debounce_seconds: int = 5,
        auto_sync: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.board_dir = Path(board_dir)
        self._doc_provider = doc_provider
        self.drive_client = drive_client
        self.drive_folder_id = drive_folder_id
        self.auto_sync = auto_sync
        self._is_syncing = False
        self._dirty_pending = False
        self._closed = False

        meta = load_sync_meta(self.board_dir)
        self.remote_file_id: str = meta.get("board_file_id", "")
        self.last_modified_time: str = meta.get("last_modified_time", "")
        if not self.drive_folder_id and meta.get("drive_folder_id"):
            self.drive_folder_id = meta["drive_folder_id"]

        # Single GUI-thread-owned signal relay (never destroyed on worker threads!)
        self._signals = _SyncWorkerSignals(self)
        self._signals.synced.connect(self._on_synced, Qt.ConnectionType.QueuedConnection)
        self._signals.conflict.connect(self._on_conflict, Qt.ConnectionType.QueuedConnection)
        self._signals.error.connect(self._on_error, Qt.ConnectionType.QueuedConnection)
        self._signals.lock_detected.connect(self._on_lock_detected, Qt.ConnectionType.QueuedConnection)

        self._pool = QThreadPool.globalInstance()
        self._local_dirty = False
        self._local_save_timer = QTimer(self)
        self._local_save_timer.setSingleShot(True)
        self._local_save_timer.setInterval(400)
        self._local_save_timer.timeout.connect(self.flush_local_save)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(max(1, debounce_seconds) * 1000)
        self._debounce.timeout.connect(self.sync_now)

    def shutdown(self) -> None:
        """Stop timers and ignore any late worker completions during tab close."""
        self._closed = True
        self._debounce.stop()
        self._local_save_timer.stop()

    def _on_lock_detected(self, lock: dict) -> None:
        if not self._closed:
            self.lock_warning.emit(lock)

    @property
    def is_drive_backed(self) -> bool:
        return bool(self.drive_client and self.drive_folder_id)

    def bind_drive(
        self,
        drive_client: DriveClient,
        drive_folder_id: str,
        remote_file_id: str = "",
        last_modified_time: str = "",
    ) -> None:
        self.drive_client = drive_client
        self.drive_folder_id = drive_folder_id
        self.remote_file_id = remote_file_id
        self.last_modified_time = last_modified_time
        save_sync_meta(
            self.board_dir,
            {
                "drive_folder_id": drive_folder_id,
                "board_file_id": remote_file_id,
                "last_modified_time": last_modified_time,
            },
        )

    def check_soft_lock_async(self) -> None:
        if self._closed or not self.is_drive_backed or self.drive_client is None:
            return
        client = self.drive_client
        fid = self.drive_folder_id
        sig = self._signals

        class _LockTask(QRunnable):
            def run(self_inner) -> None:
                try:
                    me = client.get_user_info().get("email", "")
                    my_machine = get_machine_name()
                    lock = client.read_lock(fid)
                    if lock and (lock.get("user_email") != me or lock.get("machine_name") != my_machine):
                        try:
                            sig.lock_detected.emit(lock)
                        except RuntimeError:
                            pass
                    else:
                        client.write_lock(fid, me, my_machine)
                except Exception:
                    pass

        self._pool.start(_LockTask())

    def release_soft_lock(self) -> None:
        if not self.is_drive_backed or self.drive_client is None:
            return
        try:
            me = self.drive_client.get_user_info().get("email", "")
            self.drive_client.release_lock(self.drive_folder_id, me, get_machine_name())
        except Exception:
            pass

    def flush_local_save(self, force: bool = False) -> None:
        """Immediately persist local board.json if dirty or forced."""
        self._local_save_timer.stop()
        if not force and not self._local_dirty:
            return
        self._local_dirty = False
        try:
            doc = self._doc_provider()
            save_board_package(self.board_dir, doc)
            if not self.is_drive_backed and not self._closed:
                self.status_changed.emit("saved_local", "")
        except Exception:
            pass

    def mark_dirty(self) -> None:
        """Schedule debounced local save (400ms, zero UI stutter) and background Drive sync."""
        if self._closed:
            return
        self._local_dirty = True
        self._local_save_timer.start()
        if not self.is_drive_backed:
            return
        self._dirty_pending = True
        self.status_changed.emit("pending", "")
        if self.auto_sync:
            self._debounce.start()

    def sync_now(self, force_overwrite: bool = False) -> None:
        """Persist local copy and trigger background sync to Google Drive."""
        if self._closed:
            return
        self._debounce.stop()
        self._local_save_timer.stop()
        self._local_dirty = False
        doc = self._doc_provider().deep_copy()
        save_board_package(self.board_dir, doc)

        if not self.is_drive_backed or self.drive_client is None:
            self.status_changed.emit("saved_local", "")
            return
        if self._is_syncing:
            self._dirty_pending = True
            return

        self._is_syncing = True
        self._dirty_pending = False
        self.status_changed.emit("syncing", "")

        task = _SyncPushTask(
            client=self.drive_client,
            board_folder_id=self.drive_folder_id,
            board_dir=self.board_dir,
            local_doc=doc,
            last_known_mod_time=self.last_modified_time,
            remote_file_id=self.remote_file_id,
            force_overwrite=force_overwrite,
            signals=self._signals,
        )
        self._pool.start(task)

    def _on_synced(self, fid: str, new_mod: str) -> None:
        self._is_syncing = False
        if self._closed:
            return
        self.remote_file_id = fid
        self.last_modified_time = new_mod
        self.status_changed.emit("synced", "")
        if self._dirty_pending and self.auto_sync:
            self._debounce.start()

    def _on_conflict(
        self,
        local_doc: BoardDocument,
        remote_doc: BoardDocument,
        base_doc: BoardDocument | None,
        remote_fid: str,
        remote_mod: str,
    ) -> None:
        self._is_syncing = False
        if self._closed:
            return
        self.remote_file_id = remote_fid
        self.status_changed.emit("conflict", "")
        self.conflict_detected.emit(local_doc, remote_doc, base_doc, remote_fid, remote_mod)

    def _on_error(self, message: str) -> None:
        self._is_syncing = False
        if self._closed:
            return
        self.status_changed.emit("offline", message)

    # ------------------------------------------------------------------
    # Conflict Resolution Actions
    # ------------------------------------------------------------------

    def resolve_smart_merge(
        self,
        local_doc: BoardDocument,
        remote_doc: BoardDocument,
        base_doc: BoardDocument | None,
        remote_mod_time: str,
    ) -> BoardDocument:
        """Perform 3-way object merge, download any newly referenced remote assets, and push."""
        save_conflict_copy(self.board_dir, local_doc, label="pre_merge_local")
        save_conflict_copy(self.board_dir, remote_doc, label="pre_merge_remote")
        result = three_way_merge(base_doc, local_doc, remote_doc)
        merged = result.merged_doc
        if self.drive_client and self.drive_folder_id:
            store = AssetStore(self.board_dir)
            try:
                self.drive_client.sync_assets_down(
                    self.drive_folder_id, store, needed_hashes=merged.referenced_asset_hashes()
                )
            except Exception:
                pass
        save_board_package(self.board_dir, merged)
        self.last_modified_time = remote_mod_time
        self.document_replaced.emit(merged)
        self.sync_now(force_overwrite=True)
        return merged

    def resolve_keep_local(self, remote_doc: BoardDocument, remote_mod_time: str) -> None:
        save_conflict_copy(self.board_dir, remote_doc, label="remote_backup")
        self.last_modified_time = remote_mod_time
        self.sync_now(force_overwrite=True)

    def resolve_keep_remote(
        self, local_doc: BoardDocument, remote_doc: BoardDocument, remote_mod_time: str
    ) -> BoardDocument:
        save_conflict_copy(self.board_dir, local_doc, label="local_backup")
        if self.drive_client and self.drive_folder_id:
            store = AssetStore(self.board_dir)
            try:
                self.drive_client.sync_assets_down(
                    self.drive_folder_id, store, needed_hashes=remote_doc.referenced_asset_hashes()
                )
            except Exception:
                pass
        save_board_package(self.board_dir, remote_doc)
        save_base_snapshot(self.board_dir, remote_doc)
        self.last_modified_time = remote_mod_time
        save_sync_meta(
            self.board_dir,
            {
                "drive_folder_id": self.drive_folder_id,
                "board_file_id": self.remote_file_id,
                "last_modified_time": remote_mod_time,
            },
        )
        self.document_replaced.emit(remote_doc)
        self.status_changed.emit("synced", "")
        return remote_doc
