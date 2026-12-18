"""MainWindow — Material Design 3 Multi-Tab container with unified icons and double-click tab rename."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QTabBar,
    QTabWidget,
    QToolButton,
    QWidget,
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
from archboard.ui.icons import make_tool_icon


class MainWindow(QMainWindow):
    """Top-level ArchBoard window with Material 3 multi-tab bar, double-click rename, and shortcuts."""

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
        self.resize(1400, 880)

        dark = self.settings.theme == "dark"

        # Chrome/Material 3 Multi-Tab container (custom circular close button per board tab)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setIconSize(QSize(18, 18))
        self.tabs.tabBarDoubleClicked.connect(self._on_tab_double_clicked)
        self.setCentralWidget(self.tabs)

        # Top-right corner widget (+ New Board & Settings)
        corner = QWidget()
        c_lay = QHBoxLayout(corner)
        c_lay.setContentsMargins(4, 4, 8, 2)
        c_lay.setSpacing(4)

        self.btn_plus = QToolButton()
        self.btn_plus.setIcon(make_tool_icon("plus", dark_mode=dark, size=18))
        self.btn_plus.setIconSize(QSize(18, 18))
        self.btn_plus.setToolTip(tr("tab.new_board"))
        self.btn_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_plus.setFixedSize(34, 34)
        self.btn_plus.setStyleSheet("QToolButton { border-radius: 17px; }")
        self.btn_plus.clicked.connect(self.create_new_local_board)
        c_lay.addWidget(self.btn_plus)

        self.btn_top_settings = QToolButton()
        self.btn_top_settings.setIcon(make_tool_icon("settings", dark_mode=dark, size=18))
        self.btn_top_settings.setIconSize(QSize(18, 18))
        self.btn_top_settings.setToolTip(tr("home.settings"))
        self.btn_top_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_top_settings.setFixedSize(34, 34)
        self.btn_top_settings.setStyleSheet("QToolButton { border-radius: 17px; }")
        self.btn_top_settings.clicked.connect(self.open_settings)
        c_lay.addWidget(self.btn_top_settings)

        self.tabs.setCornerWidget(corner, Qt.Corner.TopRightCorner)

        # Persistent Home Tab (index 0, non-closable)
        self.home_tab = HomeTab(self.settings, self.oauth, None, self)
        self.home_tab.new_local_board_requested.connect(self.create_new_local_board)
        self.home_tab.new_drive_board_requested.connect(self.create_new_drive_board)
        self.home_tab.open_local_path_requested.connect(self.open_local_board)
        self.home_tab.open_local_picker_requested.connect(self.pick_and_open_local_board)
        self.home_tab.open_drive_board_requested.connect(self.open_drive_board)
        self.home_tab.delete_board_requested.connect(self.delete_board)
        self.home_tab.connect_drive_requested.connect(self.connect_google_drive)
        self.home_tab.disconnect_drive_requested.connect(self.disconnect_google_drive)
        self.home_tab.open_settings_requested.connect(self.open_settings)

        self.tabs.addTab(self.home_tab, make_tool_icon("home", dark_mode=dark, size=18), tr("tab.home"))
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
    # Double-click Tab Title to Rename Board
    # ------------------------------------------------------------------

    def _on_tab_double_clicked(self, index: int) -> None:
        if index <= 0:
            return
        w = self.tabs.widget(index)
        if not isinstance(w, BoardTab):
            return
        current_name = w.scene.document.name
        new_name, ok = QInputDialog.getText(
            self,
            "Rename Board",
            "Board name:",
            text=current_name,
        )
        if ok and new_name.strip():
            self.rename_board_tab(w, new_name.strip())

    def rename_board_tab(self, tab: BoardTab, new_name: str) -> None:
        tab.rename_board(new_name)
        src = "drive" if tab.sync.is_drive_backed else "local"
        self._record_recent(new_name, src, str(tab.board_dir), tab.sync.drive_folder_id)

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
            self, tr("home.new_local"), "Board Name:", text=tr("tab.untitled")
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
            "Board Name:",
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
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab) and w.sync.drive_folder_id == drive_folder_id:
                self.tabs.setCurrentIndex(i)
                return

        if not self.drive_client:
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
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab) and w.board_dir.resolve() == board_dir.resolve():
                self.tabs.setCurrentIndex(i)
                return w

        tab = BoardTab(
            document=doc,
            board_dir=board_dir,
            settings=self.settings,
            drive_client=self.drive_client,
            drive_folder_id=drive_folder_id,
            parent=self,
        )
        dark = self.settings.theme == "dark"
        tab_icon = make_tool_icon("cloud" if drive_folder_id else "board", dark_mode=dark, size=18)
        idx = self.tabs.addTab(tab, tab_icon, doc.name)
        self.tabs.setTabToolTip(idx, "Double-click tab to rename board")
        self._attach_tab_close_button(idx, tab)
        self.tabs.setCurrentIndex(idx)

        tab.title_changed.connect(lambda new_name, t=tab: self._update_tab_title(t, new_name))
        tab.bound_to_drive.connect(
            lambda bname, fid, ldir, t=tab: self._on_tab_bound_to_drive(t, bname, fid, ldir)
        )

        self._record_recent(doc.name, source, str(board_dir), drive_folder_id, parent_name)
        return tab

    def _make_tab_close_widget(self, tab: BoardTab) -> QWidget:
        """Create a spacious Material 3 circular close button with subtle hover circle."""
        dark = self.settings.theme == "dark"
        holder = QWidget()
        holder.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(0)

        btn = QToolButton()
        btn.setFixedSize(24, 24)
        btn.setIconSize(QSize(13, 13))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip("Close Tab (Ctrl+W)")
        self._style_close_btn(btn, dark)
        btn.clicked.connect(lambda _checked=False, t=tab: self._close_tab_widget(t))
        lay.addWidget(btn)
        holder._close_btn = btn  # type: ignore[attr-defined]
        return holder

    def _style_close_btn(self, btn: QToolButton, dark: bool) -> None:
        fg = "#A6B0BF" if dark else "#555E6D"
        hover_bg = "rgba(255, 255, 255, 0.14)" if dark else "rgba(15, 23, 42, 0.10)"
        press_bg = "rgba(255, 255, 255, 0.22)" if dark else "rgba(15, 23, 42, 0.16)"
        btn.setIcon(make_tool_icon("close", dark_mode=dark, size=13, color_override=fg))
        btn.setStyleSheet(
            f"""
            QToolButton {{
                background-color: transparent;
                border: none;
                border-radius: 12px;
                padding: 0px;
            }}
            QToolButton:hover {{
                background-color: {hover_bg};
            }}
            QToolButton:pressed {{
                background-color: {press_bg};
            }}
            """
        )

    def _attach_tab_close_button(self, index: int, tab: BoardTab) -> None:
        self.tabs.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, self._make_tab_close_widget(tab))

    def _close_tab_widget(self, tab: BoardTab) -> None:
        idx = self.tabs.indexOf(tab)
        if idx > 0:
            self._close_tab(idx)

    def delete_board(self, source: str, target: str, display_name: str, confirm: bool = True) -> bool:
        """Delete a Local board folder or move a Google Drive board/folder to Trash safely."""
        if confirm:
            loc_text = "Google Drive Trash" if source == "drive" else "this computer"
            reply = QMessageBox.question(
                self,
                tr("ctx.delete"),
                f"Delete '{display_name}' from {loc_text}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False

        # Close tab if currently open (without re-uploading deleted board)
        for i in range(self.tabs.count() - 1, 0, -1):
            w = self.tabs.widget(i)
            if not isinstance(w, BoardTab):
                continue
            match_drive = source == "drive" and w.sync.drive_folder_id == target
            match_local = source == "local" and str(w.board_dir.resolve()) == str(Path(target).resolve())
            if match_drive or match_local:
                self.tabs.removeTab(i)
                w.deleteLater()

        import shutil

        try:
            if source == "drive":
                if self.drive_client:
                    self.drive_client.trash_file(target)
                cache_dir = self.settings.cache_dir / target
                if cache_dir.exists():
                    shutil.rmtree(cache_dir, ignore_errors=True)
            else:
                p = Path(target)
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                elif p.is_file():
                    p.unlink(missing_ok=True)
        except Exception as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))
            return False

        self.settings.remove_recent_board(source, target)
        self.home_tab.refresh_view()
        return True

    def _on_tab_bound_to_drive(self, tab: BoardTab, bname: str, fid: str, ldir: str) -> None:
        self._update_tab_title(tab, bname)
        self._record_recent(bname, "drive", ldir, fid)

    def _update_tab_title(self, tab: BoardTab, new_name: str) -> None:
        idx = self.tabs.indexOf(tab)
        if idx >= 0:
            dark = self.settings.theme == "dark"
            icon = make_tool_icon("cloud" if tab.sync.is_drive_backed else "board", dark_mode=dark, size=18)
            self.tabs.setTabIcon(idx, icon)
            self.tabs.setTabText(idx, new_name)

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
        self.tabs.setTabIcon(0, make_tool_icon("home", dark_mode=dark, size=18))
        self.btn_plus.setIcon(make_tool_icon("plus", dark_mode=dark, size=18))
        self.btn_top_settings.setIcon(make_tool_icon("settings", dark_mode=dark, size=18))
        self.home_tab.apply_theme(dark)
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                self.tabs.setTabIcon(
                    i, make_tool_icon("cloud" if w.sync.is_drive_backed else "board", dark_mode=dark, size=18)
                )
                holder = self.tabs.tabBar().tabButton(i, QTabBar.ButtonPosition.RightSide)
                if holder is not None and hasattr(holder, "_close_btn"):
                    self._style_close_btn(holder._close_btn, dark)  # type: ignore[attr-defined]
                w.apply_theme_and_language(dark)

    def _retranslate_all(self) -> None:
        self.setWindowTitle(tr("app.title"))
        self.tabs.setTabText(0, tr("tab.home"))
        self.btn_plus.setToolTip(tr("tab.new_board"))
        self.btn_top_settings.setToolTip(tr("home.settings"))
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
