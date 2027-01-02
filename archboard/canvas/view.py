"""InfiniteCanvasView with smooth pan/zoom, QTabletEvent pressure ink, erasers, drag-drop, and clipboard."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QFontInfo,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QTabletEvent,
    QTextCursor,
    QTextOption,
    QTransform,
    QWheelEvent,
)
from PySide6.QtWidgets import QApplication, QFrame, QGraphicsItem, QGraphicsProxyWidget, QGraphicsView, QTextEdit

from archboard.canvas.items import (
    CARDINAL_PORTS,
    BaseBoardGraphicsItem,
    CalloutGraphicsItem,
    ConnectorGraphicsItem,
    ShapeGraphicsItem,
    StickyNoteItem,
    StrokeGraphicsItem,
    TextBoxItem,
    cardinal_port_point_for_model,
    compute_callout_autofit_size,
    compute_shape_autofit_size,
    compute_sticky_autofit_height,
    compute_textbox_autofit_size,
    compute_textbox_wrapped_size,
    shape_text_inner_rect,
)
from archboard.canvas.scene import BoardScene
from archboard.core.models import (
    BoardItem,
    simplify_points,
    split_stroke_by_eraser,
)
from archboard.themes import CANVAS_BACKGROUNDS, STICKY_NOTE_COLORS


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
PDF_EXTS = {".pdf"}


def snap_angle_point(origin: QPointF, current: QPointF) -> QPointF:
    """Snap line segment to nearest 15-degree architectural angle when Shift is held."""
    dx = current.x() - origin.x()
    dy = current.y() - origin.y()
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return current
    angle = math.atan2(dy, dx)
    step = math.radians(15.0)
    snapped = round(angle / step) * step
    return QPointF(origin.x() + dist * math.cos(snapped), origin.y() + dist * math.sin(snapped))


class InfiniteCanvasView(QGraphicsView):
    """Infinite whiteboard viewport with Microsoft Whiteboard interaction ergonomics."""

    zoom_changed = Signal(float)
    tool_changed = Signal(str)
    pdf_files_dropped = Signal(list, QPointF)  # list[Path], scene_pos
    inline_style_changed = Signal(bool, bool, bool)  # (bold, underline, typewriter)

    MIN_ZOOM = 0.05
    MAX_ZOOM = 12.0

    def __init__(self, scene: BoardScene, parent=None) -> None:
        super().__init__(scene, parent)
        self.board_scene = scene

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)
        self.setOptimizationFlag(QGraphicsView.OptimizationFlag.DontAdjustForAntialiasing, True)
        self.setOptimizationFlag(QGraphicsView.OptimizationFlag.DontSavePainterState, True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QGraphicsView { border: none; }")
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, False)

        # Cached background tile pixmaps keyed by (bg_key, px_size) for 60 FPS panning/zooming
        self._bg_tile_cache: dict[tuple[str, int], QPixmap] = {}

        # Tool state
        self.current_tool: str = "select"
        self.ink_color: str = "#1E293B"
        self.ink_width: float = 3.0
        self.highlighter_color: str = "#FACC15"
        self.highlighter_width: float = 22.0
        self.shape_stroke_color: str = "#1E293B"
        self.shape_fill_color: str = "transparent"
        self.shape_stroke_width: float = 2.5
        self.sticky_color_idx: int = 0
        self.eraser_radius: float = 16.0

        # Interaction runtime state
        self._space_panning: bool = False
        self._panning: bool = False
        self._pan_last_pos: QPoint = QPoint()

        self._active_stroke_model: BoardItem | None = None
        self._active_stroke_gitem: StrokeGraphicsItem | None = None
        self._stroke_start_scene: QPointF | None = None
        self._tablet_active: bool = False

        self._creating_item: BoardItem | None = None
        self._creating_gitem: BaseBoardGraphicsItem | None = None
        self._create_start_scene: QPointF | None = None
        self._connector_start_item_id: str = ""

        self._erased_in_drag: list[str] = []

        # Inline On-Canvas Text Editor state (TextBox, Shape, StickyNote, Callout)
        self._inline_editor: QTextEdit | None = None
        self._inline_proxy: QGraphicsProxyWidget | None = None
        self._inline_item: BaseBoardGraphicsItem | None = None
        self._inline_before: BoardItem | None = None
        self._inline_origin_w: float = 0.0
        self._inline_origin_h: float = 0.0
        self._inline_is_new: bool = False

        # Mindmap Quick-Connect drag state (4 cardinal ports)
        self._qc_active: bool = False
        self._qc_source: BaseBoardGraphicsItem | None = None
        self._qc_start_port: str = ""
        self._qc_model: BoardItem | None = None
        self._qc_gitem: ConnectorGraphicsItem | None = None
        self._qc_target_item: BaseBoardGraphicsItem | None = None
        self._qc_target_port: str = ""
        self._qc_hover_item: BaseBoardGraphicsItem | None = None

        # Top-priority view-level resize/rotate handle grab state (never stolen by neighbors)
        self._active_handle_item: BaseBoardGraphicsItem | None = None
        self._handle_hover_active: bool = False

        # Restore saved viewport center/zoom
        vp = scene.document.viewport
        zoom = float(vp.get("zoom", 1.0))
        if zoom > 0:
            self.scale(zoom, zoom)
        self.centerOn(float(vp.get("cx", 0.0)), float(vp.get("cy", 0.0)))

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        super().scrollContentsBy(dx, dy)
        if getattr(self, "_inline_editor", None) is not None:
            self._reposition_inline_editor()

    # ------------------------------------------------------------------
    # Tool & Zoom API
    # ------------------------------------------------------------------

    def set_tool(self, tool: str) -> None:
        self.current_tool = tool
        if tool == "select":
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        elif tool == "pan":
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.tool_changed.emit(tool)

    def current_zoom(self) -> float:
        return float(self.transform().m11())

    def _inline_edit_scene_center(self) -> QPointF | None:
        item = getattr(self, "_inline_item", None)
        if item is None:
            return None
        if isinstance(item, CalloutGraphicsItem):
            _, box = item._geom()
            return item.mapToScene(box.center())
        return item.mapToScene(item.content_rect().center())

    def _zoom_anchored_on_inline_item(self, target_zoom: float) -> None:
        """Zoom anchored on the active text item being edited instead of drifting toward the mouse cursor."""
        target_zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, target_zoom))
        cur = self.current_zoom()
        if cur <= 0:
            return
        anchor_scene = self._inline_edit_scene_center()
        if anchor_scene is None:
            return

        vw = max(1.0, float(self.viewport().width()))
        vh = max(1.0, float(self.viewport().height()))
        vp_pt = QPointF(self.mapFromScene(anchor_scene))
        target_vp = QPointF(vp_pt)

        # On zoom-in, softly pull edge-hugging text boxes toward comfortable central view
        if target_zoom > cur:
            mx = vw * 0.18
            my = vh * 0.18
            if target_vp.x() < mx or target_vp.x() > vw - mx:
                target_vp.setX(target_vp.x() + (vw * 0.5 - target_vp.x()) * 0.25)
            if target_vp.y() < my or target_vp.y() > vh - my:
                target_vp.setY(target_vp.y() + (vh * 0.5 - target_vp.y()) * 0.25)

        prev_anchor = self.transformationAnchor()
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        try:
            factor = target_zoom / cur
            self.scale(factor, factor)
            actual = self.current_zoom()
            if actual > 0:
                new_cx = anchor_scene.x() - (target_vp.x() - vw * 0.5) / actual
                new_cy = anchor_scene.y() - (target_vp.y() - vh * 0.5) / actual
                self.centerOn(new_cx, new_cy)
        finally:
            self.setTransformationAnchor(prev_anchor)

        self._save_viewport_to_doc()
        self._reposition_inline_editor()
        self.viewport().update()
        self.zoom_changed.emit(self.current_zoom())

    def set_zoom(self, target_zoom: float) -> None:
        if getattr(self, "_inline_editor", None) is not None and getattr(self, "_inline_item", None) is not None:
            self._zoom_anchored_on_inline_item(target_zoom)
            return
        target_zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, target_zoom))
        cur = self.current_zoom()
        if cur <= 0:
            return
        factor = target_zoom / cur
        self.scale(factor, factor)
        self._save_viewport_to_doc()
        self._reposition_inline_editor()
        self.zoom_changed.emit(self.current_zoom())

    def zoom_by(self, factor: float) -> None:
        self.set_zoom(self.current_zoom() * factor)

    def fit_all(self) -> None:
        bounds = self.board_scene.document.content_bounds()
        if bounds is None:
            self.resetTransform()
            self.centerOn(0.0, 0.0)
            self._save_viewport_to_doc()
            self.zoom_changed.emit(1.0)
            return
        pad = 80.0
        rect = QRectF(
            bounds[0] - pad,
            bounds[1] - pad,
            max(100.0, bounds[2] - bounds[0] + pad * 2),
            max(100.0, bounds[3] - bounds[1] + pad * 2),
        )
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        z = self.current_zoom()
        if z > 2.0:
            self.set_zoom(2.0)
        self._save_viewport_to_doc()
        self.zoom_changed.emit(self.current_zoom())

    def fit_rect(self, rect: QRectF, padding: float = 48.0) -> None:
        self.fitInView(rect.adjusted(-padding, -padding, padding, padding), Qt.AspectRatioMode.KeepAspectRatio)
        self._save_viewport_to_doc()
        self.zoom_changed.emit(self.current_zoom())

    def focus_find_rect(self, rect: QRectF) -> None:
        """Auto-zoom and center smoothly onto a Ctrl+F text match with comfortable architectural context."""
        ctx_w = max(rect.width() * 11.0, 420.0)
        ctx_h = max(rect.height() * 11.0, 290.0)
        c = rect.center()
        ctx_rect = QRectF(c.x() - ctx_w * 0.5, c.y() - ctx_h * 0.5, ctx_w, ctx_h)
        self.fitInView(ctx_rect, Qt.AspectRatioMode.KeepAspectRatio)
        z = self.current_zoom()
        if z > 2.6:
            self.set_zoom(2.6)
        elif z < 0.45:
            self.set_zoom(0.45)
        self.centerOn(c)
        self._save_viewport_to_doc()
        self.zoom_changed.emit(self.current_zoom())
        self.board_scene.update()

    def visible_scene_rect(self) -> QRectF:
        return self.mapToScene(self.viewport().rect()).boundingRect()

    def _save_viewport_to_doc(self) -> None:
        center = self.mapToScene(self.viewport().rect().center())
        self.board_scene.document.viewport = {
            "cx": round(center.x(), 2),
            "cy": round(center.y(), 2),
            "zoom": round(self.current_zoom(), 4),
        }

    # ------------------------------------------------------------------
    # Infinite adaptive background rendering (C++-tiled QBrush + CacheBackground)
    # ------------------------------------------------------------------

    def _get_bg_tile(self, bg_key: str, preset, px_size: int) -> QPixmap:
        cache_key = (bg_key, px_size)
        pm = self._bg_tile_cache.get(cache_key)
        if pm is not None:
            return pm

        if len(self._bg_tile_cache) >= 24:
            self._bg_tile_cache.clear()

        pm = QPixmap(px_size, px_size)
        pm.fill(QColor(preset.bg_hex))
        p = QPainter(pm)
        if preset.pattern == "dots":
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(preset.grid_hex))
            r = 1.25
            c = px_size * 0.5
            p.drawEllipse(QPointF(c, c), r, r)
        elif preset.pattern == "grid":
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            minor_pen = QPen(QColor(preset.grid_hex), 1.0)
            major_pen = QPen(QColor(preset.major_grid_hex), 1.2)
            p.setPen(minor_pen)
            for i in range(1, 5):
                pos = int(round(i * px_size / 5.0))
                p.drawLine(pos, 0, pos, px_size)
                p.drawLine(0, pos, px_size, pos)
            p.setPen(major_pen)
            p.drawLine(0, 0, 0, px_size)
            p.drawLine(0, 0, px_size, 0)
        p.end()
        self._bg_tile_cache[cache_key] = pm
        return pm

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        bg_key = self.board_scene.document.background
        preset = CANVAS_BACKGROUNDS.get(bg_key, CANVAS_BACKGROUNDS["dot_grid"])
        if preset.pattern == "plain":
            painter.fillRect(rect, QColor(preset.bg_hex))
            return

        zoom = max(0.01, self.current_zoom())
        step = 32.0
        while step * zoom < 14.0:
            step *= 2.0
        while step * zoom > 64.0:
            step *= 0.5

        if preset.pattern == "dots":
            tile_scene = step
            px_size = max(14, min(96, int(round(tile_scene * zoom))))
            tile_pm = self._get_bg_tile(bg_key, preset, px_size)
            brush = QBrush(tile_pm)
            t = QTransform()
            t.translate(-tile_scene * 0.5, -tile_scene * 0.5)
            t.scale(tile_scene / px_size, tile_scene / px_size)
            brush.setTransform(t)
            painter.fillRect(rect, brush)
        elif preset.pattern == "grid":
            tile_scene = step * 5.0
            px_size = max(50, min(400, int(round(tile_scene * zoom))))
            tile_pm = self._get_bg_tile(bg_key, preset, px_size)
            brush = QBrush(tile_pm)
            brush.setTransform(QTransform.fromScale(tile_scene / px_size, tile_scene / px_size))
            painter.fillRect(rect, brush)
        else:
            painter.fillRect(rect, QColor(preset.bg_hex))

    # ------------------------------------------------------------------
    # Wheel Zoom & Keyboard Shortcuts
    # ------------------------------------------------------------------

    def wheelEvent(self, event: QWheelEvent) -> None:
        # Let Ruler handle scroll wheel for rotation when cursor is over the ruler
        if self.board_scene.ruler.isVisible():
            scene_pt = self.mapToScene(event.position().toPoint())
            if self.board_scene.ruler.contains(self.board_scene.ruler.mapFromScene(scene_pt)):
                super().wheelEvent(event)
                return

        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.15 if delta > 0 else (1.0 / 1.15)
        self.zoom_by(factor)
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._inline_editor is not None and self._inline_proxy is not None:
            if event.key() == Qt.Key.Key_Escape:
                self.commit_inline_text_edit(cancel=False)
                event.accept()
                return
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                if event.key() == Qt.Key.Key_B:
                    self.apply_inline_text_style("bold")
                    event.accept()
                    return
                if event.key() == Qt.Key.Key_U:
                    self.apply_inline_text_style("underline")
                    event.accept()
                    return
                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.commit_inline_text_edit(cancel=False)
                    event.accept()
                    return
            super().keyPressEvent(event)
            return

        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_panning = True
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return

        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.cancel_active_interactions()
            self.board_scene.delete_selected()
            event.accept()
            return

        if event.key() == Qt.Key.Key_Escape:
            for it in self.board_scene.selected_board_items():
                it.set_crop_mode(False)
            self.board_scene.clearSelection()
            self.set_tool("select")
            event.accept()
            return

        # Single-key tool shortcuts (when no Ctrl/Alt modifier)
        if not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            key_map = {
                Qt.Key.Key_V: "select",
                Qt.Key.Key_H: "pan",
                Qt.Key.Key_P: "pen",
                Qt.Key.Key_M: "highlighter",
                Qt.Key.Key_B: "pencil",
                Qt.Key.Key_E: "eraser_partial" if shift else "eraser_stroke",
                Qt.Key.Key_N: "sticky",
                Qt.Key.Key_T: "text",
                Qt.Key.Key_U: "rect",
                Qt.Key.Key_O: "ellipse",
                Qt.Key.Key_L: "line",
                Qt.Key.Key_A: "arrow",
                Qt.Key.Key_C: "revcloud",
                Qt.Key.Key_K: "callout",
                Qt.Key.Key_F: "frame",
            }
            if event.key() == Qt.Key.Key_R:
                self.toggle_ruler()
                event.accept()
                return
            if event.key() in key_map:
                self.set_tool(key_map[event.key()])
                event.accept()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if self._inline_editor is not None and self._inline_proxy is not None:
            super().keyReleaseEvent(event)
            return
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_panning = False
            self._panning = False
            self.set_tool(self.current_tool)
            event.accept()
            return
        super().keyReleaseEvent(event)

    def toggle_ruler(self) -> bool:
        visible = not self.board_scene.ruler.isVisible()
        if visible:
            center = self.mapToScene(self.viewport().rect().center())
            self.board_scene.ruler.setPos(center)
        self.board_scene.ruler.setVisible(visible)
        return visible

    # ------------------------------------------------------------------
    # Stylus / Tablet Event Support (Wacom, Surface Pen)
    # ------------------------------------------------------------------

    def tabletEvent(self, event: QTabletEvent) -> None:
        # Handle native stylus eraser end automatically
        is_stylus_eraser = event.pointerType() == QTabletEvent.PointerType.Eraser
        effective_tool = "eraser_stroke" if is_stylus_eraser else self.current_tool
        if effective_tool not in ("pen", "highlighter", "pencil", "eraser_stroke", "eraser_partial"):
            super().tabletEvent(event)
            return

        scene_pt = self.mapToScene(event.position().toPoint())
        pressure = max(0.1, min(1.0, float(event.pressure())))
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

        if event.type() == QTabletEvent.Type.TabletPress:
            self._tablet_active = True
            if effective_tool.startswith("eraser"):
                self._apply_eraser_at(scene_pt, partial=(effective_tool == "eraser_partial"))
            else:
                self._begin_stroke(scene_pt, pressure, tool=effective_tool)
            event.accept()
        elif event.type() == QTabletEvent.Type.TabletMove and self._tablet_active:
            if effective_tool.startswith("eraser"):
                self._apply_eraser_at(scene_pt, partial=(effective_tool == "eraser_partial"))
            else:
                self._extend_stroke(scene_pt, pressure, shift=shift)
            event.accept()
        elif event.type() == QTabletEvent.Type.TabletRelease and self._tablet_active:
            self._tablet_active = False
            if not effective_tool.startswith("eraser"):
                self._finish_stroke()
            event.accept()
        else:
            super().tabletEvent(event)

    # ------------------------------------------------------------------
    # Mouse Events (Pan, Ink, Eraser, Shapes, Sticky, Text, Frame, Callout)
    # ------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._tablet_active:
            event.accept()
            return

        if self._inline_editor is not None:
            if (
                self._inline_proxy is not None
                and event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton)
            ):
                scene_pt = self.mapToScene(event.position().toPoint())
                if self._inline_proxy.contains(self._inline_proxy.mapFromScene(scene_pt)):
                    super().mousePressEvent(event)
                    return
            if event.button() != Qt.MouseButton.MiddleButton:
                self.commit_inline_shape_edit()

        # Middle button or Space+Left or Pan tool -> smooth pan
        if (
            event.button() == Qt.MouseButton.MiddleButton
            or (event.button() == Qt.MouseButton.LeftButton and (self._space_panning or self.current_tool == "pan"))
        ):
            self._panning = True
            self._pan_last_pos = event.position().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton and self.current_tool == "select":
            scene_pt = self.mapToScene(event.position().toPoint())
            hit_item, hit_port = self._find_selected_connect_dot(scene_pt)
            if hit_item is not None and hit_port:
                self.begin_quick_connect(hit_item, hit_port)
                event.accept()
                return
            h_item, h_name = self._find_selected_handle(scene_pt)
            if h_item is not None and h_name:
                h_item.begin_handle_drag(h_name, scene_pt)
                self._active_handle_item = h_item
                event.accept()
                return

        if event.button() == Qt.MouseButton.LeftButton and self.current_tool != "select":
            scene_pt = self.mapToScene(event.position().toPoint())
            # Allow moving the ruler even while Pen tool is active
            if self.board_scene.ruler.isVisible():
                r_local = self.board_scene.ruler.mapFromScene(scene_pt)
                # Inner body drags ruler; edges snap ink!
                inner = self.board_scene.ruler.boundingRect().adjusted(0, 12, 0, -12)
                if inner.contains(r_local):
                    super().mousePressEvent(event)
                    return

            if self.current_tool in ("pen", "highlighter", "pencil"):
                self._begin_stroke(scene_pt, pressure=0.8, tool=self.current_tool)
                event.accept()
                return

            if self.current_tool in ("eraser_stroke", "eraser_partial"):
                self._apply_eraser_at(scene_pt, partial=(self.current_tool == "eraser_partial"))
                event.accept()
                return

            if self.current_tool == "sticky":
                self._create_sticky_at(scene_pt)
                self.set_tool("select")
                event.accept()
                return

            if self.current_tool == "text":
                self._create_text_at(scene_pt)
                self.set_tool("select")
                event.accept()
                return

            if self.current_tool in ("rect", "ellipse", "line", "arrow", "revcloud", "callout", "frame"):
                self._begin_drag_item(scene_pt)
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._inline_editor is not None and self._inline_proxy is not None:
            scene_pt = self.mapToScene(event.position().toPoint())
            if self._inline_proxy.contains(self._inline_proxy.mapFromScene(scene_pt)):
                super().mouseDoubleClickEvent(event)
                return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._tablet_active:
            event.accept()
            return

        if self._inline_editor is not None and self._inline_proxy is not None and not self._panning:
            scene_pt = self.mapToScene(event.position().toPoint())
            if (event.buttons() & Qt.MouseButton.LeftButton) or self._inline_proxy.contains(
                self._inline_proxy.mapFromScene(scene_pt)
            ):
                super().mouseMoveEvent(event)
                return

        if self._active_handle_item is not None:
            scene_pt = self.mapToScene(event.position().toPoint())
            self._active_handle_item.update_handle_drag(scene_pt, event.modifiers())
            event.accept()
            return

        if self._qc_active:
            scene_pt = self.mapToScene(event.position().toPoint())
            self._update_quick_connect(scene_pt)
            event.accept()
            return

        if self._panning:
            pos = event.position().toPoint()
            delta = pos - self._pan_last_pos
            self._pan_last_pos = pos
            hs = self.horizontalScrollBar()
            vs = self.verticalScrollBar()
            hs.setValue(hs.value() - delta.x())
            vs.setValue(vs.value() - delta.y())
            self._save_viewport_to_doc()
            event.accept()
            return

        if self._active_stroke_model is not None:
            scene_pt = self.mapToScene(event.position().toPoint())
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._extend_stroke(scene_pt, pressure=0.8, shift=shift)
            event.accept()
            return

        if self.current_tool in ("eraser_stroke", "eraser_partial") and (
            event.buttons() & Qt.MouseButton.LeftButton
        ):
            scene_pt = self.mapToScene(event.position().toPoint())
            self._apply_eraser_at(scene_pt, partial=(self.current_tool == "eraser_partial"))
            event.accept()
            return

        if self._creating_item is not None and self._create_start_scene is not None:
            scene_pt = self.mapToScene(event.position().toPoint())
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._update_drag_item(scene_pt, shift=shift)
            event.accept()
            return

        if self.current_tool == "select" and event.buttons() == Qt.MouseButton.NoButton:
            scene_pt = self.mapToScene(event.position().toPoint())
            if self._update_connect_dot_hover(scene_pt):
                event.accept()
                return
            if self._update_handle_hover(scene_pt):
                event.accept()
                return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._tablet_active:
            event.accept()
            return

        if self._inline_editor is not None and self._inline_proxy is not None and not self._panning:
            super().mouseReleaseEvent(event)
            return

        if self._active_handle_item is not None:
            item = self._active_handle_item
            self._active_handle_item = None
            item.finish_handle_drag(event.modifiers())
            event.accept()
            return

        if self._qc_active:
            self._finish_quick_connect()
            event.accept()
            return

        if self._panning:
            self._panning = False
            self.viewport().setCursor(
                Qt.CursorShape.OpenHandCursor
                if (self._space_panning or self.current_tool == "pan")
                else Qt.CursorShape.ArrowCursor
            )
            self._save_viewport_to_doc()
            event.accept()
            return

        if self._active_stroke_model is not None:
            self._finish_stroke()
            event.accept()
            return

        if self._creating_item is not None:
            self._finish_drag_item()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------
    # Stroke Drawing Helpers
    # ------------------------------------------------------------------

    def _begin_stroke(self, scene_pt: QPointF, pressure: float, tool: str) -> None:
        snapped = self.board_scene.ruler.snap_scene_point(scene_pt)
        if snapped is not None:
            scene_pt = snapped
        self._stroke_start_scene = scene_pt

        if tool == "highlighter":
            color = self.highlighter_color
            width = self.highlighter_width
        else:
            color = self.ink_color
            width = self.ink_width

        model = BoardItem(
            kind="stroke",
            x=scene_pt.x(),
            y=scene_pt.y(),
            width=1.0,
            height=1.0,
            z_index=self.board_scene.document.next_z_index(),
            data={
                "tool": tool,
                "points": [[0.0, 0.0, round(pressure, 3)]],
                "color": color,
                "width": width,
            },
        )
        gitem = StrokeGraphicsItem(model, self.board_scene)
        self.board_scene.addItem(gitem)
        self._active_stroke_model = model
        self._active_stroke_gitem = gitem

    def _extend_stroke(self, scene_pt: QPointF, pressure: float, shift: bool) -> None:
        if self._active_stroke_model is None or self._active_stroke_gitem is None:
            return
        snapped = self.board_scene.ruler.snap_scene_point(scene_pt)
        if snapped is not None:
            scene_pt = snapped
        elif shift and self._stroke_start_scene is not None:
            scene_pt = snap_angle_point(self._stroke_start_scene, scene_pt)

        rel_x = round(scene_pt.x() - self._active_stroke_model.x, 2)
        rel_y = round(scene_pt.y() - self._active_stroke_model.y, 2)
        pts = self._active_stroke_model.data["points"]

        if shift and len(pts) >= 1:
            self._active_stroke_model.data["points"] = [pts[0], [rel_x, rel_y, round(pressure, 3)]]
        else:
            last = pts[-1]
            if math.hypot(rel_x - last[0], rel_y - last[1]) >= 1.2:
                pts.append([rel_x, rel_y, round(pressure, 3)])
        self._active_stroke_gitem.sync_from_model()

    def _finish_stroke(self) -> None:
        model = self._active_stroke_model
        gitem = self._active_stroke_gitem
        self._active_stroke_model = None
        self._active_stroke_gitem = None
        self._stroke_start_scene = None
        if model is None or gitem is None:
            return

        # Remove temporary preview item and commit cleanly via UndoStack
        self.board_scene.removeItem(gitem)
        pts = model.data.get("points", [])
        if len(pts) > 3:
            model.data["points"] = simplify_points(pts, epsilon=0.65)
        self.board_scene.push_add_command([model], "Draw Stroke")

    # ------------------------------------------------------------------
    # Eraser (Stroke & Partial)
    # ------------------------------------------------------------------

    def _apply_eraser_at(self, scene_pt: QPointF, partial: bool) -> None:
        r = self.eraser_radius / max(0.25, self.current_zoom())
        hit_rect = QRectF(scene_pt.x() - r, scene_pt.y() - r, r * 2, r * 2)
        candidates = [
            it for it in self.board_scene.items(hit_rect)
            if isinstance(it, StrokeGraphicsItem) and not it.model.locked
        ]
        if not candidates:
            return

        if not partial:
            ids = [c.item_id for c in candidates]
            self.board_scene.push_delete_command(ids, "Erase Stroke")
            return

        # Partial eraser splits touched strokes cleanly into remaining sub-strokes
        removed_ids: list[str] = []
        added_items: list[BoardItem] = []
        for c in candidates:
            m = c.model
            local_x = scene_pt.x() - m.x
            local_y = scene_pt.y() - m.y
            segments = split_stroke_by_eraser(m.data.get("points", []), local_x, local_y, r)
            if segments is None:
                continue
            removed_ids.append(m.id)
            for seg in segments:
                sub = m.clone(new_uuid=True)
                sub.data["points"] = seg
                added_items.append(sub)
        if removed_ids:
            self.board_scene.push_replace_command(removed_ids, added_items, "Partial Erase")

    # ------------------------------------------------------------------
    # Sticky, Text, Shapes, Connectors, RevCloud, Callout, Frame
    # ------------------------------------------------------------------

    def _create_sticky_at(self, scene_pt: QPointF) -> None:
        bg, border = STICKY_NOTE_COLORS[self.sticky_color_idx % len(STICKY_NOTE_COLORS)]
        self.sticky_color_idx += 1
        item = BoardItem(
            kind="sticky",
            x=scene_pt.x() - 105.0,
            y=scene_pt.y() - 90.0,
            width=210.0,
            height=180.0,
            z_index=self.board_scene.document.next_z_index(),
            data={
                "text": "",
                "bg_color": bg,
                "border_color": border,
                "text_color": "#1E293B",
                "font_size": 14,
            },
        )
        self.board_scene.push_add_command([item], "Add Sticky Note")
        gi = self.board_scene.graphics_items.get(item.id)
        if gi:
            self.board_scene.clearSelection()
            gi.setSelected(True)
            self.start_inline_text_edit(gi, is_new=False)

    def _create_text_at(self, scene_pt: QPointF) -> None:
        preset = CANVAS_BACKGROUNDS.get(self.board_scene.document.background, CANVAS_BACKGROUNDS["dot_grid"])
        color = "#F8FAFC" if preset.is_dark else "#0F172A"
        font = QFont("Segoe UI", 18)
        init_w, init_h = compute_textbox_autofit_size("", font)
        item = BoardItem(
            kind="text",
            x=scene_pt.x(),
            y=scene_pt.y() - init_h * 0.5,
            width=init_w,
            height=init_h,
            z_index=self.board_scene.document.next_z_index(),
            data={
                "text": "",
                "color": color,
                "font_size": 18,
                "bold": False,
                "italic": False,
            },
        )
        self.board_scene.push_add_command([item], "Add Text")
        gi = self.board_scene.graphics_items.get(item.id)
        if gi:
            self.board_scene.clearSelection()
            gi.setSelected(True)
            self.start_inline_text_edit(gi, is_new=True)

    def _find_anchor_item_at(self, scene_pt: QPointF) -> str:
        for it in self.board_scene.items(scene_pt):
            if isinstance(it, BaseBoardGraphicsItem) and it.model.kind not in ("connector", "stroke", "frame"):
                return it.item_id
        return ""

    def _begin_drag_item(self, scene_pt: QPointF) -> None:
        self._create_start_scene = scene_pt
        tool = self.current_tool

        if tool == "arrow":
            self._connector_start_item_id = self._find_anchor_item_at(scene_pt)
            item = BoardItem(
                kind="connector",
                x=scene_pt.x(),
                y=scene_pt.y(),
                width=10.0,
                height=10.0,
                z_index=self.board_scene.document.next_z_index(),
                data={
                    "start_item_id": self._connector_start_item_id,
                    "end_item_id": "",
                    "start_pt": [scene_pt.x(), scene_pt.y()],
                    "end_pt": [scene_pt.x() + 2.0, scene_pt.y() + 2.0],
                    "stroke_color": self.shape_stroke_color,
                    "stroke_width": self.shape_stroke_width,
                    "arrow_end": True,
                },
            )
        elif tool == "revcloud":
            item = BoardItem(
                kind="revcloud",
                x=scene_pt.x(),
                y=scene_pt.y(),
                width=10.0,
                height=10.0,
                z_index=self.board_scene.document.next_z_index(),
                data={
                    "stroke_color": "#DC2626",
                    "fill_color": "transparent",
                    "stroke_width": 2.5,
                    "arc_radius": 16.0,
                },
            )
        elif tool == "callout":
            item = BoardItem(
                kind="callout",
                x=scene_pt.x(),
                y=scene_pt.y(),
                width=200.0,
                height=80.0,
                z_index=self.board_scene.document.next_z_index(),
                data={
                    "target_pt": [scene_pt.x(), scene_pt.y()],
                    "box_pt": [scene_pt.x() + 120.0, scene_pt.y() - 70.0],
                    "box_w": 190.0,
                    "box_h": 64.0,
                    "text": "Ghi chú chi tiết...",
                    "stroke_color": "#DC2626",
                    "fill_color": "#FFFBEB",
                    "text_color": "#0F172A",
                    "font_size": 12,
                },
            )
        elif tool == "frame":
            idx = len(self.board_scene.document.frames()) + 1
            item = BoardItem(
                kind="frame",
                x=scene_pt.x(),
                y=scene_pt.y(),
                width=10.0,
                height=10.0,
                z_index=self.board_scene.document.next_z_index(is_frame=True),
                data={
                    "title": f"Frame {idx}",
                    "preset": "custom",
                    "bg_color": "#FFFFFF",
                    "border_color": "#3B82F6",
                    "order": idx,
                },
            )
        else:
            item = BoardItem(
                kind="shape",
                x=scene_pt.x(),
                y=scene_pt.y(),
                width=10.0,
                height=10.0,
                z_index=self.board_scene.document.next_z_index(),
                data={
                    "shape_type": tool,
                    "stroke_color": self.shape_stroke_color,
                    "fill_color": self.shape_fill_color,
                    "stroke_width": self.shape_stroke_width,
                },
            )

        from archboard.canvas.items import create_graphics_item
        gitem = create_graphics_item(item, self.board_scene)
        self.board_scene.addItem(gitem)
        self._creating_item = item
        self._creating_gitem = gitem

    def _update_drag_item(self, scene_pt: QPointF, shift: bool) -> None:
        item = self._creating_item
        gitem = self._creating_gitem
        start = self._create_start_scene
        if item is None or gitem is None or start is None:
            return

        if item.kind == "connector":
            pt = snap_angle_point(start, scene_pt) if shift else scene_pt
            item.data["end_pt"] = [pt.x(), pt.y()]
            item.data["end_item_id"] = self._find_anchor_item_at(pt)
            if item.data["end_item_id"] == item.data["start_item_id"]:
                item.data["end_item_id"] = ""
            gitem.sync_from_model()
            return

        if item.kind == "callout":
            item.data["box_pt"] = [scene_pt.x(), scene_pt.y() - float(item.data.get("box_h", 64.0)) * 0.5]
            gitem.sync_from_model()
            return

        dx = scene_pt.x() - start.x()
        dy = scene_pt.y() - start.y()
        if shift and item.kind in ("shape", "revcloud", "frame"):
            side = max(abs(dx), abs(dy))
            dx = math.copysign(side, dx) if dx != 0 else side
            dy = math.copysign(side, dy) if dy != 0 else side

        rect = QRectF(start, QPointF(start.x() + dx, start.y() + dy)).normalized()
        item.x = rect.left()
        item.y = rect.top()
        item.width = max(12.0, rect.width())
        item.height = max(12.0, rect.height())
        gitem.sync_from_model()

    def _finish_drag_item(self) -> None:
        item = self._creating_item
        gitem = self._creating_gitem
        self._creating_item = None
        self._creating_gitem = None
        self._create_start_scene = None
        if item is None or gitem is None:
            return

        self.board_scene.removeItem(gitem)
        # Provide sensible default dimensions if user simply clicked without dragging
        if item.kind == "frame" and item.width < 60.0 and item.height < 60.0:
            item.width, item.height = 1280.0, 720.0
        elif item.kind in ("shape", "revcloud") and item.width < 20.0 and item.height < 20.0:
            item.width, item.height = 180.0, 120.0
        elif item.kind == "connector":
            sp = item.data.get("start_pt", [0, 0])
            ep = item.data.get("end_pt", [0, 0])
            if math.hypot(ep[0] - sp[0], ep[1] - sp[1]) < 12.0:
                item.data["end_pt"] = [sp[0] + 180.0, sp[1]]

        self.board_scene.push_add_command([item], f"Add {item.kind.title()}")
        created_g = self.board_scene.graphics_items.get(item.id)
        if created_g:
            self.board_scene.clearSelection()
            created_g.setSelected(True)
        self.set_tool("select")
        if isinstance(created_g, CalloutGraphicsItem):
            self.start_inline_text_edit(created_g, is_new=False)

    # ------------------------------------------------------------------
    # Drag & Drop Images / PDFs directly onto Canvas
    # ------------------------------------------------------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    ext = Path(url.toLocalFile()).suffix.lower()
                    if ext in IMAGE_EXTS or ext in PDF_EXTS:
                        event.acceptProposedAction()
                        return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if not event.mimeData().hasUrls():
            super().dropEvent(event)
            return
        scene_pt = self.mapToScene(event.position().toPoint())
        img_paths: list[Path] = []
        pdf_paths: list[Path] = []
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            p = Path(url.toLocalFile())
            ext = p.suffix.lower()
            if ext in IMAGE_EXTS:
                img_paths.append(p)
            elif ext in PDF_EXTS:
                pdf_paths.append(p)

        offset = 0.0
        for p in img_paths:
            self.board_scene.insert_image_file(p, QPointF(scene_pt.x() + offset, scene_pt.y() + offset))
            offset += 40.0

        if pdf_paths:
            self.pdf_files_dropped.emit(pdf_paths, QPointF(scene_pt.x() + offset, scene_pt.y()))
        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Clipboard Copy & Paste (Cross-tab BoardItems + OS Screenshots/Files)
    # ------------------------------------------------------------------

    def copy_selection_to_clipboard(self) -> None:
        payload = self.board_scene.serialize_selection_for_clipboard()
        if payload is None:
            return
        QApplication.clipboard().setText(json.dumps(payload, ensure_ascii=False))

    def paste_from_clipboard(self) -> None:
        cb = QApplication.clipboard()
        mime = cb.mimeData()
        center = self.mapToScene(self.viewport().rect().center())

        # 1. Check ArchBoard JSON items (supports cross-tab copy-paste!)
        if mime.hasText():
            txt = mime.text().strip()
            if txt.startswith("{") and '"archboard_clipboard"' in txt:
                try:
                    payload = json.loads(txt)
                    if payload.get("archboard_clipboard"):
                        self.board_scene.paste_from_clipboard_payload(payload, center)
                        return
                except Exception:
                    pass

        # 2. Check pasted image (screenshot / browser copy)
        if mime.hasImage():
            img = cb.image()
            if not img.isNull():
                self.board_scene.insert_qimage(img, center)
                return

        # 3. Check pasted file URLs from Windows Explorer
        if mime.hasUrls():
            pdf_paths: list[Path] = []
            offset = 0.0
            for url in mime.urls():
                if not url.isLocalFile():
                    continue
                p = Path(url.toLocalFile())
                ext = p.suffix.lower()
                if ext in IMAGE_EXTS:
                    self.board_scene.insert_image_file(p, QPointF(center.x() + offset, center.y() + offset))
                    offset += 36.0
                elif ext in PDF_EXTS:
                    pdf_paths.append(p)
            if pdf_paths:
                self.pdf_files_dropped.emit(pdf_paths, center)
                return

        # 4. Plain text pasted -> create auto-fitted Text Box
        if mime.hasText() and mime.text().strip():
            preset = CANVAS_BACKGROUNDS.get(self.board_scene.document.background, CANVAS_BACKGROUNDS["dot_grid"])
            color = "#F8FAFC" if preset.is_dark else "#0F172A"
            pasted = mime.text().strip()
            fit_w, fit_h = compute_textbox_autofit_size(pasted, QFont("Segoe UI", 16))
            item = BoardItem(
                kind="text",
                x=center.x() - fit_w * 0.5,
                y=center.y() - fit_h * 0.5,
                width=fit_w,
                height=fit_h,
                z_index=self.board_scene.document.next_z_index(),
                data={"text": pasted, "color": color, "font_size": 16, "bold": False, "italic": False},
            )
            self.board_scene.push_add_command([item], "Paste Text")

    # ------------------------------------------------------------------
    # Direct On-Canvas Inline Text Editor (TextBox, Sticky, Callout, Shape)
    # ------------------------------------------------------------------

    def start_inline_shape_edit(self, shape_item: ShapeGraphicsItem) -> None:
        """Backward-compatible wrapper for direct inline editing on a ShapeGraphicsItem."""
        self.start_inline_text_edit(shape_item, is_new=False)

    def start_inline_text_edit(self, item: BaseBoardGraphicsItem, *, is_new: bool = False) -> None:
        """Open a live borderless QTextEdit directly inside the item's frame with real-time auto-fit."""
        if item.model.locked:
            return
        if isinstance(item, ShapeGraphicsItem) and not item.supports_text():
            return
        if not isinstance(item, (TextBoxItem, StickyNoteItem, CalloutGraphicsItem, ShapeGraphicsItem)):
            return
        if self._inline_editor is not None:
            self.commit_inline_text_edit()

        self._inline_item = item
        self._inline_is_new = is_new
        self._inline_before = copy.deepcopy(item.model)
        if isinstance(item, CalloutGraphicsItem):
            self._inline_origin_w = float(item.model.data.get("box_w", 190.0))
            self._inline_origin_h = float(item.model.data.get("box_h", 64.0))
        else:
            self._inline_origin_w = float(item.model.width)
            self._inline_origin_h = float(item.model.height)
        item._inline_editing = True
        item.update()

        editor = QTextEdit()
        editor.setFrameShape(QFrame.Shape.NoFrame)
        editor.setAcceptRichText(False)
        editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        editor.viewport().setAutoFillBackground(False)
        editor.document().setDocumentMargin(0.0)

        from archboard.canvas.items import resolve_text_align

        _, qt_align = resolve_text_align(item.model)
        if isinstance(item, TextBoxItem):
            if item.model.data.get("fixed_width"):
                editor.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
            else:
                editor.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
            text_col = QColor(item.model.data.get("color", "#0F172A"))
            pad_css = "0px"
        elif isinstance(item, ShapeGraphicsItem):
            editor.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
            text_col, _ = item._effective_text_colors()
            pad_css = "0px"
        elif isinstance(item, StickyNoteItem):
            editor.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
            text_col = QColor(item.model.data.get("text_color", "#1E293B"))
            pad_css = "0px"
        else:  # CalloutGraphicsItem
            editor.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
            text_col = QColor(item.model.data.get("text_color", "#0F172A"))
            pad_css = "0px"

        doc_opt = editor.document().defaultTextOption()
        doc_opt.setAlignment(qt_align)
        doc_opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        editor.document().setDefaultTextOption(doc_opt)
        editor.setAlignment(qt_align)

        # Explicitly override BOTH QTextEdit and QTextEdit:focus so global themes.py padding/border never bleeds in
        editor.setStyleSheet(
            f"QTextEdit, QTextEdit:focus {{"
            f"  background: transparent;"
            f"  border: none;"
            f"  border-radius: 0px;"
            f"  margin: 0px;"
            f"  color: {text_col.name()};"
            f"  selection-background-color: #1A73E8;"
            f"  selection-color: #FFFFFF;"
            f"  padding: {pad_css};"
            f"}}"
        )
        editor.viewport().setStyleSheet("background: transparent;")

        proxy = QGraphicsProxyWidget()
        proxy.setWidget(editor)
        proxy.setCacheMode(QGraphicsItem.CacheMode.NoCache)
        proxy.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        proxy.setZValue(1e9)
        self.board_scene.addItem(proxy)

        # Disable rubberband drag while dragging to highlight text inside the scene proxy
        self.setDragMode(QGraphicsView.DragMode.NoDrag)

        # Configure exact 1:1 scene-space font & geometry BEFORE populating text
        self._inline_editor = editor
        self._inline_proxy = proxy
        self._reposition_inline_editor()

        initial_text = str(item.model.data.get("text", ""))
        editor.setPlainText(initial_text)
        editor.selectAll()
        editor.setAlignment(qt_align)
        if not initial_text:
            cursor = editor.textCursor()
            cursor.clearSelection()
            editor.setTextCursor(cursor)

        # Apply existing partial inline runs AFTER base font is configured
        from archboard.canvas.items import apply_text_runs_to_qtextdocument

        base_weight = QFont.Weight.Medium if item.model.kind in ("shape", "callout") else QFont.Weight.Normal
        apply_text_runs_to_qtextdocument(
            editor.document(),
            item.model.data.get("text_runs"),
            base_weight=base_weight,
            base_bold=bool(item.model.data.get("bold", False)),
            base_underline=bool(item.model.data.get("underline", False)),
            base_typewriter=bool(item.model.data.get("typewriter", False)),
        )
        # Re-sync proxy height in case bold runs increased line height slightly
        self._reposition_inline_editor()

        # Select all anchored from End -> Start so QTextEdit NEVER scrolls Line 1 off the top!
        if initial_text:
            cur = editor.textCursor()
            cur.movePosition(QTextCursor.MoveOperation.End)
            cur.movePosition(QTextCursor.MoveOperation.Start, QTextCursor.MoveMode.KeepAnchor)
            editor.setTextCursor(cur)
        editor.verticalScrollBar().setValue(0)
        editor.horizontalScrollBar().setValue(0)

        editor.textChanged.connect(self._on_inline_text_changed)
        editor.selectionChanged.connect(self._emit_inline_style_state)
        editor.cursorPositionChanged.connect(self._emit_inline_style_state)
        editor.installEventFilter(self)
        editor.viewport().installEventFilter(self)

        # Repaint underlying item cleanly before focusing so zero double-text flash can appear
        item.update()
        self.viewport().update()

        self.board_scene.setFocusItem(proxy)
        editor.setFocus(Qt.FocusReason.MouseFocusReason)
        self._emit_inline_style_state()

    def _reposition_inline_editor(self) -> None:
        editor = self._inline_editor
        proxy = self._inline_proxy
        item = self._inline_item
        if editor is None or proxy is None or item is None:
            return

        from archboard.canvas.items import font_for_item

        def _apply_scene_font(scene_font: QFont) -> None:
            f = QFont(scene_font)
            editor.setFont(f)
            editor.document().setDefaultFont(f)

        if isinstance(item, TextBoxItem):
            inner_local = item.content_rect().adjusted(6.0, 4.0, -6.0, -4.0)
            _apply_scene_font(item._text_font())
            if item.model.data.get("fixed_width"):
                w = max(24.0, inner_local.width())
            else:
                w = max(56.0, inner_local.width() + 14.0)
            doc_h = float(editor.document().size().height()) if editor.toPlainText() else 0.0
            h = max(24.0, inner_local.height() + 4.0, doc_h + 4.0)
            top_left_scene = item.mapToScene(inner_local.topLeft())
        elif isinstance(item, ShapeGraphicsItem):
            inner_local = shape_text_inner_rect(
                item.content_rect(),
                str(item.model.data.get("shape_type", "rect")),
            )
            shape_font = item._adaptive_font()[0] if hasattr(item, "_adaptive_font") else font_for_item(item.model)
            _apply_scene_font(shape_font)
            w = max(36.0, inner_local.width())
            h = max(24.0, inner_local.height())
            top_left_scene = item.mapToScene(inner_local.topLeft())
        elif isinstance(item, StickyNoteItem):
            inner_local = item.content_rect().adjusted(14.0, 18.0, -14.0, -12.0)
            _apply_scene_font(font_for_item(item.model))
            w = max(48.0, inner_local.width())
            doc_h = float(editor.document().size().height()) if editor.toPlainText() else 0.0
            h = max(36.0, inner_local.height(), doc_h + 4.0)
            top_left_scene = item.mapToScene(inner_local.topLeft())
        elif isinstance(item, CalloutGraphicsItem):
            _, box = item._geom()
            inner_local = box.adjusted(10.0, 6.0, -10.0, -6.0)
            _apply_scene_font(font_for_item(item.model))
            w = max(48.0, inner_local.width() + 6.0)
            h = max(24.0, inner_local.height() + 4.0)
            top_left_scene = item.mapToScene(inner_local.topLeft())
        else:
            return

        iw = max(24, int(math.ceil(w)))
        ih = max(20, int(math.ceil(h)))
        editor.setFixedSize(iw, ih)
        proxy.setPos(top_left_scene)
        proxy.setRotation(float(item.rotation()))
        proxy.resize(float(iw), float(ih))
        editor.verticalScrollBar().setValue(0)
        editor.horizontalScrollBar().setValue(0)

    def _sync_inline_runs_to_model(self) -> None:
        editor = self._inline_editor
        item = self._inline_item
        if editor is None or item is None:
            return
        from archboard.canvas.items import extract_text_runs_from_qtextdocument

        runs = extract_text_runs_from_qtextdocument(
            editor.document(),
            base_bold=bool(item.model.data.get("bold", False)),
            base_underline=bool(item.model.data.get("underline", False)),
            base_typewriter=bool(item.model.data.get("typewriter", False)),
        )
        if runs:
            item.model.data["text_runs"] = runs
        else:
            item.model.data.pop("text_runs", None)

    def inline_selection_style_state(self) -> tuple[bool, bool, bool] | None:
        """Return (bold, underline, typewriter) at the active inline editor cursor/selection."""
        editor = self._inline_editor
        item = self._inline_item
        if editor is None or item is None:
            return None
        from PySide6.QtGui import QTextCharFormat, QTextCursor
        from archboard.canvas.items import resolve_typewriter_font_family

        cur = editor.textCursor()
        if cur.hasSelection():
            probe = QTextCursor(editor.document())
            probe.setPosition(min(cur.selectionStart() + 1, cur.selectionEnd()))
            cf = probe.charFormat()
        else:
            cf = cur.charFormat()

        base_bold = bool(item.model.data.get("bold", False))
        base_ul = bool(item.model.data.get("underline", False))
        base_tw = bool(item.model.data.get("typewriter", False))
        tw_names = {resolve_typewriter_font_family().lower(), "american typewriter", "aleo", "courier new"}

        is_bold = (
            cf.fontWeight() >= int(QFont.Weight.DemiBold)
            if cf.hasProperty(QTextCharFormat.Property.FontWeight)
            else base_bold
        )
        is_ul = (
            bool(cf.fontUnderline())
            if (
                cf.hasProperty(QTextCharFormat.Property.TextUnderlineStyle)
                or cf.hasProperty(QTextCharFormat.Property.FontUnderline)
            )
            else base_ul
        )
        if cf.hasProperty(QTextCharFormat.Property.FontFamilies):
            fams = cf.fontFamilies() or []
            is_tw = (str(fams[0]).lower() in tw_names) if fams else base_tw
        elif cf.hasProperty(QTextCharFormat.Property.FontFamily):
            is_tw = str(cf.fontFamily()).lower() in tw_names
        else:
            is_tw = base_tw
        return (is_bold, is_ul, is_tw)

    def _emit_inline_style_state(self) -> None:
        st = self.inline_selection_style_state()
        if st is not None:
            self.inline_style_changed.emit(st[0], st[1], st[2])

    def apply_inline_text_style(self, style_key: str) -> bool:
        """Toggle Bold, Underline, or Typewriter on the highlighted text range inside the inline editor."""
        editor = self._inline_editor
        item = self._inline_item
        if editor is None or item is None or style_key not in ("bold", "underline", "typewriter"):
            return False
        cur = editor.textCursor()
        if not cur.hasSelection():
            return False

        from PySide6.QtGui import QTextCharFormat
        from archboard.canvas.items import resolve_typewriter_font_family

        st = self.inline_selection_style_state() or (False, False, False)
        cur_val = {"bold": st[0], "underline": st[1], "typewriter": st[2]}[style_key]
        new_val = not cur_val
        base_weight = QFont.Weight.Medium if item.model.kind in ("shape", "callout") else QFont.Weight.Normal

        fmt = QTextCharFormat()
        if style_key == "bold":
            fmt.setFontWeight(QFont.Weight.Bold if new_val else base_weight)
        elif style_key == "underline":
            fmt.setFontUnderline(new_val)
        elif style_key == "typewriter":
            fmt.setFontFamilies([resolve_typewriter_font_family()] if new_val else ["Segoe UI"])

        cur.mergeCharFormat(fmt)
        editor.setTextCursor(cur)
        self._sync_inline_runs_to_model()
        self._on_inline_text_changed()
        self._emit_inline_style_state()
        editor.setFocus(Qt.FocusReason.MouseFocusReason)
        return True

    def _on_inline_text_changed(self) -> None:
        editor = self._inline_editor
        item = self._inline_item
        if editor is None or item is None:
            return
        text = editor.toPlainText()
        item.model.data["text"] = text
        self._sync_inline_runs_to_model()
        runs = item.model.data.get("text_runs") or []
        is_bold = bool(item.model.data.get("bold", False)) or any(bool(r.get("bold")) for r in runs)
        is_tw = bool(item.model.data.get("typewriter", False)) or any(bool(r.get("typewriter")) for r in runs)

        if isinstance(item, TextBoxItem):
            # Preserve scaled wrap width if manually resized; otherwise auto-expand anchored at top-left
            if item.model.data.get("fixed_width"):
                fit_w, fit_h = compute_textbox_wrapped_size(
                    text, item._text_font(), float(item.model.width), text_runs=runs
                )
            else:
                fit_w, fit_h = compute_textbox_autofit_size(text, item._text_font(), text_runs=runs)
            item.model.width = fit_w
            item.model.height = fit_h
            item.sync_from_model()
            self.board_scene.update_connectors_for(item.item_id)
            self._reposition_inline_editor()
        elif isinstance(item, ShapeGraphicsItem):
            base_fs = int(item.model.data.get("font_size", 14))
            stype = str(item.model.data.get("shape_type", "rect"))
            new_w, new_h = compute_shape_autofit_size(
                text,
                base_fs,
                self._inline_origin_w,
                self._inline_origin_h,
                stype,
                bold=is_bold,
                typewriter=is_tw,
            )
            cx = item.model.x + item.model.width * 0.5
            cy = item.model.y + item.model.height * 0.5
            item.model.width = new_w
            item.model.height = new_h
            item.model.x = cx - new_w * 0.5
            item.model.y = cy - new_h * 0.5
            item.model.data["text_ref_w"] = new_w
            item.model.data["text_ref_h"] = new_h
            item.sync_from_model()
            self.board_scene.update_connectors_for(item.item_id)
            self._reposition_inline_editor()
        elif isinstance(item, StickyNoteItem):
            fs = int(item.model.data.get("font_size", 14))
            item.model.height = compute_sticky_autofit_height(
                text,
                fs,
                item.model.width,
                min_h=max(180.0, self._inline_origin_h),
                bold=is_bold,
                typewriter=is_tw,
            )
            item.sync_from_model()
            self.board_scene.update_connectors_for(item.item_id)
            self._reposition_inline_editor()
        elif isinstance(item, CalloutGraphicsItem):
            fs = int(item.model.data.get("font_size", 12))
            bw, bh = compute_callout_autofit_size(text, fs, bold=is_bold, typewriter=is_tw)
            item.model.data["box_w"] = bw
            item.model.data["box_h"] = bh
            item.sync_from_model()
            self._reposition_inline_editor()

    def eventFilter(self, obj, event) -> bool:
        editor = getattr(self, "_inline_editor", None)
        if editor is not None and (obj is editor or obj is editor.viewport()):
            if event.type() == QEvent.Type.Wheel:
                delta = event.angleDelta().y()
                if delta != 0:
                    factor = 1.15 if delta > 0 else (1.0 / 1.15)
                    self.zoom_by(factor)
                event.accept()
                return True
            if obj is editor:
                if event.type() == QEvent.Type.KeyPress:
                    if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                        if event.key() == Qt.Key.Key_B:
                            self.apply_inline_text_style("bold")
                            return True
                        if event.key() == Qt.Key.Key_U:
                            self.apply_inline_text_style("underline")
                            return True
                    if event.key() == Qt.Key.Key_Escape:
                        self.commit_inline_text_edit(cancel=False)
                        return True
                    if (
                        event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                        and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                    ):
                        self.commit_inline_text_edit(cancel=False)
                        return True
                elif event.type() == QEvent.Type.FocusOut:
                    self.commit_inline_text_edit(cancel=False)
                    return False
        return super().eventFilter(obj, event)

    def commit_inline_shape_edit(self, cancel: bool = False) -> None:
        """Backward-compatible wrapper for committing inline edits."""
        self.commit_inline_text_edit(cancel=cancel)

    def commit_inline_text_edit(self, cancel: bool = False) -> None:
        editor = self._inline_editor
        proxy = self._inline_proxy
        item = self._inline_item
        before = self._inline_before
        is_new = self._inline_is_new
        if editor is None or item is None:
            return
        self._sync_inline_runs_to_model()
        final_runs = copy.deepcopy(item.model.data.get("text_runs"))
        self._inline_editor = None
        self._inline_proxy = None
        self._inline_item = None
        self._inline_before = None
        self._inline_is_new = False

        if self.current_tool == "select":
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)

        try:
            editor.removeEventFilter(self)
            editor.viewport().removeEventFilter(self)
            editor.textChanged.disconnect(self._on_inline_text_changed)
            editor.selectionChanged.disconnect(self._emit_inline_style_state)
            editor.cursorPositionChanged.disconnect(self._emit_inline_style_state)
        except Exception:
            pass
        final_text = editor.toPlainText()
        editor.clearFocus()
        editor.hide()
        if proxy is not None:
            try:
                proxy.setWidget(None)
                if proxy.scene() is self.board_scene:
                    self.board_scene.removeItem(proxy)
                proxy.deleteLater()
            except RuntimeError:
                pass
        editor.setParent(None)
        editor.deleteLater()

        item._inline_editing = False
        if cancel:
            if is_new and isinstance(item, TextBoxItem):
                if self.board_scene.undo_stack.canUndo() and self.board_scene.undo_stack.undoText() == "Add Text":
                    self.board_scene.undo_stack.undo()
                else:
                    self.board_scene.apply_item_delete(item.item_id)
                self.viewport().update()
                return
            if before is not None:
                item.model = copy.deepcopy(before)
                item.sync_from_model()
                self.board_scene.update_connectors_for(item.item_id)
            item.update()
            self.viewport().update()
            return

        # Discard brand-new empty TextBox cleanly so invisible ghost text boxes aren't left behind
        if is_new and isinstance(item, TextBoxItem) and not final_text.strip():
            if self.board_scene.undo_stack.canUndo() and self.board_scene.undo_stack.undoText() == "Add Text":
                self.board_scene.undo_stack.undo()
            else:
                self.board_scene.apply_item_delete(item.item_id)
            self.viewport().update()
            return

        item.model.data["text"] = final_text
        if final_runs:
            item.model.data["text_runs"] = final_runs
        else:
            item.model.data.pop("text_runs", None)

        text_unchanged = (
            not is_new
            and before is not None
            and final_text == str(before.data.get("text", ""))
            and (final_runs or None) == (before.data.get("text_runs") or None)
        )
        if not text_unchanged:
            if isinstance(item, TextBoxItem):
                if item.model.data.get("fixed_width"):
                    fit_w, fit_h = compute_textbox_wrapped_size(
                        final_text, item._text_font(), float(item.model.width), text_runs=final_runs
                    )
                else:
                    fit_w, fit_h = compute_textbox_autofit_size(final_text, item._text_font(), text_runs=final_runs)
                item.model.width = fit_w
                item.model.height = fit_h
            elif isinstance(item, ShapeGraphicsItem) and final_text.strip():
                item.model.data["text_ref_w"] = float(item.model.width)
                item.model.data["text_ref_h"] = float(item.model.height)
            elif isinstance(item, CalloutGraphicsItem):
                bw, bh = compute_callout_autofit_size(
                    final_text,
                    int(item.model.data.get("font_size", 12)),
                    bold=bool(item.model.data.get("bold", False)),
                    typewriter=bool(item.model.data.get("typewriter", False)),
                )
                item.model.data["box_w"] = bw
                item.model.data["box_h"] = bh

        item.sync_from_model()
        item.update()
        self.board_scene.update_connectors_for(item.item_id)
        self.viewport().update()

        cmd_label = {
            "text": "Edit Text",
            "sticky": "Edit Sticky Note",
            "callout": "Edit Callout",
            "shape": "Edit Shape Text",
        }.get(item.model.kind, "Edit Text")
        if before is not None and before.to_dict() != item.model.to_dict():
            self.board_scene.push_modify_command([before], [copy.deepcopy(item.model)], cmd_label)

    # ------------------------------------------------------------------
    # Mindmap Quick-Connect Drag (4 Cardinal Ports: Top/Left/Bottom/Right)
    # ------------------------------------------------------------------

    def cancel_active_interactions(self) -> None:
        """Safely tear down any in-progress inline edit, handle drag, quick-connect drag, or hover ref."""
        if self._inline_editor is not None:
            self.commit_inline_shape_edit(cancel=True)
        if self._active_handle_item is not None:
            try:
                self._active_handle_item.finish_handle_drag()
            except RuntimeError:
                pass
            self._active_handle_item = None
        if self._handle_hover_active:
            self._handle_hover_active = False
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if self._qc_hover_item is not None:
            try:
                self._qc_hover_item._hovered_connect_port = None
                self._qc_hover_item.update()
            except RuntimeError:
                pass
            self._qc_hover_item = None
        if self._qc_active:
            if self._qc_source is not None:
                try:
                    self._qc_source.set_highlight_connect_port(None)
                except RuntimeError:
                    pass
            if self._qc_target_item is not None:
                try:
                    self._qc_target_item.set_highlight_connect_port(None)
                except RuntimeError:
                    pass
            if self._qc_gitem is not None:
                try:
                    self.board_scene.removeItem(self._qc_gitem)
                except RuntimeError:
                    pass
            self._qc_active = False
            self._qc_source = None
            self._qc_start_port = ""
            self._qc_model = None
            self._qc_gitem = None
            self._qc_target_item = None
            self._qc_target_port = ""

    def _find_selected_handle(
        self, scene_pt: QPointF
    ) -> tuple[BaseBoardGraphicsItem | None, str]:
        """Top-priority zoom-invariant hit-test for resize/rotate handles on selected items.

        Runs at the view level BEFORE QGraphicsScene dispatch so neighboring or overlapping
        higher-z unselected items can NEVER steal a scale or rotate click from the selected object.
        """
        zoom = max(0.2, self.current_zoom())
        # Comfortable zoom-invariant hit radius (~11 screen px, at least 7 scene px)
        hit_r = max(7.0, 11.0 / zoom)
        best_item: BaseBoardGraphicsItem | None = None
        best_handle: str = ""
        best_dist = hit_r + 1.0

        selected = sorted(
            self.board_scene.selected_board_items(),
            key=lambda g: g.zValue(),
            reverse=True,
        )
        for gitem in selected:
            if gitem.model.locked:
                continue
            local_pt = gitem.mapFromScene(scene_pt)
            for name, hrect in gitem._handle_rects().items():
                c = hrect.center()
                d = math.hypot(local_pt.x() - c.x(), local_pt.y() - c.y())
                if d <= hit_r and d < best_dist:
                    best_dist = d
                    best_item = gitem
                    best_handle = name
        return best_item, best_handle

    def _update_handle_hover(self, scene_pt: QPointF) -> bool:
        """Show exact resize/rotate cursor whenever hovering a selected item's handle."""
        h_item, h_name = self._find_selected_handle(scene_pt)
        if h_item is not None and h_name:
            self._handle_hover_active = True
            if h_name == "rot":
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            elif h_name in ("tl", "br"):
                self.viewport().setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif h_name in ("tr", "bl"):
                self.viewport().setCursor(Qt.CursorShape.SizeBDiagCursor)
            elif h_name in ("tm", "bm"):
                self.viewport().setCursor(Qt.CursorShape.SizeVerCursor)
            elif h_name in ("ml", "mr"):
                self.viewport().setCursor(Qt.CursorShape.SizeHorCursor)
            return True

        if self._handle_hover_active:
            self._handle_hover_active = False
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        return False

    def _find_selected_connect_dot(
        self, scene_pt: QPointF
    ) -> tuple[BaseBoardGraphicsItem | None, str]:
        """Top-priority zoom-invariant hit-test for the 4 outer blue connect dots on selected items.

        Runs at the view level BEFORE QGraphicsScene dispatch so existing connectors passing
        over a port can never steal hover or click events from the blue connect dot.
        """
        zoom = max(0.2, self.current_zoom())
        # Always at least 15 screen pixels (and >= 11 scene px) of forgiving click area
        hit_r = max(11.0, 15.0 / zoom)
        best_item: BaseBoardGraphicsItem | None = None
        best_port: str = ""
        best_dist = hit_r + 1.0

        for gitem in self.board_scene.selected_board_items():
            if gitem.model.locked or gitem._crop_mode or not gitem.supports_quick_connect():
                continue
            local_pt = gitem.mapFromScene(scene_pt)
            for port, drect in gitem.connect_dot_rects().items():
                c = drect.center()
                d = math.hypot(local_pt.x() - c.x(), local_pt.y() - c.y())
                if d <= hit_r and d < best_dist:
                    best_dist = d
                    best_item = gitem
                    best_port = port
        return best_item, best_port

    def _update_connect_dot_hover(self, scene_pt: QPointF) -> bool:
        """Update hover halo & cursor when pointer is over a selected item's connect dot."""
        hit_item, hit_port = self._find_selected_connect_dot(scene_pt)

        prev = self._qc_hover_item
        if prev is not None and prev is not hit_item:
            try:
                if prev._hovered_connect_port is not None:
                    prev._hovered_connect_port = None
                    prev.update()
            except RuntimeError:
                pass
            self._qc_hover_item = None

        if hit_item is not None and hit_port:
            self._qc_hover_item = hit_item
            if hit_item._hovered_connect_port != hit_port:
                hit_item._hovered_connect_port = hit_port
                hit_item.update()
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self.viewport().setToolTip("Drag to add mindmap connection")
            return True

        if prev is not None:
            try:
                if prev._hovered_connect_port is not None:
                    prev._hovered_connect_port = None
                    prev.update()
            except RuntimeError:
                pass
            self._qc_hover_item = None
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            self.viewport().setToolTip("")
        return False

    def begin_quick_connect(self, source_item: BaseBoardGraphicsItem, start_port: str) -> None:
        """Start dragging a live cubic Bezier mindmap connector from a cardinal port."""
        if self._inline_editor is not None:
            self.commit_inline_shape_edit()
        if start_port not in CARDINAL_PORTS:
            return

        start_pt = cardinal_port_point_for_model(source_item.model, start_port)
        # Keep mindmap connectors just behind shapes (still above frames) so handles & connect dots stay on top
        conn_z = min(source_item.model.z_index, self.board_scene.document.min_z_index(include_frames=False)) - 0.05
        model = BoardItem(
            kind="connector",
            x=start_pt.x(),
            y=start_pt.y(),
            width=10.0,
            height=10.0,
            z_index=conn_z,
            data={
                "start_item_id": source_item.item_id,
                "start_port": start_port,
                "end_item_id": "",
                "end_port": "",
                "start_pt": [start_pt.x(), start_pt.y()],
                "end_pt": [start_pt.x() + 2.0, start_pt.y() + 2.0],
                "stroke_color": "#2563EB",
                "stroke_width": 2.5,
                "arrow_end": True,
                "curved": True,
            },
        )
        gitem = ConnectorGraphicsItem(model, self.board_scene)
        self.board_scene.addItem(gitem)

        self._qc_active = True
        self._qc_source = source_item
        self._qc_start_port = start_port
        self._qc_model = model
        self._qc_gitem = gitem
        self._qc_target_item = None
        self._qc_target_port = ""
        source_item.set_highlight_connect_port(start_port)
        self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def _find_nearest_connect_port(
        self,
        scene_pt: QPointF,
        exclude_id: str,
    ) -> tuple[BaseBoardGraphicsItem | None, str, QPointF | None]:
        """Find nearest target item's cardinal port within snap radius (or inside target bounds)."""
        snap_r = max(32.0, 28.0 / max(0.25, self.current_zoom()))
        best_item: BaseBoardGraphicsItem | None = None
        best_port: str = ""
        best_pt: QPointF | None = None
        best_dist = snap_r + 1.0

        # 1. Check direct proximity to any cardinal port across all eligible items
        for iid, gitem in self.board_scene.graphics_items.items():
            if iid == exclude_id or gitem.model.deleted or not gitem.supports_quick_connect():
                continue
            b = gitem.model.bounding_rect()
            if (
                scene_pt.x() < b[0] - snap_r - 24.0
                or scene_pt.x() > b[2] + snap_r + 24.0
                or scene_pt.y() < b[1] - snap_r - 24.0
                or scene_pt.y() > b[3] + snap_r + 24.0
            ):
                continue
            inside = b[0] <= scene_pt.x() <= b[2] and b[1] <= scene_pt.y() <= b[3]
            for port in CARDINAL_PORTS:
                pt = cardinal_port_point_for_model(gitem.model, port)
                d = math.hypot(scene_pt.x() - pt.x(), scene_pt.y() - pt.y())
                if d <= snap_r and d < best_dist:
                    best_dist = d
                    best_item = gitem
                    best_port = port
                    best_pt = pt
            # If cursor is directly inside the target item and didn't already hit a closer port, pick nearest port on it
            if inside and best_item is None:
                inner_best_d = 1e9
                for port in CARDINAL_PORTS:
                    pt = cardinal_port_point_for_model(gitem.model, port)
                    d = math.hypot(scene_pt.x() - pt.x(), scene_pt.y() - pt.y())
                    if d < inner_best_d:
                        inner_best_d = d
                        best_item = gitem
                        best_port = port
                        best_pt = pt
                        best_dist = 0.0

        return best_item, best_port, best_pt

    def _update_quick_connect(self, scene_pt: QPointF) -> None:
        if not self._qc_active or self._qc_model is None or self._qc_gitem is None or self._qc_source is None:
            return
        tgt_item, tgt_port, tgt_pt = self._find_nearest_connect_port(scene_pt, self._qc_source.item_id)

        if self._qc_target_item is not None and self._qc_target_item is not tgt_item:
            self._qc_target_item.set_highlight_connect_port(None)
        self._qc_target_item = tgt_item
        self._qc_target_port = tgt_port

        if tgt_item is not None and tgt_pt is not None:
            tgt_item.set_highlight_connect_port(tgt_port)
            self._qc_model.data["end_item_id"] = tgt_item.item_id
            self._qc_model.data["end_port"] = tgt_port
            self._qc_model.data["end_pt"] = [tgt_pt.x(), tgt_pt.y()]
        else:
            self._qc_model.data["end_item_id"] = ""
            self._qc_model.data["end_port"] = ""
            self._qc_model.data["end_pt"] = [scene_pt.x(), scene_pt.y()]
        self._qc_gitem.sync_from_model()

    def _finish_quick_connect(self) -> None:
        source = self._qc_source
        target = self._qc_target_item
        model = self._qc_model
        gitem = self._qc_gitem

        self._qc_active = False
        self._qc_source = None
        self._qc_start_port = ""
        self._qc_model = None
        self._qc_gitem = None
        self._qc_target_item = None
        self._qc_target_port = ""

        if source is not None:
            source.set_highlight_connect_port(None)
        if target is not None:
            target.set_highlight_connect_port(None)
        self.set_tool(self.current_tool)

        if gitem is not None:
            self.board_scene.removeItem(gitem)
        if model is None:
            return

        sp = model.data.get("start_pt", [0.0, 0.0])
        ep = model.data.get("end_pt", [0.0, 0.0])
        dist = math.hypot(ep[0] - sp[0], ep[1] - sp[1])
        if model.data.get("end_item_id") or dist >= 16.0:
            self.board_scene.push_add_command([model], "Quick Connect")
            created_g = self.board_scene.graphics_items.get(model.id)
            if created_g:
                self.board_scene.clearSelection()
                created_g.setSelected(True)

