"""Unified Google Material Rounded crisp SVG/QPainter icon factory (zero emojis)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def make_tool_icon(name: str, dark_mode: bool = False, size: int = 24, color_override: str | None = None) -> QIcon:
    """Render crisp HiDPI Material Rounded monochrome icons scaled cleanly to `size`."""
    # Render at 2x internal resolution for ultra-sharp HiDPI antialiasing
    scale = 2
    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(scale)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # Normalize coordinate space to 24x24 viewBox
    s = size / 24.0
    p.scale(s, s)

    fg = QColor(color_override) if color_override else (QColor("#F3F5F8") if dark_mode else QColor("#1F242D"))
    accent = QColor("#8AB4F8") if dark_mode else QColor("#1A73E8")
    danger = QColor("#F28B82") if dark_mode else QColor("#D93025")

    pen = QPen(fg, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "home":
        p.drawPolyline(QPolygonF([QPointF(3, 10.5), QPointF(12, 3), QPointF(21, 10.5)]))
        p.drawPolyline(QPolygonF([QPointF(5.5, 9.5), QPointF(5.5, 20), QPointF(18.5, 20), QPointF(18.5, 9.5)]))
    elif name == "board":
        p.setPen(QPen(accent if not color_override else fg, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawRoundedRect(QRectF(3.5, 3.5, 17, 17), 3, 3)
        p.drawLine(QPointF(3.5, 9), QPointF(20.5, 9))
        p.drawLine(QPointF(9.5, 9), QPointF(9.5, 20.5))
    elif name == "cloud":
        path = QPainterPath()
        path.moveTo(7.5, 19)
        path.lineTo(17.2, 19)
        path.arcTo(QRectF(13.5, 11.5, 7.5, 7.5), -90, 180)
        path.arcTo(QRectF(6.5, 6, 10.5, 10.5), 10, 170)
        path.arcTo(QRectF(3, 11.5, 7.5, 7.5), 90, 180)
        p.drawPath(path)
    elif name == "cloud_upload":
        p.drawLine(QPointF(12, 12.5), QPointF(12, 20.5))
        p.drawPolyline(QPolygonF([QPointF(9, 15.5), QPointF(12, 12.5), QPointF(15, 15.5)]))
        p.drawArc(QRectF(4, 10.5, 7, 7), 85 * 16, 145 * 16)
        p.drawArc(QRectF(7, 4.5, 10, 10), 15 * 16, 165 * 16)
        p.drawArc(QRectF(13, 10.5, 7, 7), -50 * 16, 145 * 16)
    elif name == "sync":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 145 * 16)
        p.drawPolyline(QPolygonF([QPointF(16.2, 5.2), QPointF(19.0, 7.6), QPointF(15.5, 8.8)]))
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 215 * 16, 145 * 16)
        p.drawPolyline(QPolygonF([QPointF(7.8, 18.8), QPointF(5.0, 16.4), QPointF(8.5, 15.2)]))
    elif name == "save":
        p.drawRoundedRect(QRectF(4, 3.5, 16, 17), 2.5, 2.5)
        p.drawRect(QRectF(7.5, 3.5, 8, 5))
        p.drawRect(QRectF(7.5, 13, 9, 7.5))
    elif name == "export":
        p.drawPolyline(QPolygonF([QPointF(4, 15), QPointF(4, 19.5), QPointF(20, 19.5), QPointF(20, 15)]))
        p.drawLine(QPointF(12, 4), QPointF(12, 15))
        p.drawPolyline(QPolygonF([QPointF(8, 11), QPointF(12, 15), QPointF(16, 11)]))
    elif name == "undo":
        p.drawPolyline(QPolygonF([QPointF(9, 14), QPointF(4, 9), QPointF(9, 4)]))
        path = QPainterPath()
        path.moveTo(4.5, 9)
        path.lineTo(14.5, 9)
        path.arcTo(QRectF(9, 9, 11, 11), 90, -180)
        path.lineTo(11, 20)
        p.drawPath(path)
    elif name == "redo":
        p.drawPolyline(QPolygonF([QPointF(15, 14), QPointF(20, 9), QPointF(15, 4)]))
        path = QPainterPath()
        path.moveTo(19.5, 9)
        path.lineTo(9.5, 9)
        path.arcTo(QRectF(4, 9, 11, 11), 90, 180)
        path.lineTo(13, 20)
        p.drawPath(path)
    elif name == "minimap":
        p.drawPolyline(QPolygonF([QPointF(3.5, 6), QPointF(9.2, 3.5), QPointF(14.8, 6), QPointF(20.5, 3.5), QPointF(20.5, 18), QPointF(14.8, 20.5), QPointF(9.2, 18), QPointF(3.5, 20.5), QPointF(3.5, 6)]))
        p.drawLine(QPointF(9.2, 3.5), QPointF(9.2, 18))
        p.drawLine(QPointF(14.8, 6), QPointF(14.8, 20.5))
    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.4, 3.4)
        p.drawEllipse(QPointF(12, 12), 7.6, 7.6)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            p.drawLine(QPointF(12 + 7.4 * math.cos(rad), 12 + 7.4 * math.sin(rad)), QPointF(12 + 9.6 * math.cos(rad), 12 + 9.6 * math.sin(rad)))
    elif name == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "minus":
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "chevron_down":
        p.drawPolyline(QPolygonF([QPointF(6.5, 9.5), QPointF(12, 15), QPointF(17.5, 9.5)]))
    elif name == "check":
        p.drawPolyline(QPolygonF([QPointF(5, 12.5), QPointF(10, 17.5), QPointF(19.5, 7)]))
    elif name == "close":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif name == "folder":
        p.drawPolygon(QPolygonF([QPointF(3.5, 6), QPointF(9.5, 6), QPointF(11.5, 8.5), QPointF(20.5, 8.5), QPointF(20.5, 19), QPointF(3.5, 19)]))
    elif name == "pin":
        p.drawLine(QPointF(12, 17), QPointF(12, 21))
        p.drawPolygon(QPolygonF([QPointF(7, 17), QPointF(17, 17), QPointF(15, 12), QPointF(15, 6), QPointF(17, 4), QPointF(7, 4), QPointF(9, 6), QPointF(9, 12)]))
    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawLine(QPointF(12, 7.5), QPointF(12, 12))
        p.drawLine(QPointF(12, 12), QPointF(15.5, 14))
    elif name == "users":
        p.drawEllipse(QPointF(9, 8.5), 3.2, 3.2)
        p.drawArc(QRectF(3.5, 14, 11, 8), 0, 180 * 16)
        p.drawEllipse(QPointF(16.5, 9.5), 2.5, 2.5)
        p.drawArc(QRectF(13.5, 14.5, 7.5, 6.5), 0, 140 * 16)
    elif name == "select":
        p.drawPolygon(QPolygonF([QPointF(5, 4), QPointF(11.5, 20), QPointF(13.8, 13.8), QPointF(20, 11.5)]))
    elif name == "pan":
        p.drawRoundedRect(QRectF(7.5, 10, 9.5, 10), 4.2, 4.2)
        for x, top_y in ((9, 5.5), (12, 4), (15, 5.5), (17.2, 8)):
            p.drawLine(QPointF(x, 10.5), QPointF(x, top_y))
        p.drawLine(QPointF(7.5, 14.5), QPointF(4.8, 12))
    elif name == "pen":
        p.drawPolygon(QPolygonF([QPointF(4, 20), QPointF(5.6, 15.2), QPointF(16.8, 4), QPointF(20, 7.2), QPointF(8.8, 18.4)]))
    elif name == "highlighter":
        p.drawPolygon(QPolygonF([QPointF(9, 11), QPointF(15.5, 4.5), QPointF(19.5, 8.5), QPointF(13, 15)]))
        p.drawPolygon(QPolygonF([QPointF(9, 11), QPointF(5, 15), QPointF(5, 19), QPointF(9, 19), QPointF(13, 15)]))
    elif name == "pencil":
        p.drawPolygon(QPolygonF([QPointF(4, 20), QPointF(5.8, 14.8), QPointF(16.5, 4), QPointF(20, 7.5), QPointF(9.2, 18.2)]))
        p.drawLine(QPointF(14, 6.5), QPointF(17.5, 10))
    elif name == "eraser_stroke":
        p.drawPolygon(QPolygonF([QPointF(8, 20), QPointF(3.5, 15.5), QPointF(13.5, 5.5), QPointF(20, 12), QPointF(12, 20)]))
        p.drawLine(QPointF(8, 20), QPointF(20.5, 20))
        p.drawLine(QPointF(8.5, 10.5), QPointF(15, 17))
    elif name == "eraser_partial":
        p.drawPolygon(QPolygonF([QPointF(7.5, 19.5), QPointF(3.5, 15.5), QPointF(13, 6), QPointF(19, 12), QPointF(11.5, 19.5)]))
        dash = QPen(fg, 1.85, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap)
        p.setPen(dash)
        p.drawLine(QPointF(14, 19.5), QPointF(21, 19.5))
    elif name == "ruler":
        p.drawPolygon(QPolygonF([QPointF(3.5, 8.5), QPointF(8.5, 3.5), QPointF(20.5, 15.5), QPointF(15.5, 20.5)]))
        p.drawLine(QPointF(8.5, 8.5), QPointF(10.5, 6.5))
        p.drawLine(QPointF(11.5, 11.5), QPointF(13.5, 9.5))
        p.drawLine(QPointF(14.5, 14.5), QPointF(16.5, 12.5))
    elif name == "sticky":
        p.drawPolygon(QPolygonF([QPointF(4.5, 4), QPointF(15.5, 4), QPointF(20, 8.5), QPointF(20, 20), QPointF(4.5, 20)]))
        p.drawPolyline(QPolygonF([QPointF(15.5, 4), QPointF(15.5, 8.5), QPointF(20, 8.5)]))
    elif name == "text":
        p.drawPolyline(QPolygonF([QPointF(5, 7.5), QPointF(5, 4.5), QPointF(19, 4.5), QPointF(19, 7.5)]))
        p.drawLine(QPointF(12, 4.5), QPointF(12, 19.5))
        p.drawLine(QPointF(8.5, 19.5), QPointF(15.5, 19.5))
    elif name == "rect":
        p.drawRoundedRect(QRectF(3.5, 5.5, 17, 13), 2.5, 2.5)
    elif name == "ellipse":
        p.drawEllipse(QRectF(3.5, 5.5, 17, 13))
    elif name == "line":
        p.drawLine(QPointF(5, 19), QPointF(19, 5))
    elif name == "arrow":
        p.drawLine(QPointF(5, 19), QPointF(19, 5))
        p.drawPolyline(QPolygonF([QPointF(11.5, 5), QPointF(19, 5), QPointF(19, 12.5)]))
    elif name == "revcloud":
        path = QPainterPath()
        path.moveTo(7.5, 18.5)
        path.lineTo(17.2, 18.5)
        path.arcTo(QRectF(13.5, 11, 7.5, 7.5), -90, 180)
        path.arcTo(QRectF(6.5, 5.5, 10.5, 10.5), 10, 170)
        path.arcTo(QRectF(3, 11, 7.5, 7.5), 90, 180)
        p.drawPath(path)
    elif name == "callout":
        p.drawPolyline(QPolygonF([QPointF(3.5, 19), QPointF(9, 11), QPointF(12.5, 11)]))
        p.drawRoundedRect(QRectF(12.5, 6, 8, 9.5), 2, 2)
    elif name == "frame":
        p.drawLine(QPointF(2.5, 6.5), QPointF(21.5, 6.5))
        p.drawLine(QPointF(2.5, 17.5), QPointF(21.5, 17.5))
        p.drawLine(QPointF(6.5, 2.5), QPointF(6.5, 21.5))
        p.drawLine(QPointF(17.5, 2.5), QPointF(17.5, 21.5))
    elif name == "image":
        p.drawRoundedRect(QRectF(3.5, 4, 17, 16), 2.5, 2.5)
        p.drawEllipse(QPointF(8.8, 9.2), 1.6, 1.6)
        p.drawPolyline(QPolygonF([QPointF(4.5, 18.5), QPointF(10.5, 12.5), QPointF(14.5, 16), QPointF(17, 13.5), QPointF(20, 17)]))
    elif name == "pdf":
        p.drawPolygon(QPolygonF([QPointF(5, 3), QPointF(14.5, 3), QPointF(19, 7.5), QPointF(19, 21), QPointF(5, 21)]))
        p.drawPolyline(QPolygonF([QPointF(14.5, 3), QPointF(14.5, 7.5), QPointF(19, 7.5)]))
        p.drawLine(QPointF(8.5, 12.5), QPointF(15.5, 12.5))
        p.drawLine(QPointF(8.5, 16.5), QPointF(13.5, 16.5))
    elif name == "crop":
        p.drawPolyline(QPolygonF([QPointF(6.5, 3), QPointF(6.5, 17.5), QPointF(21, 17.5)]))
        p.drawPolyline(QPolygonF([QPointF(17.5, 21), QPointF(17.5, 6.5), QPointF(3, 6.5)]))
    elif name == "reset_crop":
        p.drawRect(QRectF(5.5, 5.5, 13, 13))
        p.drawLine(QPointF(4, 4), QPointF(20, 20))
    elif name == "rotate_90":
        p.drawArc(QRectF(4, 4, 16, 16), 35 * 16, 290 * 16)
        p.drawPolyline(QPolygonF([QPointF(19.5, 4), QPointF(19.5, 9), QPointF(14.5, 9)]))
    elif name == "lock":
        p.drawRoundedRect(QRectF(5, 11, 14, 9.5), 2.5, 2.5)
        p.drawArc(QRectF(8, 4.5, 8, 9), 0, 180 * 16)
        p.drawLine(QPointF(8, 9), QPointF(8, 11))
        p.drawLine(QPointF(16, 9), QPointF(16, 11))
    elif name == "unlock":
        p.drawRoundedRect(QRectF(5, 11, 14, 9.5), 2.5, 2.5)
        p.drawArc(QRectF(8, 4.5, 8, 9), 20 * 16, 160 * 16)
        p.drawLine(QPointF(8, 9), QPointF(8, 11))
    elif name == "bring_front":
        p.drawRoundedRect(QRectF(8.5, 8.5, 11.5, 11.5), 2, 2)
        p.drawPolyline(QPolygonF([QPointF(6, 15.5), QPointF(4, 15.5), QPointF(4, 4), QPointF(15.5, 4), QPointF(15.5, 6)]))
    elif name == "send_back":
        p.drawRoundedRect(QRectF(4, 4, 11.5, 11.5), 2, 2)
        p.drawPolyline(QPolygonF([QPointF(18, 8.5), QPointF(20, 8.5), QPointF(20, 20), QPointF(8.5, 20), QPointF(8.5, 18)]))
    elif name == "duplicate":
        p.drawRoundedRect(QRectF(9, 9, 11, 11), 2, 2)
        p.drawPolyline(QPolygonF([QPointF(6, 15), QPointF(4, 15), QPointF(4, 4), QPointF(15, 4), QPointF(15, 6)]))
    elif name == "delete":
        p.setPen(QPen(danger, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        p.drawPolyline(QPolygonF([QPointF(6, 6.5), QPointF(6.8, 19.5), QPointF(17.2, 19.5), QPointF(18, 6.5)]))
        p.drawPolyline(QPolygonF([QPointF(9, 6.5), QPointF(9, 4), QPointF(15, 4), QPointF(15, 6.5)]))
    elif name == "palette":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        for pt, col in (
            (QPointF(8.5, 9.5), "#DC2626"),
            (QPointF(12.5, 7.8), "#1A73E8"),
            (QPointF(15.8, 10.5), "#16A34A"),
            (QPointF(14.2, 15.2), "#FACC15"),
        ):
            p.setBrush(QBrush(QColor(col)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(pt, 1.6, 1.6)
    elif name == "sun":
        p.drawEllipse(QPointF(12, 12), 4.0, 4.0)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            p.drawLine(
                QPointF(12 + 6.5 * math.cos(rad), 12 + 6.5 * math.sin(rad)),
                QPointF(12 + 9.0 * math.cos(rad), 12 + 9.0 * math.sin(rad)),
            )
    elif name == "moon":
        path = QPainterPath()
        path.moveTo(19.5, 14.5)
        path.arcTo(QRectF(4.0, 4.0, 16.0, 16.0), -20, -250)
        path.arcTo(QRectF(9.0, 3.0, 12.5, 12.5), 115, 145)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6.2, 6.2)
        p.drawLine(QPointF(15.2, 15.2), QPointF(20.0, 20.0))
    elif name == "chevron_left":
        p.drawPolyline(QPolygonF([QPointF(15.0, 6.0), QPointF(9.0, 12.0), QPointF(15.0, 18.0)]))
    elif name == "chevron_right":
        p.drawPolyline(QPolygonF([QPointF(9.0, 6.0), QPointF(15.0, 12.0), QPointF(9.0, 18.0)]))
    elif name == "align_quick" or name == "align_left":
        p.drawLine(QPointF(4.5, 4.0), QPointF(4.5, 20.0))
        p.drawRoundedRect(QRectF(7.5, 6.0, 12.0, 4.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(7.5, 13.5, 8.0, 4.5), 1.5, 1.5)
    elif name == "align_center_x":
        p.drawLine(QPointF(12.0, 3.5), QPointF(12.0, 20.5))
        p.drawRoundedRect(QRectF(5.5, 6.0, 13.0, 4.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(7.5, 13.5, 9.0, 4.5), 1.5, 1.5)
    elif name == "align_right":
        p.drawLine(QPointF(19.5, 4.0), QPointF(19.5, 20.0))
        p.drawRoundedRect(QRectF(4.5, 6.0, 12.0, 4.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(8.5, 13.5, 8.0, 4.5), 1.5, 1.5)
    elif name == "align_top":
        p.drawLine(QPointF(4.0, 4.5), QPointF(20.0, 4.5))
        p.drawRoundedRect(QRectF(6.0, 7.5, 4.5, 12.0), 1.5, 1.5)
        p.drawRoundedRect(QRectF(13.5, 7.5, 4.5, 8.0), 1.5, 1.5)
    elif name == "align_center_y":
        p.drawLine(QPointF(3.5, 12.0), QPointF(20.5, 12.0))
        p.drawRoundedRect(QRectF(6.0, 5.5, 4.5, 13.0), 1.5, 1.5)
        p.drawRoundedRect(QRectF(13.5, 7.5, 4.5, 9.0), 1.5, 1.5)
    elif name == "align_bottom":
        p.drawLine(QPointF(4.0, 19.5), QPointF(20.0, 19.5))
        p.drawRoundedRect(QRectF(6.0, 4.5, 4.5, 12.0), 1.5, 1.5)
        p.drawRoundedRect(QRectF(13.5, 8.5, 4.5, 8.0), 1.5, 1.5)
    elif name in ("mindmap", "mindmap_lr"):
        p.drawRoundedRect(QRectF(3.0, 9.5, 5.5, 5.0), 1.5, 1.5)
        p.drawRoundedRect(QRectF(15.0, 4.0, 6.0, 4.0), 1.4, 1.4)
        p.drawRoundedRect(QRectF(15.0, 10.0, 6.0, 4.0), 1.4, 1.4)
        p.drawRoundedRect(QRectF(15.0, 16.0, 6.0, 4.0), 1.4, 1.4)
        p.drawLine(QPointF(8.5, 12.0), QPointF(15.0, 12.0))
        path = QPainterPath(QPointF(8.5, 12.0))
        path.cubicTo(11.8, 12.0, 11.8, 6.0, 15.0, 6.0)
        path.moveTo(8.5, 12.0)
        path.cubicTo(11.8, 12.0, 11.8, 18.0, 15.0, 18.0)
        p.drawPath(path)
    elif name == "mindmap_tb":
        p.drawRoundedRect(QRectF(9.0, 3.0, 6.0, 4.8), 1.5, 1.5)
        p.drawRoundedRect(QRectF(3.5, 15.5, 4.8, 5.0), 1.4, 1.4)
        p.drawRoundedRect(QRectF(9.6, 15.5, 4.8, 5.0), 1.4, 1.4)
        p.drawRoundedRect(QRectF(15.7, 15.5, 4.8, 5.0), 1.4, 1.4)
        p.drawLine(QPointF(12.0, 7.8), QPointF(12.0, 15.5))
        path = QPainterPath(QPointF(12.0, 7.8))
        path.cubicTo(12.0, 11.8, 5.9, 11.8, 5.9, 15.5)
        path.moveTo(12.0, 7.8)
        path.cubicTo(12.0, 11.8, 18.1, 11.8, 18.1, 15.5)
        p.drawPath(path)
    elif name == "external_link":
        p.drawPolyline(QPolygonF([QPointF(14.5, 4.5), QPointF(19.5, 4.5), QPointF(19.5, 9.5)]))
        p.drawLine(QPointF(10.5, 13.5), QPointF(19.2, 4.8))
        path = QPainterPath()
        path.moveTo(11.0, 5.5)
        path.lineTo(6.0, 5.5)
        path.quadTo(4.5, 5.5, 4.5, 7.0)
        path.lineTo(4.5, 18.0)
        path.quadTo(4.5, 19.5, 6.0, 19.5)
        path.lineTo(17.0, 19.5)
        path.quadTo(18.5, 19.5, 18.5, 18.0)
        path.lineTo(18.5, 13.0)
        p.drawPath(path)
    elif name == "update":
        p.drawEllipse(QPointF(12.0, 12.0), 8.6, 8.6)
        p.drawLine(QPointF(12.0, 7.2), QPointF(12.0, 15.8))
        p.drawPolyline(QPolygonF([QPointF(8.6, 12.6), QPointF(12.0, 16.0), QPointF(15.4, 12.6)]))
    elif name == "text_align_left":
        p.drawLine(QPointF(4.0, 6.0), QPointF(20.0, 6.0))
        p.drawLine(QPointF(4.0, 10.0), QPointF(14.5, 10.0))
        p.drawLine(QPointF(4.0, 14.0), QPointF(19.0, 14.0))
        p.drawLine(QPointF(4.0, 18.0), QPointF(12.5, 18.0))
    elif name == "text_align_center":
        p.drawLine(QPointF(4.0, 6.0), QPointF(20.0, 6.0))
        p.drawLine(QPointF(6.5, 10.0), QPointF(17.5, 10.0))
        p.drawLine(QPointF(4.5, 14.0), QPointF(19.5, 14.0))
        p.drawLine(QPointF(7.5, 18.0), QPointF(16.5, 18.0))
    elif name == "text_align_right":
        p.drawLine(QPointF(4.0, 6.0), QPointF(20.0, 6.0))
        p.drawLine(QPointF(9.5, 10.0), QPointF(20.0, 10.0))
        p.drawLine(QPointF(5.0, 14.0), QPointF(20.0, 14.0))
        p.drawLine(QPointF(11.5, 18.0), QPointF(20.0, 18.0))
    elif name == "match_width":
        p.drawLine(QPointF(4.0, 4.0), QPointF(4.0, 20.0))
        p.drawLine(QPointF(20.0, 4.0), QPointF(20.0, 20.0))
        p.drawRoundedRect(QRectF(6.8, 6.2, 10.4, 4.2), 1.4, 1.4)
        p.drawRoundedRect(QRectF(6.8, 13.6, 10.4, 4.2), 1.4, 1.4)
    elif name == "text_bold":
        # Crisp geometric Bold "B"
        bpen = QPen(fg, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(bpen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(7.2, 5.2)
        path.lineTo(13.2, 5.2)
        path.cubicTo(16.6, 5.2, 16.6, 11.4, 13.0, 11.4)
        path.lineTo(7.2, 11.4)
        path.moveTo(7.2, 5.2)
        path.lineTo(7.2, 18.8)
        path.lineTo(14.0, 18.8)
        path.cubicTo(17.8, 18.8, 17.8, 11.4, 13.6, 11.4)
        p.drawPath(path)
    elif name == "text_underline":
        # Crisp "U" with horizontal underline bar
        path = QPainterPath()
        path.moveTo(7.2, 5.0)
        path.lineTo(7.2, 11.8)
        path.cubicTo(7.2, 16.2, 16.8, 16.2, 16.8, 11.8)
        path.lineTo(16.8, 5.0)
        p.drawPath(path)
        p.drawLine(QPointF(5.5, 19.2), QPointF(18.5, 19.2))
    elif name == "text_typewriter":
        # Clean crisp serif/slab "T" icon matching Apple Typewriter aesthetic
        tpen = QPen(fg, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(tpen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Top bar with vertical left/right drop serifs
        p.drawPolyline(
            QPolygonF([QPointF(5.5, 8.2), QPointF(5.5, 5.2), QPointF(18.5, 5.2), QPointF(18.5, 8.2)])
        )
        # Central vertical stem
        p.drawLine(QPointF(12.0, 5.2), QPointF(12.0, 18.8))
        # Bottom horizontal serif foot
        p.drawLine(QPointF(8.6, 18.8), QPointF(15.4, 18.8))
    else:
        p.drawEllipse(QPointF(12, 12), 6, 6)

    p.end()
    return QIcon(pm)


def make_color_swatch_icon(color_hex: str, size: int = 24, selected: bool = False, dark_mode: bool = False) -> QIcon:
    """Crisp circular Material color swatch with optional active ring."""
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(scale)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if selected:
        ring_col = QColor("#8AB4F8") if dark_mode else QColor("#1A73E8")
        p.setPen(QPen(ring_col, 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(1.5, 1.5, size - 3.0, size - 3.0))
        inset = 4.2
    else:
        inset = 3.2

    c = QColor(color_hex) if color_hex != "transparent" else QColor(255, 255, 255, 0)
    p.setBrush(QBrush(c))
    border = QColor(255, 255, 255, 120) if dark_mode else QColor(15, 23, 42, 60)
    p.setPen(QPen(border, 1.2))
    p.drawEllipse(QRectF(inset, inset, size - inset * 2, size - inset * 2))

    if color_hex == "transparent":
        p.setPen(QPen(QColor("#D93025"), 1.7))
        p.drawLine(QPointF(inset + 2, size - inset - 2), QPointF(size - inset - 2, inset + 2))
    p.end()
    return QIcon(pm)


def make_text_color_icon(color_hex: str, size: int = 18, dark_mode: bool = False) -> QIcon:
    """Crisp 'A' glyph with a colored underline bar for Text Color pickers."""
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(scale)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    fg = QColor("#E2E8F0") if dark_mode else QColor("#1E293B")
    pen = QPen(fg, 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    cx = size * 0.5
    top_y = size * 0.14
    bot_y = size * 0.68
    half_w = size * 0.27
    p.drawLine(QPointF(cx, top_y), QPointF(cx - half_w, bot_y))
    p.drawLine(QPointF(cx, top_y), QPointF(cx + half_w, bot_y))
    bar_y = top_y + (bot_y - top_y) * 0.65
    p.drawLine(QPointF(cx - half_w * 0.62, bar_y), QPointF(cx + half_w * 0.62, bar_y))

    swatch_col = QColor(color_hex)
    if not swatch_col.isValid():
        swatch_col = QColor("#1E293B")
    p.setBrush(QBrush(swatch_col))
    border = QColor(255, 255, 255, 110) if dark_mode else QColor(15, 23, 42, 65)
    p.setPen(QPen(border, 0.8))
    p.drawRoundedRect(QRectF(2.0, size - 4.5, size - 4.0, 3.2), 1.4, 1.4)
    p.end()
    return QIcon(pm)


def make_bg_chip_icon(bg_key: str, size: int = 18) -> QIcon:
    """Mini visual swatch showing Dot Grid / Plain / Square Grid / Warm Paper / Dark Blueprint."""
    from archboard.themes import CANVAS_BACKGROUNDS

    preset = CANVAS_BACKGROUNDS.get(bg_key, CANVAS_BACKGROUNDS["dot_grid"])
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(scale)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    r = QRectF(1, 1, size - 2, size - 2)
    p.setBrush(QBrush(QColor(preset.bg_hex)))
    p.setPen(QPen(QColor("#686F7A") if preset.is_dark else QColor("#94A3B8"), 1.0))
    p.drawRoundedRect(r, 4, 4)

    if preset.pattern == "dots":
        p.setPen(QPen(QColor(preset.grid_hex), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for x in (5, 9, 13):
            for y in (5, 9, 13):
                p.drawPoint(QPointF(x, y))
    elif preset.pattern == "grid":
        p.setPen(QPen(QColor(preset.grid_hex), 0.9))
        for v in (6, 12):
            p.drawLine(QPointF(v, 2), QPointF(v, size - 2))
            p.drawLine(QPointF(2, v), QPointF(size - 2, v))

    p.end()
    return QIcon(pm)
