"""Google Material Design 3 Floating Tool Dock and Contextual Selection Bar (zero emojis)."""

from __future__ import annotations

import copy

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSlider,
    QToolButton,
)

from archboard.canvas.items import BaseBoardGraphicsItem
from archboard.canvas.scene import BoardScene
from archboard.i18n import tr
from archboard.themes import INK_PALETTE
from archboard.ui.color_dialog import MaterialColorDialog
from archboard.ui.icons import make_color_swatch_icon, make_text_color_icon, make_tool_icon
from archboard.ui.material_widgets import MaterialStepper


def _apply_pill_shadow(widget: QFrame, dark_mode: bool = False) -> None:
    # Avoid QGraphicsDropShadowEffect over QGraphicsView: software Gaussian blur causes
    # per-frame full-overlay recompositing lag on Windows. Crisp Material 3 elevation borders
    # in themes.py keep floating pills sharp at 60 FPS.
    widget.setGraphicsEffect(None)


def _style_popup_menu(menu: QMenu, dark_mode: bool) -> None:
    if dark_mode:
        menu.setStyleSheet(
            "QMenu { background-color: #4B5058; color: #F3F5F8; border: 1px solid #686F7A; "
            "border-radius: 12px; padding: 6px; }"
            "QMenu::item { padding: 8px 14px; border-radius: 8px; font-size: 13px; }"
            "QMenu::item:selected { background-color: #3B5878; color: #E0F0FF; }"
            "QMenu::separator { height: 1px; background: #646B76; margin: 4px 8px; }"
        )
    else:
        menu.setStyleSheet(
            "QMenu { background-color: #F4F6FA; color: #1F242D; border: 1px solid #C9D3E2; "
            "border-radius: 12px; padding: 6px; }"
            "QMenu::item { padding: 8px 14px; border-radius: 8px; font-size: 13px; }"
            "QMenu::item:selected { background-color: #D3E3FD; color: #0B57D0; }"
            "QMenu::separator { height: 1px; background: #D2DAE6; margin: 4px 8px; }"
        )


class FloatingToolDock(QFrame):
    """Floating bottom-center Material 3 toolbar with large 42px buttons, 24px color swatches, and width readout."""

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
        self._dividers: list[QFrame] = []

        _apply_pill_shadow(self, dark_mode)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 7, 14, 7)
        outer.setSpacing(4)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        for idx, (key, tr_key) in enumerate(self.TOOLS):
            if idx in (2, 7, 13, 15):
                outer.addWidget(self._divider())
            btn = QToolButton()
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIcon(make_tool_icon(key, dark_mode=dark_mode, size=22))
            btn.setIconSize(QSize(22, 22))
            btn.setToolTip(tr(tr_key))
            btn.setFixedSize(42, 42)
            btn.setStyleSheet("QToolButton { border-radius: 21px; }")
            btn.clicked.connect(lambda checked, k=key: self.tool_selected.emit(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            outer.addWidget(btn)

        # Ruler toggle
        self.btn_ruler = QToolButton()
        self.btn_ruler.setCheckable(True)
        self.btn_ruler.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ruler.setIcon(make_tool_icon("ruler", dark_mode=dark_mode, size=22))
        self.btn_ruler.setIconSize(QSize(22, 22))
        self.btn_ruler.setToolTip(tr("tool.ruler"))
        self.btn_ruler.setFixedSize(42, 42)
        self.btn_ruler.setStyleSheet("QToolButton { border-radius: 21px; }")
        self.btn_ruler.clicked.connect(self.ruler_toggled.emit)
        outer.addWidget(self.btn_ruler)

        outer.addWidget(self._divider())

        # Insert Image & PDF buttons
        self.btn_img = QToolButton()
        self.btn_img.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_img.setIcon(make_tool_icon("image", dark_mode=dark_mode, size=22))
        self.btn_img.setIconSize(QSize(22, 22))
        self.btn_img.setToolTip(tr("tool.insert_image"))
        self.btn_img.setFixedSize(42, 42)
        self.btn_img.setStyleSheet("QToolButton { border-radius: 21px; }")
        self.btn_img.clicked.connect(self.insert_image_clicked.emit)
        outer.addWidget(self.btn_img)

        self.btn_pdf = QToolButton()
        self.btn_pdf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pdf.setIcon(make_tool_icon("pdf", dark_mode=dark_mode, size=22))
        self.btn_pdf.setIconSize(QSize(22, 22))
        self.btn_pdf.setToolTip(tr("tool.insert_pdf"))
        self.btn_pdf.setFixedSize(42, 42)
        self.btn_pdf.setStyleSheet("QToolButton { border-radius: 21px; }")
        self.btn_pdf.clicked.connect(self.insert_pdf_clicked.emit)
        outer.addWidget(self.btn_pdf)

        outer.addWidget(self._divider())

        # Large crisp 24px circular ink color swatches
        for hex_col in INK_PALETTE[:6]:
            sbtn = QToolButton()
            sbtn.setObjectName("SwatchBtn")
            sbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            sbtn.setFixedSize(28, 28)
            sbtn.setIconSize(QSize(24, 24))
            sbtn.setIcon(
                make_color_swatch_icon(hex_col, size=24, selected=(hex_col == self._current_color), dark_mode=dark_mode)
            )
            sbtn.setToolTip(hex_col)
            sbtn.clicked.connect(lambda checked, c=hex_col: self.set_active_color(c))
            self._swatch_buttons[hex_col] = sbtn
            outer.addWidget(sbtn)

        # Custom color picker (unified MaterialColorDialog)
        self.btn_custom_color = QToolButton()
        self.btn_custom_color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_custom_color.setFixedSize(34, 34)
        self.btn_custom_color.setIcon(make_tool_icon("palette", dark_mode=dark_mode, size=20))
        self.btn_custom_color.setIconSize(QSize(20, 20))
        self.btn_custom_color.setToolTip(tr("ctx.color"))
        self.btn_custom_color.clicked.connect(self._pick_custom_color)
        outer.addWidget(self.btn_custom_color)

        # Stroke width slider + live px readout
        self.width_slider = QSlider(Qt.Orientation.Horizontal)
        self.width_slider.setRange(1, 24)
        self.width_slider.setValue(3)
        self.width_slider.setFixedWidth(78)
        self.width_slider.setToolTip(tr("ctx.width"))
        self.width_slider.valueChanged.connect(self._on_width_slider)
        outer.addWidget(self.width_slider)

        self.width_lbl = QLabel("3px")
        self.width_lbl.setObjectName("MutedLabel")
        self.width_lbl.setFixedWidth(34)
        self.width_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.width_lbl.setStyleSheet("background: transparent; font-size: 12px; font-weight: 600;")
        outer.addWidget(self.width_lbl)

        self.set_active_tool("select")

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFixedSize(1, 24)
        line.setStyleSheet(f"background-color: {'#686F7A' if self._dark_mode else '#C9D3E2'}; border: none;")
        self._dividers.append(line)
        return line

    def _on_width_slider(self, val: int) -> None:
        self.width_lbl.setText(f"{val}px")
        self.ink_width_changed.emit(float(val))

    def set_active_tool(self, tool: str) -> None:
        btn = self._buttons.get(tool)
        if btn:
            btn.setChecked(True)

    def set_active_color(self, hex_col: str) -> None:
        self._current_color = hex_col
        for col, sbtn in self._swatch_buttons.items():
            sbtn.setIcon(
                make_color_swatch_icon(col, size=24, selected=(col == hex_col), dark_mode=self._dark_mode)
            )
        self.ink_color_changed.emit(hex_col)

    def _pick_custom_color(self) -> None:
        chosen = MaterialColorDialog.pick_color(
            self._current_color,
            parent=self,
            dark_mode=self._dark_mode,
            allow_transparent=False,
        )
        if chosen:
            self.set_active_color(chosen)

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        _apply_pill_shadow(self, dark_mode)
        div_col = "#686F7A" if dark_mode else "#C9D3E2"
        for d in self._dividers:
            d.setStyleSheet(f"background-color: {div_col}; border: none;")
        for key, btn in self._buttons.items():
            btn.setIcon(make_tool_icon(key, dark_mode=dark_mode, size=22))
        self.btn_ruler.setIcon(make_tool_icon("ruler", dark_mode=dark_mode, size=22))
        self.btn_img.setIcon(make_tool_icon("image", dark_mode=dark_mode, size=22))
        self.btn_pdf.setIcon(make_tool_icon("pdf", dark_mode=dark_mode, size=22))
        self.btn_custom_color.setIcon(make_tool_icon("palette", dark_mode=dark_mode, size=20))
        for col, sbtn in self._swatch_buttons.items():
            sbtn.setIcon(
                make_color_swatch_icon(col, size=24, selected=(col == self._current_color), dark_mode=dark_mode)
            )

    def retranslate(self) -> None:
        for key, tr_key in self.TOOLS:
            if key in self._buttons:
                self._buttons[key].setToolTip(tr(tr_key))
        self.btn_ruler.setToolTip(tr("tool.ruler"))
        self.btn_img.setToolTip(tr("tool.insert_image"))
        self.btn_pdf.setToolTip(tr("tool.insert_pdf"))
        self.btn_custom_color.setToolTip(tr("ctx.color"))
        self.width_slider.setToolTip(tr("ctx.width"))


class ContextSelectionBar(QFrame):
    """Floating Material 3 contextual action bar with MaterialStepper, Quick Align, Mindmap Arrange, and Link opener."""

    def __init__(self, scene: BoardScene, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("ContextBar")
        self.board_scene = scene
        self._dark_mode = dark_mode
        self._items: list[BaseBoardGraphicsItem] = []
        self._selection_urls: list[str] = []
        self._dividers: list[QFrame] = []

        _apply_pill_shadow(self, dark_mode)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(6)

        self.btn_color = QToolButton()
        self.btn_color.setObjectName("TonalPillBtn")
        self.btn_color.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_color.setIcon(make_color_swatch_icon("#1A73E8", size=18, dark_mode=dark_mode))
        self.btn_color.setIconSize(QSize(18, 18))
        self.btn_color.setText(tr("ctx.color"))
        self.btn_color.setFixedHeight(36)
        self.btn_color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_color.clicked.connect(self._change_color)
        lay.addWidget(self.btn_color)

        self.btn_fill = QToolButton()
        self.btn_fill.setObjectName("TonalPillBtn")
        self.btn_fill.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_fill.setIcon(make_color_swatch_icon("#FEF08A", size=18, dark_mode=dark_mode))
        self.btn_fill.setIconSize(QSize(18, 18))
        self.btn_fill.setText(tr("ctx.fill"))
        self.btn_fill.setFixedHeight(36)
        self.btn_fill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fill.clicked.connect(self._change_fill)
        lay.addWidget(self.btn_fill)

        self.btn_text_color = QToolButton()
        self.btn_text_color.setObjectName("TonalPillBtn")
        self.btn_text_color.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_text_color.setIcon(make_text_color_icon("#1E293B", size=18, dark_mode=dark_mode))
        self.btn_text_color.setIconSize(QSize(18, 18))
        self.btn_text_color.setText(tr("ctx.text_color"))
        self.btn_text_color.setFixedHeight(36)
        self.btn_text_color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_text_color.clicked.connect(self._change_text_color)
        self.btn_text_color.setVisible(False)
        lay.addWidget(self.btn_text_color)

        self.font_stepper = MaterialStepper(minimum=8, maximum=96, step=2, value=16, dark_mode=dark_mode)
        self.font_stepper.valueChanged.connect(self._change_font_size)
        lay.addWidget(self.font_stepper)

        # Text style toggle buttons (Bold / Underline / Typewriter)
        self._text_style_btns: dict[str, QToolButton] = {}
        for style_key, ico_name, tr_key in (
            ("bold", "text_bold", "ctx.text_bold"),
            ("underline", "text_underline", "ctx.text_underline"),
            ("typewriter", "text_typewriter", "ctx.text_typewriter"),
        ):
            sbtn = QToolButton()
            sbtn.setCheckable(True)
            sbtn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            sbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            sbtn.setFixedSize(34, 34)
            sbtn.setIcon(make_tool_icon(ico_name, dark_mode=dark_mode, size=18))
            sbtn.setIconSize(QSize(18, 18))
            sbtn.setToolTip(tr(tr_key))
            sbtn.clicked.connect(lambda checked=False, k=style_key: self.toggle_text_style(k))
            self._text_style_btns[style_key] = sbtn
            lay.addWidget(sbtn)
        self.btn_text_bold = self._text_style_btns["bold"]
        self.btn_text_underline = self._text_style_btns["underline"]
        self.btn_text_typewriter = self._text_style_btns["typewriter"]

        # Text horizontal alignment buttons (Left / Center / Right)
        self._text_align_group = QButtonGroup(self)
        self._text_align_group.setExclusive(True)
        self._text_align_btns: dict[str, QToolButton] = {}
        for align_key, ico_name, tr_key in (
            ("left", "text_align_left", "ctx.text_align_left"),
            ("center", "text_align_center", "ctx.text_align_center"),
            ("right", "text_align_right", "ctx.text_align_right"),
        ):
            abtn = QToolButton()
            abtn.setCheckable(True)
            abtn.setCursor(Qt.CursorShape.PointingHandCursor)
            abtn.setFixedSize(34, 34)
            abtn.setIcon(make_tool_icon(ico_name, dark_mode=dark_mode, size=18))
            abtn.setIconSize(QSize(18, 18))
            abtn.setToolTip(tr(tr_key))
            abtn.clicked.connect(lambda checked=False, a=align_key: self._change_text_align(a))
            self._text_align_group.addButton(abtn)
            self._text_align_btns[align_key] = abtn
            lay.addWidget(abtn)
        self.btn_text_left = self._text_align_btns["left"]
        self.btn_text_center = self._text_align_btns["center"]
        self.btn_text_right = self._text_align_btns["right"]

        # Quick Align menu button (visible when >= 2 non-connector objects are selected)
        dropdown_btn_qss = (
            "QToolButton { padding-left: 10px; padding-right: 22px; }"
            "QToolButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 6px; }"
        )
        self.btn_quick_align = QToolButton()
        self.btn_quick_align.setObjectName("TonalPillBtn")
        self.btn_quick_align.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_quick_align.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_quick_align.setIcon(make_tool_icon("align_quick", dark_mode=dark_mode, size=18))
        self.btn_quick_align.setIconSize(QSize(18, 18))
        self.btn_quick_align.setText(tr("ctx.quick_align"))
        self.btn_quick_align.setFixedHeight(36)
        self.btn_quick_align.setStyleSheet(dropdown_btn_qss)
        self.btn_quick_align.setCursor(Qt.CursorShape.PointingHandCursor)
        self._align_menu = QMenu(self.btn_quick_align)
        self._align_actions: list[tuple[str, str, str, QAction]] = []
        align_specs = (
            ("left", "align_left", "ctx.align_left"),
            ("center_x", "align_center_x", "ctx.align_center_x"),
            ("right", "align_right", "ctx.align_right"),
            ("top", "align_top", "ctx.align_top"),
            ("center_y", "align_center_y", "ctx.align_center_y"),
            ("bottom", "align_bottom", "ctx.align_bottom"),
        )
        for idx, (mode, ico, key) in enumerate(align_specs):
            if idx == 3:
                self._align_menu.addSeparator()
            act = self._align_menu.addAction(
                make_tool_icon(ico, dark_mode=dark_mode, size=18),
                tr(key),
            )
            act.triggered.connect(lambda checked=False, m=mode: self._run_quick_align(m))
            self._align_actions.append((mode, ico, key, act))
        self._align_menu.addSeparator()
        self._act_match_width = self._align_menu.addAction(
            make_tool_icon("match_width", dark_mode=dark_mode, size=18),
            tr("ctx.match_width"),
        )
        self._act_match_width.triggered.connect(self._run_match_width)
        _style_popup_menu(self._align_menu, dark_mode)
        self.btn_quick_align.setMenu(self._align_menu)
        self.btn_quick_align.setVisible(False)
        lay.addWidget(self.btn_quick_align)

        # Arrange Mindmap menu button (visible when selection contains connected items)
        self.btn_arrange_mindmap = QToolButton()
        self.btn_arrange_mindmap.setObjectName("TonalPillBtn")
        self.btn_arrange_mindmap.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_arrange_mindmap.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_arrange_mindmap.setIcon(make_tool_icon("mindmap", dark_mode=dark_mode, size=18))
        self.btn_arrange_mindmap.setIconSize(QSize(18, 18))
        self.btn_arrange_mindmap.setText(tr("ctx.arrange_mindmap"))
        self.btn_arrange_mindmap.setFixedHeight(36)
        self.btn_arrange_mindmap.setStyleSheet(dropdown_btn_qss)
        self.btn_arrange_mindmap.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mindmap_menu = QMenu(self.btn_arrange_mindmap)
        self._act_mindmap_lr = self._mindmap_menu.addAction(
            make_tool_icon("mindmap_lr", dark_mode=dark_mode, size=18),
            tr("ctx.mindmap_lr"),
        )
        self._act_mindmap_lr.triggered.connect(lambda: self._run_arrange_mindmap("lr"))
        self._act_mindmap_tb = self._mindmap_menu.addAction(
            make_tool_icon("mindmap_tb", dark_mode=dark_mode, size=18),
            tr("ctx.mindmap_tb"),
        )
        self._act_mindmap_tb.triggered.connect(lambda: self._run_arrange_mindmap("tb"))
        _style_popup_menu(self._mindmap_menu, dark_mode)
        self.btn_arrange_mindmap.setMenu(self._mindmap_menu)
        self.btn_arrange_mindmap.setVisible(False)
        lay.addWidget(self.btn_arrange_mindmap)

        # Open Link button (visible when selected item(s) contain one or more URLs)
        self.btn_open_link = QToolButton()
        self.btn_open_link.setObjectName("TonalPillBtn")
        self.btn_open_link.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_open_link.setIcon(make_tool_icon("external_link", dark_mode=dark_mode, size=17))
        self.btn_open_link.setIconSize(QSize(17, 17))
        self.btn_open_link.setText(tr("ctx.open_link"))
        self.btn_open_link.setFixedHeight(36)
        self.btn_open_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_link.clicked.connect(self._open_selection_links)
        self.btn_open_link.setVisible(False)
        lay.addWidget(self.btn_open_link)

        lay.addWidget(self._divider())

        self.opacity_lbl = QLabel(tr("ctx.opacity"))
        self.opacity_lbl.setObjectName("MutedLabel")
        self.opacity_lbl.setStyleSheet("background: transparent; font-size: 12px; font-weight: 500;")
        lay.addWidget(self.opacity_lbl)

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(10, 100)
        self.opacity_slider.setFixedWidth(84)
        self.opacity_slider.sliderReleased.connect(self._commit_opacity)
        self.opacity_slider.valueChanged.connect(self._preview_opacity)
        lay.addWidget(self.opacity_slider)

        lay.addWidget(self._divider())

        self.btn_crop = self._make_action_btn("crop", tr("ctx.crop"), self._toggle_crop, checkable=True)
        lay.addWidget(self.btn_crop)

        self.btn_reset_crop = self._make_action_btn("reset_crop", tr("ctx.reset_crop"), self._reset_crop)
        lay.addWidget(self.btn_reset_crop)

        self.btn_rot90 = self._make_action_btn("rotate_90", tr("ctx.rotate_90"), self.board_scene.rotate_selected_90)
        lay.addWidget(self.btn_rot90)

        self.btn_lock = self._make_action_btn("lock", tr("ctx.lock"), self.board_scene.toggle_lock_selected)
        lay.addWidget(self.btn_lock)

        self.btn_front = self._make_action_btn("bring_front", tr("ctx.bring_front"), self.board_scene.bring_selected_to_front)
        lay.addWidget(self.btn_front)

        self.btn_back = self._make_action_btn("send_back", tr("ctx.send_back"), self.board_scene.send_selected_to_back)
        lay.addWidget(self.btn_back)

        self.btn_dup = self._make_action_btn("duplicate", tr("ctx.duplicate"), lambda: self.board_scene.duplicate_selected())
        lay.addWidget(self.btn_dup)

        self.btn_del = self._make_action_btn("delete", tr("ctx.delete"), self.board_scene.delete_selected)
        lay.addWidget(self.btn_del)

        self._opacity_before: list = []
        self.setVisible(False)

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFixedSize(1, 22)
        line.setStyleSheet(f"background-color: {'#686F7A' if self._dark_mode else '#C9D3E2'}; border: none;")
        self._dividers.append(line)
        return line

    def _make_action_btn(self, icon_name: str, tooltip: str, slot, checkable: bool = False) -> QToolButton:
        btn = QToolButton()
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedSize(38, 38)
        btn.setIcon(make_tool_icon(icon_name, dark_mode=self._dark_mode, size=20))
        btn.setIconSize(QSize(20, 20))
        btn.setToolTip(tooltip)
        btn.clicked.connect(slot)
        return btn

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        _apply_pill_shadow(self, dark_mode)
        div_col = "#686F7A" if dark_mode else "#C9D3E2"
        for d in self._dividers:
            d.setStyleSheet(f"background-color: {div_col}; border: none;")
        self.font_stepper.refresh_theme(dark_mode)
        for style_key, ico_name in (
            ("bold", "text_bold"),
            ("underline", "text_underline"),
            ("typewriter", "text_typewriter"),
        ):
            self._text_style_btns[style_key].setIcon(make_tool_icon(ico_name, dark_mode=dark_mode, size=18))
        for align_key, ico_name in (
            ("left", "text_align_left"),
            ("center", "text_align_center"),
            ("right", "text_align_right"),
        ):
            self._text_align_btns[align_key].setIcon(make_tool_icon(ico_name, dark_mode=dark_mode, size=18))
        self.btn_quick_align.setIcon(make_tool_icon("align_quick", dark_mode=dark_mode, size=18))
        for _mode, ico, _key, act in self._align_actions:
            act.setIcon(make_tool_icon(ico, dark_mode=dark_mode, size=18))
        self._act_match_width.setIcon(make_tool_icon("match_width", dark_mode=dark_mode, size=18))
        _style_popup_menu(self._align_menu, dark_mode)
        self.btn_arrange_mindmap.setIcon(make_tool_icon("mindmap", dark_mode=dark_mode, size=18))
        self._act_mindmap_lr.setIcon(make_tool_icon("mindmap_lr", dark_mode=dark_mode, size=18))
        self._act_mindmap_tb.setIcon(make_tool_icon("mindmap_tb", dark_mode=dark_mode, size=18))
        _style_popup_menu(self._mindmap_menu, dark_mode)
        self.btn_open_link.setIcon(make_tool_icon("external_link", dark_mode=dark_mode, size=17))
        self.btn_crop.setIcon(make_tool_icon("crop", dark_mode=dark_mode, size=20))
        self.btn_reset_crop.setIcon(make_tool_icon("reset_crop", dark_mode=dark_mode, size=20))
        self.btn_rot90.setIcon(make_tool_icon("rotate_90", dark_mode=dark_mode, size=20))
        all_locked = bool(self._items) and all(g.model.locked for g in self._items)
        self.btn_lock.setIcon(make_tool_icon("unlock" if all_locked else "lock", dark_mode=dark_mode, size=20))
        self.btn_front.setIcon(make_tool_icon("bring_front", dark_mode=dark_mode, size=20))
        self.btn_back.setIcon(make_tool_icon("send_back", dark_mode=dark_mode, size=20))
        self.btn_dup.setIcon(make_tool_icon("duplicate", dark_mode=dark_mode, size=20))
        self.btn_del.setIcon(make_tool_icon("delete", dark_mode=dark_mode, size=20))
        if self._items:
            tcol_hex = self._resolve_selection_text_color(self._items)
            self.btn_text_color.setIcon(make_text_color_icon(tcol_hex, size=18, dark_mode=dark_mode))
        else:
            self.btn_text_color.setIcon(make_text_color_icon("#1E293B", size=18, dark_mode=dark_mode))

    def retranslate(self) -> None:
        self.btn_color.setText(tr("ctx.color"))
        self.btn_fill.setText(tr("ctx.fill"))
        self.btn_text_color.setText(tr("ctx.text_color"))
        self.btn_text_bold.setToolTip(tr("ctx.text_bold"))
        self.btn_text_underline.setToolTip(tr("ctx.text_underline"))
        self.btn_text_typewriter.setToolTip(tr("ctx.text_typewriter"))
        self.btn_text_left.setToolTip(tr("ctx.text_align_left"))
        self.btn_text_center.setToolTip(tr("ctx.text_align_center"))
        self.btn_text_right.setToolTip(tr("ctx.text_align_right"))
        self.btn_quick_align.setText(tr("ctx.quick_align"))
        for _mode, _ico, key, act in self._align_actions:
            act.setText(tr(key))
        self._act_match_width.setText(tr("ctx.match_width"))
        self.btn_arrange_mindmap.setText(tr("ctx.arrange_mindmap"))
        self._act_mindmap_lr.setText(tr("ctx.mindmap_lr"))
        self._act_mindmap_tb.setText(tr("ctx.mindmap_tb"))
        self.btn_open_link.setText(tr("ctx.open_link"))
        self.opacity_lbl.setText(tr("ctx.opacity"))
        self.btn_crop.setToolTip(tr("ctx.crop"))
        self.btn_reset_crop.setToolTip(tr("ctx.reset_crop"))
        self.btn_rot90.setToolTip(tr("ctx.rotate_90"))
        self.btn_front.setToolTip(tr("ctx.bring_front"))
        self.btn_back.setToolTip(tr("ctx.send_back"))
        self.btn_dup.setToolTip(tr("ctx.duplicate"))
        self.btn_del.setToolTip(tr("ctx.delete"))

    @staticmethod
    def _text_color_targets(items: list[BaseBoardGraphicsItem]) -> list[BaseBoardGraphicsItem]:
        """Return items that have a separate interior text color (Sticky/TextBox, Callout, Rect/Ellipse Geometry)."""
        return [
            g for g in items
            if g.model.kind in ("sticky", "callout")
            or (g.model.kind == "shape" and g.model.data.get("shape_type") in ("rect", "ellipse"))
        ]

    @classmethod
    def _resolve_selection_text_color(cls, items: list[BaseBoardGraphicsItem]) -> str:
        targets = cls._text_color_targets(items)
        if not targets:
            return "#1E293B"
        ref = targets[0]
        explicit = ref.model.data.get("text_color")
        if explicit:
            return str(explicit)
        if ref.model.kind == "shape" and hasattr(ref, "_effective_text_colors"):
            try:
                return ref._effective_text_colors()[0].name()
            except Exception:
                pass
        return "#0F172A" if ref.model.kind == "callout" else "#1E293B"

    def update_for_selection(self, items: list[BaseBoardGraphicsItem]) -> None:
        from archboard.canvas.items import resolve_text_align

        self._items = items
        if not items:
            self._selection_urls = []
            self.setVisible(False)
            return
        self.setVisible(True)
        first = items[0]
        kinds = {g.model.kind for g in items}

        has_color = bool(kinds & {"stroke", "shape", "connector", "revcloud", "callout", "text", "sticky", "frame"})
        has_fill = bool(kinds & {"shape", "revcloud", "callout", "sticky", "frame"})
        text_color_targets = self._text_color_targets(items)
        has_text_color = bool(text_color_targets)
        text_bearing = [
            g for g in items
            if g.model.kind in ("sticky", "text", "callout")
            or (g.model.kind == "shape" and g.model.data.get("shape_type") in ("rect", "ellipse"))
        ]
        has_font = bool(text_bearing)
        has_crop = len(items) == 1 and first.supports_crop()
        has_rot = any(g.supports_rotate() for g in items)
        alignable_count = sum(1 for g in items if not g.model.locked and g.model.kind != "connector")
        has_mindmap = self.board_scene.selected_has_mindmap_connections()

        urls: list[str] = []
        seen_urls: set[str] = set()
        for g in items:
            for u in g.item_urls():
                if u not in seen_urls:
                    seen_urls.add(u)
                    urls.append(u)
        self._selection_urls = urls

        self.btn_color.setVisible(has_color)
        self.btn_fill.setVisible(has_fill)
        self.btn_text_color.setVisible(has_text_color)
        self.font_stepper.setVisible(has_font)
        for sbtn in self._text_style_btns.values():
            sbtn.setVisible(has_font)
        for abtn in self._text_align_btns.values():
            abtn.setVisible(has_font)
        self.btn_quick_align.setVisible(alignable_count >= 2)
        self.btn_arrange_mindmap.setVisible(has_mindmap)
        self.btn_open_link.setVisible(bool(urls))
        if urls:
            self.btn_open_link.setToolTip(urls[0] if len(urls) == 1 else f"{len(urls)} links")
        self.btn_crop.setVisible(has_crop)
        self.btn_reset_crop.setVisible(has_crop)
        self.btn_rot90.setVisible(has_rot)

        if has_color:
            col = first.model.data.get("color") or first.model.data.get("stroke_color") or first.model.data.get("border_color") or "#1A73E8"
            self.btn_color.setIcon(make_color_swatch_icon(str(col), size=18, dark_mode=self._dark_mode))
        if has_fill:
            fcol = first.model.data.get("bg_color") or first.model.data.get("fill_color") or "transparent"
            self.btn_fill.setIcon(make_color_swatch_icon(str(fcol), size=18, dark_mode=self._dark_mode))
        if has_text_color:
            tcol_hex = self._resolve_selection_text_color(items)
            self.btn_text_color.setIcon(make_text_color_icon(tcol_hex, size=18, dark_mode=self._dark_mode))

        self.btn_crop.setChecked(first.is_crop_mode() if has_crop else False)
        all_locked = all(g.model.locked for g in items)
        self.btn_lock.setIcon(make_tool_icon("unlock" if all_locked else "lock", dark_mode=self._dark_mode, size=20))
        self.btn_lock.setToolTip(tr("ctx.unlock") if all_locked else tr("ctx.lock"))

        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(int(round(first.model.opacity * 100)))
        self.opacity_slider.blockSignals(False)
        self._opacity_before = [copy.deepcopy(g.model) for g in items]

        if has_font:
            ref_t = text_bearing[0]
            self.font_stepper.blockSignals(True)
            self.font_stepper.setValue(int(ref_t.model.data.get("font_size", 14 if ref_t.model.kind == "shape" else 16)))
            self.font_stepper.blockSignals(False)
            for sk, sbtn in self._text_style_btns.items():
                sbtn.blockSignals(True)
                sbtn.setChecked(bool(ref_t.model.data.get(sk, False)))
                sbtn.blockSignals(False)
            cur_align, _ = resolve_text_align(ref_t.model)
            for ak, abtn in self._text_align_btns.items():
                abtn.blockSignals(True)
                abtn.setChecked(ak == cur_align)
                abtn.blockSignals(False)

        self.adjustSize()

    def _run_quick_align(self, mode: str) -> None:
        self.board_scene.quick_align_selected(mode)

    def _run_match_width(self) -> None:
        self.board_scene.match_width_selected()

    def _change_text_align(self, align_mode: str) -> None:
        if not self._items or align_mode not in ("left", "center", "right"):
            return
        targets = [
            g for g in self._items
            if not g.model.locked
            and (
                g.model.kind in ("sticky", "text", "callout")
                or (g.model.kind == "shape" and g.model.data.get("shape_type") in ("rect", "ellipse"))
            )
        ]
        if not targets:
            return
        before = [copy.deepcopy(g.model) for g in targets]
        after = []
        for g in targets:
            m = copy.deepcopy(g.model)
            m.data["text_align"] = align_mode
            if m.kind == "text":
                m.data["align"] = align_mode
            after.append(m)
        if any(b.to_dict() != a.to_dict() for b, a in zip(before, after)):
            self.board_scene.push_modify_command(before, after, f"Text Align ({align_mode})")

    def _run_arrange_mindmap(self, direction: str) -> None:
        self.board_scene.quick_arrange_mindmap(direction)

    def _open_selection_links(self) -> None:
        if not self._selection_urls:
            return
        if len(self._selection_urls) == 1:
            QDesktopServices.openUrl(QUrl(self._selection_urls[0]))
            return
        menu = QMenu(self.btn_open_link)
        _style_popup_menu(menu, self._dark_mode)
        for u in self._selection_urls:
            label = u if len(u) <= 46 else f"{u[:43]}..."
            act = menu.addAction(make_tool_icon("external_link", dark_mode=self._dark_mode, size=15), label)
            act.triggered.connect(lambda checked=False, url=u: QDesktopServices.openUrl(QUrl(url)))
        menu.exec(self.btn_open_link.mapToGlobal(self.btn_open_link.rect().bottomLeft()))

    def _change_color(self) -> None:
        if not self._items:
            return
        first = self._items[0]
        cur = str(
            first.model.data.get("color")
            or first.model.data.get("stroke_color")
            or first.model.data.get("border_color")
            or "#1A73E8"
        )
        hex_c = MaterialColorDialog.pick_color(
            cur,
            parent=self,
            dark_mode=self._dark_mode,
            allow_transparent=False,
        )
        if not hex_c:
            return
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
        self.btn_color.setIcon(make_color_swatch_icon(hex_c, size=18, dark_mode=self._dark_mode))

    def _change_fill(self) -> None:
        if not self._items:
            return
        first = self._items[0]
        cur = str(first.model.data.get("bg_color") or first.model.data.get("fill_color") or "transparent")
        hex_c = MaterialColorDialog.pick_color(
            cur,
            parent=self,
            dark_mode=self._dark_mode,
            allow_transparent=True,
        )
        if not hex_c:
            return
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
        self.btn_fill.setIcon(make_color_swatch_icon(hex_c, size=18, dark_mode=self._dark_mode))

    def apply_text_color(self, hex_c: str) -> None:
        """Apply interior text color to selected Sticky/TextBox, Callout, Geometry Shapes (and co-selected Text)."""
        if not self._items or not hex_c:
            return
        targets = [
            g for g in self._items
            if not g.model.locked
            and (
                g.model.kind in ("sticky", "callout", "text")
                or (g.model.kind == "shape" and g.model.data.get("shape_type") in ("rect", "ellipse"))
            )
        ]
        if not targets:
            return
        before = [copy.deepcopy(g.model) for g in targets]
        after = []
        for g in targets:
            m = copy.deepcopy(g.model)
            if m.kind == "text":
                m.data["color"] = hex_c
            else:
                m.data["text_color"] = hex_c
            after.append(m)
        if any(b.to_dict() != a.to_dict() for b, a in zip(before, after)):
            self.board_scene.push_modify_command(before, after, "Change Text Color")
        self.btn_text_color.setIcon(make_text_color_icon(hex_c, size=18, dark_mode=self._dark_mode))

    def _change_text_color(self) -> None:
        if not self._items:
            return
        cur = self._resolve_selection_text_color(self._items)
        hex_c = MaterialColorDialog.pick_color(
            cur,
            parent=self,
            dark_mode=self._dark_mode,
            allow_transparent=False,
        )
        if not hex_c:
            return
        self.apply_text_color(hex_c)

    def _refit_text_model(self, m: BoardItem) -> None:
        """Refit a text-bearing item model to its current font size and styles (Bold/Typewriter)."""
        from archboard.canvas.items import (
            compute_callout_autofit_size,
            compute_shape_autofit_size,
            compute_shape_fit_to_text_at_width,
            compute_sticky_autofit_height,
            compute_textbox_autofit_size,
            compute_textbox_wrapped_size,
            font_for_item,
        )

        is_bold = bool(m.data.get("bold", False))
        is_tw = bool(m.data.get("typewriter", False))
        if m.kind == "text":
            font = font_for_item(m)
            if m.data.get("fixed_width"):
                fw, fh = compute_textbox_wrapped_size(str(m.data.get("text", "")), font, float(m.width))
            else:
                fw, fh = compute_textbox_autofit_size(str(m.data.get("text", "")), font)
            m.width = fw
            m.height = fh
        elif m.kind == "shape" and m.data.get("shape_type") in ("rect", "ellipse"):
            txt = str(m.data.get("text", ""))
            if txt.strip():
                fs = int(m.data.get("font_size", 14))
                stype = str(m.data.get("shape_type", "rect"))
                if m.data.get("font_size_manual"):
                    fw, fh = compute_shape_fit_to_text_at_width(
                        txt, fs, m.width, stype, bold=is_bold, typewriter=is_tw
                    )
                else:
                    fw, fh = compute_shape_autofit_size(
                        txt, fs, m.width, m.height, stype, bold=is_bold, typewriter=is_tw
                    )
                cx = m.x + m.width * 0.5
                cy = m.y + m.height * 0.5
                m.width = fw
                m.height = fh
                m.x = cx - fw * 0.5
                m.y = cy - fh * 0.5
                m.data["text_ref_w"] = fw
                m.data["text_ref_h"] = fh
        elif m.kind == "callout":
            fs = int(m.data.get("font_size", 12))
            bw, bh = compute_callout_autofit_size(
                str(m.data.get("text", "")), fs, bold=is_bold, typewriter=is_tw
            )
            m.data["box_w"] = bw
            m.data["box_h"] = bh
        elif m.kind == "sticky":
            fs = int(m.data.get("font_size", 14))
            m.height = compute_sticky_autofit_height(
                str(m.data.get("text", "")),
                fs,
                m.width,
                min_h=max(180.0, m.height),
                bold=is_bold,
                typewriter=is_tw,
            )

    def sync_inline_style_buttons(self, bold: bool, underline: bool, typewriter: bool) -> None:
        """Update B / U / T button checked states to match the live inline QTextEdit selection."""
        for key, val in (("bold", bold), ("underline", underline), ("typewriter", typewriter)):
            btn = self._text_style_btns.get(key)
            if btn is not None:
                btn.blockSignals(True)
                btn.setChecked(bool(val))
                btn.blockSignals(False)

    def toggle_text_style(self, style_key: str) -> None:
        """Toggle bold, underline, or typewriter on selected inline text (when editing) or whole items."""
        if style_key not in ("bold", "underline", "typewriter"):
            return

        # 1. If the user is actively editing inline and has highlighted a substring, style ONLY that selection!
        views = self.board_scene.views()
        active_view = views[0] if views else None
        if active_view is not None and hasattr(active_view, "apply_inline_text_style"):
            if active_view.apply_inline_text_style(style_key):
                return

        if not self._items:
            return
        from archboard.canvas.items import strip_run_attribute

        targets = [
            g for g in self._items
            if not g.model.locked
            and (
                g.model.kind in ("sticky", "text", "callout")
                or (g.model.kind == "shape" and g.model.data.get("shape_type") in ("rect", "ellipse"))
            )
        ]
        if not targets:
            return
        new_val = not bool(targets[0].model.data.get(style_key, False))
        before = [copy.deepcopy(g.model) for g in targets]
        after = []
        for g in targets:
            m = copy.deepcopy(g.model)
            m.data[style_key] = new_val
            if m.data.get("text_runs"):
                cleaned = strip_run_attribute(m.data.get("text_runs"), style_key)
                if cleaned:
                    m.data["text_runs"] = cleaned
                else:
                    m.data.pop("text_runs", None)
            if style_key in ("bold", "typewriter"):
                self._refit_text_model(m)
            after.append(m)
        label = {"bold": "Toggle Bold", "underline": "Toggle Underline", "typewriter": "Toggle Typewriter"}[style_key]
        if any(b.to_dict() != a.to_dict() for b, a in zip(before, after)):
            self.board_scene.push_modify_command(before, after, label)
        if active_view is not None and getattr(active_view, "_inline_editor", None) is not None:
            active_view._reposition_inline_editor()
        btn = self._text_style_btns.get(style_key)
        if btn is not None:
            btn.blockSignals(True)
            btn.setChecked(new_val)
            btn.blockSignals(False)

    def _change_font_size(self, val: int) -> None:
        if not self._items:
            return

        before = [copy.deepcopy(g.model) for g in self._items]
        after = []
        for g in self._items:
            m = copy.deepcopy(g.model)
            if m.kind in ("sticky", "text", "callout") or (
                m.kind == "shape" and m.data.get("shape_type") in ("rect", "ellipse")
            ):
                m.data["font_size"] = val
                if m.kind == "shape":
                    m.data["font_size_manual"] = True
                self._refit_text_model(m)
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


class FloatingFindBar(QFrame):
    """Material Design 3 Floating Find Bar (Ctrl+F) with live count badge and Prev/Next auto-zoom."""

    query_changed = Signal(str)
    find_next_requested = Signal()
    find_prev_requested = Signal()
    closed = Signal()

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("TopPill")
        self._dark_mode = dark_mode
        self._has_query = False
        self._total = 0
        self._active_idx = -1

        from PySide6.QtCore import QEvent, QTimer
        from PySide6.QtWidgets import QLineEdit

        self._qevent_keypress = QEvent.Type.KeyPress
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(160)
        self._debounce.timeout.connect(self._emit_query)

        self.setFixedHeight(52)
        self.setMinimumWidth(400)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 6, 10, 6)
        lay.setSpacing(6)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(20, 20)
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.icon_lbl)

        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("Find text in board...")
        self.input_edit.setMinimumWidth(165)
        self.input_edit.setFixedHeight(32)
        self.input_edit.textChanged.connect(self._on_text_changed)
        self.input_edit.installEventFilter(self)
        lay.addWidget(self.input_edit, 1)

        self.count_lbl = QLabel("")
        self.count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_lbl.setVisible(False)
        lay.addWidget(self.count_lbl)

        self.btn_clear = QToolButton()
        self.btn_clear.setFixedSize(24, 24)
        self.btn_clear.setIconSize(QSize(13, 13))
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.setToolTip("Clear")
        self.btn_clear.setVisible(False)
        self.btn_clear.clicked.connect(self._clear_text)
        lay.addWidget(self.btn_clear)

        self._divider = QFrame()
        self._divider.setFrameShape(QFrame.Shape.VLine)
        self._divider.setFixedSize(1, 22)
        lay.addWidget(self._divider)

        self.btn_prev = QToolButton()
        self.btn_prev.setFixedSize(32, 32)
        self.btn_prev.setIconSize(QSize(18, 18))
        self.btn_prev.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_prev.setToolTip("Previous Match (Shift+Enter)")
        self.btn_prev.setEnabled(False)
        self.btn_prev.clicked.connect(self.find_prev_requested.emit)
        lay.addWidget(self.btn_prev)

        self.btn_next = QToolButton()
        self.btn_next.setFixedSize(32, 32)
        self.btn_next.setIconSize(QSize(18, 18))
        self.btn_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_next.setToolTip("Next Match (Enter)")
        self.btn_next.setEnabled(False)
        self.btn_next.clicked.connect(self.find_next_requested.emit)
        lay.addWidget(self.btn_next)

        self.btn_close = QToolButton()
        self.btn_close.setFixedSize(32, 32)
        self.btn_close.setIconSize(QSize(15, 15))
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setToolTip("Close (Esc)")
        self.btn_close.clicked.connect(self.close_bar)
        lay.addWidget(self.btn_close)

        self.refresh_theme(dark_mode)
        self.setVisible(False)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.input_edit and event.type() == self._qevent_keypress:
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self.close_bar()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._debounce.isActive():
                    self._debounce.stop()
                    self._emit_query()
                    return True
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.find_prev_requested.emit()
                else:
                    self.find_next_requested.emit()
                return True
        return super().eventFilter(obj, event)

    def open_and_focus(self) -> None:
        self.setVisible(True)
        self.raise_()
        self.input_edit.setFocus()
        self.input_edit.selectAll()

    def close_bar(self) -> None:
        self._debounce.stop()
        self.setVisible(False)
        self.closed.emit()

    def query(self) -> str:
        return self.input_edit.text().strip()

    def _clear_text(self) -> None:
        self.input_edit.clear()
        self.input_edit.setFocus()

    def _on_text_changed(self, text: str) -> None:
        self._has_query = bool(text.strip())
        self.btn_clear.setVisible(bool(text))
        if not self._has_query:
            self._debounce.stop()
            self.set_match_status(0, -1, has_query=False)
            self.query_changed.emit("")
        else:
            self._debounce.start()

    def _emit_query(self) -> None:
        self.query_changed.emit(self.input_edit.text().strip())

    def set_match_status(self, total: int, active_index: int, has_query: bool = True) -> None:
        self._total = total
        self._active_idx = active_index
        self._has_query = has_query
        has_hits = total > 0
        self.btn_prev.setEnabled(has_hits)
        self.btn_next.setEnabled(has_hits)
        if not has_query:
            self.count_lbl.setVisible(False)
            return
        self.count_lbl.setVisible(True)
        if has_hits:
            self.count_lbl.setText(f"{active_index + 1} / {total}")
            bg = "#2B5E94" if self._dark_mode else "#D3E3FD"
            fg = "#E0F0FF" if self._dark_mode else "#0B57D0"
        else:
            self.count_lbl.setText("0 / 0")
            bg = "#5F2D2D" if self._dark_mode else "#FADBD8"
            fg = "#FCA5A5" if self._dark_mode else "#B91C1C"
        self.count_lbl.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 11px; "
            f"padding: 2px 9px; font-size: 12px; font-weight: 600;"
        )

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        fg = "#F3F5F8" if dark_mode else "#1F242D"
        muted = "#CFD5DF" if dark_mode else "#555E6D"
        div_col = "#686F7A" if dark_mode else "#C9D3E2"
        self._divider.setStyleSheet(f"background-color: {div_col}; border: none;")
        self.icon_lbl.setPixmap(make_tool_icon("search", dark_mode=dark_mode, size=18, color_override=muted).pixmap(18, 18))
        self.input_edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {fg}; font-size: 13px; padding: 0px 4px; }}"
        )
        self.btn_clear.setIcon(make_tool_icon("close", dark_mode=dark_mode, size=12, color_override=muted))
        self.btn_clear.setStyleSheet("QToolButton { border-radius: 12px; }")
        self.btn_prev.setIcon(make_tool_icon("chevron_left", dark_mode=dark_mode, size=18, color_override=fg))
        self.btn_prev.setStyleSheet("QToolButton { border-radius: 16px; }")
        self.btn_next.setIcon(make_tool_icon("chevron_right", dark_mode=dark_mode, size=18, color_override=fg))
        self.btn_next.setStyleSheet("QToolButton { border-radius: 16px; }")
        self.btn_close.setIcon(make_tool_icon("close", dark_mode=dark_mode, size=14, color_override=muted))
        self.btn_close.setStyleSheet("QToolButton { border-radius: 16px; }")
        if self._has_query:
            self.set_match_status(self._total, self._active_idx, has_query=True)
