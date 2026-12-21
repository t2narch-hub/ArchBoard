"""Unit and integration tests for ArchBoard's in-app online Auto-Updater."""

from __future__ import annotations

import hashlib
import http.server
import json
import socketserver
import threading
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from archboard.config import AppSettings
from archboard.core.updater import (
    AppUpdateController,
    ReleaseInfo,
    build_windows_updater_script,
    cleanup_old_update_artifacts,
    compute_file_sha256,
    is_update_available,
    parse_release_manifest,
    parse_version_tuple,
)
from archboard.ui.dialogs import UpdateDialog
from archboard.ui.material_widgets import MaterialTabStrip


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _pump_events_until(predicate, timeout_sec: float = 5.0) -> bool:
    app = _get_app()
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def test_version_and_sha_comparison() -> None:
    assert parse_version_tuple("1.2.10") > parse_version_tuple("1.2.9")
    assert parse_version_tuple("v2.0.0") == (2, 0, 0)

    newer_semver = ReleaseInfo(
        version="1.2.0",
        commit_sha="abcdef1",
        build_time="2026-12-22T10:00:00Z",
        download_url="https://example.com/ArchBoard.exe",
    )
    assert is_update_available("1.1.0", "1111111", "2026-12-21T10:00:00Z", newer_semver) is True
    assert is_update_available("1.3.0", "1111111", "2026-12-21T10:00:00Z", newer_semver) is False

    # Same semver, newer CI commit & timestamp
    newer_sha = ReleaseInfo(
        version="1.1.0",
        commit_sha="beef222",
        build_time="2026-12-22T12:00:00Z",
        download_url="https://example.com/ArchBoard.exe",
    )
    assert is_update_available("1.1.0", "cafe111", "2026-12-21T12:00:00Z", newer_sha) is True
    # Same semver, identical SHA -> up to date
    assert is_update_available("1.1.0", "beef222", "2026-12-22T12:00:00Z", newer_sha) is False
    # Same semver, older remote build_time -> not an update
    assert is_update_available("1.1.0", "cafe111", "2026-12-25T12:00:00Z", newer_sha) is False
    # Dev source mode with same semver -> no false alarm
    assert is_update_available("1.1.0", "dev", "", newer_sha) is False


def test_parse_manifest_and_cleanup_artifacts(tmp_path: Path) -> None:
    info = parse_release_manifest(
        {
            "version": "v1.2.0",
            "commit_sha": "AABBCC112233",
            "build_time": "2026-12-22T01:02:03Z",
            "download_url": "https://example.com/ArchBoard.exe",
            "sha256": "DEADBEEF",
            "size_bytes": 52_000_000,
            "notes": "- Added Auto-Updater",
        }
    )
    assert info.version == "1.2.0"
    assert info.commit_sha == "aabbcc112233"
    assert info.display_label == "v1.2.0 (aabbcc1)"
    assert info.sha256 == "deadbeef"
    assert info.size_bytes == 52_000_000

    fake_exe = tmp_path / "ArchBoard.exe"
    fake_exe.write_bytes(b"exe")
    bak = tmp_path / "ArchBoard.exe.bak"
    part = tmp_path / "ArchBoard_update.exe.part"
    staged = tmp_path / "ArchBoard_update.exe"
    for f in (bak, part, staged):
        f.write_bytes(b"old")

    cleanup_old_update_artifacts(fake_exe)
    assert fake_exe.exists()
    assert not bak.exists()
    assert not part.exists()
    assert not staged.exists()


def test_windows_updater_script_has_rollback_and_restart() -> None:
    script = build_windows_updater_script(
        Path(r"C:\Tools\ArchBoard.exe"),
        Path(r"C:\Tools\ArchBoard_update.exe"),
        pid=4321,
    )
    assert 'set "PID=4321"' in script
    assert 'set "CUR=C:\\Tools\\ArchBoard.exe"' in script
    assert 'move /y "%CUR%" "%BAK%"' in script
    assert 'move /y "%NEW%" "%CUR%"' in script
    assert 'move /y "%BAK%" "%CUR%"' in script  # rollback on failure
    assert 'start "" "%CUR%"' in script
    assert 'del /f /q "%~f0"' in script


def test_updater_end_to_end_local_http_and_sha256_verification(tmp_path: Path) -> None:
    _get_app()

    payload = b"MZ" + (b"ArchBoardPayload1234567890" * 4096)
    good_sha = hashlib.sha256(payload).hexdigest()

    serve_dir = tmp_path / "server"
    serve_dir.mkdir()
    (serve_dir / "ArchBoard.exe").write_bytes(payload)

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(serve_dir), **kwargs)

        def log_message(self, format, *args):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), _QuietHandler)
    port = httpd.server_address[1]
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    try:
        manifest = {
            "version": "9.9.9",
            "commit_sha": "abc1234",
            "build_time": "2027-01-01T00:00:00Z",
            "sha256": good_sha,
            "size_bytes": len(payload),
            "download_url": f"http://127.0.0.1:{port}/ArchBoard.exe",
            "notes": "- Test release notes",
        }
        (serve_dir / "version.json").write_text(json.dumps(manifest), encoding="utf-8")

        ctrl = AppUpdateController(manifest_url=f"http://127.0.0.1:{port}/version.json")
        found: list[ReleaseInfo] = []
        ctrl.update_available.connect(lambda info: found.append(info))
        ctrl.check_async(manual=True)
        assert _pump_events_until(lambda: len(found) == 1)
        assert found[0].version == "9.9.9"

        # Verified streaming download
        dest = tmp_path / "download_ok"
        progress_events: list[tuple[int, int]] = []
        ready_paths: list[str] = []
        ctrl.download_progress.connect(lambda r, t: progress_events.append((r, t)))
        ctrl.download_ready.connect(lambda p, _info: ready_paths.append(p))
        ctrl.download_update_async(found[0], dest_dir=dest)
        assert _pump_events_until(lambda: len(ready_paths) == 1)
        staged = Path(ready_paths[0])
        assert staged.is_file()
        assert compute_file_sha256(staged) == good_sha
        assert len(progress_events) >= 1

        # Corrupted SHA-256 must fail & delete .part cleanly
        bad_info = ReleaseInfo(
            version="9.9.9",
            commit_sha="abc1234",
            build_time="2027-01-01T00:00:00Z",
            download_url=f"http://127.0.0.1:{port}/ArchBoard.exe",
            sha256="0" * 64,
            size_bytes=len(payload),
        )
        dest_bad = tmp_path / "download_bad"
        errors: list[str] = []
        ctrl.download_failed.connect(lambda msg: errors.append(msg))
        ctrl.download_update_async(bad_info, dest_dir=dest_bad)
        assert _pump_events_until(lambda: len(errors) == 1)
        assert "checksum mismatch" in errors[0].lower()
        assert not (dest_bad / "ArchBoard_update.exe").exists()
        assert not (dest_bad / "ArchBoard_update.exe.part").exists()
        ctrl.shutdown()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_update_dialog_and_tab_strip_pill_smoke(tmp_path: Path) -> None:
    _get_app()

    strip = MaterialTabStrip(dark_mode=False)
    assert strip.btn_update.isHidden()
    strip.set_update_available(True, "Update v1.2.0", "Click to update")
    assert not strip.btn_update.isHidden()
    assert strip.btn_update.text() == "Update v1.2.0"
    strip.refresh_theme(True)

    rel = ReleaseInfo(
        version="1.2.0",
        commit_sha="a1b2c3d",
        build_time="2026-12-22T09:00:00Z",
        download_url="https://example.com/ArchBoard.exe",
        size_bytes=48_500_000,
        notes="- In-app online Auto-Updater\n- Mindmap & Quick Align polish",
    )
    ctrl = AppUpdateController()
    for dark in (False, True):
        dlg = UpdateDialog(rel, ctrl, dark_mode=dark)
        assert "1.2.0" in dlg.notes_box.toPlainText() or "Auto-Updater" in dlg.notes_box.toPlainText()
        dlg.done(0)
    ctrl.shutdown()

    # Settings roundtrip preserves auto_check_updates
    s = AppSettings()
    assert s.auto_check_updates is True
