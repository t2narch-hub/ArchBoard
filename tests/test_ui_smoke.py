"""Offscreen PySide6 UI smoke tests for MainWindow, BoardTab, HomeTab, and all Dialogs."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from archboard.config import AppSettings
from archboard.core.models import BoardDocument
from archboard.core.package_io import create_board_package
from archboard.sync.oauth import GoogleOAuthManager
from archboard.ui.dialogs import ConflictResolutionDialog, ExportDialog, SettingsDialog
from archboard.ui.main_window import MainWindow
from archboard.ui.pdf_picker import PdfPagePickerDialog


def test_main_window_and_dialogs_smoke(qapp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "appdata"))
    settings = AppSettings.load()
    win = MainWindow(settings)
    win.show()

    # Open a local board tab
    board_dir, doc = create_board_package(tmp_path / "boards", "Smoke Board")
    win.open_local_board(board_dir)
    assert win.tabs.count() == 2

    # Switch language and theme live across all tabs
    settings.language = "en"
    settings.theme = "dark"
    win._apply_theme()
    win._retranslate_all()

    # Dialog smoke checks
    exp_dlg = ExportDialog(doc, has_selection=True, parent=win)
    assert exp_dlg.selected_format() == "pdf"
    assert exp_dlg.selected_scope() == "all"

    conf_dlg = ConflictResolutionDialog(doc, doc.deep_copy(), parent=win)
    assert conf_dlg.choice == "cancel"

    set_dlg = SettingsDialog(settings, GoogleOAuthManager(settings), parent=win)
    assert set_dlg.lang_combo.count() == 2

    # PDF Page Picker smoke test
    pdf_path = tmp_path / "plan.pdf"
    pdf_doc = fitz.open()
    pdf_doc.new_page(width=1190, height=842)  # A3 landscape
    pdf_doc.save(str(pdf_path))
    pdf_doc.close()

    picker = PdfPagePickerDialog(pdf_path, parent=win)
    assert picker.selected_page_indices() == [0]

    win.close()
    win.deleteLater()
    qapp.processEvents()
