"""Microsoft Whiteboard-style Floating Tool Dock and Contextual Selection Bar."""

from __future__ import annotations

import copy

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSlider,
    QSpinBox,
    QToolButton,
)

from archboard.canvas.items import BaseBoardGraphicsItem
from archboard.canvas.scene import BoardScene
from archboard.i18n import tr
from archboard.themes import INK_PALETTE, STICKY_NOTE_COLORS
from archboard.ui.icons import make_color_swatch_icon, make_tool_icon


class FloatingToolDock(QFrame):
    """Floating bottom-center Microsoft Whiteboard toolbar with ink swatches and width slider."""

    tool_selected = Signal(str)
    ruler_toggled = Signal()
    insert_image_clicked = Signal()
    insert_pdf_clicked = Signal()
    ink_color_changed = Signal(str)
    ink_width_changed = Signal(float)

    TOOLS: list[tuple[str, str]] = [
        ("select", "tool.select"),
        ("pan", "tool.pan"),
        ("pen", "tool.pen"),
        ("highlighter", "tool.highlighter"),
        ("pencil", "tool.pencil"),
        ("eraser_stroke", "tool.eraser_stroke"),
        ("eraser_partial", "tool.eraser_partial"),
        ("sticky", "tool.sticky"),
        ("text", "tool.text"),
        ("rect", "tool.rect"),
        ("ellipse", "tool.ellipse"),
        ("line", "tool.line"),
        ("arrow", "tool.arrow"),
        ("revcloud", "tool.revcloud"),
        ("callout", "tool.callout"),
        ("frame", "tool.frame"),
    ]

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingToolbar")
        self._dark_mode = dark_mode
        self._current_color = "#1E293B"
        self._buttons: dict[str, QToolButton] = {}
        self._swatch_buttons: dict[str, QToolButton] = {}

        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 6, 10, 6)
        outer.setSpacing(3)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        for idx, (key, tr_key) in enumerate(self.TOOLS):
            if idx in (2, 7, 13, 15):
                outer.addWidget(self._divider())
            btn = QToolButton()
            btn.setCheckable(True)
            btn.setIcon(make_tool_icon(key, dark_mode=dark_mode))
            btn.setIconSize(QSize(20, 20))
            btn.setToolTip(tr(tr_key))
            btn.setFixedSize(34, 34)
            btn.clicked.connect(lambda checked, k=key: self.tool_selected.emit(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            outer.addWidget(btn)

        # Ruler toggle
        self.btn_ruler = QToolButton()
        self.btn_ruler.setCheckable(True)
        self.btn_ruler.setIcon(make_tool_icon("ruler", dark_mode=dark_mode))
        self.btn_ruler.setIconSize(QSize(20, 20))
        self.btn_ruler.setToolTip(tr("tool.ruler"))
        self.btn_ruler.setFixedSize(34, 34)
        self.btn_ruler.clicked.connect(self.ruler_toggled.emit)
        outer.addWidget(self.btn_ruler)

        outer.addWidget(self._divider())

        # Insert Image & PDF buttons
        self.btn_img = QToolButton()
        self.btn_img.setIcon(make_tool_icon("image", dark_mode=dark_mode))
        self.btn_img.setIconSize(QSize(20, 20))
        self.btn_img.setToolTip(tr("tool.insert_image"))
        self.btn_img.setFixedSize(34, 34)
        self.btn_img.clicked.connect(self.insert_image_clicked.emit)
        outer.addWidget(self.btn_img)

        self.btn_pdf = QToolButton()
        self.btn_pdf.setIcon(make_tool_icon("pdf", dark_mode=dark_mode))
        self.btn_pdf.setIconSize(QSize(20, 20))
        self.btn_pdf.setToolTip(tr("tool.insert_pdf"))
        self.btn_pdf.setFixedSize(34, 34)
        self.btn_pdf.clicked.connect(self.insert_pdf_clicked.emit)
        outer.addWidget(self.btn_pdf)

        outer.addWidget(self._divider())

        # Compact ink color swatches
        for hex_col in INK_PALETTE[:7]:
            sbtn = QToolButton()
            sbtn.setFixedSize(24, 24)
            sbtn.setIcon(make_color_swatch_icon(hex_col, size=18, selected=(hex_col == self._current_color)))
            sbtn.setToolTip(hex_col)
            sbtn.clicked.connect(lambda checked, c=hex_col: self.set_active_color(c))
            self._swatch_buttons[hex_col] = sbtn
            outer.addWidget(sbtn)

        # Custom color picker
        self.btn_custom_color = QToolButton()
        self.btn_custom_color.setText("🎨")
        self.btn_custom_color.setFixedSize(26, 26)
        self.btn_custom_color.clicked.connect(self._pick_custom_color)
        outer.addWidget(self.btn_custom_color)

        # Stroke width slider
        self.width_slider = QSlider(Qt.Orientation.Horizontal)
        self.width_slider.setRange(1, 24)
        self.width_slider.setValue(3)
        self.width_slider.setFixedWidth(74)
        self.width_slider.setToolTip(tr("ctx.width"))
        self.width_slider.valueChanged.connect(lambda v: self.ink_width_changed.emit(float(v)))
        outer.addWidget(self.width_slider)

        self.set_active_tool("select")

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFixedHeight(22)
        line.setStyleSheet("color: #CBD5E1;")
        return line

    def set_active_tool(self, tool: str) -> None:
        btn = self._buttons.get(tool)
        if btn:
            btn.setChecked(True)

    def set_active_color(self, hex_col: str) -> None:
        self._current_color = hex_col
        for col, sbtn in self._swatch_buttons.items():
            sbtn.setIcon(make_color_swatch_icon(col, size=18, selected=(col == hex_col)))
        self.ink_color_changed.emit(hex_col)

    def _pick_custom_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._current_color), self)
        if col.isValid():
            self.set_active_color(col.name())

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        for key, btn in self._buttons.items():
            btn.setIcon(make_tool_icon(key, dark_mode=dark_mode))
        self.btn_ruler.setIcon(make_tool_icon("ruler", dark_mode=dark_mode))
        self.btn_img.setIcon(make_tool_icon("image", dark_mode=dark_mode))
        self.btn_pdf.setIcon(make_tool_icon("pdf", dark_mode=dark_mode))

    def retranslate(self) -> None:
        for key, tr_key in self.TOOLS:
            if key in self._buttons:
                self._buttons[key].setToolTip(tr(tr_key))
        self.btn_ruler.setToolTip(tr("tool.ruler"))
        self.btn_img.setToolTip(tr("tool.insert_image"))
        self.btn_pdf.setToolTip(tr("tool.insert_pdf"))


class ContextSelectionBar(QFrame):
    """Floating contextual action bar that appears when one or more canvas items are selected."""

    def __init__(self, scene: BoardScene, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("ContextBar")
        self.board_scene = scene
        self._items: list[BaseBoardGraphicsItem] = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 5, 10, 5)
        lay.setSpacing(6)

        self.btn_color = QToolButton()
        self.btn_color.setText(tr("ctx.color"))
        self.btn_color.clicked.connect(self._change_color)
        lay.addWidget(self.btn_color)

        self.btn_fill = QToolButton()
        self.btn_fill.setText(tr("ctx.fill"))
        self.btn_fill.clicked.connect(self._change_fill)
        lay.addWidget(self.btn_fill)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(8, 96)
        self.font_spin.setPrefix("Aa ")
        self.font_spin.setFixedWidth(74)
        self.font_spin.valueChanged.connect(self._change_font_size)
        lay.addWidget(self.font_spin)

        lay.addWidget(QLabel(tr("ctx.opacity")))
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(10, 100)
        self.opacity_slider.setFixedWidth(76)
        self.opacity_slider.sliderReleased.connect(self._commit_opacity)
        self.opacity_slider.valueChanged.connect(self._preview_opacity)
        lay.addWidget(self.opacity_slider)

        self.btn_crop = QToolButton()
        self.btn_crop.setText(tr("ctx.crop"))
        self.btn_crop.setCheckable(True)
        self.btn_crop.clicked.connect(self._toggle_crop)
        lay.addWidget(self.btn_crop)

        self.btn_reset_crop = QToolButton()
        self.btn_reset_crop.setText(tr("ctx.reset_crop"))
        self.btn_reset_crop.clicked.connect(self._reset_crop)
        lay.addWidget(self.btn_reset_crop)

        self.btn_rot90 = QToolButton()
        self.btn_rot90.setText(tr("ctx.rotate_90"))
        self.btn_rot90.clicked.connect(self.board_scene.rotate_selected_90)
        lay.addWidget(self.btn_rot90)

        self.btn_lock = QToolButton()
        self.btn_lock.setText(tr("ctx.lock"))
        self.btn_lock.clicked.connect(self.board_scene.toggle_lock_selected)
        lay.addWidget(self.btn_lock)

        self.btn_front = QToolButton()
        self.btn_front.setText("⬆")
        self.btn_front.setToolTip(tr("ctx.bring_front"))
        self.btn_front.clicked.connect(self.board_scene.bring_selected_to_front)
        lay.addWidget(self.btn_front)

        self.btn_back = QToolButton()
        self.btn_back.setText("⬇")
        self.btn_back.setToolTip(tr("ctx.send_back"))
        self.btn_back.clicked.connect(self.board_scene.send_selected_to_back)
        lay.addWidget(self.btn_back)

        self.btn_dup = QToolButton()
        self.btn_dup.setText("⧉")
        self.btn_dup.setToolTip(tr("ctx.duplicate"))
        self.btn_dup.clicked.connect(lambda: self.board_scene.duplicate_selected())
        lay.addWidget(self.btn_dup)

        self.btn_del = QToolButton()
        self.btn_del.setText("🗑")
        self.btn_del.setToolTip(tr("ctx.delete"))
        self.btn_del.clicked.connect(self.board_scene.delete_selected)
        lay.addWidget(self.btn_del)

        self._opacity_before: list = []
        self.setVisible(False)

    def update_for_selection(self, items: list[BaseBoardGraphicsItem]) -> None:
        self._items = items
        if not items:
            self.setVisible(False)
            return
        self.setVisible(True)
        first = items[0]
        kinds = {g.model.kind for g in items}

        has_color = bool(kinds & {"stroke", "shape", "connector", "revcloud", "callout", "text", "sticky", "frame"})
        has_fill = bool(kinds & {"shape", "revcloud", "callout", "sticky", "frame"})
        has_font = bool(kinds & {"sticky", "text", "callout"})
        has_crop = len(items) == 1 and first.supports_crop()
        has_rot = any(g.supports_rotate() for g in items)

        self.btn_color.setVisible(has_color)
        self.btn_fill.setVisible(has_fill)
        self.font_spin.setVisible(has_font)
        self.btn_crop.setVisible(has_crop)
        self.btn_reset_crop.setVisible(has_crop)
        self.btn_rot90.setVisible(has_rot)

        self.btn_crop.setChecked(first.is_crop_mode() if has_crop else False)
        all_locked = all(g.model.locked for g in items)
        self.btn_lock.setText(tr("ctx.unlock") if all_locked else tr("ctx.lock"))

        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(int(round(first.model.opacity * 100)))
        self.opacity_slider.blockSignals(False)
        self._opacity_before = [copy.deepcopy(g.model) for g in items]

        if has_font:
            self.font_spin.blockSignals(True)
            self.font_spin.setValue(int(first.model.data.get("font_size", 14)))
            self.font_spin.blockSignals(False)

        self.adjustSize()

    def _change_color(self) -> None:
        if not self._items:
            return
        col = QColorDialog.getColor(QColor("#2563EB"), self)
        if not col.isValid():
            return
        hex_c = col.name()
        before = [copy.deepcopy(g.model) for g in self._items]
        after = []
        for g in self._items:
            m = copy.deepcopy(g.model)
            if m.kind in ("stroke", "text"):
                m.data["color"] = hex_c
            elif m.kind in ("shape", "connector", "revcloud", "callout"):
                m.data["stroke_color"] = hex_c
            elif m.kind in ("sticky", "frame"):
                m.data["border_color"] = hex_c
            after.append(m)
        self.board_scene.push_modify_command(before, after, "Change Color")

    def _change_fill(self) -> None:
        if not self._items:
            return
        col = QColorDialog.getColor(QColor("#FEF08A"), self)
        if not col.isValid():
            return
        hex_c = col.name()
        before = [copy.deepcopy(g.model) for g in self._items]
        after = []
        for g in self._items:
            m = copy.deepcopy(g.model)
            if m.kind in ("sticky", "frame"):
                m.data["bg_color"] = hex_c
            elif m.kind in ("shape", "revcloud", "callout"):
                m.data["fill_color"] = hex_c
            after.append(m)
        self.board_scene.push_modify_command(before, after, "Change Fill")

    def _change_font_size(self, val: int) -> None:
        if not self._items:
            return
        before = [copy.deepcopy(g.model) for g in self._items]
        after = []
        for g in self._items:
            m = copy.deepcopy(g.model)
            if m.kind in ("sticky", "text", "callout"):
                m.data["font_size"] = val
            after.append(m)
        self.board_scene.push_modify_command(before, after, "Change Font Size")

    def _preview_opacity(self, val: int) -> None:
        op = val / 100.0
        for g in self._items:
            g.model.opacity = op
            g.setOpacity(op)

    def _commit_opacity(self) -> None:
        if not self._items or not self._opacity_before:
            return
        after = [copy.deepcopy(g.model) for g in self._items]
        self.board_scene.push_modify_command(self._opacity_before, after, "Change Opacity")
        self._opacity_before = [copy.deepcopy(g.model) for g in self._items]

    def _toggle_crop(self) -> None:
        if len(self._items) == 1 and self._items[0].supports_crop():
            self._items[0].set_crop_mode(self.btn_crop.isChecked())

    def _reset_crop(self) -> None:
        if len(self._items) != 1 or not self._items[0].supports_crop():
            return
        g = self._items[0]
        before = [copy.deepcopy(g.model)]
        after_m = copy.deepcopy(g.model)
        after_m.data["crop"] = [0.0, 0.0, 1.0, 1.0]
        g.set_crop_mode(False)
        self.btn_crop.setChecked(False)
        self.board_scene.push_modify_command(before, [after_m], "Reset Crop")
