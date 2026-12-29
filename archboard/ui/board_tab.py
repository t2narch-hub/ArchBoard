"""BoardTab — Full-bleed Material Design 3 Infinite Canvas workspace."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from archboard.canvas.scene import BoardScene
from archboard.canvas.view import InfiniteCanvasView
from archboard.config import AppSettings
from archboard.core.models import BoardDocument, BoardItem
from archboard.core.package_io import THUMBNAIL_NAME, save_board_package
from archboard.export.exporter import (
    export_board_wboard,
    export_to_png,
    export_to_vector_pdf,
    resolve_export_regions,
)
from archboard.i18n import tr
from archboard.sync.drive_client import DriveClient
from archboard.sync.sync_manager import BoardSyncController
from archboard.themes import CANVAS_BACKGROUNDS
from archboard.ui.dialogs import ConflictResolutionDialog, DriveFolderPickerDialog, ExportDialog
from archboard.ui.icons import make_bg_chip_icon, make_tool_icon
from archboard.ui.material_widgets import MaterialDropdown
from archboard.ui.minimap import MinimapFrameDrawer
from archboard.ui.pdf_picker import PdfPagePickerDialog
from archboard.ui.toolbars import ContextSelectionBar, FloatingFindBar, FloatingToolDock


def _pill_shadow(w: QFrame, dark: bool) -> None:
    # Avoid software QGraphicsDropShadowEffect over QGraphicsView for 60 FPS panning/ink.
    w.setGraphicsEffect(None)


class BoardTab(QWidget):
    """Single open Board workspace tab inside MainWindow."""

    title_changed = Signal(str)
    bound_to_drive = Signal(str, str, str)  # board_name, drive_folder_id, local_dir

    def __init__(
        self,
        document: BoardDocument,
        board_dir: Path,
        settings: AppSettings,
        drive_client: DriveClient | None = None,
        drive_folder_id: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.board_dir = Path(board_dir)
        self.drive_client = drive_client
        self._dark_mode = settings.theme == "dark"
        self._last_sync_code = "synced" if drive_folder_id else "local_only"
        self._last_sync_detail = ""
        self._dividers: list[QFrame] = []
        self._find_matches: list = []
        self._find_index: int = -1

        self.scene = BoardScene(document, self.board_dir, self)
        self.view = InfiniteCanvasView(self.scene, self)

        self.sync = BoardSyncController(
            board_dir=self.board_dir,
            doc_provider=lambda: self.scene.document,
            drive_client=drive_client,
            drive_folder_id=drive_folder_id,
            debounce_seconds=settings.auto_sync_debounce_sec,
            auto_sync=settings.auto_sync_enabled,
            parent=self,
        )

        base_layout = QVBoxLayout(self)
        base_layout.setContentsMargins(0, 0, 0, 0)
        base_layout.setSpacing(0)

        # Soft-lock warning banner (only shown when a *different* Google account holds the lock)
        self.lock_banner = QFrame()
        self.lock_banner.setObjectName("LockBanner")
        self.lock_banner.setStyleSheet(
            "QFrame#LockBanner { background-color: #FEF3C7; border-bottom: 1px solid #F59E0B; }"
            "QFrame#LockBanner QLabel { color: #92400E; font-size: 13px; font-weight: 500; background: transparent; border: none; }"
        )
        lb_lay = QHBoxLayout(self.lock_banner)
        lb_lay.setContentsMargins(14, 6, 10, 6)
        lb_lay.setSpacing(8)
        self.lock_lbl = QLabel()
        lb_lay.addWidget(self.lock_lbl, 1)
        btn_dismiss_lock = QPushButton("×")
        btn_dismiss_lock.setFixedSize(26, 26)
        btn_dismiss_lock.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dismiss_lock.setStyleSheet(
            "QPushButton { background: transparent; color: #92400E; border: none; border-radius: 13px; "
            "padding: 0px; font-size: 17px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(146, 64, 14, 0.14); }"
        )
        btn_dismiss_lock.clicked.connect(self.lock_banner.hide)
        lb_lay.addWidget(btn_dismiss_lock)
        self.lock_banner.hide()
        base_layout.addWidget(self.lock_banner)

        base_layout.addWidget(self.view, 1)

        dark = self._dark_mode

        # Floating Top-Left Material 3 Action Pill
        self.top_left_pill = QFrame(self.view)
        self.top_left_pill.setObjectName("TopPill")
        _pill_shadow(self.top_left_pill, dark)
        tl_lay = QHBoxLayout(self.top_left_pill)
        tl_lay.setContentsMargins(10, 6, 10, 6)
        tl_lay.setSpacing(4)

        self.btn_undo = self._icon_btn("undo", tr("action.undo"), self.scene.undo_stack.undo, 40)
        tl_lay.addWidget(self.btn_undo)

        self.btn_redo = self._icon_btn("redo", tr("action.redo"), self.scene.undo_stack.redo, 40)
        tl_lay.addWidget(self.btn_redo)

        tl_lay.addWidget(self._divider())

        self.btn_save = self._icon_btn("save", tr("action.save"), self.save_and_sync_now, 40)
        tl_lay.addWidget(self.btn_save)

        self.btn_save_drive = self._icon_btn("cloud_upload", tr("action.save_to_drive"), self.save_to_google_drive, 40)
        self.btn_save_drive.setVisible(not self.sync.is_drive_backed)
        tl_lay.addWidget(self.btn_save_drive)

        self.btn_export = QToolButton()
        self.btn_export.setObjectName("TonalPillBtn")
        self.btn_export.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_export.setIcon(make_tool_icon("export", dark_mode=dark, size=18))
        self.btn_export.setIconSize(QSize(18, 18))
        self.btn_export.setText("Export")
        self.btn_export.setFixedHeight(38)
        self.btn_export.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export.setToolTip(tr("action.export"))
        self.btn_export.clicked.connect(self.open_export_dialog)
        tl_lay.addWidget(self.btn_export)

        tl_lay.addWidget(self._divider())

        # Custom Material 3 Elevated Stack Dropdown for Canvas Background
        self.bg_dropdown = MaterialDropdown(pill_style=True, dark_mode=dark, parent=self.top_left_pill)
        self.bg_dropdown.setMinimumWidth(176)
        self._populate_bg_dropdown()
        self.bg_dropdown.currentIndexChanged.connect(self._on_bg_changed)
        tl_lay.addWidget(self.bg_dropdown)

        # Floating Top-Right Material 3 Status & Zoom Pill
        self.top_right_pill = QFrame(self.view)
        self.top_right_pill.setObjectName("TopPill")
        _pill_shadow(self.top_right_pill, dark)
        tr_lay = QHBoxLayout(self.top_right_pill)
        tr_lay.setContentsMargins(12, 6, 10, 6)
        tr_lay.setSpacing(5)

        self.sync_badge = QToolButton()
        self.sync_badge.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.sync_badge.setIconSize(QSize(15, 15))
        self.sync_badge.setFixedHeight(32)
        self.sync_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_badge.clicked.connect(self.save_and_sync_now)
        tr_lay.addWidget(self.sync_badge)

        tr_lay.addWidget(self._divider())

        self.btn_z_out = self._icon_btn("minus", "Zoom Out", lambda: self.view.zoom_by(1.0 / 1.2), 34, icon_sz=18)
        tr_lay.addWidget(self.btn_z_out)

        self.btn_zoom_lbl = QToolButton()
        self.btn_zoom_lbl.setText("100%")
        self.btn_zoom_lbl.setFixedHeight(34)
        self.btn_zoom_lbl.setMinimumWidth(52)
        self.btn_zoom_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_lbl.setStyleSheet("QToolButton { font-size: 13px; font-weight: 600; border-radius: 17px; padding: 0 6px; }")
        self.btn_zoom_lbl.setToolTip(tr("action.zoom_100"))
        self.btn_zoom_lbl.clicked.connect(lambda: self.view.set_zoom(1.0))
        tr_lay.addWidget(self.btn_zoom_lbl)

        self.btn_z_in = self._icon_btn("plus", "Zoom In", lambda: self.view.zoom_by(1.2), 34, icon_sz=18)
        tr_lay.addWidget(self.btn_z_in)

        self.btn_fit = QToolButton()
        self.btn_fit.setObjectName("TonalPillBtn")
        self.btn_fit.setText("Fit")
        self.btn_fit.setFixedHeight(36)
        self.btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit.setToolTip(tr("action.fit_all"))
        self.btn_fit.clicked.connect(self.view.fit_all)
        tr_lay.addWidget(self.btn_fit)

        tr_lay.addWidget(self._divider())

        self.btn_find = self._icon_btn("search", "Find Text (Ctrl+F)", self.open_find_bar, 38, icon_sz=19)
        tr_lay.addWidget(self.btn_find)

        self.btn_minimap = self._icon_btn("minimap", tr("action.minimap"), self._toggle_drawer, 38, checkable=True)
        tr_lay.addWidget(self.btn_minimap)

        # Contextual selection bar, Floating Find bar & Floating bottom tool dock
        self.context_bar = ContextSelectionBar(self.scene, dark_mode=dark, parent=self.view)
        self.find_bar = FloatingFindBar(dark_mode=dark, parent=self.view)
        self.tool_dock = FloatingToolDock(dark_mode=dark, parent=self.view)
        self.drawer = MinimapFrameDrawer(self.scene, self.view, self.view)
        self.drawer.hide()

        # Connect signals
        self.find_bar.query_changed.connect(self._on_find_query)
        self.find_bar.find_next_requested.connect(self.find_next)
        self.find_bar.find_prev_requested.connect(self.find_prev)
        self.find_bar.closed.connect(self._on_find_closed)

        self.tool_dock.tool_selected.connect(self.view.set_tool)
        self.tool_dock.ruler_toggled.connect(self._on_ruler_toggled)
        self.tool_dock.insert_image_clicked.connect(self.pick_and_insert_images)
        self.tool_dock.insert_pdf_clicked.connect(self.pick_and_insert_pdf)
        self.tool_dock.ink_color_changed.connect(self._on_ink_color_changed)
        self.tool_dock.ink_width_changed.connect(self._on_ink_width_changed)

        self.view.tool_changed.connect(self.tool_dock.set_active_tool)
        self.view.zoom_changed.connect(self._on_zoom_changed)
        self.view.pdf_files_dropped.connect(self._on_pdf_files_dropped)
        self.view.inline_style_changed.connect(self.context_bar.sync_inline_style_buttons)

        self.scene.selection_changed_custom.connect(self._on_selection_changed)
        self.scene.document_changed.connect(self._on_document_changed)
        self.scene.frames_changed.connect(self.drawer.refresh)

        self.drawer.frame_selected.connect(self._jump_to_frame)
        self.drawer.add_preset_frame.connect(self._add_preset_frame)

        self.sync.status_changed.connect(self._update_sync_badge)
        self.sync.conflict_detected.connect(self._on_conflict_detected)
        self.sync.document_replaced.connect(self._on_remote_document_replaced)
        self.sync.lock_warning.connect(self._on_lock_warning)

        self._update_sync_badge("synced" if self.sync.is_drive_backed else "local_only", "")
        if self.sync.is_drive_backed:
            self.sync.check_soft_lock_async()

    def _icon_btn(
        self, icon_name: str, tooltip: str, slot, btn_size: int = 40, icon_sz: int = 20, checkable: bool = False
    ) -> QToolButton:
        btn = QToolButton()
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedSize(btn_size, btn_size)
        btn.setIcon(make_tool_icon(icon_name, dark_mode=self._dark_mode, size=icon_sz))
        btn.setIconSize(QSize(icon_sz, icon_sz))
        btn.setStyleSheet(f"QToolButton {{ border-radius: {btn_size // 2}px; }}")
        btn.setToolTip(tooltip)
        btn.clicked.connect(slot)
        return btn

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFixedSize(1, 22)
        line.setStyleSheet(f"background-color: {'#686F7A' if self._dark_mode else '#C9D3E2'}; border: none;")
        self._dividers.append(line)
        return line

    def _populate_bg_dropdown(self) -> None:
        self.bg_dropdown.blockSignals(True)
        self.bg_dropdown.clear()
        for key in CANVAS_BACKGROUNDS:
            self.bg_dropdown.addItem(tr(f"bg.{key}"), key, icon=make_bg_chip_icon(key, size=18))
        idx = self.bg_dropdown.findData(self.scene.document.background)
        if idx >= 0:
            self.bg_dropdown.setCurrentIndex(idx)
        self.bg_dropdown.blockSignals(False)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reposition_overlays()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._reposition_overlays()

    def _reposition_overlays(self) -> None:
        vw = self.view.width()
        vh = self.view.height()
        margin = 16

        self.top_left_pill.adjustSize()
        self.top_left_pill.move(margin, margin)

        self.top_right_pill.adjustSize()
        self.top_right_pill.move(max(margin, vw - self.top_right_pill.width() - margin), margin)

        self.find_bar.adjustSize()
        fb_y = margin + self.top_right_pill.height() + 10
        self.find_bar.move(max(margin, vw - self.find_bar.width() - margin), fb_y)

        self.context_bar.adjustSize()
        cx = max(margin, (vw - self.context_bar.width()) // 2)
        self.context_bar.move(cx, margin + self.top_left_pill.height() + 12)

        self.tool_dock.adjustSize()
        dx = max(margin, (vw - self.tool_dock.width()) // 2)
        dy = max(margin, vh - self.tool_dock.height() - margin)
        self.tool_dock.move(dx, dy)

        if self.drawer.isVisible():
            top_y = (fb_y + self.find_bar.height() + 10) if self.find_bar.isVisible() else (margin + self.top_right_pill.height() + 12)
            drawer_h = max(240, dy - top_y - 12)
            self.drawer.setGeometry(vw - self.drawer.width() - margin, top_y, self.drawer.width(), drawer_h)

    # ------------------------------------------------------------------
    # Ctrl+F Quick Find, Highlight & Auto-Zoom
    # ------------------------------------------------------------------

    def open_find_bar(self) -> None:
        self.find_bar.open_and_focus()
        self._reposition_overlays()
        q = self.find_bar.query()
        if q:
            self._on_find_query(q)

    def _on_find_query(self, query: str) -> None:
        self.find_bar._debounce.stop()
        if not query:
            self._find_matches = []
            self._find_index = -1
            self.scene.clear_find_highlights()
            self.find_bar.set_match_status(0, -1, has_query=False)
            self._reposition_overlays()
            return
        self._find_matches = self.scene.search_text(query)
        if self._find_matches:
            self._find_index = 0
            self.scene.set_find_highlights(self._find_matches, 0)
            self.find_bar.set_match_status(len(self._find_matches), 0, has_query=True)
            self.view.focus_find_rect(self._find_matches[0].bounding_rect)
        else:
            self._find_index = -1
            self.scene.clear_find_highlights()
            self.find_bar.set_match_status(0, -1, has_query=True)
        self._reposition_overlays()

    def find_next(self) -> None:
        if not self._find_matches:
            q = self.find_bar.query()
            if q:
                self._on_find_query(q)
            return
        self._find_index = (self._find_index + 1) % len(self._find_matches)
        self.scene.set_find_highlights(self._find_matches, self._find_index)
        self.find_bar.set_match_status(len(self._find_matches), self._find_index, has_query=True)
        self.view.focus_find_rect(self._find_matches[self._find_index].bounding_rect)
        self._reposition_overlays()

    def find_prev(self) -> None:
        if not self._find_matches:
            q = self.find_bar.query()
            if q:
                self._on_find_query(q)
            return
        self._find_index = (self._find_index - 1) % len(self._find_matches)
        self.scene.set_find_highlights(self._find_matches, self._find_index)
        self.find_bar.set_match_status(len(self._find_matches), self._find_index, has_query=True)
        self.view.focus_find_rect(self._find_matches[self._find_index].bounding_rect)
        self._reposition_overlays()

    def _on_find_closed(self) -> None:
        self._find_matches = []
        self._find_index = -1
        self.scene.clear_find_highlights()
        self._reposition_overlays()
        self.view.setFocus()

    def set_drive_client(self, client: DriveClient | None) -> None:
        self.drive_client = client
        if client and self.sync.drive_folder_id:
            self.sync.bind_drive(
                client,
                self.sync.drive_folder_id,
                self.sync.remote_file_id,
                self.sync.last_modified_time,
            )
            self._update_sync_badge("synced", "")
            self.sync.poll_remote_async()

    def _on_remote_document_replaced(self, doc: BoardDocument) -> None:
        self.scene.replace_document(doc, emit_changed=False)
        if self.drawer.isVisible():
            self.drawer.refresh()

    def rename_board(self, new_name: str) -> None:
        cleaned = new_name.strip()
        if not cleaned or cleaned == self.scene.document.name:
            return
        self.scene.document.name = cleaned
        self.scene.document.touch()
        self.title_changed.emit(cleaned)
        self.sync.mark_dirty()
        if self.sync.is_drive_backed and self.drive_client:
            try:
                self.drive_client.rename_board_folder(self.sync.drive_folder_id, cleaned)
            except Exception:
                pass

    def _on_document_changed(self) -> None:
        if self.drawer.isVisible():
            self.drawer.refresh()
        self.sync.mark_dirty()

    def _on_selection_changed(self, items) -> None:
        self.context_bar.update_for_selection(items)
        self._reposition_overlays()

    def _on_zoom_changed(self, z: float) -> None:
        self.btn_zoom_lbl.setText(f"{int(round(z * 100))}%")
        if self.drawer.isVisible():
            self.drawer.minimap.update()

    def _on_ruler_toggled(self) -> None:
        vis = self.view.toggle_ruler()
        self.tool_dock.btn_ruler.setChecked(vis)

    def _on_ink_color_changed(self, hex_col: str) -> None:
        if self.view.current_tool == "highlighter":
            self.view.highlighter_color = hex_col
        else:
            self.view.ink_color = hex_col
            self.view.shape_stroke_color = hex_col

    def _on_ink_width_changed(self, width: float) -> None:
        if self.view.current_tool == "highlighter":
            self.view.highlighter_width = max(8.0, width * 2.0)
        else:
            self.view.ink_width = width
            self.view.shape_stroke_width = max(1.0, width)

    def _on_bg_changed(self) -> None:
        key = str(self.bg_dropdown.currentData() or "dot_grid")
        self.scene.document.background = key
        self.view.resetCachedContent()
        self.view.viewport().update()
        if self.drawer.isVisible():
            self.drawer.minimap.update()
        self.sync.mark_dirty()

    def _toggle_drawer(self) -> None:
        self.drawer.setVisible(self.btn_minimap.isChecked())
        if self.drawer.isVisible():
            self.drawer.refresh()
        self._reposition_overlays()

    def _jump_to_frame(self, frame_id: str) -> None:
        f = self.scene.document.get_item(frame_id)
        if f and not f.deleted:
            self.view.fit_rect(QRectF(f.x, f.y, f.width, f.height), padding=48.0)

    def _add_preset_frame(self, preset_name: str, w: float, h: float) -> None:
        center = self.view.mapToScene(self.view.viewport().rect().center())
        idx = len(self.scene.document.frames()) + 1
        item = BoardItem(
            kind="frame",
            x=center.x() - w * 0.5,
            y=center.y() - h * 0.5,
            width=w,
            height=h,
            z_index=self.scene.document.next_z_index(is_frame=True),
            data={
                "title": f"Frame {idx} ({preset_name})",
                "preset": preset_name,
                "bg_color": "#FFFFFF",
                "border_color": "#1A73E8",
                "order": idx,
            },
        )
        self.scene.push_add_command([item], f"Add {preset_name} Frame")
        self.view.fit_rect(QRectF(item.x, item.y, item.width, item.height), padding=60.0)

    # ------------------------------------------------------------------
    # Insert Images & Multi-Page PDFs
    # ------------------------------------------------------------------

    def pick_and_insert_images(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("tool.insert_image"),
            self.settings.last_local_dir,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)",
        )
        if not files:
            return
        self.settings.last_local_dir = str(Path(files[0]).parent)
        self.settings.save()
        center = self.view.mapToScene(self.view.viewport().rect().center())
        offset = 0.0
        for f in files:
            self.scene.insert_image_file(Path(f), QPointF(center.x() + offset, center.y() + offset))
            offset += 42.0

    def pick_and_insert_pdf(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("tool.insert_pdf"),
            self.settings.last_local_dir,
            "PDF Drawings (*.pdf)",
        )
        if not files:
            return
        self.settings.last_local_dir = str(Path(files[0]).parent)
        self.settings.save()
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self._on_pdf_files_dropped([Path(f) for f in files], center)

    def _on_pdf_files_dropped(self, pdf_paths: list[Path], scene_pos: QPointF) -> None:
        cur_y = scene_pos.y()
        for pdf_path in pdf_paths:
            try:
                dlg = PdfPagePickerDialog(pdf_path, self)
                if dlg.exec() == PdfPagePickerDialog.DialogCode.Accepted:
                    pages = dlg.selected_page_indices()
                    if pages:
                        self.scene.insert_pdf_pages(
                            pdf_path=pdf_path,
                            page_indices=pages,
                            scene_pos=QPointF(scene_pos.x(), cur_y),
                            layout=dlg.selected_layout(),
                            lock_items=dlg.lock_after_insert(),
                        )
                        cur_y += 720.0
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), f"{pdf_path.name}:\n{exc}")

    # ------------------------------------------------------------------
    # Save, Sync, Conflict Resolution, and Export
    # ------------------------------------------------------------------

    def save_and_sync_now(self) -> None:
        if self.sync._local_dirty or self.sync._dirty_pending or not self.sync.is_drive_backed:
            try:
                self.scene.render_thumbnail(self.board_dir / THUMBNAIL_NAME)
            except Exception:
                pass
        self.sync.pull_and_sync_now()

    def save_to_google_drive(self) -> None:
        if not self.drive_client:
            QMessageBox.information(self, tr("common.info"), tr("home.drive_not_connected"))
            return
        dlg = DriveFolderPickerDialog(
            self.drive_client,
            self.scene.document.name,
            default_root_name=self.settings.default_drive_root_name,
            parent=self,
        )
        if dlg.exec() != DriveFolderPickerDialog.DialogCode.Accepted:
            return
        try:
            board_name = dlg.board_name()
            self.scene.document.name = board_name
            self.title_changed.emit(board_name)
            folder = self.drive_client.create_board_folder(board_name, parent_id=dlg.current_folder_id())
            save_board_package(self.board_dir, self.scene.document)
            self.scene.render_thumbnail(self.board_dir / THUMBNAIL_NAME)
            self.sync.bind_drive(self.drive_client, folder.file_id)
            self.btn_save_drive.setVisible(False)
            self.sync.sync_now(force_overwrite=True)
            self.bound_to_drive.emit(board_name, folder.file_id, str(self.board_dir))
        except Exception as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))

    def _update_sync_badge(self, code: str, detail: str) -> None:
        self._last_sync_code = code
        self._last_sync_detail = detail
        if self._dark_mode:
            colors = {
                "local_only": ("#595F69", "#E2E7F0"),
                "saved_local": ("#2B4F3C", "#8BD8A4"),
                "pending": ("#574A24", "#FDE047"),
                "syncing": ("#2B5E94", "#E0F0FF"),
                "synced": ("#2B4F3C", "#8BD8A4"),
                "offline": ("#5A3C24", "#FDBA74"),
                "conflict": ("#5F2D2D", "#FCA5A5"),
                "error": ("#5F2D2D", "#FCA5A5"),
            }
        else:
            colors = {
                "local_only": ("#E8EDF5", "#444D5C"),
                "saved_local": ("#DCEFE2", "#137333"),
                "pending": ("#FEF3C7", "#92400E"),
                "syncing": ("#D0E1FC", "#08306B"),
                "synced": ("#DCEFE2", "#137333"),
                "offline": ("#FFEDD5", "#9A3412"),
                "conflict": ("#FADBD8", "#B91C1C"),
                "error": ("#FADBD8", "#B91C1C"),
            }
        bg, fg = colors.get(code, ("#E8EDF5", "#444D5C"))
        self.sync_badge.setIcon(make_tool_icon("sync", dark_mode=self._dark_mode, size=15, color_override=fg))
        self.sync_badge.setText(tr(f"sync.{code}"))
        tip = detail or (
            "Click to sync & pull latest changes from Google Drive (Ctrl+S)"
            if self.sync.is_drive_backed
            else "Click to save local board (Ctrl+S)"
        )
        self.sync_badge.setToolTip(tip)
        self.sync_badge.setStyleSheet(
            f"QToolButton {{ background-color: {bg}; color: {fg}; font-size: 12px; font-weight: 600; "
            f"padding: 4px 12px 4px 10px; border-radius: 16px; border: 1px solid transparent; }}"
            f"QToolButton:hover {{ border: 1px solid {fg}; }}"
        )
        self.sync_badge.adjustSize()
        self._reposition_overlays()

    def _on_lock_warning(self, lock_info: dict) -> None:
        self.lock_lbl.setText(
            tr(
                "sync.locked_by",
                user=lock_info.get("user_email", "Unknown"),
                machine=lock_info.get("machine_name", "PC"),
            )
        )
        self.lock_banner.show()

    def _on_conflict_detected(
        self,
        local_doc: BoardDocument,
        remote_doc: BoardDocument,
        base_doc: BoardDocument | None,
        remote_fid: str,
        remote_mod: str,
    ) -> None:
        dlg = ConflictResolutionDialog(local_doc, remote_doc, self)
        if dlg.exec() != ConflictResolutionDialog.DialogCode.Accepted:
            return
        if dlg.choice == "merge":
            self.sync.resolve_smart_merge(local_doc, remote_doc, base_doc, remote_mod)
        elif dlg.choice == "keep_local":
            self.sync.resolve_keep_local(remote_doc, remote_mod)
        elif dlg.choice == "keep_remote":
            self.sync.resolve_keep_remote(local_doc, remote_doc, remote_mod)

    def open_export_dialog(self) -> None:
        has_sel = len(self.scene.selected_board_items()) > 0
        dlg = ExportDialog(self.scene.document, has_selection=has_sel, dark_mode=self._dark_mode, parent=self)
        if dlg.exec() != ExportDialog.DialogCode.Accepted:
            return

        fmt = dlg.selected_format()
        scope = dlg.selected_scope()
        frame_ids = dlg.selected_frame_ids() if scope == "frames" else None
        include_bg = dlg.include_background()
        default_name = self.scene.document.name or "ArchBoard"

        if fmt == "pdf":
            out_str, _ = QFileDialog.getSaveFileName(
                self, tr("export.title"), f"{default_name}.pdf", "Vector PDF (*.pdf)"
            )
            if not out_str:
                return
            try:
                regions = resolve_export_regions(
                    self.scene,
                    scope=scope,
                    viewport_rect=self.view.visible_scene_rect(),
                    frame_ids=frame_ids,
                )
                out_path = export_to_vector_pdf(
                    self.scene.document,
                    self.scene.asset_store,
                    Path(out_str),
                    regions=regions,
                    include_background=include_bg,
                )
                QMessageBox.information(self, tr("common.info"), tr("export.success", path=str(out_path)))
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), str(exc))

        elif fmt == "png":
            out_str, _ = QFileDialog.getSaveFileName(
                self, tr("export.title"), f"{default_name}.png", "PNG Image (*.png)"
            )
            if not out_str:
                return
            try:
                written = export_to_png(
                    self.scene,
                    Path(out_str),
                    scope=scope,
                    viewport_rect=self.view.visible_scene_rect(),
                    frame_ids=frame_ids,
                    scale=dlg.png_scale(),
                    include_background=include_bg,
                )
                QMessageBox.information(
                    self, tr("common.info"), tr("export.success", path="\n".join(str(p) for p in written))
                )
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), str(exc))

        elif fmt == "wboard":
            out_str, _ = QFileDialog.getSaveFileName(
                self, tr("export.title"), f"{default_name}.wboard", "ArchBoard Package (*.wboard)"
            )
            if not out_str:
                return
            try:
                self.scene.render_thumbnail(self.board_dir / THUMBNAIL_NAME)
                out_path = export_board_wboard(self.board_dir, Path(out_str), self.scene.document)
                QMessageBox.information(self, tr("common.info"), tr("export.success", path=str(out_path)))
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), str(exc))

    def cleanup_before_close(self) -> None:
        self.view.cancel_active_interactions()
        try:
            self.scene.render_thumbnail(self.board_dir / THUMBNAIL_NAME)
        except Exception:
            pass
        self.sync.flush_local_save(force=True)
        if self.sync.is_drive_backed:
            self.sync.sync_now()
            self.sync.release_soft_lock()
        self.sync.shutdown()

    def apply_theme_and_language(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        _pill_shadow(self.top_left_pill, dark_mode)
        _pill_shadow(self.top_right_pill, dark_mode)
        div_col = "#686F7A" if dark_mode else "#C9D3E2"
        for d in self._dividers:
            d.setStyleSheet(f"background-color: {div_col}; border: none;")

        self.btn_undo.setIcon(make_tool_icon("undo", dark_mode=dark_mode, size=20))
        self.btn_redo.setIcon(make_tool_icon("redo", dark_mode=dark_mode, size=20))
        self.btn_save.setIcon(make_tool_icon("save", dark_mode=dark_mode, size=20))
        self.btn_save_drive.setIcon(make_tool_icon("cloud_upload", dark_mode=dark_mode, size=20))
        self.btn_export.setIcon(make_tool_icon("export", dark_mode=dark_mode, size=18))
        self.btn_z_out.setIcon(make_tool_icon("minus", dark_mode=dark_mode, size=18))
        self.btn_z_in.setIcon(make_tool_icon("plus", dark_mode=dark_mode, size=18))
        self.btn_find.setIcon(make_tool_icon("search", dark_mode=dark_mode, size=19))
        self.btn_minimap.setIcon(make_tool_icon("minimap", dark_mode=dark_mode, size=20))

        self.btn_undo.setToolTip(tr("action.undo"))
        self.btn_redo.setToolTip(tr("action.redo"))
        self.btn_save.setToolTip(tr("action.save"))
        self.btn_save_drive.setToolTip(tr("action.save_to_drive"))
        self.btn_export.setToolTip(tr("action.export"))
        self.btn_fit.setToolTip(tr("action.fit_all"))
        self.btn_minimap.setToolTip(tr("action.minimap"))

        self.bg_dropdown.refresh_theme(dark_mode)
        self._populate_bg_dropdown()
        self.find_bar.refresh_theme(dark_mode)
        self.tool_dock.refresh_theme(dark_mode)
        self.tool_dock.retranslate()
        self.context_bar.refresh_theme(dark_mode)
        self.context_bar.retranslate()
        self.drawer.retranslate()
        self._update_sync_badge(self._last_sync_code, self._last_sync_detail)
        self._reposition_overlays()
