"""BoardScene managing BoardDocument, QGraphicsItems, Undo/Redo, assets, and connectors."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QUndoStack
from PySide6.QtWidgets import QGraphicsScene

from archboard.canvas.items import (
    BaseBoardGraphicsItem,
    ConnectorGraphicsItem,
    PdfPageGraphicsItem,
    create_graphics_item,
)
from archboard.canvas.ruler import RulerGraphicsItem
from archboard.core.asset_store import AssetStore
from archboard.core.models import BoardDocument, BoardItem, new_id, utc_now_iso
from archboard.core.pdf_renderer import PdfLodCache, inspect_pdf_pages
from archboard.core.undo import (
    AddItemsCommand,
    DeleteItemsCommand,
    ModifyItemsCommand,
    ReplaceItemsCommand,
)
from archboard.themes import CANVAS_BACKGROUNDS


# Huge logical scene bounds simulating an infinite canvas
INFINITE_EXTENT = 400_000.0


class BoardScene(QGraphicsScene):
    """Scene synchronized with a `BoardDocument` and `QUndoStack`."""

    document_changed = Signal()
    frames_changed = Signal()
    selection_changed_custom = Signal(list)  # list[BaseBoardGraphicsItem]

    def __init__(
        self,
        document: BoardDocument,
        board_dir: Path,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setSceneRect(-INFINITE_EXTENT, -INFINITE_EXTENT, INFINITE_EXTENT * 2, INFINITE_EXTENT * 2)

        self.document = document
        self.board_dir = Path(board_dir)
        self.asset_store = AssetStore(self.board_dir)
        self.pdf_cache = PdfLodCache(max_entries=48, parent=self)
        self.pdf_cache.page_ready.connect(self._on_pdf_lod_ready)

        self.undo_stack = QUndoStack(self)
        self.graphics_items: dict[str, BaseBoardGraphicsItem] = {}
        self._connector_ids: set[str] = set()
        self._align_guides: list[tuple[str, float, float, float, str]] = []

        self.ruler = RulerGraphicsItem()
        self.ruler.setVisible(False)
        self.addItem(self.ruler)

        self.selectionChanged.connect(self._emit_selection_changed)
        self.rebuild_from_document()

    def set_alignment_guides(self, guides: list[tuple[str, float, float, float, str]]) -> None:
        self._align_guides = guides
        self.update()

    def clear_alignment_guides(self) -> None:
        if self._align_guides:
            self._align_guides = []
            self.update()

    def compute_alignment_snap(
        self,
        moving_ids: set[str],
        proposed_rect: QRectF,
        threshold: float = 8.0,
    ) -> tuple[float, float, list[tuple[str, float, float, float, str]]]:
        """Compute outer-edge and horizontal/vertical center-line snap deltas and guide lines.

        Aligns strictly against:
        - Outer bounding box edges (left, right, top, bottom)
        - Horizontal & vertical center lines (centerX, centerY)
        """
        ml, mt = proposed_rect.left(), proposed_rect.top()
        mr, mb = proposed_rect.right(), proposed_rect.bottom()
        mcx, mcy = proposed_rect.center().x(), proposed_rect.center().y()

        best_dx_abs = threshold + 1.0
        best_dx = 0.0
        best_x_guide: tuple[str, float, float, float, str] | None = None

        best_dy_abs = threshold + 1.0
        best_dy = 0.0
        best_y_guide: tuple[str, float, float, float, str] | None = None

        margin = 28.0
        for iid, gitem in self.graphics_items.items():
            if iid in moving_ids or gitem.model.deleted or gitem.model.kind == "connector":
                continue
            b = gitem.model.bounding_rect()
            ol, ot, or_, ob = b[0], b[1], b[2], b[3]
            ocx = (ol + or_) * 0.5
            ocy = (ot + ob) * 0.5

            # Vertical guide lines (X alignment: outer edges + vertical center line)
            x_candidates = (
                (ml, ol, "edge"),
                (ml, or_, "edge"),
                (mr, or_, "edge"),
                (mr, ol, "edge"),
                (mcx, ocx, "center"),
            )
            for cur_x, tgt_x, kind in x_candidates:
                diff = tgt_x - cur_x
                ad = abs(diff)
                if ad <= threshold and ad < best_dx_abs:
                    best_dx_abs = ad
                    best_dx = diff
                    best_x_guide = ("v", tgt_x, min(mt, ot) - margin, max(mb, ob) + margin, kind)

            # Horizontal guide lines (Y alignment: outer edges + horizontal center line)
            y_candidates = (
                (mt, ot, "edge"),
                (mt, ob, "edge"),
                (mb, ob, "edge"),
                (mb, ot, "edge"),
                (mcy, ocy, "center"),
            )
            for cur_y, tgt_y, kind in y_candidates:
                diff = tgt_y - cur_y
                ad = abs(diff)
                if ad <= threshold and ad < best_dy_abs:
                    best_dy_abs = ad
                    best_dy = diff
                    best_y_guide = ("h", tgt_y, min(ml, ol) - margin, max(mr, or_) + margin, kind)

        guides: list[tuple[str, float, float, float, str]] = []
        if best_x_guide is not None:
            guides.append(best_x_guide)
        if best_y_guide is not None:
            guides.append(best_y_guide)
        return best_dx, best_dy, guides

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawForeground(painter, rect)
        if not self._align_guides:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for orient, coord, span_a, span_b, kind in self._align_guides:
            if kind == "center":
                pen = QPen(QColor("#1A73E8"), 1.5, Qt.PenStyle.DashLine)
            else:
                pen = QPen(QColor("#E91E63"), 1.5, Qt.PenStyle.SolidLine)
            pen.setCosmetic(True)
            painter.setPen(pen)
            if orient == "v":
                painter.drawLine(QPointF(coord, span_a), QPointF(coord, span_b))
            else:
                painter.drawLine(QPointF(span_a, coord), QPointF(span_b, coord))
        painter.restore()

    def _emit_selection_changed(self) -> None:
        self.selection_changed_custom.emit(self.selected_board_items())

    def selected_board_items(self) -> list[BaseBoardGraphicsItem]:
        return [it for it in self.selectedItems() if isinstance(it, BaseBoardGraphicsItem)]

    def rebuild_from_document(self) -> None:
        """Clear and reconstruct all QGraphicsItems from `self.document`."""
        for gitem in list(self.graphics_items.values()):
            self.removeItem(gitem)
        self.graphics_items.clear()
        self._connector_ids.clear()

        for model in self.document.active_items():
            gitem = create_graphics_item(model, self)
            self.graphics_items[model.id] = gitem
            if isinstance(gitem, ConnectorGraphicsItem):
                self._connector_ids.add(model.id)
            self.addItem(gitem)

        # Ensure connectors align to loaded anchor items
        for cid in self._connector_ids:
            gitem = self.graphics_items.get(cid)
            if isinstance(gitem, ConnectorGraphicsItem):
                gitem.update_endpoints_from_anchors()

        self.frames_changed.emit()

    def replace_document(self, new_doc: BoardDocument) -> None:
        """Replace current document (e.g. after remote sync or conflict merge)."""
        self.document = new_doc
        self.undo_stack.clear()
        self.rebuild_from_document()
        self.document_changed.emit()

    def apply_item_upsert(self, item: BoardItem) -> BaseBoardGraphicsItem:
        """Low-level mutation called by QUndoCommand.redo/undo."""
        self.document.upsert_item(item)
        existing = self.graphics_items.get(item.id)
        if existing is not None:
            existing.model = item
            existing.sync_from_model()
            gitem = existing
        else:
            gitem = create_graphics_item(item, self)
            self.graphics_items[item.id] = gitem
            self.addItem(gitem)
        if isinstance(gitem, ConnectorGraphicsItem):
            self._connector_ids.add(item.id)
        self.update_connectors_for(item.id)
        if item.kind == "frame":
            self.frames_changed.emit()
        return gitem

    def apply_item_delete(self, item_id: str) -> None:
        """Low-level tombstone deletion called by QUndoCommand."""
        model = self.document.mark_deleted(item_id)
        self._connector_ids.discard(item_id)
        gitem = self.graphics_items.pop(item_id, None)
        if gitem is not None:
            self.removeItem(gitem)
        if model and model.kind == "frame":
            self.frames_changed.emit()

    def notify_document_mutated(self) -> None:
        self.document_changed.emit()

    def push_add_command(self, items: list[BoardItem], text: str = "Add") -> None:
        if not items:
            return
        self.undo_stack.push(AddItemsCommand(self, items, text))

    def push_delete_command(self, item_ids: list[str], text: str = "Delete") -> None:
        valid = [iid for iid in item_ids if iid in self.graphics_items]
        if not valid:
            return
        self.undo_stack.push(DeleteItemsCommand(self, valid, text))

    def push_modify_command(
        self, before: list[BoardItem], after: list[BoardItem], text: str = "Modify"
    ) -> None:
        if not before or not after:
            return
        self.undo_stack.push(ModifyItemsCommand(self, before, after, text))

    def push_replace_command(
        self, removed_ids: list[str], added_items: list[BoardItem], text: str = "Partial Erase"
    ) -> None:
        if not removed_ids and not added_items:
            return
        self.undo_stack.push(ReplaceItemsCommand(self, removed_ids, added_items, text))

    def update_connectors_for(self, moved_item_id: str) -> None:
        if not self._connector_ids:
            return
        for cid in self._connector_ids:
            gitem = self.graphics_items.get(cid)
            if isinstance(gitem, ConnectorGraphicsItem):
                if (
                    gitem.model.data.get("start_item_id") == moved_item_id
                    or gitem.model.data.get("end_item_id") == moved_item_id
                ):
                    gitem.update_endpoints_from_anchors()

    def _on_pdf_lod_ready(self, asset_hash: str, page_index: int, _dpi: int) -> None:
        for gitem in self.graphics_items.values():
            if (
                isinstance(gitem, PdfPageGraphicsItem)
                and gitem.model.data.get("asset_hash") == asset_hash
                and int(gitem.model.data.get("page_index", -1)) == page_index
            ):
                gitem.update()

    # ------------------------------------------------------------------
    # High-level item insertion helpers
    # ------------------------------------------------------------------

    def insert_image_file(self, image_path: Path, scene_pos: QPointF) -> BoardItem | None:
        img = QImage(str(image_path))
        if img.isNull():
            return None
        digest, _ = self.asset_store.ingest_file(image_path)
        w, h = float(img.width()), float(img.height())
        max_side = 680.0
        if max(w, h) > max_side:
            scale = max_side / max(w, h)
            w *= scale
            h *= scale
        item = BoardItem(
            kind="image",
            x=scene_pos.x() - w * 0.5,
            y=scene_pos.y() - h * 0.5,
            width=w,
            height=h,
            z_index=self.document.next_z_index(),
            data={
                "asset_hash": digest,
                "filename": image_path.name,
                "crop": [0.0, 0.0, 1.0, 1.0],
                "orig_w": img.width(),
                "orig_h": img.height(),
            },
        )
        self.push_add_command([item], "Insert Image")
        return item

    def insert_qimage(self, image: QImage, scene_pos: QPointF, filename: str = "clipboard.png") -> BoardItem | None:
        if image.isNull():
            return None
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buf, "PNG")
        raw = bytes(buf.data())
        digest, _ = self.asset_store.ingest_bytes(raw, ext=".png")
        w, h = float(image.width()), float(image.height())
        max_side = 680.0
        if max(w, h) > max_side:
            scale = max_side / max(w, h)
            w *= scale
            h *= scale
        item = BoardItem(
            kind="image",
            x=scene_pos.x() - w * 0.5,
            y=scene_pos.y() - h * 0.5,
            width=w,
            height=h,
            z_index=self.document.next_z_index(),
            data={
                "asset_hash": digest,
                "filename": filename,
                "crop": [0.0, 0.0, 1.0, 1.0],
                "orig_w": image.width(),
                "orig_h": image.height(),
            },
        )
        self.push_add_command([item], "Paste Image")
        return item

    def insert_pdf_pages(
        self,
        pdf_path: Path,
        page_indices: list[int],
        scene_pos: QPointF,
        layout: str = "row",
        lock_items: bool = False,
    ) -> list[BoardItem]:
        if not page_indices:
            return []
        infos = inspect_pdf_pages(pdf_path)
        if not infos:
            return []
        digest, _ = self.asset_store.ingest_file(pdf_path)
        created: list[BoardItem] = []

        gap = 48.0
        cols = max(1, int(round(len(page_indices) ** 0.5))) if layout == "grid" else len(page_indices)
        cur_x = scene_pos.x()
        cur_y = scene_pos.y()
        row_max_h = 0.0
        base_z = self.document.next_z_index()

        for idx, p_idx in enumerate(page_indices):
            if p_idx < 0 or p_idx >= len(infos):
                continue
            info = infos[p_idx]
            # Normalize large architectural sheets (A0/A1) to comfortable scene width (~900px)
            scale = min(1.5, 920.0 / max(info.width_pt, 1.0))
            w = info.width_pt * scale
            h = info.height_pt * scale

            if idx > 0 and layout == "grid" and (idx % cols == 0):
                cur_x = scene_pos.x()
                cur_y += row_max_h + gap
                row_max_h = 0.0

            item = BoardItem(
                kind="pdf_page",
                x=cur_x,
                y=cur_y,
                width=w,
                height=h,
                z_index=base_z + idx * 0.01,
                locked=lock_items,
                data={
                    "asset_hash": digest,
                    "filename": pdf_path.name,
                    "page_index": p_idx,
                    "page_count": len(infos),
                    "page_w_pt": info.width_pt,
                    "page_h_pt": info.height_pt,
                    "crop": [0.0, 0.0, 1.0, 1.0],
                },
            )
            created.append(item)
            cur_x += w + gap
            row_max_h = max(row_max_h, h)

        if created:
            self.push_add_command(created, f"Insert {len(created)} PDF Page(s)")
        return created

    # ------------------------------------------------------------------
    # Selection editing & Cross-tab clipboard
    # ------------------------------------------------------------------

    def delete_selected(self) -> None:
        ids = [it.item_id for it in self.selected_board_items() if not it.model.locked]
        if ids:
            self.push_delete_command(ids, "Delete Selection")

    def duplicate_selected(self, offset: float = 36.0) -> list[BoardItem]:
        selected = self.selected_board_items()
        if not selected:
            return []
        clones: list[BoardItem] = []
        base_z = self.document.next_z_index()
        for idx, gitem in enumerate(selected):
            c = gitem.model.clone(new_uuid=True, dx=offset, dy=offset)
            c.locked = False
            c.z_index = base_z + idx * 0.1 if c.kind != "frame" else self.document.next_z_index(is_frame=True)
            clones.append(c)
        self.push_add_command(clones, "Duplicate")
        self.clearSelection()
        for c in clones:
            gi = self.graphics_items.get(c.id)
            if gi:
                gi.setSelected(True)
        return clones

    def serialize_selection_for_clipboard(self) -> dict[str, Any] | None:
        selected = self.selected_board_items()
        if not selected:
            return None
        return {
            "archboard_clipboard": True,
            "source_board_dir": str(self.board_dir),
            "items": [g.model.to_dict() for g in selected],
        }

    def paste_from_clipboard_payload(self, payload: dict[str, Any], target_center: QPointF) -> list[BoardItem]:
        raw_items = payload.get("items") or []
        if not raw_items:
            return []
        source_dir_str = payload.get("source_board_dir", "")
        parsed = [BoardItem.from_dict(d) for d in raw_items]

        # Copy referenced binary assets if pasted from another Board tab!
        needed_hashes = {h for it in parsed if (h := it.referenced_asset_hash())}
        if needed_hashes and source_dir_str and Path(source_dir_str) != self.board_dir:
            src_store = AssetStore(Path(source_dir_str))
            self.asset_store.copy_assets_from(src_store, hashes=needed_hashes)

        rects = [it.bounding_rect() for it in parsed]
        cx = (min(r[0] for r in rects) + max(r[2] for r in rects)) * 0.5
        cy = (min(r[1] for r in rects) + max(r[3] for r in rects)) * 0.5
        dx = target_center.x() - cx
        dy = target_center.y() - cy

        base_z = self.document.next_z_index()
        pasted: list[BoardItem] = []
        for idx, it in enumerate(parsed):
            c = it.clone(new_uuid=True, dx=dx, dy=dy)
            c.locked = False
            c.z_index = base_z + idx * 0.1 if c.kind != "frame" else self.document.next_z_index(is_frame=True)
            pasted.append(c)
        self.push_add_command(pasted, "Paste Items")
        self.clearSelection()
        for c in pasted:
            gi = self.graphics_items.get(c.id)
            if gi:
                gi.setSelected(True)
        return pasted

    def toggle_lock_selected(self) -> None:
        selected = self.selected_board_items()
        if not selected:
            return
        any_unlocked = any(not g.model.locked for g in selected)
        before = [copy.deepcopy(g.model) for g in selected]
        after = []
        for g in selected:
            m = copy.deepcopy(g.model)
            m.locked = any_unlocked
            after.append(m)
        self.push_modify_command(before, after, "Toggle Lock")

    def bring_selected_to_front(self) -> None:
        selected = self.selected_board_items()
        if not selected:
            return
        before = [copy.deepcopy(g.model) for g in selected]
        top_z = self.document.next_z_index()
        after = []
        for idx, g in enumerate(selected):
            m = copy.deepcopy(g.model)
            m.z_index = top_z + idx * 0.1
            after.append(m)
        self.push_modify_command(before, after, "Bring to Front")

    def send_selected_to_back(self) -> None:
        selected = self.selected_board_items()
        if not selected:
            return
        before = [copy.deepcopy(g.model) for g in selected]
        low_z = self.document.min_z_index(include_frames=False)
        after = []
        for idx, g in enumerate(selected):
            m = copy.deepcopy(g.model)
            m.z_index = low_z - (len(selected) - idx) * 0.1
            after.append(m)
        self.push_modify_command(before, after, "Send to Back")

    def rotate_selected_90(self) -> None:
        selected = [g for g in self.selected_board_items() if g.supports_rotate() and not g.model.locked]
        if not selected:
            return
        before = [copy.deepcopy(g.model) for g in selected]
        after = []
        for g in selected:
            m = copy.deepcopy(g.model)
            m.rotation = (m.rotation + 90.0) % 360.0
            after.append(m)
        self.push_modify_command(before, after, "Rotate 90°")

    def render_thumbnail(self, dest_path: Path, width: int = 420, height: int = 260) -> Path:
        """Render a clean preview thumbnail for Home cards and Drive sync."""
        bounds = self.document.content_bounds()
        if bounds is None:
            source_rect = QRectF(-400, -250, 800, 500)
        else:
            pad = 60.0
            source_rect = QRectF(
                bounds[0] - pad,
                bounds[1] - pad,
                max(200.0, (bounds[2] - bounds[0]) + pad * 2),
                max(150.0, (bounds[3] - bounds[1]) + pad * 2),
            )
        img = QImage(width, height, QImage.Format.Format_ARGB32)
        bg = CANVAS_BACKGROUNDS.get(self.document.background, CANVAS_BACKGROUNDS["dot_grid"])
        img.fill(QColor(bg.bg_hex))

        was_ruler = self.ruler.isVisible()
        self.ruler.setVisible(False)
        selected = self.selectedItems()
        for s in selected:
            s.setSelected(False)
        try:
            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            self.render(painter, QRectF(0, 0, width, height), source_rect, Qt.AspectRatioMode.KeepAspectRatio)
            painter.end()
        finally:
            self.ruler.setVisible(was_ruler)
            for s in selected:
                s.setSelected(True)

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(dest_path), "PNG")
        return dest_path
