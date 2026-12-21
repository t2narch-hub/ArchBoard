"""Material Design 3 Color Picker Dialog (Light Soft Gray & DarkGrey).

Replaces Qt's default QColorDialog with an antialiased, theme-harmonized picker featuring:
- Interactive Saturation/Value (SV) field + exact-height Hue slider
- Smooth rounded Material & Architectural swatch palette (zero pixelated borders)
- Live synced HEX + R/G/B inputs, optional 'No Fill' (transparent), and screen eyedropper
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

PALETTE_SWATCHES = [
    "#1E293B", "#475569", "#94A3B8", "#E2E8F0", "#FFFFFF", "#DC2626",
    "#EA580C", "#F59E0B", "#EAB308", "#16A34A", "#0D9488", "#0284C7",
    "#1A73E8", "#4F46E5", "#7C3AED", "#DB2777", "#FDA4AF", "#FDBA74",
    "#FEF08A", "#BBF7D0", "#99F6E4", "#BAE6FD", "#C7D2FE", "#F5D0FE",
]


class _SVFieldWidget(QWidget):
    """Smooth Saturation (X) x Value (Y) gradient field with antialiased circular handle."""

    sv_changed = Signal(float, float)  # s in [0, 1], v in [0, 1]

    def __init__(self, hue: float = 210.0, s: float = 0.85, v: float = 0.9, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._hue = hue
        self._s = max(0.0, min(1.0, s))
        self._v = max(0.0, min(1.0, v))
        self._dark = dark_mode
        self._dragging = False
        self._cached_img: QImage | None = None
        self._cached_hue: float = -1.0
        self.setFixedSize(286, 206)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_hsv(self, hue: float, s: float, v: float) -> None:
        self._hue = hue % 360.0
        self._s = max(0.0, min(1.0, s))
        self._v = max(0.0, min(1.0, v))
        self.update()

    def _ensure_image(self) -> QImage:
        if self._cached_img is not None and abs(self._cached_hue - self._hue) < 0.25:
            return self._cached_img
        iw, ih = 144, 104
        img = QImage(iw, ih, QImage.Format.Format_RGB32)
        h_int = int(round(self._hue)) % 360
        for iy in range(ih):
            val = int(round(255 * (1.0 - iy / (ih - 1))))
            for ix in range(iw):
                sat = int(round(255 * (ix / (iw - 1))))
                img.setPixelColor(ix, iy, QColor.fromHsv(h_int, sat, val))
        self._cached_img = img
        self._cached_hue = self._hue
        return img

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        r = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        clip = QPainterPath()
        clip.addRoundedRect(r, 12.0, 12.0)

        p.save()
        p.setClipPath(clip)
        p.drawImage(r, self._ensure_image())
        p.restore()

        border = QColor("#3F4756" if self._dark else "#C5CFDE")
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.3))
        p.drawRoundedRect(r, 12.0, 12.0)

        # Crisp antialiased circular thumb
        tx = r.left() + self._s * r.width()
        ty = r.top() + (1.0 - self._v) * r.height()
        cur = QColor.fromHsv(int(round(self._hue)) % 360, int(round(self._s * 255)), int(round(self._v * 255)))
        p.setBrush(cur)
        p.setPen(QPen(QColor("#FFFFFF"), 2.6))
        p.drawEllipse(QPointF(tx, ty), 7.5, 7.5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 125), 1.0))
        p.drawEllipse(QPointF(tx, ty), 8.6, 8.6)
        p.end()

    def _update_from_pos(self, pos: QPointF) -> None:
        s = max(0.0, min(1.0, pos.x() / max(1.0, float(self.width()))))
        v = max(0.0, min(1.0, 1.0 - pos.y() / max(1.0, float(self.height()))))
        self._s, self._v = s, v
        self.update()
        self.sv_changed.emit(s, v)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._update_from_pos(event.position())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._update_from_pos(event.position())
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            event.accept()


class _HueBarWidget(QWidget):
    """Vertical rainbow Hue slider matching exact height (206px) of _SVFieldWidget."""

    hue_changed = Signal(float)  # hue in [0, 359]

    def __init__(self, hue: float = 210.0, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._hue = hue % 360.0
        self._dark = dark_mode
        self._dragging = False
        self.setFixedSize(30, 206)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_hue(self, hue: float) -> None:
        self._hue = hue % 360.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bar = QRectF(4.0, 0.75, 22.0, self.height() - 1.5)
        grad = QLinearGradient(bar.topLeft(), bar.bottomLeft())
        for stop in (0.0, 1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0):
            grad.setColorAt(stop, QColor.fromHsv(int(round(stop * 359)) % 360, 255, 255))

        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(bar, 11.0, 11.0)
        p.setClipPath(clip)
        p.fillRect(bar, grad)
        p.restore()

        border = QColor("#3F4756" if self._dark else "#C5CFDE")
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.2))
        p.drawRoundedRect(bar, 11.0, 11.0)

        # Rounded pill thumb clamped cleanly inside widget height
        hy = bar.top() + 5.0 + (self._hue / 359.0) * (bar.height() - 10.0)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#1F242D"), 1.5))
        p.drawRoundedRect(QRectF(1.0, hy - 5.0, self.width() - 2.0, 10.0), 5.0, 5.0)
        p.end()

    def _update_from_pos(self, pos: QPointF) -> None:
        frac = max(0.0, min(1.0, pos.y() / max(1.0, float(self.height()))))
        self._hue = frac * 359.0
        self.update()
        self.hue_changed.emit(self._hue)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._update_from_pos(event.position())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._update_from_pos(event.position())
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            event.accept()


class _SwatchButton(QWidget):
    """Crisp antialiased rounded color swatch tile (zero pixelated borders in Dark Mode)."""

    clicked = Signal(str)

    def __init__(self, hex_color: str, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.hex_color = hex_color.lower()
        self._dark = dark_mode
        self._selected = False
        self._hovered = False
        self.setFixedSize(32, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(hex_color.upper())

    def set_selected(self, sel: bool) -> None:
        if self._selected != sel:
            self._selected = sel
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.hex_color)
            event.accept()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0)
        p.setBrush(QColor(self.hex_color))
        if self._selected:
            ring = QColor("#8AB4F8" if self._dark else "#1A73E8")
            p.setPen(QPen(ring, 2.5))
        elif self._hovered:
            p.setPen(QPen(QColor("#CBD5E1" if self._dark else "#475569"), 1.6))
        else:
            p.setPen(QPen(QColor(255, 255, 255, 38) if self._dark else QColor(15, 23, 42, 38), 1.0))
        p.drawRoundedRect(r, 9.0, 9.0)
        p.end()


class _ColorPreviewBox(QWidget):
    """Preview swatch showing either solid color or checkerboard + diagonal slash for transparent."""

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._dark = dark_mode
        self._color = QColor("#1A73E8")
        self._transparent = False
        self.setFixedSize(156, 54)

    def set_preview(self, color: QColor, transparent: bool = False) -> None:
        self._color = QColor(color)
        self._transparent = transparent
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        clip = QPainterPath()
        clip.addRoundedRect(r, 12.0, 12.0)

        p.save()
        p.setClipPath(clip)
        if self._transparent:
            c1 = QColor("#2D333E" if self._dark else "#E2E8F0")
            c2 = QColor("#39414F" if self._dark else "#F8FAFC")
            step = 10
            for yy in range(0, self.height(), step):
                for xx in range(0, self.width(), step):
                    p.fillRect(xx, yy, step, step, c1 if ((xx // step + yy // step) % 2 == 0) else c2)
            p.setPen(QPen(QColor("#EF4444"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(16, self.height() - 12), QPointF(self.width() - 16, 12))
        else:
            p.fillRect(r, self._color)
        p.restore()

        border = QColor("#3F4756" if self._dark else "#C5CFDE")
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, 1.2))
        p.drawRoundedRect(r, 12.0, 12.0)
        p.end()


class _ScreenColorGrabber(QWidget):
    """Lightweight fullscreen overlay to sample any pixel on screen cleanly."""

    color_picked = Signal(QColor)

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setCursor(Qt.CursorShape.CrossCursor)
        screen = QGuiApplication.primaryScreen()
        self._pm = screen.grabWindow(0) if screen else QPixmap()
        if screen:
            self.setGeometry(screen.geometry())

    def paintEvent(self, event) -> None:
        if not self._pm.isNull():
            p = QPainter(self)
            p.drawPixmap(0, 0, self._pm)
            p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._pm.isNull():
            pos = event.position().toPoint()
            img = self._pm.toImage()
            if 0 <= pos.x() < img.width() and 0 <= pos.y() < img.height():
                self.color_picked.emit(img.pixelColor(pos))
        self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()


class MaterialColorDialog(QDialog):
    """Custom Material Design 3 Select Color dialog matching ArchBoard Light & DarkGrey themes."""

    def __init__(
        self,
        initial: QColor | str = "#1A73E8",
        dark_mode: bool = False,
        allow_transparent: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._dark = dark_mode
        self._allow_transparent = allow_transparent
        self._transparent = isinstance(initial, str) and initial.lower() == "transparent"
        self._grabber: _ScreenColorGrabber | None = None

        init_col = QColor("#1A73E8") if self._transparent else QColor(initial)
        if not init_col.isValid():
            init_col = QColor("#1A73E8")

        h, s, v, _ = init_col.getHsvF()
        self._hue = 0.0 if h < 0 else (h * 360.0) % 360.0
        self._sat = max(0.0, s)
        self._val = max(0.0, v)
        self._exact_color: QColor | None = QColor(init_col)
        self._syncing_inputs = False

        self.setWindowTitle("Select Color")
        self.setModal(True)
        self.setFixedSize(540, 444)
        self._apply_dialog_style()
        self._build_ui()
        self._refresh_all_controls()

    def _apply_dialog_style(self) -> None:
        bg = "#252932" if self._dark else "#ECEFF4"
        card = "#2D333E" if self._dark else "#F6F8FB"
        border = "#3F4756" if self._dark else "#C5CFDE"
        fg = "#E8ECF2" if self._dark else "#1F242D"
        muted = "#98A4B8" if self._dark else "#5B6576"
        input_bg = "#1E222A" if self._dark else "#FFFFFF"
        hover = "#384050" if self._dark else "#DCE4F0"
        primary = "#1A73E8"
        primary_h = "#1557B0"

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {fg};
            }}
            QLabel#SectionLbl {{
                color: {muted};
                font-size: 11px;
                font-weight: 600;
                background: transparent;
            }}
            QLineEdit {{
                background-color: {input_bg};
                color: {fg};
                border: 1.2px solid {border};
                border-radius: 9px;
                padding: 4px 8px;
                font-size: 13px;
                font-weight: 600;
            }}
            QLineEdit:focus {{
                border: 1.5px solid {primary};
            }}
            QPushButton#SecondaryBtn {{
                background-color: {card};
                color: {fg};
                border: 1.2px solid {border};
                border-radius: 17px;
                padding: 6px 16px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#SecondaryBtn:hover {{
                background-color: {hover};
            }}
            QPushButton#PrimaryBtn {{
                background-color: {primary};
                color: #FFFFFF;
                border: none;
                border-radius: 17px;
                padding: 6px 22px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#PrimaryBtn:hover {{
                background-color: {primary_h};
            }}
            QPushButton#ChipBtn {{
                background-color: {card};
                color: {fg};
                border: 1.2px solid {border};
                border-radius: 14px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#ChipBtn:hover {{
                background-color: {hover};
            }}
            QPushButton#ChipBtn[active="true"] {{
                background-color: {primary};
                color: #FFFFFF;
                border-color: {primary};
            }}
        """)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                val = ctypes.c_int(1 if self._dark else 0)
                dwmapi = ctypes.windll.dwmapi
                if dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)) != 0:
                    dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
            except Exception:
                pass

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Top Area: [SV Field] [Hue Bar] [Right Controls]
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        self.sv_field = _SVFieldWidget(self._hue, self._sat, self._val, dark_mode=self._dark)
        self.sv_field.sv_changed.connect(self._on_sv_changed)
        top_row.addWidget(self.sv_field, 0, Qt.AlignmentFlag.AlignTop)

        self.hue_bar = _HueBarWidget(self._hue, dark_mode=self._dark)
        self.hue_bar.hue_changed.connect(self._on_hue_changed)
        top_row.addWidget(self.hue_bar, 0, Qt.AlignmentFlag.AlignTop)

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        right_col.setContentsMargins(2, 0, 0, 0)

        self.preview_box = _ColorPreviewBox(dark_mode=self._dark)
        right_col.addWidget(self.preview_box)

        lbl_hex = QLabel("HEX")
        lbl_hex.setObjectName("SectionLbl")
        right_col.addWidget(lbl_hex)

        self.hex_edit = QLineEdit()
        self.hex_edit.setFixedHeight(34)
        self.hex_edit.textEdited.connect(self._on_hex_edited)
        right_col.addWidget(self.hex_edit)

        rgb_row = QHBoxLayout()
        rgb_row.setSpacing(6)
        self._rgb_edits: list[QLineEdit] = []
        for ch_lbl in ("R", "G", "B"):
            col = QVBoxLayout()
            col.setSpacing(2)
            l = QLabel(ch_lbl)
            l.setObjectName("SectionLbl")
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ed = QLineEdit()
            ed.setFixedSize(48, 30)
            ed.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ed.textEdited.connect(self._on_rgb_edited)
            self._rgb_edits.append(ed)
            col.addWidget(l)
            col.addWidget(ed)
            rgb_row.addLayout(col)
        right_col.addLayout(rgb_row)

        self.btn_no_fill = QPushButton("⊘  No Fill")
        self.btn_no_fill.setObjectName("ChipBtn")
        self.btn_no_fill.setFixedHeight(28)
        self.btn_no_fill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_no_fill.setVisible(self._allow_transparent)
        self.btn_no_fill.clicked.connect(self._select_transparent)
        right_col.addWidget(self.btn_no_fill)
        right_col.addStretch(1)

        top_row.addLayout(right_col)
        root.addLayout(top_row)

        # Palette Label + 2x12 Smooth Swatches
        lbl_pal = QLabel("Material & Architectural Palette")
        lbl_pal.setObjectName("SectionLbl")
        root.addWidget(lbl_pal)

        grid = QGridLayout()
        grid.setSpacing(9)
        grid.setContentsMargins(0, 0, 0, 0)
        self._swatches: list[_SwatchButton] = []
        for idx, hx in enumerate(PALETTE_SWATCHES):
            sw = _SwatchButton(hx, dark_mode=self._dark)
            sw.clicked.connect(self._on_swatch_clicked)
            grid.addWidget(sw, idx // 12, idx % 12)
            self._swatches.append(sw)
        root.addLayout(grid)

        # Divider
        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setFixedHeight(1)
        div.setStyleSheet(f"background-color: {'#3F4756' if self._dark else '#C5CFDE'}; border: none;")
        root.addWidget(div)

        # Footer Row: Pick Screen Color | Cancel | Apply
        foot = QHBoxLayout()
        foot.setSpacing(10)

        self.btn_eyedrop = QPushButton("+ Pick Screen Color")
        self.btn_eyedrop.setObjectName("SecondaryBtn")
        self.btn_eyedrop.setFixedHeight(36)
        self.btn_eyedrop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_eyedrop.clicked.connect(self._pick_screen_color)
        foot.addWidget(self.btn_eyedrop)
        foot.addStretch(1)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setObjectName("SecondaryBtn")
        self.btn_cancel.setFixedHeight(36)
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)
        foot.addWidget(self.btn_cancel)

        self.btn_apply = QPushButton("Apply")
        self.btn_apply.setObjectName("PrimaryBtn")
        self.btn_apply.setFixedHeight(36)
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.clicked.connect(self.accept)
        foot.addWidget(self.btn_apply)

        root.addLayout(foot)

    def current_color(self) -> QColor:
        if self._exact_color is not None and self._exact_color.isValid():
            return QColor(self._exact_color)
        h_norm = max(0.0, min(0.999999, (self._hue % 360.0) / 360.0))
        return QColor.fromHsvF(h_norm, max(0.0, min(1.0, self._sat)), max(0.0, min(1.0, self._val)))

    def selected_value(self) -> str:
        return "transparent" if self._transparent else self.current_color().name()

    def _refresh_all_controls(self) -> None:
        col = self.current_color()
        self.sv_field.set_hsv(self._hue, self._sat, self._val)
        self.hue_bar.set_hue(self._hue)
        self.preview_box.set_preview(col, transparent=self._transparent)

        self._syncing_inputs = True
        try:
            self.hex_edit.setText("TRANSPARENT" if self._transparent else col.name().upper())
            self._rgb_edits[0].setText(str(col.red()))
            self._rgb_edits[1].setText(str(col.green()))
            self._rgb_edits[2].setText(str(col.blue()))
        finally:
            self._syncing_inputs = False

        cur_hex = "" if self._transparent else col.name().lower()
        for sw in self._swatches:
            sw.set_selected(sw.hex_color == cur_hex)

        self.btn_no_fill.setProperty("active", "true" if self._transparent else "false")
        self.btn_no_fill.style().unpolish(self.btn_no_fill)
        self.btn_no_fill.style().polish(self.btn_no_fill)

    def _on_sv_changed(self, s: float, v: float) -> None:
        self._transparent = False
        self._exact_color = None
        self._sat, self._val = s, v
        self._refresh_all_controls()

    def _on_hue_changed(self, hue: float) -> None:
        self._transparent = False
        self._exact_color = None
        self._hue = hue
        self._refresh_all_controls()

    def _on_swatch_clicked(self, hex_c: str) -> None:
        self._transparent = False
        c = QColor(hex_c)
        self._exact_color = QColor(c)
        h, s, v, _ = c.getHsvF()
        if h >= 0:
            self._hue = (h * 360.0) % 360.0
        self._sat = max(0.0, s)
        self._val = max(0.0, v)
        self._refresh_all_controls()

    def _select_transparent(self) -> None:
        self._transparent = True
        self._refresh_all_controls()

    def _on_hex_edited(self, text: str) -> None:
        if self._syncing_inputs:
            return
        cleaned = text.strip()
        if not cleaned.startswith("#"):
            cleaned = "#" + cleaned
        if len(cleaned) == 7:
            c = QColor(cleaned)
            if c.isValid():
                self._transparent = False
                self._exact_color = QColor(c)
                h, s, v, _ = c.getHsvF()
                if h >= 0:
                    self._hue = (h * 360.0) % 360.0
                self._sat = max(0.0, s)
                self._val = max(0.0, v)
                self._refresh_all_controls()

    def _on_rgb_edited(self, _text: str) -> None:
        if self._syncing_inputs:
            return
        try:
            r = max(0, min(255, int(self._rgb_edits[0].text() or 0)))
            g = max(0, min(255, int(self._rgb_edits[1].text() or 0)))
            b = max(0, min(255, int(self._rgb_edits[2].text() or 0)))
        except ValueError:
            return
        self._transparent = False
        c = QColor(r, g, b)
        self._exact_color = QColor(c)
        h, s, v, _ = c.getHsvF()
        if h >= 0:
            self._hue = (h * 360.0) % 360.0
        self._sat = max(0.0, s)
        self._val = max(0.0, v)
        self._refresh_all_controls()

    def _pick_screen_color(self) -> None:
        self._grabber = _ScreenColorGrabber()
        self._grabber.color_picked.connect(self._on_screen_color_picked)
        self._grabber.showFullScreen()

    def _on_screen_color_picked(self, col: QColor) -> None:
        if col.isValid():
            self._on_swatch_clicked(col.name())

    @classmethod
    def pick_color(
        cls,
        initial: QColor | str = "#1A73E8",
        parent=None,
        dark_mode: bool = False,
        allow_transparent: bool = False,
    ) -> str | None:
        dlg = cls(initial=initial, dark_mode=dark_mode, allow_transparent=allow_transparent, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.selected_value()
        return None
