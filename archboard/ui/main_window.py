"""MainWindow — Chrome-style Multi-Tab container (persistent Home tab + parallel Board tabs)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QTabBar,
    QTabWidget,
    QToolButton,
)

from archboard.config import AppSettings, RecentBoardEntry, get_resource_path
from archboard.core.models import BoardDocument, utc_now_iso
from archboard.core.package_io import (
    THUMBNAIL_NAME,
    WBOARD_FILE_SUFFIX,
    create_board_package,
    is_board_folder,
    load_board_package,
    save_base_snapshot,
    save_board_package,
    save_sync_meta,
    unpack_wboard,
)
from archboard.i18n import set_language, tr
from archboard.sync.drive_client import DriveClient
from archboard.sync.oauth import GoogleOAuthManager, OAuthConfigurationError
from archboard.themes import get_stylesheet
from archboard.ui.board_tab import BoardTab
from archboard.ui.dialogs import SettingsDialog
from archboard.ui.home_tab import HomeTab


class MainWindow(QMainWindow):
    """Top-level ArchBoard window with multi-tab browsing and global shortcuts."""

    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        set_language(self.settings.language)

        self.oauth = GoogleOAuthManager(self.settings)
        self.drive_client: DriveClient | None = None
        self._user_email: str = ""

        self.setWindowTitle(tr("app.title"))
        icon_path = get_resource_path("assets/app_icon.png")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1380, 860)

        # Chrome-style Multi-Tab container
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.setCentralWidget(self.tabs)

        # Corner quick-action buttons (+ New Board & Settings)
        self.btn_plus = QToolButton()
        self.btn_plus.setText("＋")
        self.btn_plus.setToolTip(tr("tab.new_board"))
        self.btn_plus.setFixedSize(32, 30)
        self.btn_plus.clicked.connect(self.create_new_local_board)
        self.tabs.setCornerWidget(self.btn_plus, Qt.Corner.TopRightCorner)

        # Persistent Home Tab (index 0, non-closable)
        self.home_tab = HomeTab(self.settings, self.oauth, None, self)
        self.home_tab.new_local_board_requested.connect(self.create_new_local_board)
        self.home_tab.new_drive_board_requested.connect(self.create_new_drive_board)
        self.home_tab.open_local_path_requested.connect(self.open_local_board)
        self.home_tab.open_local_picker_requested.connect(self.pick_and_open_local_board)
        self.home_tab.open_drive_board_requested.connect(self.open_drive_board)
        self.home_tab.connect_drive_requested.connect(self.connect_google_drive)
        self.home_tab.disconnect_drive_requested.connect(self.disconnect_google_drive)
        self.home_tab.open_settings_requested.connect(self.open_settings)

        self.tabs.addTab(self.home_tab, f"🏠 {tr('tab.home')}")
        # Hide close button on Home tab
        self.tabs.tabBar().setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
        self.tabs.tabBar().setTabButton(0, QTabBar.ButtonPosition.LeftSide, None)

        self._setup_shortcuts()
        self._apply_theme()
        self._try_silent_drive_restore()

    def _setup_shortcuts(self) -> None:
        def _bind(seq: str, fn) -> None:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)

        _bind("Ctrl+N", self.create_new_local_board)
        _bind("Ctrl+O", self.pick_and_open_local_board)
        _bind("Ctrl+S", self._active_save_sync)
        _bind("Ctrl+E", self._active_export)
        _bind("Ctrl+Z", self._active_undo)
        _bind("Ctrl+Y", self._active_redo)
        _bind("Ctrl+Shift+Z", self._active_redo)
        _bind("Ctrl+C", self._active_copy)
        _bind("Ctrl+V", self._active_paste)
        _bind("Ctrl+D", self._active_duplicate)
        _bind("Ctrl+W", self._close_active_tab)
        _bind("Ctrl+0", self._active_fit_all)

    def _current_board_tab(self) -> BoardTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, BoardTab) else None

    def _active_save_sync(self) -> None:
        t = self._current_board_tab()
        if t:
            t.save_and_sync_now()

    def _active_export(self) -> None:
        t = self._current_board_tab()
        if t:
            t.open_export_dialog()

    def _active_undo(self) -> None:
        t = self._current_board_tab()
        if t:
            t.scene.undo_stack.undo()

    def _active_redo(self) -> None:
        t = self._current_board_tab()
        if t:
            t.scene.undo_stack.redo()

    def _active_copy(self) -> None:
        t = self._current_board_tab()
        if t:
            t.view.copy_selection_to_clipboard()

    def _active_paste(self) -> None:
        t = self._current_board_tab()
        if t:
            t.view.paste_from_clipboard()

    def _active_duplicate(self) -> None:
        t = self._current_board_tab()
        if t:
            t.scene.duplicate_selected()

    def _active_fit_all(self) -> None:
        t = self._current_board_tab()
        if t:
            t.view.fit_all()

    def _close_active_tab(self) -> None:
        idx = self.tabs.currentIndex()
        if idx > 0:
            self._close_tab(idx)

    # ------------------------------------------------------------------
    # Google Drive Auth Lifecycle
    # ------------------------------------------------------------------

    def _try_silent_drive_restore(self) -> None:
        creds = self.oauth.load_saved_credentials()
        if creds:
            client = DriveClient(creds)
            try:
                info = client.get_user_info()
                self._user_email = info.get("email", "")
            except Exception:
                self._user_email = "Google Drive"
            self.drive_client = client
            self.home_tab.set_drive_client(client, self._user_email)

    def connect_google_drive(self) -> None:
        if not self.oauth.has_client_secret():
            QMessageBox.information(self, tr("settings.drive"), tr("settings.oauth_status_missing"))
            self.open_settings()
            if not self.oauth.has_client_secret():
                return
        try:
            creds = self.oauth.sign_in_interactive()
            client = DriveClient(creds)
            info = client.get_user_info()
            self._user_email = info.get("email", "Google Drive")
            self.drive_client = client
            self.home_tab.set_drive_client(client, self._user_email)
            for i in range(1, self.tabs.count()):
                w = self.tabs.widget(i)
                if isinstance(w, BoardTab):
                    w.set_drive_client(client)
        except (OAuthConfigurationError, Exception) as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))

    def disconnect_google_drive(self) -> None:
        self.oauth.sign_out()
        self.drive_client = None
        self._user_email = ""
        self.home_tab.set_drive_client(None, "")

    # ------------------------------------------------------------------
    # Creating & Opening Local / Google Drive Boards
    # ------------------------------------------------------------------

    def create_new_local_board(self) -> None:
        name, ok = QInputDialog.getText(
            self, tr("home.new_local"), "Tên Board / Board Name:", text=tr("tab.untitled")
        )
        if not ok or not name.strip():
            return
        folder, doc = create_board_package(
            self.settings.local_boards_dir, name.strip(), background=self.settings.default_canvas_bg
        )
        self._open_board_tab(doc, folder, source="local")

    def create_new_drive_board(self, parent_folder_id: str, parent_folder_name: str) -> None:
        if not self.drive_client:
            self.connect_google_drive()
            if not self.drive_client:
                return
        name, ok = QInputDialog.getText(
            self,
            f"{tr('home.new_drive')} ({parent_folder_name})",
            "Tên Board / Board Name:",
            text=tr("tab.untitled"),
        )
        if not ok or not name.strip():
            return
        try:
            board_folder = self.drive_client.create_board_folder(name.strip(), parent_id=parent_folder_id)
            local_cache = self.settings.cache_dir / board_folder.file_id
            doc = BoardDocument(name=name.strip(), background=self.settings.default_canvas_bg)
            save_board_package(local_cache, doc)
            fid, mod_time = self.drive_client.upload_board_json(board_folder.file_id, doc)
            save_base_snapshot(local_cache, doc)
            save_sync_meta(
                local_cache,
                {
                    "drive_folder_id": board_folder.file_id,
                    "board_file_id": fid,
                    "last_modified_time": mod_time,
                },
            )
            self._open_board_tab(
                doc, local_cache, source="drive", drive_folder_id=board_folder.file_id, parent_name=parent_folder_name
            )
            self.home_tab.refresh_view()
        except Exception as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))

    def pick_and_open_local_board(self) -> None:
        # Allow opening either a `.wboard` package OR a `board.json` inside a `.archboard` folder
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            tr("home.open_local"),
            self.settings.last_local_dir or str(self.settings.local_boards_dir),
            "ArchBoard (*.wboard board.json);;All Files (*.*)",
        )
        if not file_str:
            return
        p = Path(file_str)
        self.settings.last_local_dir = str(p.parent)
        self.settings.save()
        if p.name == "board.json":
            self.open_local_board(p.parent)
        else:
            self.open_local_board(p)

    def open_local_board(self, path: Path) -> None:
        path = Path(path)
        try:
            if path.is_file() and path.suffix.lower() == WBOARD_FILE_SUFFIX:
                board_dir, doc = unpack_wboard(path, self.settings.local_boards_dir)
            elif is_board_folder(path):
                board_dir = path
                doc = load_board_package(board_dir)
            else:
                QMessageBox.warning(self, tr("common.error"), f"Not a valid ArchBoard package:\n{path}")
                return
            self._open_board_tab(doc, board_dir, source="local")
        except Exception as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))

    def open_drive_board(self, drive_folder_id: str, board_name: str) -> None:
        # Focus existing open tab if already open
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab) and w.sync.drive_folder_id == drive_folder_id:
                self.tabs.setCurrentIndex(i)
                return

        if not self.drive_client:
            # Allow offline opening from cache if available
            cached_dir = self.settings.cache_dir / drive_folder_id
            if is_board_folder(cached_dir):
                doc = load_board_package(cached_dir)
                self._open_board_tab(doc, cached_dir, source="drive", drive_folder_id=drive_folder_id)
                return
            self.connect_google_drive()
            if not self.drive_client:
                return

        try:
            cache_dir = self.settings.cache_dir / drive_folder_id
            doc, file_id, mod_time = self.drive_client.download_board_package(drive_folder_id, cache_dir)
            if not doc.name or doc.name == "New Drive Board":
                doc.name = board_name
            save_board_package(cache_dir, doc)
            save_base_snapshot(cache_dir, doc)
            save_sync_meta(
                cache_dir,
                {
                    "drive_folder_id": drive_folder_id,
                    "board_file_id": file_id or "",
                    "last_modified_time": mod_time or "",
                },
            )
            self._open_board_tab(doc, cache_dir, source="drive", drive_folder_id=drive_folder_id)
        except Exception as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))

    def _open_board_tab(
        self,
        doc: BoardDocument,
        board_dir: Path,
        source: str,
        drive_folder_id: str = "",
        parent_name: str = "",
    ) -> BoardTab:
        # Focus if already open by local path
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab) and w.board_dir.resolve() == board_dir.resolve():
                self.tabs.setCurrentIndex(i)
                return w

        tab = BoardTab(
            document=doc,
            board_dir=board_dir,
            settings=self.settings,
            drive_client=self.drive_client if source == "drive" else self.drive_client,
            drive_folder_id=drive_folder_id,
            parent=self,
        )
        prefix = "☁ " if drive_folder_id else "📐 "
        idx = self.tabs.addTab(tab, f"{prefix}{doc.name}")
        self.tabs.setCurrentIndex(idx)

        tab.title_changed.connect(lambda new_name, t=tab: self._update_tab_title(t, new_name))
        tab.bound_to_drive.connect(
            lambda bname, fid, ldir: self._record_recent(bname, "drive", ldir, fid)
        )

        self._record_recent(doc.name, source, str(board_dir), drive_folder_id, parent_name)
        return tab

    def _update_tab_title(self, tab: BoardTab, new_name: str) -> None:
        idx = self.tabs.indexOf(tab)
        if idx >= 0:
            prefix = "☁ " if tab.sync.is_drive_backed else "📐 "
            self.tabs.setTabText(idx, f"{prefix}{new_name}")

    def _record_recent(
        self,
        name: str,
        source: str,
        local_path: str,
        drive_folder_id: str = "",
        parent_name: str = "",
    ) -> None:
        thumb = str(Path(local_path) / THUMBNAIL_NAME)
        self.settings.add_recent_board(
            RecentBoardEntry(
                name=name,
                source=source,
                local_path=local_path,
                drive_folder_id=drive_folder_id,
                drive_parent_name=parent_name,
                last_opened=utc_now_iso(),
                thumbnail_path=thumb,
            )
        )
        self.home_tab.refresh_view()

    def _close_tab(self, index: int) -> None:
        if index <= 0:
            return
        w = self.tabs.widget(index)
        if isinstance(w, BoardTab):
            w.cleanup_before_close()
        self.tabs.removeTab(index)
        if w:
            w.deleteLater()
        self.home_tab.refresh_view()

    # ------------------------------------------------------------------
    # Settings, Theme, Language & Shutdown
    # ------------------------------------------------------------------

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self.oauth, self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            set_language(self.settings.language)
            self._apply_theme()
            self._retranslate_all()

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_stylesheet(self.settings.theme))
        dark = self.settings.theme == "dark"
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                w.apply_theme_and_language(dark)

    def _retranslate_all(self) -> None:
        self.setWindowTitle(tr("app.title"))
        self.tabs.setTabText(0, f"🏠 {tr('tab.home')}")
        self.btn_plus.setToolTip(tr("tab.new_board"))
        self.home_tab.retranslate()
        dark = self.settings.theme == "dark"
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                w.apply_theme_and_language(dark)

    def closeEvent(self, event) -> None:
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                w.cleanup_before_close()
        self.settings.save()
        super().closeEvent(event)
