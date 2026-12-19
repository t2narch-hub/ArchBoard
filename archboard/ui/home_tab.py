"""HomeTab Dashboard — Material Design 3 unified icons (zero emojis) for Recent, Local, and Google Drive."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from archboard.config import AppSettings, PinnedDriveFolder, get_resource_path
from archboard.core.package_io import BOARD_FOLDER_SUFFIX, THUMBNAIL_NAME, is_board_folder
from archboard.i18n import tr
from archboard.sync.drive_client import DriveClient, DriveEntry
from archboard.sync.oauth import GoogleOAuthManager
from archboard.ui.icons import make_tool_icon


CARD_TITLE_ROLE = Qt.ItemDataRole.UserRole + 10
CARD_BADGE_ROLE = Qt.ItemDataRole.UserRole + 11
CARD_BADGE_KIND_ROLE = Qt.ItemDataRole.UserRole + 12


class _BoardCardDelegate(QStyledItemDelegate):
    """Paints HomeTab board/folder items as Material Design 3 rounded cards with zero Win32 focus box."""

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.dark_mode = dark_mode

    def sizeHint(self, option, index) -> QSize:
        return QSize(232, 198)

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)

        rect = QRectF(option.rect).adjusted(5.0, 5.0, -5.0, -5.0)
        if self.dark_mode:
            card_bg = QColor("#283A52") if selected else (QColor("#38404E") if hovered else QColor("#323843"))
            border_col = QColor("#8AB4F8") if selected else (QColor("#62728A") if hovered else QColor("#495160"))
            title_col = QColor("#E8ECF2")
        else:
            card_bg = QColor("#E4EEFC") if selected else (QColor("#EDF2F9") if hovered else QColor("#FFFFFF"))
            border_col = QColor("#1A73E8") if selected else (QColor("#A3B8D8") if hovered else QColor("#D2DCEB"))
            title_col = QColor("#08306B") if selected else QColor("#1F242D")

        border_w = 2.0 if selected else 1.0
        painter.setBrush(QBrush(card_bg))
        painter.setPen(QPen(border_col, border_w))
        painter.drawRoundedRect(rect, 16.0, 16.0)

        # Thumbnail area (rounded clipped rect)
        thumb_rect = QRectF(rect.left() + 10.0, rect.top() + 10.0, rect.width() - 20.0, 118.0)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(icon, QIcon) and not icon.isNull():
            pm = icon.pixmap(int(thumb_rect.width()), int(thumb_rect.height()))
            if not pm.isNull():
                clip = QPainterPath()
                clip.addRoundedRect(thumb_rect, 10.0, 10.0)
                painter.save()
                painter.setClipPath(clip)
                scaled = pm.scaled(
                    int(thumb_rect.width()),
                    int(thumb_rect.height()),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                sx = (scaled.width() - int(thumb_rect.width())) // 2
                sy = (scaled.height() - int(thumb_rect.height())) // 2
                painter.drawPixmap(thumb_rect.toRect(), scaled, scaled.rect().adjusted(sx, sy, -sx, -sy))
                painter.restore()

        thumb_border = QColor("#495160") if self.dark_mode else QColor("#CFD9E7")
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(thumb_border, 1.0))
        painter.drawRoundedRect(thumb_rect, 10.0, 10.0)

        # Board / Folder title (clean 1-line elided)
        title = str(index.data(CARD_TITLE_ROLE) or index.data(Qt.ItemDataRole.DisplayRole) or "").split("\n")[0]
        title_font = QFont(option.font)
        title_font.setPointSize(10)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(title_col)
        title_rect = QRectF(rect.left() + 12.0, thumb_rect.bottom() + 8.0, rect.width() - 24.0, 22.0)
        elided = QFontMetrics(title_font).elidedText(title, Qt.TextElideMode.ElideRight, int(title_rect.width()))
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)

        # Material 3 source pill badge ("Local", "Google Drive", "Folder")
        badge_text = str(index.data(CARD_BADGE_ROLE) or "")
        badge_kind = str(index.data(CARD_BADGE_KIND_ROLE) or "local")
        if badge_text:
            badge_font = QFont(option.font)
            badge_font.setPointSize(8)
            badge_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(badge_font)
            fm = QFontMetrics(badge_font)
            tw = fm.horizontalAdvance(badge_text)
            pill_w = min(rect.width() - 24.0, float(tw + 18))
            pill_h = 20.0
            pill_rect = QRectF(rect.left() + 12.0, title_rect.bottom() + 4.0, pill_w, pill_h)
            if badge_kind == "drive":
                pbg = QColor("#1F4D7A") if self.dark_mode else QColor("#D3E3FD")
                pfg = QColor("#C2E7FF") if self.dark_mode else QColor("#0B57D0")
            elif badge_kind == "folder":
                pbg = QColor("#3A3554") if self.dark_mode else QColor("#E8E4FA")
                pfg = QColor("#C4B5FD") if self.dark_mode else QColor("#5B21B6")
            else:
                pbg = QColor("#3E4552") if self.dark_mode else QColor("#E5EBF3")
                pfg = QColor("#CBD5E1") if self.dark_mode else QColor("#475569")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(pbg))
            painter.drawRoundedRect(pill_rect, 10.0, 10.0)
            painter.setPen(pfg)
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, badge_text)

        painter.restore()


class HomeTab(QWidget):
    """Persistent Home tab for managing Local & Google Drive boards."""

    new_local_board_requested = Signal()
    new_drive_board_requested = Signal(str, str)  # parent_folder_id, parent_folder_name
    open_local_path_requested = Signal(Path)
    open_local_picker_requested = Signal()
    open_drive_board_requested = Signal(str, str)  # drive_folder_id, board_name
    delete_board_requested = Signal(str, str, str)  # source ("local"|"drive"|"recent_only"), target_id_or_path, display_name
    connect_drive_requested = Signal()
    disconnect_drive_requested = Signal()
    open_settings_requested = Signal()

    def __init__(
        self,
        settings: AppSettings,
        oauth: GoogleOAuthManager,
        drive_client: DriveClient | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.oauth = oauth
        self.drive_client = drive_client
        self._dark_mode = settings.theme == "dark"

        self._mode: str = "recent"
        self._drive_stack: list[tuple[str, str]] = []
        self._drive_default_id: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Header bar
        header = QHBoxLayout()
        header.setSpacing(10)
        logo_path = get_resource_path("assets/app_icon.png")
        if logo_path.is_file():
            lbl_logo = QLabel()
            lbl_logo.setPixmap(
                QPixmap(str(logo_path)).scaled(
                    48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
            header.addWidget(lbl_logo)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.lbl_title = QLabel(tr("home.welcome"))
        self.lbl_title.setStyleSheet("font-size: 22px; font-weight: 700; background: transparent;")
        self.lbl_sub = QLabel(tr("home.subtitle"))
        self.lbl_sub.setObjectName("MutedLabel")
        title_box.addWidget(self.lbl_title)
        title_box.addWidget(self.lbl_sub)
        header.addLayout(title_box, 1)

        self.btn_new_local = QPushButton(tr("home.new_local"))
        self.btn_new_local.setObjectName("PrimaryBtn")
        self.btn_new_local.setFixedHeight(38)
        self.btn_new_local.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_local.clicked.connect(self.new_local_board_requested.emit)
        header.addWidget(self.btn_new_local)

        self.btn_new_drive = QPushButton(tr("home.new_drive"))
        self.btn_new_drive.setObjectName("SecondaryBtn")
        self.btn_new_drive.setFixedHeight(36)
        self.btn_new_drive.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_drive.clicked.connect(self._create_drive_board_here)
        header.addWidget(self.btn_new_drive)

        self.btn_open_local = QPushButton(tr("home.open_local"))
        self.btn_open_local.setObjectName("SecondaryBtn")
        self.btn_open_local.setFixedHeight(36)
        self.btn_open_local.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_local.clicked.connect(self.open_local_picker_requested.emit)
        header.addWidget(self.btn_open_local)

        self.btn_settings = QPushButton(tr("home.settings"))
        self.btn_settings.setObjectName("SecondaryBtn")
        self.btn_settings.setFixedHeight(36)
        self.btn_settings.setIcon(make_tool_icon("settings", dark_mode=self._dark_mode, size=18))
        self.btn_settings.setIconSize(QSize(18, 18))
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.clicked.connect(self.open_settings_requested.emit)
        header.addWidget(self.btn_settings)

        root.addLayout(header)

        # Main split: Sidebar + Content Browser
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        sidebar = QWidget()
        sidebar.setMinimumWidth(230)
        sidebar.setMaximumWidth(285)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(0, 0, 10, 0)
        sb_lay.setSpacing(10)

        self.nav_list = QListWidget()
        self.nav_list.setIconSize(QSize(18, 18))
        self.nav_list.setSpacing(3)
        self.nav_list.currentItemChanged.connect(self._on_nav_changed)
        sb_lay.addWidget(self.nav_list, 1)

        # Google Drive Account Card
        self.account_card = QFrame()
        self.account_card.setObjectName("SettingsCard")
        ac_lay = QVBoxLayout(self.account_card)
        ac_lay.setContentsMargins(14, 12, 14, 12)
        ac_lay.setSpacing(8)
        self.lbl_account = QLabel(tr("home.google_drive"))
        self.lbl_account.setWordWrap(True)
        ac_lay.addWidget(self.lbl_account)

        self.btn_connect = QPushButton(tr("home.connect_drive"))
        self.btn_connect.setObjectName("PrimaryBtn")
        self.btn_connect.setFixedHeight(38)
        self.btn_connect.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_connect.clicked.connect(self.connect_drive_requested.emit)
        ac_lay.addWidget(self.btn_connect)

        self.btn_disconnect = QPushButton(tr("home.disconnect_drive"))
        self.btn_disconnect.setObjectName("SecondaryBtn")
        self.btn_disconnect.setFixedHeight(36)
        self.btn_disconnect.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_disconnect.clicked.connect(self.disconnect_drive_requested.emit)
        ac_lay.addWidget(self.btn_disconnect)
        sb_lay.addWidget(self.account_card)

        splitter.addWidget(sidebar)

        # Right Main Content Area
        content = QWidget()
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(10, 0, 0, 0)
        c_lay.setSpacing(10)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_up = QPushButton("Up")
        self.btn_up.setObjectName("SecondaryBtn")
        self.btn_up.setFixedHeight(36)
        self.btn_up.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_up.clicked.connect(self._drive_go_up)
        bar.addWidget(self.btn_up)

        self.lbl_path = QLabel(tr("home.recent"))
        self.lbl_path.setObjectName("SectionTitle")
        bar.addWidget(self.lbl_path, 1)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("home.search_placeholder"))
        self.search_edit.setFixedHeight(36)
        self.search_edit.setMinimumWidth(220)
        self.search_edit.setMaximumWidth(280)
        self.search_edit.setStyleSheet("QLineEdit { border-radius: 18px; padding: 0px 14px; }")
        self.search_edit.returnPressed.connect(self.refresh_view)
        bar.addWidget(self.search_edit)

        self.btn_delete = QPushButton(tr("ctx.delete"))
        self.btn_delete.setObjectName("SecondaryBtn")
        self.btn_delete.setFixedHeight(36)
        self.btn_delete.setIcon(make_tool_icon("delete", dark_mode=self._dark_mode, size=17))
        self.btn_delete.setIconSize(QSize(17, 17))
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.setEnabled(False)
        self.btn_delete.clicked.connect(self._delete_selected_item)
        bar.addWidget(self.btn_delete)

        self.btn_new_folder = QPushButton(tr("home.new_folder"))
        self.btn_new_folder.setObjectName("SecondaryBtn")
        self.btn_new_folder.setFixedHeight(36)
        self.btn_new_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_folder.clicked.connect(self._create_drive_folder_here)
        bar.addWidget(self.btn_new_folder)

        self.btn_pin_folder = QPushButton(tr("home.pin_folder"))
        self.btn_pin_folder.setObjectName("SecondaryBtn")
        self.btn_pin_folder.setFixedHeight(36)
        self.btn_pin_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pin_folder.clicked.connect(self._pin_current_drive_folder)
        bar.addWidget(self.btn_pin_folder)

        self.btn_refresh = QPushButton(tr("home.refresh"))
        self.btn_refresh.setObjectName("SecondaryBtn")
        self.btn_refresh.setFixedHeight(36)
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_view)
        bar.addWidget(self.btn_refresh)
        c_lay.addLayout(bar)

        self.info_banner = QLabel()
        self.info_banner.setObjectName("MutedLabel")
        self.info_banner.setWordWrap(True)
        c_lay.addWidget(self.info_banner)

        self.grid_list = QListWidget()
        self.grid_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid_list.setIconSize(QSize(202, 118))
        self.grid_list.setGridSize(QSize(242, 206))
        self.grid_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid_list.setMovement(QListWidget.Movement.Static)
        self.grid_list.setWordWrap(True)
        self.grid_list.setSpacing(6)
        self.grid_list.setMouseTracking(True)
        self._card_delegate = _BoardCardDelegate(dark_mode=self._dark_mode, parent=self.grid_list)
        self.grid_list.setItemDelegate(self._card_delegate)
        self.grid_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid_list.customContextMenuRequested.connect(self._open_card_context_menu)
        self.grid_list.itemSelectionChanged.connect(self._on_grid_selection_changed)
        self.grid_list.itemDoubleClicked.connect(self._on_item_activated)
        c_lay.addWidget(self.grid_list, 1)

        splitter.addWidget(content)
        splitter.setSizes([250, 880])

        self._rebuild_nav()
        self.set_drive_client(drive_client)

    def _rebuild_nav(self) -> None:
        self.nav_list.blockSignals(True)
        self.nav_list.clear()

        entries = [
            ("recent", "clock", tr("home.recent")),
            ("local", "board", tr("home.local_boards")),
            ("drive_default", "cloud", tr("home.default_folder")),
            ("drive_my", "folder", tr("home.my_drive")),
            ("drive_shared", "users", tr("home.shared_with_me")),
        ]
        for key, icon_name, text in entries:
            it = QListWidgetItem(make_tool_icon(icon_name, dark_mode=self._dark_mode, size=18), text)
            it.setData(Qt.ItemDataRole.UserRole, ("section", key))
            self.nav_list.addItem(it)

        pin_icon = make_tool_icon("pin", dark_mode=self._dark_mode, size=18)
        for pf in self.settings.pinned_drive_folders:
            it = QListWidgetItem(pin_icon, pf.get("name", "Project"))
            it.setData(Qt.ItemDataRole.UserRole, ("pinned", pf))
            self.nav_list.addItem(it)

        self.nav_list.setCurrentRow(0)
        self.nav_list.blockSignals(False)

    def set_drive_client(self, client: DriveClient | None, user_email: str = "") -> None:
        self.drive_client = client
        connected = client is not None
        self.btn_connect.setVisible(not connected)
        self.btn_disconnect.setVisible(connected)
        self.btn_new_drive.setEnabled(connected)
        if connected:
            label = user_email or tr("home.google_drive")
            self.lbl_account.setText(f"● <b>{label}</b>")
            self.lbl_account.setStyleSheet("color: #137333;" if not self._dark_mode else "color: #8BD8A4;")
        else:
            self.lbl_account.setText(f"○ {tr('home.google_drive')}")
            self.lbl_account.setStyleSheet("")
        self.refresh_view()

    def _on_nav_changed(self, current: QListWidgetItem | None, _prev) -> None:
        if current is None:
            return
        kind, payload = current.data(Qt.ItemDataRole.UserRole)
        self.search_edit.clear()
        if kind == "section":
            self._mode = str(payload)
            self._drive_stack = []
            if self._mode == "drive_my":
                self._drive_stack = [("root", tr("home.my_drive"))]
            elif self._mode == "drive_shared":
                self._drive_stack = [("shared", tr("home.shared_with_me"))]
        elif kind == "pinned":
            self._mode = "drive_pinned"
            self._drive_stack = [(payload["folder_id"], payload["name"])]
        self.refresh_view()

    def refresh_view(self) -> None:
        self.grid_list.clear()
        is_drive_mode = self._mode.startswith("drive_")
        self.btn_up.setVisible(is_drive_mode and len(self._drive_stack) > 1)
        self.btn_new_folder.setVisible(is_drive_mode and self.drive_client is not None)
        self.btn_pin_folder.setVisible(is_drive_mode and self.drive_client is not None and len(self._drive_stack) >= 1)

        if self._mode == "recent":
            self.lbl_path.setText(tr("home.recent"))
            self._populate_recent()
        elif self._mode == "local":
            self.lbl_path.setText(f"{tr('home.local_boards')} — {self.settings.local_boards_dir}")
            self._populate_local()
        else:
            self._populate_drive()

    def _make_card_icon(self, thumb_path: Path | None, badge: str) -> QIcon:
        if thumb_path and thumb_path.is_file():
            pm = QPixmap(str(thumb_path))
            if not pm.isNull():
                return QIcon(pm)
        pm = QPixmap(202, 118)
        if self._dark_mode:
            bg = QColor("#2B313B") if badge == "folder" else QColor("#262B33")
        else:
            bg = QColor("#E5EDF8") if badge == "folder" else QColor("#EEF2F8")
        pm.fill(bg)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        icon_name = "folder" if badge == "folder" else ("cloud" if badge == "drive" else "board")
        icon_col = "#8AB4F8" if (self._dark_mode and badge == "drive") else ("#1A73E8" if (not self._dark_mode and badge == "drive") else None)
        glyph_pm = make_tool_icon(icon_name, dark_mode=self._dark_mode, size=40, color_override=icon_col).pixmap(40, 40)
        p.drawPixmap((202 - 40) // 2, (118 - 40) // 2, glyph_pm)
        p.end()
        return QIcon(pm)

    def _add_card_item(self, icon: QIcon, title: str, badge_text: str, badge_kind: str, user_data) -> None:
        it = QListWidgetItem(icon, title)
        it.setData(Qt.ItemDataRole.UserRole, user_data)
        it.setData(CARD_TITLE_ROLE, title)
        it.setData(CARD_BADGE_ROLE, badge_text)
        it.setData(CARD_BADGE_KIND_ROLE, badge_kind)
        self.grid_list.addItem(it)

    def _populate_recent(self) -> None:
        query = self.search_edit.text().strip().lower()
        entries = self.settings.recent_boards
        shown = 0
        for rec in entries:
            name = rec.get("name", "Board")
            if query and query not in name.lower():
                continue
            src = rec.get("source", "local")
            thumb = Path(rec["thumbnail_path"]) if rec.get("thumbnail_path") else None
            tag = tr("home.source_drive") if src == "drive" else tr("home.source_local")
            kind = "drive" if src == "drive" else "local"
            self._add_card_item(self._make_card_icon(thumb, kind), name, tag, kind, ("recent", rec))
            shown += 1
        self.info_banner.setText("" if shown else tr("home.no_recent"))

    def _populate_local(self) -> None:
        query = self.search_edit.text().strip().lower()
        root_dir = self.settings.local_boards_dir
        shown = 0
        if root_dir.is_dir():
            for child in sorted(root_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if not is_board_folder(child):
                    continue
                name = child.name[:-len(BOARD_FOLDER_SUFFIX)] if child.name.endswith(BOARD_FOLDER_SUFFIX) else child.name
                if query and query not in name.lower():
                    continue
                thumb = child / THUMBNAIL_NAME
                self._add_card_item(
                    self._make_card_icon(thumb, "local"), name, tr("home.source_local"), "local", ("local_board", child)
                )
                shown += 1
        self.info_banner.setText("" if shown else tr("home.no_recent"))

    def _populate_drive(self) -> None:
        if not self.drive_client:
            self.lbl_path.setText(tr("home.google_drive"))
            self.info_banner.setText(tr("home.drive_not_connected"))
            return

        self.info_banner.setText("")
        try:
            if self._mode == "drive_default" and not self._drive_stack:
                default_entry = self.drive_client.ensure_default_root_folder(self.settings.default_drive_root_name)
                self._drive_default_id = default_entry.file_id
                self._drive_stack = [(default_entry.file_id, default_entry.name)]

            if not self._drive_stack:
                self._drive_stack = [("root", tr("home.my_drive"))]

            self.lbl_path.setText(" / ".join(n for _, n in self._drive_stack))
            self.btn_up.setVisible(len(self._drive_stack) > 1)

            cur_id = self._drive_stack[-1][0]
            is_shared_root = self._mode == "drive_shared" and len(self._drive_stack) == 1
            entries = self.drive_client.list_folder(
                folder_id=cur_id,
                shared_with_me=is_shared_root,
                search_text=self.search_edit.text().strip(),
            )
            for e in entries:
                if e.is_board:
                    cached_thumb = self.settings.cache_dir / e.file_id / THUMBNAIL_NAME
                    self._add_card_item(
                        self._make_card_icon(cached_thumb, "drive"),
                        e.display_name,
                        tr("home.source_drive"),
                        "drive",
                        ("drive_board", e),
                    )
                else:
                    self._add_card_item(
                        self._make_card_icon(None, "folder"), e.name, "Folder", "folder", ("drive_folder", e)
                    )
        except Exception as exc:
            self.info_banner.setText(str(exc))

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        kind, payload = item.data(Qt.ItemDataRole.UserRole)
        if kind == "local_board":
            self.open_local_path_requested.emit(Path(payload))
        elif kind == "recent":
            if payload.get("source") == "drive" and payload.get("drive_folder_id"):
                self.open_drive_board_requested.emit(payload["drive_folder_id"], payload.get("name", "Board"))
            elif payload.get("local_path"):
                self.open_local_path_requested.emit(Path(payload["local_path"]))
        elif kind == "drive_folder":
            entry: DriveEntry = payload
            self._drive_stack.append((entry.file_id, entry.name))
            self.refresh_view()
        elif kind == "drive_board":
            entry = payload
            self.open_drive_board_requested.emit(entry.file_id, entry.display_name)

    def _on_grid_selection_changed(self) -> None:
        self.btn_delete.setEnabled(len(self.grid_list.selectedItems()) > 0)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Delete and self.grid_list.hasFocus() and self.grid_list.selectedItems():
            self._delete_selected_item()
            event.accept()
            return
        super().keyPressEvent(event)

    def _open_card_context_menu(self, pos) -> None:
        item = self.grid_list.itemAt(pos)
        if item is None:
            return
        item.setSelected(True)
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        act_open = menu.addAction(tr("home.open_board"))
        act_del = menu.addAction(make_tool_icon("delete", dark_mode=self._dark_mode, size=16), tr("ctx.delete"))
        chosen = menu.exec(self.grid_list.viewport().mapToGlobal(pos))
        if chosen == act_open:
            self._on_item_activated(item)
        elif chosen == act_del:
            self._delete_selected_item()

    def _delete_selected_item(self) -> None:
        items = self.grid_list.selectedItems()
        if not items:
            return
        item = items[0]
        kind, payload = item.data(Qt.ItemDataRole.UserRole)
        if kind == "local_board":
            p = Path(payload)
            name = p.name[: -len(BOARD_FOLDER_SUFFIX)] if p.name.endswith(BOARD_FOLDER_SUFFIX) else p.name
            self.delete_board_requested.emit("local", str(p), name)
        elif kind == "drive_board":
            entry: DriveEntry = payload
            self.delete_board_requested.emit("drive", entry.file_id, entry.display_name)
        elif kind == "drive_folder":
            entry = payload
            self.delete_board_requested.emit("drive", entry.file_id, entry.name)
        elif kind == "recent":
            name = payload.get("name", "Board")
            if payload.get("source") == "drive" and payload.get("drive_folder_id"):
                self.delete_board_requested.emit("drive", payload["drive_folder_id"], name)
            elif payload.get("local_path"):
                self.delete_board_requested.emit("local", payload["local_path"], name)

    def _drive_go_up(self) -> None:
        if len(self._drive_stack) > 1:
            self._drive_stack.pop()
            self.refresh_view()

    def _create_drive_board_here(self) -> None:
        if not self.drive_client:
            self.connect_drive_requested.emit()
            return
        # Default into `ArchBoard/` folder unless the user explicitly navigated inside a subfolder!
        if (
            self._mode.startswith("drive_")
            and self._drive_stack
            and self._drive_stack[-1][0] not in ("root", "shared")
        ):
            pid, pname = self._drive_stack[-1]
        else:
            default_entry = self.drive_client.ensure_default_root_folder(self.settings.default_drive_root_name)
            pid, pname = default_entry.file_id, default_entry.name
        self.new_drive_board_requested.emit(pid, pname)

    def _create_drive_folder_here(self) -> None:
        if not self.drive_client or not self._drive_stack:
            return
        pid = self._drive_stack[-1][0]
        if pid == "shared":
            return
        name, ok = QInputDialog.getText(self, tr("home.new_folder"), "Folder name:")
        if ok and name.strip():
            try:
                self.drive_client.create_folder(name.strip(), parent_id=pid)
                self.refresh_view()
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), str(exc))

    def _pin_current_drive_folder(self) -> None:
        if not self._drive_stack:
            return
        fid, fname = self._drive_stack[-1]
        if fid in ("root", "shared"):
            return
        self.settings.add_pinned_folder(
            PinnedDriveFolder(folder_id=fid, name=fname, is_shared=(self._mode == "drive_shared"))
        )
        self._rebuild_nav()

    def apply_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        self._card_delegate.dark_mode = dark_mode
        self.btn_settings.setIcon(make_tool_icon("settings", dark_mode=dark_mode, size=18))
        self.btn_delete.setIcon(make_tool_icon("delete", dark_mode=dark_mode, size=17))
        self._rebuild_nav()
        self.refresh_view()
        self.grid_list.viewport().update()

    def retranslate(self) -> None:
        self.lbl_title.setText(tr("home.welcome"))
        self.lbl_sub.setText(tr("home.subtitle"))
        self.btn_new_local.setText(tr("home.new_local"))
        self.btn_new_drive.setText(tr("home.new_drive"))
        self.btn_open_local.setText(tr("home.open_local"))
        self.btn_settings.setText(tr("home.settings"))
        self.btn_delete.setText(tr("ctx.delete"))
        self.btn_connect.setText(tr("home.connect_drive"))
        self.btn_disconnect.setText(tr("home.disconnect_drive"))
        self.search_edit.setPlaceholderText(tr("home.search_placeholder"))
        self.btn_new_folder.setText(tr("home.new_folder"))
        self.btn_pin_folder.setText(tr("home.pin_folder"))
        self.btn_refresh.setText(tr("home.refresh"))
        self._rebuild_nav()
        self.refresh_view()
