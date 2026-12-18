"""Microsoft Whiteboard-style rotatable straightedge Ruler with edge snapping for ink."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsSceneMouseEvent, QGraphicsSceneWheelEvent


class RulerGraphicsItem(QGraphicsItem):
    """Draggable, rotatable translucent ruler that snaps pen strokes to its edges."""

    def __init__(self, length: float = 720.0, thickness: float = 68.0) -> None:
        super().__init__()
        self._length = length
        self._thickness = thickness
        self._angle_deg = 0.0
        self.setZValue(900_000)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def boundingRect(self) -> QRectF:
        return QRectF(-self._length * 0.5, -self._thickness * 0.5, self._length, self._thickness)

    def set_angle_deg(self, angle: float) -> None:
        angle = angle % 360.0
        # Subtle magnetic snap to architectural angles
        for target in (0.0, 15.0, 30.0, 45.0, 60.0, 90.0, 120.0, 135.0, 150.0, 180.0, 225.0, 270.0, 315.0, 360.0):
            if abs(angle - target) <= 2.0:
                angle = target % 360.0
                break
        self._angle_deg = angle
        self.setRotation(angle)
        self.update()

    def angle_deg(self) -> float:
        return self._angle_deg

    def wheelEvent(self, event: QGraphicsSceneWheelEvent) -> None:
        delta = event.delta()
        step = 1.0 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 5.0
        self.set_angle_deg(self._angle_deg + (step if delta > 0 else -step))
        event.accept()

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def snap_scene_point(self, scene_pt: QPointF, threshold: float = 22.0) -> QPointF | None:
        """If `scene_pt` is within `threshold` of top or bottom ruler edge, return snapped scene point."""
        if not self.isVisible():
            return None
        local = self.mapFromScene(scene_pt)
        half_l = self._length * 0.5 + 30.0
        half_t = self._thickness * 0.5
        if abs(local.x()) > half_l:
            return None
        if abs(local.y() - (-half_t)) <= threshold:
            return self.mapToScene(QPointF(local.x(), -half_t))
        if abs(local.y() - half_t) <= threshold:
            return self.mapToScene(QPointF(local.x(), half_t))
        return None

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.boundingRect()

        # Translucent brushed ruler body
        painter.setBrush(QBrush(QColor(248, 250, 252, 220)))
        painter.setPen(QPen(QColor(59, 130, 246, 220), 1.6))
        painter.drawRoundedRect(rect, 6, 6)

        # Tick marks along top and bottom edges
        tick_pen = QPen(QColor(71, 85, 105, 180), 1.0)
        painter.setPen(tick_pen)
        half_l = int(self._length * 0.5)
        half_t = self._thickness * 0.5
        for x in range(-half_l + 10, half_l - 9, 10):
            major = (x % 50 == 0)
            tick_h = 13.0 if major else 6.0
            painter.drawLine(QPointF(x, -half_t), QPointF(x, -half_t + tick_h))
            painter.drawLine(QPointF(x, half_t), QPointF(x, half_t - tick_h))

        # Center angle badge
        badge_rect = QRectF(-38, -14, 76, 28)
        painter.setBrush(QBrush(QColor(37, 99, 235, 230)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(badge_rect, 12, 12)

        painter.setPen(QColor(255, 255, 255))
        font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        painter.setFont(font)
        display_deg = self._angle_deg % 180.0
        if display_deg > 90.0:
            display_deg = display_deg - 180.0
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, f"{display_deg:.0f}°")
        painter.restore()
