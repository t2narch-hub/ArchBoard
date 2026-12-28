"""Tests for BoardSyncController using an in-memory mock DriveClient."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QCoreApplication

from archboard.core.asset_store import AssetStore
from archboard.core.models import BoardDocument, BoardItem
from archboard.core.package_io import create_board_package, save_base_snapshot
from archboard.sync.sync_manager import BoardSyncController


class FakeDriveClient:
    """In-memory mock matching DriveClient's sync interface."""

    def __init__(self) -> None:
        self.remote_doc: BoardDocument | None = None
        self.remote_mod_time: str = "2026-12-18T08:00:00Z"
        self.remote_file_id: str = "file_board_json_1"
        self.uploaded_assets: dict[str, bytes] = {}
        self.lock_info: dict | None = None

    def get_user_info(self) -> dict[str, str]:
        return {"email": "architect@example.com", "display_name": "Architect"}

    def get_remote_board_modified_time(self, board_folder_id: str):
        return self.remote_file_id, self.remote_mod_time

    def get_remote_board_json(self, board_folder_id: str):
        return self.remote_doc.deep_copy() if self.remote_doc else None, self.remote_file_id, self.remote_mod_time

    def sync_assets_up(self, board_folder_id: str, asset_store: AssetStore, referenced_hashes=None):
        uploaded = []
        for digest, path in asset_store.list_assets().items():
            if referenced_hashes and digest not in referenced_hashes:
                continue
            if digest not in self.uploaded_assets:
                self.uploaded_assets[digest] = path.read_bytes()
                uploaded.append(digest)
        return uploaded

    def sync_assets_down(self, board_folder_id: str, asset_store: AssetStore, needed_hashes=None):
        downloaded = []
        for digest, data in self.uploaded_assets.items():
            if needed_hashes and digest not in needed_hashes:
                continue
            if asset_store.resolve(digest) is None:
                asset_store.ingest_bytes(data, ext=".png")
                downloaded.append(digest)
        return downloaded

    def upload_board_json(self, board_folder_id: str, doc: BoardDocument, existing_file_id=None):
        self.remote_doc = doc.deep_copy()
        self.remote_mod_time = f"2026-12-18T09:00:{doc.revision:02d}Z"
        return self.remote_file_id, self.remote_mod_time

    def upload_thumbnail(self, board_folder_id: str, thumb_path: Path) -> None:
        pass

    def read_lock(self, board_folder_id: str):
        return self.lock_info

    def write_lock(self, board_folder_id: str, email: str, machine: str) -> None:
        self.lock_info = {"user_email": email, "machine_name": machine}

    def release_lock(self, board_folder_id: str, email: str, machine: str) -> None:
        self.lock_info = None


def _drain_events(sync: BoardSyncController, max_spins: int = 200) -> None:
    import time
    for _ in range(max_spins):
        QCoreApplication.processEvents()
        if not sync._is_syncing:
            break
        time.sleep(0.01)


def test_sync_push_and_conflict_smart_merge(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Drive Sync Board")
    fake = FakeDriveClient()
    fake.remote_doc = doc.deep_copy()
    save_base_snapshot(board_dir, doc)

    # Put one asset on local board
    digest, _ = AssetStore(board_dir).ingest_bytes(b"IMG_BYTES", ext=".png")
    doc.upsert_item(BoardItem(id="img_local", kind="image", data={"asset_hash": digest, "filename": "a.png"}))

    statuses: list[str] = []
    conflicts: list[tuple] = []
    replaced: list[BoardDocument] = []

    sync = BoardSyncController(
        board_dir=board_dir,
        doc_provider=lambda: doc,
        drive_client=fake,  # type: ignore[arg-type]
        drive_folder_id="drive_folder_123",
        debounce_seconds=1,
        auto_sync=False,
    )
    sync.last_modified_time = fake.remote_mod_time
    sync.status_changed.connect(lambda code, _d: statuses.append(code))
    sync.conflict_detected.connect(lambda l, r, b, fid, mod: conflicts.append((l, r, b, fid, mod)))
    sync.document_replaced.connect(lambda new_doc: replaced.append(new_doc))

    # 1. Clean push uploads asset and board.json
    sync.sync_now()
    _drain_events(sync)
    assert "synced" in statuses
    assert digest in fake.uploaded_assets
    assert fake.remote_doc.get_item("img_local") is not None

    # 2. Disjoint concurrent remote edit (Web/other PC adds note_remote while local adds note_local)
    #    -> seamlessly auto-merges without interrupting the user with a conflict dialog!
    fake.remote_doc.upsert_item(BoardItem(id="note_remote", kind="sticky", data={"text": "From Office PC"}))
    fake.remote_mod_time = "2026-12-18T11:22:33Z"

    doc.upsert_item(BoardItem(id="note_local", kind="sticky", data={"text": "From Laptop"}))
    sync.sync_now()
    _drain_events(sync)

    assert len(conflicts) == 0
    assert len(replaced) == 1
    assert replaced[0].get_item("note_local") is not None
    assert replaced[0].get_item("note_remote") is not None
    assert fake.remote_doc.get_item("note_local") is not None
    assert fake.remote_doc.get_item("note_remote") is not None

    # 3. True same-item conflict (both sides edit note_local differently) -> emits conflict_detected
    doc = replaced[0].deep_copy()
    remote_item = fake.remote_doc.get_item("note_local")
    assert remote_item is not None
    remote_item.data["text"] = "Edited on Web"
    fake.remote_mod_time = "2026-12-18T12:00:00Z"

    local_item = doc.get_item("note_local")
    assert local_item is not None
    local_item.data["text"] = "Edited on Desktop"
    sync.sync_now()
    _drain_events(sync)

    assert len(conflicts) == 1
    l_doc, r_doc, b_doc, _fid, r_mod = conflicts[0]

    # 4. Resolve with Smart Merge -> both notes preserved + backup created in conflicts/
    merged = sync.resolve_smart_merge(l_doc, r_doc, b_doc, r_mod)
    _drain_events(sync)
    assert merged.get_item("note_local") is not None
    assert merged.get_item("note_remote") is not None
    assert len(list((board_dir / "conflicts").glob("*.json"))) >= 2
    sync.shutdown()


def test_soft_lock_ignores_same_user_devices_and_auto_pull_updates_idle_desktop(qapp, tmp_path: Path):
    import time

    board_dir, doc = create_board_package(tmp_path, "Web Sync Board")
    fake = FakeDriveClient()
    fake.remote_doc = doc.deep_copy()
    save_base_snapshot(board_dir, doc)

    locks_seen: list[dict] = []
    pulled_docs: list[BoardDocument] = []
    sync = BoardSyncController(
        board_dir=board_dir,
        doc_provider=lambda: doc,
        drive_client=fake,  # type: ignore[arg-type]
        drive_folder_id="drive_folder_web",
        debounce_seconds=1,
        auto_sync=True,
    )
    sync.last_modified_time = fake.remote_mod_time
    sync.lock_warning.connect(lambda info: locks_seen.append(info))
    sync.document_replaced.connect(lambda d: pulled_docs.append(d))

    # 1. Same user on ArchBoard Web must NOT show a lock banner
    fake.lock_info = {"user_email": "architect@example.com", "machine_name": "ArchBoard Web"}
    sync.check_soft_lock_async()
    for _ in range(50):
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert len(locks_seen) == 0

    # 2. A DIFFERENT Google account DOES trigger lock_warning
    fake.lock_info = {"user_email": "teammate@example.com", "machine_name": "Teammate-PC"}
    sync.check_soft_lock_async()
    for _ in range(80):
        QCoreApplication.processEvents()
        if locks_seen:
            break
        time.sleep(0.01)
    assert len(locks_seen) == 1
    assert locks_seen[0]["user_email"] == "teammate@example.com"

    # 3. Background auto-pull fetches new Web item silently while Desktop is idle
    fake.remote_doc.upsert_item(BoardItem(id="from_web_1", kind="text", data={"text": "Pasted on Web"}))
    fake.remote_mod_time = "2026-12-18T13:45:00Z"
    sync.poll_remote_async()
    for _ in range(100):
        QCoreApplication.processEvents()
        if pulled_docs:
            break
        time.sleep(0.01)
    assert len(pulled_docs) == 1
    assert pulled_docs[0].get_item("from_web_1") is not None

    # 4. 1-click manual pull_and_sync_now() pulls fresh Web edit immediately with syncing -> synced status
    statuses: list[str] = []
    sync.status_changed.connect(lambda code, _d: statuses.append(code))
    fake.remote_doc.upsert_item(BoardItem(id="from_web_2", kind="text", data={"text": "Manual Pull Web Edit"}))
    fake.remote_mod_time = "2026-12-18T14:00:00Z"
    sync.pull_and_sync_now()
    for _ in range(100):
        QCoreApplication.processEvents()
        if len(pulled_docs) >= 2 and not sync._is_polling:
            break
        time.sleep(0.01)
    assert len(pulled_docs) == 2
    assert pulled_docs[1].get_item("from_web_2") is not None
    assert "syncing" in statuses and statuses[-1] == "synced"

    # 5. Clicking pull_and_sync_now() when already up to date still cycles syncing -> synced cleanly
    statuses.clear()
    sync.pull_and_sync_now()
    for _ in range(100):
        QCoreApplication.processEvents()
        if not sync._is_polling and "synced" in statuses:
            break
        time.sleep(0.01)
    assert statuses[0] == "syncing" and statuses[-1] == "synced"
    sync.shutdown()

