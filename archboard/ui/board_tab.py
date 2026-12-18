"""BoardTab — Full-bleed Infinite Canvas workspace with floating pills, minimap, export, and Drive sync."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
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
from archboard.ui.icons import make_tool_icon
from archboard.ui.minimap import MinimapFrameDrawer
from archboard.ui.pdf_picker import PdfPagePickerDialog
from archboard.ui.toolbars import ContextSelectionBar, FloatingToolDock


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

        # Core scene + infinite view
        self.scene = BoardScene(document, self.board_dir, self)
        self.view = InfiniteCanvasView(self.scene, self)

        # Sync controller (offline-first local save + optional Google Drive 2-way sync)
        self.sync = BoardSyncController(
            board_dir=self.board_dir,
            doc_provider=lambda: self.scene.document,
            drive_client=drive_client,
            drive_folder_id=drive_folder_id,
            debounce_seconds=settings.auto_sync_debounce_sec,
            auto_sync=settings.auto_sync_enabled,
            parent=self,
        )

        # Main full-bleed layout
        base_layout = QVBoxLayout(self)
        base_layout.setContentsMargins(0, 0, 0, 0)
        base_layout.setSpacing(0)

        # Soft-lock warning bar (hidden unless another user/PC holds an active lock)
        self.lock_banner = QFrame()
        self.lock_banner.setStyleSheet(
            "background-color: #FEF3C7; color: #92400E; border-bottom: 1px solid #F59E0B; padding: 6px 12px;"
        )
        lb_lay = QHBoxLayout(self.lock_banner)
        lb_lay.setContentsMargins(10, 4, 10, 4)
        self.lock_lbl = QLabel()
        lb_lay.addWidget(self.lock_lbl, 1)
        btn_dismiss_lock = QPushButton("×")
        btn_dismiss_lock.setFixedSize(24, 24)
        btn_dismiss_lock.clicked.connect(self.lock_banner.hide)
        lb_lay.addWidget(btn_dismiss_lock)
        self.lock_banner.hide()
        base_layout.addWidget(self.lock_banner)

        base_layout.addWidget(self.view, 1)

        dark = settings.theme == "dark"

        # Floating Top-Left Action Pill
        self.top_left_pill = QFrame(self.view)
        self.top_left_pill.setObjectName("TopPill")
        tl_lay = QHBoxLayout(self.top_left_pill)
        tl_lay.setContentsMargins(8, 5, 8, 5)
        tl_lay.setSpacing(4)

        self.btn_undo = QToolButton()
        self.btn_undo.setIcon(make_tool_icon("undo", dark_mode=dark))
        self.btn_undo.setToolTip(tr("action.undo"))
        self.btn_undo.clicked.connect(self.scene.undo_stack.undo)
        tl_lay.addWidget(self.btn_undo)

        self.btn_redo = QToolButton()
        self.btn_redo.setIcon(make_tool_icon("redo", dark_mode=dark))
        self.btn_redo.setToolTip(tr("action.redo"))
        self.btn_redo.clicked.connect(self.scene.undo_stack.redo)
        tl_lay.addWidget(self.btn_redo)

        self.btn_save = QToolButton()
        self.btn_save.setText("💾")
        self.btn_save.setToolTip(tr("action.save"))
        self.btn_save.clicked.connect(self.save_and_sync_now)
        tl_lay.addWidget(self.btn_save)

        self.btn_save_drive = QToolButton()
        self.btn_save_drive.setText("☁↑")
        self.btn_save_drive.setToolTip(tr("action.save_to_drive"))
        self.btn_save_drive.clicked.connect(self.save_to_google_drive)
        self.btn_save_drive.setVisible(not self.sync.is_drive_backed)
        tl_lay.addWidget(self.btn_save_drive)

        self.btn_export = QToolButton()
        self.btn_export.setText("⤓ Export")
        self.btn_export.setToolTip(tr("action.export"))
        self.btn_export.clicked.connect(self.open_export_dialog)
        tl_lay.addWidget(self.btn_export)

        self.bg_combo = QComboBox()
        self.bg_combo.setMaximumWidth(150)
        for key in CANVAS_BACKGROUNDS:
            self.bg_combo.addItem(tr(f"bg.{key}"), key)
        bg_idx = self.bg_combo.findData(self.scene.document.background)
        if bg_idx >= 0:
            self.bg_combo.setCurrentIndex(bg_idx)
        self.bg_combo.currentIndexChanged.connect(self._on_bg_changed)
        tl_lay.addWidget(self.bg_combo)

        # Floating Top-Right Status & Zoom Pill
        self.top_right_pill = QFrame(self.view)
        self.top_right_pill.setObjectName("TopPill")
        tr_lay = QHBoxLayout(self.top_right_pill)
        tr_lay.setContentsMargins(10, 5, 10, 5)
        tr_lay.setSpacing(6)

        self.sync_badge = QLabel()
        self.sync_badge.setStyleSheet("font-weight: 600; padding: 2px 8px; border-radius: 8px;")
        tr_lay.addWidget(self.sync_badge)

        btn_z_out = QToolButton()
        btn_z_out.setText("−")
        btn_z_out.clicked.connect(lambda: self.view.zoom_by(1.0 / 1.2))
        tr_lay.addWidget(btn_z_out)

        self.btn_zoom_lbl = QToolButton()
        self.btn_zoom_lbl.setText("100%")
        self.btn_zoom_lbl.setToolTip(tr("action.zoom_100"))
        self.btn_zoom_lbl.clicked.connect(lambda: self.view.set_zoom(1.0))
        tr_lay.addWidget(self.btn_zoom_lbl)

        btn_z_in = QToolButton()
        btn_z_in.setText("+")
        btn_z_in.clicked.connect(lambda: self.view.zoom_by(1.2))
        tr_lay.addWidget(btn_z_in)

        self.btn_fit = QToolButton()
        self.btn_fit.setText("Fit")
        self.btn_fit.setToolTip(tr("action.fit_all"))
        self.btn_fit.clicked.connect(self.view.fit_all)
        tr_lay.addWidget(self.btn_fit)

        self.btn_minimap = QToolButton()
        self.btn_minimap.setText("🗺")
        self.btn_minimap.setCheckable(True)
        self.btn_minimap.setToolTip(tr("action.minimap"))
        self.btn_minimap.clicked.connect(self._toggle_drawer)
        tr_lay.addWidget(self.btn_minimap)

        # Contextual selection bar & Floating bottom tool dock
        self.context_bar = ContextSelectionBar(self.scene, self.view)
        self.tool_dock = FloatingToolDock(dark_mode=dark, parent=self.view)
        self.drawer = MinimapFrameDrawer(self.scene, self.view, self.view)
        self.drawer.hide()

        # Connect signals
        self.tool_dock.tool_selected.connect(self.view.set_tool)
        self.tool_dock.ruler_toggled.connect(self._on_ruler_toggled)
        self.tool_dock.insert_image_clicked.connect(self.pick_and_insert_images)
        self.tool_dock.insert_pdf_clicked.connect(self.pick_and_insert_pdf)
        self.tool_dock.ink_color_changed.connect(self._on_ink_color_changed)
        self.tool_dock.ink_width_changed.connect(self._on_ink_width_changed)

        self.view.tool_changed.connect(self.tool_dock.set_active_tool)
        self.view.zoom_changed.connect(self._on_zoom_changed)
        self.view.pdf_files_dropped.connect(self._on_pdf_files_dropped)

        self.scene.selection_changed_custom.connect(self._on_selection_changed)
        self.scene.document_changed.connect(self._on_document_changed)
        self.scene.frames_changed.connect(self.drawer.refresh)

        self.drawer.frame_selected.connect(self._jump_to_frame)
        self.drawer.add_preset_frame.connect(self._add_preset_frame)

        self.sync.status_changed.connect(self._update_sync_badge)
        self.sync.conflict_detected.connect(self._on_conflict_detected)
        self.sync.document_replaced.connect(self.scene.replace_document)
        self.sync.lock_warning.connect(self._on_lock_warning)

        self._update_sync_badge("synced" if self.sync.is_drive_backed else "local_only", "")
        if self.sync.is_drive_backed:
            self.sync.check_soft_lock_async()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reposition_overlays()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._reposition_overlays()

    def _reposition_overlays(self) -> None:
        vw = self.view.width()
        vh = self.view.height()
        margin = 14

        self.top_left_pill.adjustSize()
        self.top_left_pill.move(margin, margin)

        self.top_right_pill.adjustSize()
        self.top_right_pill.move(max(margin, vw - self.top_right_pill.width() - margin), margin)

        self.context_bar.adjustSize()
        cx = max(margin, (vw - self.context_bar.width()) // 2)
        self.context_bar.move(cx, margin + self.top_left_pill.height() + 8)

        self.tool_dock.adjustSize()
        dx = max(margin, (vw - self.tool_dock.width()) // 2)
        dy = max(margin, vh - self.tool_dock.height() - margin)
        self.tool_dock.move(dx, dy)

        if self.drawer.isVisible():
            top_y = margin + self.top_right_pill.height() + 10
            drawer_h = max(260, dy - top_y - 10)
            self.drawer.setGeometry(vw - self.drawer.width() - margin, top_y, self.drawer.width(), drawer_h)

    def set_drive_client(self, client: DriveClient | None) -> None:
        self.drive_client = client
        if client and self.sync.drive_folder_id:
            self.sync.drive_client = client
            self._update_sync_badge("synced", "")

    def _on_document_changed(self) -> None:
        self.drawer.refresh()
        self.sync.mark_dirty()

    def _on_selection_changed(self, items) -> None:
        self.context_bar.update_for_selection(items)
        self._reposition_overlays()

    def _on_zoom_changed(self, z: float) -> None:
        self.btn_zoom_lbl.setText(f"{int(round(z * 100))}%")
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
        key = str(self.bg_combo.currentData() or "dot_grid")
        self.scene.document.background = key
        self.view.viewport().update()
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
                "border_color": "#3B82F6",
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
        try:
            self.scene.render_thumbnail(self.board_dir / THUMBNAIL_NAME)
        except Exception:
            pass
        self.sync.sync_now()

    def save_to_google_drive(self) -> None:
        if not self.drive_client:
            QMessageBox.information(self, tr("common.info"), tr("home.drive_not_connected"))
            return
        dlg = DriveFolderPickerDialog(self.drive_client, self.scene.document.name, self)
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
        colors = {
            "local_only": ("#E2E8F0", "#334155"),
            "saved_local": ("#DCFCE7", "#166534"),
            "pending": ("#FEF9C3", "#854D0E"),
            "syncing": ("#DBEAFE", "#1D4ED8"),
            "synced": ("#DCFCE7", "#15803D"),
            "offline": ("#FFEDD5", "#9A3412"),
            "conflict": ("#FEE2E2", "#B91C1C"),
            "error": ("#FEE2E2", "#B91C1C"),
        }
        bg, fg = colors.get(code, ("#E2E8F0", "#334155"))
        self.sync_badge.setText(tr(f"sync.{code}"))
        self.sync_badge.setToolTip(detail or tr(f"sync.{code}"))
        self.sync_badge.setStyleSheet(
            f"background-color: {bg}; color: {fg}; font-weight: 600; padding: 3px 10px; border-radius: 9px;"
        )
        self._reposition_overlays()

    def _on_lock_warning(self, lock_info: dict) -> None:
        self.lock_lbl.setText(
            "⚠️ "
            + tr(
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
        dlg = ExportDialog(self.scene.document, has_selection=has_sel, parent=self)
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
        try:
            self.scene.render_thumbnail(self.board_dir / THUMBNAIL_NAME)
        except Exception:
            pass
        save_board_package(self.board_dir, self.scene.document)
        if self.sync.is_drive_backed:
            self.sync.sync_now()
            self.sync.release_soft_lock()

    def apply_theme_and_language(self, dark_mode: bool) -> None:
        self.tool_dock.refresh_theme(dark_mode)
        self.tool_dock.retranslate()
        self.btn_undo.setIcon(make_tool_icon("undo", dark_mode=dark_mode))
        self.btn_redo.setIcon(make_tool_icon("redo", dark_mode=dark_mode))
        self.btn_undo.setToolTip(tr("action.undo"))
        self.btn_redo.setToolTip(tr("action.redo"))
        self.btn_save.setToolTip(tr("action.save"))
        self.btn_save_drive.setToolTip(tr("action.save_to_drive"))
        self.btn_export.setToolTip(tr("action.export"))
        self.btn_fit.setToolTip(tr("action.fit_all"))
        self.btn_minimap.setToolTip(tr("action.minimap"))
        self.drawer.retranslate()
        self._reposition_overlays()
