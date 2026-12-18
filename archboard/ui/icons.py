"""Crisp programmatic QIcon factory for Light and Dark modes."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def make_tool_icon(name: str, dark_mode: bool = False, size: int = 24) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    fg = QColor("#E2E8F0") if dark_mode else QColor("#1E293B")
    accent = QColor("#60A5FA") if dark_mode else QColor("#2563EB")
    pen = QPen(fg, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    if name == "select":
        poly = QPolygonF([QPointF(6, 4), QPointF(6, 19), QPointF(10.5, 15), QPointF(14.5, 20), QPointF(17, 18.5), QPointF(13, 13.5), QPointF(18, 13.5)])
        p.setBrush(QBrush(fg))
        p.drawPolygon(poly)
    elif name == "pan":
        p.drawRoundedRect(QRectF(7, 9, 10, 10), 4, 4)
        for x in (9, 12, 15):
            p.drawLine(QPointF(x, 9), QPointF(x, 5))
    elif name == "pen":
        p.drawLine(QPointF(5, 19), QPointF(18, 6))
        p.drawLine(QPointF(15, 5), QPointF(19, 9))
        p.setPen(QPen(accent, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(4, 20), QPointF(7, 17))
    elif name == "highlighter":
        p.setPen(QPen(QColor("#EAB308"), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawLine(QPointF(5, 18), QPointF(17, 18))
        p.setPen(pen)
        p.drawRect(QRectF(8, 5, 8, 9))
    elif name == "pencil":
        p.drawPolygon(QPolygonF([QPointF(5, 19), QPointF(7, 13), QPointF(16, 4), QPointF(20, 8), QPointF(11, 17)]))
    elif name == "eraser_stroke":
        p.drawRoundedRect(QRectF(5, 9, 14, 9), 3, 3)
        p.drawLine(QPointF(11, 9), QPointF(11, 18))
    elif name == "eraser_partial":
        p.drawRoundedRect(QRectF(4, 9, 13, 8), 3, 3)
        p.setPen(QPen(QColor("#EF4444"), 1.6, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(16, 17), QPointF(21, 17))
    elif name == "ruler":
        p.drawRoundedRect(QRectF(3, 8, 18, 8), 2, 2)
        for x in (6, 9, 12, 15, 18):
            p.drawLine(QPointF(x, 8), QPointF(x, 12 if x % 6 == 0 else 10.5))
    elif name == "sticky":
        p.setBrush(QBrush(QColor("#FEF08A")))
        p.setPen(QPen(QColor("#CA8A04"), 1.6))
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 3, 3)
        p.drawLine(QPointF(8, 9), QPointF(16, 9))
        p.drawLine(QPointF(8, 13), QPointF(14, 13))
    elif name == "text":
        p.drawLine(QPointF(6, 6), QPointF(18, 6))
        p.drawLine(QPointF(12, 6), QPointF(12, 19))
        p.drawLine(QPointF(9, 19), QPointF(15, 19))
    elif name == "rect":
        p.drawRoundedRect(QRectF(4, 6, 16, 12), 2, 2)
    elif name == "ellipse":
        p.drawEllipse(QRectF(4, 6, 16, 12))
    elif name == "line":
        p.drawLine(QPointF(5, 19), QPointF(19, 5))
    elif name == "arrow":
        p.drawLine(QPointF(5, 18), QPointF(19, 6))
        p.drawLine(QPointF(13, 6), QPointF(19, 6))
        p.drawLine(QPointF(19, 6), QPointF(19, 12))
    elif name == "revcloud":
        p.setPen(QPen(QColor("#DC2626"), 1.8))
        path = QPainterPath()
        path.addEllipse(QRectF(4, 9, 8, 7))
        path.addEllipse(QRectF(8, 6, 9, 8))
        path.addEllipse(QRectF(12, 9, 8, 7))
        p.drawPath(path)
    elif name == "callout":
        p.setPen(QPen(QColor("#DC2626"), 1.7))
        p.drawLine(QPointF(4, 18), QPointF(9, 10))
        p.drawLine(QPointF(9, 10), QPointF(12, 10))
        p.drawRoundedRect(QRectF(12, 6, 9, 8), 2, 2)
    elif name == "frame":
        p.setPen(QPen(accent, 1.8))
        p.drawRect(QRectF(4, 7, 16, 13))
        p.setBrush(QBrush(accent))
        p.drawRoundedRect(QRectF(4, 3, 9, 4), 1, 1)
    elif name == "image":
        p.drawRoundedRect(QRectF(4, 5, 16, 14), 2, 2)
        p.drawEllipse(QPointF(9, 9.5), 1.6, 1.6)
        p.drawPolyline(QPolygonF([QPointF(5, 17), QPointF(10, 12), QPointF(14, 15.5), QPointF(17, 13), QPointF(19, 17)]))
    elif name == "pdf":
        p.setPen(QPen(QColor("#DC2626"), 1.7))
        p.drawRoundedRect(QRectF(5, 3, 14, 18), 2, 2)
        p.drawLine(QPointF(8, 9), QPointF(16, 9))
        p.drawLine(QPointF(8, 13), QPointF(16, 13))
        p.drawLine(QPointF(8, 17), QPointF(13, 17))
    elif name == "undo":
        p.drawArc(QRectF(6, 8, 13, 11), 0, 180 * 16)
        p.drawLine(QPointF(6, 12), QPointF(10, 8))
        p.drawLine(QPointF(6, 12), QPointF(10, 15))
    elif name == "redo":
        p.drawArc(QRectF(5, 8, 13, 11), 0, 180 * 16)
        p.drawLine(QPointF(18, 12), QPointF(14, 8))
        p.drawLine(QPointF(18, 12), QPointF(14, 15))
    else:
        p.drawEllipse(QRectF(6, 6, 12, 12))

    p.end()
    return QIcon(pm)


def make_color_swatch_icon(color_hex: str, size: int = 18, selected: bool = False) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color_hex) if color_hex != "transparent" else QColor(255, 255, 255, 0)
    p.setBrush(QBrush(c))
    border = QColor("#2563EB") if selected else QColor("#94A3B8")
    p.setPen(QPen(border, 2.2 if selected else 1.2))
    p.drawEllipse(QRectF(2, 2, size - 4, size - 4))
    if color_hex == "transparent":
        p.setPen(QPen(QColor("#EF4444"), 1.6))
        p.drawLine(QPointF(4, size - 4), QPointF(size - 4, 4))
    p.end()
    return QIcon(pm)
