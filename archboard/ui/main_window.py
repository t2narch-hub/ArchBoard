"""MainWindow — Material Design 3 custom Chrome-style Tab Strip + Stacked Workspace."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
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
from archboard.core.updater import (
    AppUpdateController,
    ReleaseInfo,
    can_overwrite_exe,
    cleanup_old_update_artifacts,
    current_exe_path,
    launch_windows_self_update,
)
from archboard.i18n import set_language, tr
from archboard.sync.drive_client import DriveClient
from archboard.sync.oauth import GoogleOAuthManager, OAuthConfigurationError
from archboard.themes import get_stylesheet
from archboard.ui.board_tab import BoardTab
from archboard.ui.dialogs import NewBoardDialog, SettingsDialog, UpdateDialog
from archboard.ui.home_tab import HomeTab
from archboard.ui.material_widgets import MaterialTabStrip


class _WorkspaceCornerOverlay(QWidget):
    """Click-through antialiased corner mask & continuous rounded border around the workspace frame."""

    RADIUS = 14.0

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._dark_mode = dark_mode
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        self.update()

    def paintEvent(self, event) -> None:
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

        w = float(self.width())
        h = float(self.height())
        if w <= 2.0 or h <= 2.0:
            return

        chrome_bg = QColor("#3A3E44") if self._dark_mode else QColor("#DCE2EC")
        border_col = QColor("#606773") if self._dark_mode else QColor("#BCC8DC")

        outer = QPainterPath()
        outer.addRect(QRectF(0.0, 0.0, w, h))
        inner = QPainterPath()
        inner.addRoundedRect(QRectF(0.75, 0.75, w - 1.5, h - 1.5), self.RADIUS, self.RADIUS)
        corners = outer.subtracted(inner)

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillPath(corners, chrome_bg)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border_col, 1.3))
        p.drawPath(inner)
        p.end()


class _RoundedWorkspaceHost(QWidget):
    """Hosts the workspace QStackedWidget with crisp antialiased 14px rounded corners at all 4 sides."""

    def __init__(self, stack: QStackedWidget, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.stack = stack
        self.stack.setParent(self)
        self.overlay = _WorkspaceCornerOverlay(dark_mode=dark_mode, parent=self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.stack)
        self.overlay.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.overlay.setGeometry(self.rect())
        self.overlay.raise_()

    def refresh_theme(self, dark_mode: bool) -> None:
        self.overlay.refresh_theme(dark_mode)


class MaterialTabContainer(QWidget):
    """Combines `MaterialTabStrip` + 4px inset 14px-rounded workspace container."""

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("AppChromeContainer")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.tab_strip = MaterialTabStrip(dark_mode=dark_mode, parent=self)
        self.stack = QStackedWidget(self)
        self.workspace_host = _RoundedWorkspaceHost(self.stack, dark_mode=dark_mode, parent=self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.tab_strip)

        # 4px inset offset around all 4 edges of the workspace frame
        inset_wrap = QWidget(self)
        inset_lay = QVBoxLayout(inset_wrap)
        inset_lay.setContentsMargins(4, 4, 4, 4)
        inset_lay.setSpacing(0)
        inset_lay.addWidget(self.workspace_host, 1)
        lay.addWidget(inset_wrap, 1)

        self.tab_strip.current_changed.connect(self.stack.setCurrentIndex)
        self.refresh_theme(dark_mode)

    def add_page(self, widget: QWidget, title: str, icon_name: str, closable: bool = True, tooltip: str = "") -> int:
        self.stack.addWidget(widget)
        return self.tab_strip.add_tab(title, icon_name, closable=closable, tooltip=tooltip)

    def removeTab(self, index: int) -> None:
        w = self.stack.widget(index)
        if w is not None:
            self.stack.removeWidget(w)
        self.tab_strip.remove_tab(index)
        cur = self.tab_strip.current_index()
        if 0 <= cur < self.stack.count():
            self.stack.setCurrentIndex(cur)

    def count(self) -> int:
        return self.stack.count()

    def widget(self, index: int) -> QWidget | None:
        return self.stack.widget(index)

    def currentWidget(self) -> QWidget | None:
        return self.stack.currentWidget()

    def currentIndex(self) -> int:
        return self.stack.currentIndex()

    def setCurrentIndex(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.tab_strip.set_current_index(index)
            self.stack.setCurrentIndex(index)

    def indexOf(self, widget: QWidget) -> int:
        return self.stack.indexOf(widget)

    def tabText(self, index: int) -> str:
        return self.tab_strip.tab_text(index)

    def setTabText(self, index: int, text: str) -> None:
        self.tab_strip.set_tab_text(index, text)

    def setTabIconName(self, index: int, icon_name: str) -> None:
        self.tab_strip.set_tab_icon_name(index, icon_name)

    def refresh_theme(self, dark_mode: bool) -> None:
        chrome_bg = "#3A3E44" if dark_mode else "#DCE2EC"
        self.setStyleSheet(f"QWidget#AppChromeContainer {{ background-color: {chrome_bg}; }}")
        self.tab_strip.refresh_theme(dark_mode)
        self.workspace_host.refresh_theme(dark_mode)


class MainWindow(QMainWindow):
    """Top-level ArchBoard window with Material 3 custom tab strip, inline `+`, and double-click rename."""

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

        # Custom Chrome/Material 3 tab strip (aligned icons/title/close + inline `+` button!)
        self.tabs = MaterialTabContainer(dark_mode=dark, parent=self)
        self.tabs.tab_strip.tab_close_requested.connect(self._close_tab)
        self.tabs.tab_strip.tab_double_clicked.connect(self._on_tab_double_clicked)
        self.tabs.tab_strip.new_tab_clicked.connect(self.create_new_board_dialog)
        self.tabs.tab_strip.update_clicked.connect(self.open_update_dialog)
        self.tabs.tab_strip.theme_toggle_clicked.connect(self.toggle_theme)
        self.tabs.tab_strip.settings_clicked.connect(self.open_settings)
        self.tabs.tab_strip.btn_plus.setToolTip(tr("tab.new_board"))
        self.tabs.tab_strip.btn_settings.setToolTip(tr("home.settings"))
        self.setCentralWidget(self.tabs)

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

        self.tabs.add_page(self.home_tab, tr("tab.home"), icon_name="home", closable=False)

        # In-app online Auto-Updater (checks GitHub Release latest/version.json silently)
        cleanup_old_update_artifacts()
        self._manual_update_check = False
        self.updater = AppUpdateController(parent=self)
        self.updater.update_available.connect(self._on_update_available)
        self.updater.up_to_date.connect(self._on_up_to_date)
        self.updater.check_failed.connect(self._on_update_check_failed)

        self._setup_shortcuts()
        self._apply_theme()
        self._try_silent_drive_restore()

        self._update_check_timer = QTimer(self)
        self._update_check_timer.setSingleShot(True)
        self._update_check_timer.timeout.connect(lambda: self.updater.check_async(manual=False))
        if self.settings.auto_check_updates:
            self._update_check_timer.start(2500)

    def _setup_shortcuts(self) -> None:
        def _bind(seq: str, fn) -> None:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)

        _bind("Ctrl+N", self.create_new_board_dialog)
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
        _bind("Ctrl+F", self._active_find)
        _bind("F3", self._active_find_next)
        _bind("Shift+F3", self._active_find_prev)

    def _current_board_tab(self) -> BoardTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, BoardTab) else None

    def _active_find(self) -> None:
        t = self._current_board_tab()
        if t:
            t.open_find_bar()

    def _active_find_next(self) -> None:
        t = self._current_board_tab()
        if t and t.find_bar.isVisible():
            t.find_next()

    def _active_find_prev(self) -> None:
        t = self._current_board_tab()
        if t and t.find_bar.isVisible():
            t.find_prev()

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
        new_name, ok = QInputDialog.getText(self, "Rename Board", "Board name:", text=current_name)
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
    # Creating, Opening, and Deleting Boards
    # ------------------------------------------------------------------

    def create_new_board_dialog(self) -> None:
        """Open Material NewBoardDialog letting the user choose Local Board or Google Drive Board."""
        dlg = NewBoardDialog(
            drive_client=self.drive_client,
            default_drive_root=self.settings.default_drive_root_name,
            dark_mode=(self.settings.theme == "dark"),
            parent=self,
        )
        if dlg.exec() != NewBoardDialog.DialogCode.Accepted:
            return
        name = dlg.board_name()
        if not dlg.is_drive_selected():
            folder, doc = create_board_package(
                self.settings.local_boards_dir, name, background=self.settings.default_canvas_bg
            )
            self._open_board_tab(doc, folder, source="local")
            return

        if not self.drive_client:
            self.connect_google_drive()
            if not self.drive_client:
                return

        parent_id = dlg.chosen_drive_folder_id()
        parent_name = dlg.chosen_drive_folder_name()
        if not parent_id:
            try:
                root_entry = self.drive_client.ensure_default_root_folder(self.settings.default_drive_root_name)
                parent_id = root_entry.file_id
                parent_name = root_entry.name
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), str(exc))
                return
        self._create_drive_board_with_name(name, parent_id, parent_name)

    def create_new_local_board(self) -> None:
        name, ok = QInputDialog.getText(self, tr("home.new_local"), "Board Name:", text=tr("tab.untitled"))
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
        self._create_drive_board_with_name(name.strip(), parent_folder_id, parent_folder_name)

    def _create_drive_board_with_name(
        self, board_name: str, parent_folder_id: str, parent_folder_name: str
    ) -> None:
        if not self.drive_client:
            return
        try:
            board_folder = self.drive_client.create_board_folder(board_name, parent_id=parent_folder_id)
            local_cache = self.settings.cache_dir / board_folder.file_id
            doc = BoardDocument(name=board_name, background=self.settings.default_canvas_bg)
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
                w.sync.poll_remote_async()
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
        icon_name = "cloud" if drive_folder_id else "board"
        idx = self.tabs.add_page(
            tab, doc.name, icon_name=icon_name, closable=True, tooltip="Double-click tab to rename board"
        )
        self.tabs.setCurrentIndex(idx)

        tab.title_changed.connect(lambda new_name, t=tab: self._update_tab_title(t, new_name))
        tab.bound_to_drive.connect(
            lambda bname, fid, ldir, t=tab: self._on_tab_bound_to_drive(t, bname, fid, ldir)
        )

        self._record_recent(doc.name, source, str(board_dir), drive_folder_id, parent_name)
        return tab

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

        for i in range(self.tabs.count() - 1, 0, -1):
            w = self.tabs.widget(i)
            if not isinstance(w, BoardTab):
                continue
            match_drive = source == "drive" and w.sync.drive_folder_id == target
            match_local = source == "local" and str(w.board_dir.resolve()) == str(Path(target).resolve())
            if match_drive or match_local:
                self.tabs.removeTab(i)
                w.deleteLater()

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
            self.tabs.setTabIconName(idx, "cloud" if tab.sync.is_drive_backed else "board")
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
    # In-App Online Auto-Updater
    # ------------------------------------------------------------------

    def check_for_updates_manual(self) -> None:
        self._manual_update_check = True
        self.updater.check_async(manual=True)

    def _on_update_available(self, info: object) -> None:
        if not isinstance(info, ReleaseInfo):
            return
        self.tabs.tab_strip.set_update_available(
            True,
            label=tr("update.pill", version=f"v{info.version}"),
            tooltip=tr("update.pill_tooltip"),
        )
        if self._manual_update_check:
            self._manual_update_check = False
            self.open_update_dialog(info)

    def _on_up_to_date(self, cur_label: str) -> None:
        self._manual_update_check = False
        QMessageBox.information(
            self,
            tr("update.up_to_date_title"),
            tr("update.up_to_date_msg", version=cur_label),
        )

    def _on_update_check_failed(self, err: str) -> None:
        self._manual_update_check = False
        QMessageBox.warning(
            self,
            tr("common.error"),
            tr("update.check_failed_msg", error=err),
        )

    def open_update_dialog(self, info: ReleaseInfo | None = None) -> None:
        release = info if isinstance(info, ReleaseInfo) else self.updater.latest_release
        if release is None:
            self.check_for_updates_manual()
            return
        dlg = UpdateDialog(
            release=release,
            updater=self.updater,
            on_apply_callback=self.apply_staged_update,
            dark_mode=(self.settings.theme == "dark"),
            parent=self,
        )
        dlg.exec()

    def apply_staged_update(self, staged_exe_path: str) -> None:
        """Verify write access, flush boards & settings, launch Windows EXE swapper, and quit cleanly."""
        exe = current_exe_path()
        if exe is not None and sys.platform == "win32" and not can_overwrite_exe(exe):
            QMessageBox.warning(
                self,
                "Folder Permission Required",
                f"Cannot overwrite '{exe.name}' directly in:\n{exe.parent}\n\n"
                "Please move ArchBoard.exe to Desktop or Documents (writable folder), "
                f"or replace it manually using the verified update file:\n{staged_exe_path}",
            )
            return

        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                w.cleanup_before_close()
        self.settings.save()
        if exe is not None and sys.platform == "win32":
            self.updater.shutdown()
            launch_windows_self_update(exe, Path(staged_exe_path))
            QTimer.singleShot(50, self._quit_for_update)

    def _quit_for_update(self) -> None:
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    # ------------------------------------------------------------------
    # Settings, Theme, Language & Shutdown
    # ------------------------------------------------------------------

    def open_settings(self) -> None:
        dlg = SettingsDialog(
            self.settings,
            self.oauth,
            self,
            check_updates_callback=self.check_for_updates_manual,
        )
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            set_language(self.settings.language)
            self._apply_theme()
            self._retranslate_all()

    def toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme == "dark" else "dark"
        self.settings.save()
        self._apply_theme()

    def _apply_windows_titlebar_theme(self, dark: bool) -> None:
        if sys.platform != "win32":
            return
        try:
            import ctypes

            hwnd = int(self.winId())
            val = ctypes.c_int(1 if dark else 0)
            dwmapi = ctypes.windll.dwmapi
            # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win10 20H1+ / Win11), fallback 19
            if dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)) != 0:
                dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_windows_titlebar_theme(self.settings.theme == "dark")

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_stylesheet(self.settings.theme))
        dark = self.settings.theme == "dark"
        self._apply_windows_titlebar_theme(dark)
        self.tabs.refresh_theme(dark)
        self.home_tab.apply_theme(dark)
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                self.tabs.setTabIconName(i, "cloud" if w.sync.is_drive_backed else "board")
                w.apply_theme_and_language(dark)

    def _retranslate_all(self) -> None:
        self.setWindowTitle(tr("app.title"))
        self.tabs.setTabText(0, tr("tab.home"))
        self.tabs.tab_strip.btn_plus.setToolTip(tr("tab.new_board"))
        self.tabs.tab_strip.btn_settings.setToolTip(tr("home.settings"))
        if self.updater.latest_release is not None and self.tabs.tab_strip.btn_update.isVisible():
            self.tabs.tab_strip.set_update_available(
                True,
                label=tr("update.pill", version=f"v{self.updater.latest_release.version}"),
                tooltip=tr("update.pill_tooltip"),
            )
        self.home_tab.retranslate()
        dark = self.settings.theme == "dark"
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                w.apply_theme_and_language(dark)

    def closeEvent(self, event) -> None:
        self._update_check_timer.stop()
        self.updater.shutdown()
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, BoardTab):
                w.cleanup_before_close()
        self.settings.save()
        super().closeEvent(event)
