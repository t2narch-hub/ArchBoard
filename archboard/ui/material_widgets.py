"""Custom Google Material Design 3 widgets: MaterialDropdown (elevated rounded popup) and MaterialStepper."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from archboard.ui.icons import make_tool_icon


class _MaterialMenuPopup(QWidget):
    """Frameless top-level popup window rendering a rounded Material 3 elevated stack menu."""

    item_chosen = Signal(int)

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._dark_mode = dark_mode

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 14)

        self.card = QFrame()
        self.card.setObjectName("MaterialMenuPopup")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 95 if dark_mode else 45))
        self.card.setGraphicsEffect(shadow)

        self.list_layout = QVBoxLayout(self.card)
        self.list_layout.setContentsMargins(6, 6, 6, 6)
        self.list_layout.setSpacing(2)
        outer.addWidget(self.card)

    def populate(
        self,
        items: list[tuple[str, Any, QIcon | None]],
        current_index: int,
        min_width: int,
        dark_mode: bool,
    ) -> None:
        self._dark_mode = dark_mode
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        bg_card = "#2F343D" if dark_mode else "#F6F8FB"
        border_card = "#495160" if dark_mode else "#C9D3E2"
        text_col = "#E8ECF2" if dark_mode else "#1F242D"
        hover_bg = "rgba(138, 180, 248, 0.14)" if dark_mode else "rgba(26, 115, 232, 0.09)"
        active_bg = "#1F4D7A" if dark_mode else "#D0E1FC"
        active_fg = "#D2E8FF" if dark_mode else "#08306B"

        self.card.setStyleSheet(
            f"QFrame#MaterialMenuPopup {{ background-color: {bg_card}; border: 1px solid {border_card}; border-radius: 16px; }}"
        )
        check_icon = make_tool_icon("check", dark_mode=dark_mode, size=16, color_override=active_fg)

        for idx, (label, _data, icon) in enumerate(items):
            is_cur = idx == current_index
            row = QPushButton()
            row.setMinimumHeight(40)
            row.setMinimumWidth(max(190, min_width))
            row.setCursor(Qt.CursorShape.PointingHandCursor)

            rlay = QHBoxLayout(row)
            rlay.setContentsMargins(12, 0, 12, 0)
            rlay.setSpacing(10)

            if icon is not None and not icon.isNull():
                ic_lbl = QLabel()
                ic_lbl.setPixmap(icon.pixmap(18, 18))
                ic_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                rlay.addWidget(ic_lbl)

            txt = QLabel(label)
            txt.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            txt.setStyleSheet(
                f"background: transparent; color: {active_fg if is_cur else text_col}; "
                f"font-size: 13px; font-weight: {'600' if is_cur else '500'};"
            )
            rlay.addWidget(txt, 1)

            if is_cur:
                chk = QLabel()
                chk.setPixmap(check_icon.pixmap(16, 16))
                chk.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                chk.setStyleSheet("background: transparent;")
                rlay.addWidget(chk)

            row.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: {active_bg if is_cur else 'transparent'};
                    border: none;
                    border-radius: 10px;
                    text-align: left;
                    padding: 0px;
                }}
                QPushButton:hover {{
                    background-color: {active_bg if is_cur else hover_bg};
                }}
                """
            )
            row.clicked.connect(lambda _checked=False, i=idx: self._choose(i))
            self.list_layout.addWidget(row)

        self.adjustSize()

    def _choose(self, idx: int) -> None:
        self.close()
        self.item_chosen.emit(idx)


class MaterialDropdown(QPushButton):
    """Material 3 rounded dropdown trigger + elevated stack popup (replaces Win32 QComboBox)."""

    currentIndexChanged = Signal(int)

    def __init__(
        self,
        pill_style: bool = True,
        dark_mode: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._pill_style = pill_style
        self._dark_mode = dark_mode
        self._items: list[tuple[str, Any, QIcon | None]] = []
        self._current_index: int = -1
        self._popup: _MaterialMenuPopup | None = None

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38 if pill_style else 40)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 10, 0)
        lay.setSpacing(8)

        self._icon_lbl = QLabel()
        self._icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._icon_lbl.setStyleSheet("background: transparent;")
        self._icon_lbl.hide()
        lay.addWidget(self._icon_lbl)

        self._text_lbl = QLabel("")
        self._text_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._text_lbl.setStyleSheet("background: transparent;")
        lay.addWidget(self._text_lbl, 1)

        self._chev_lbl = QLabel()
        self._chev_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._chev_lbl.setStyleSheet("background: transparent;")
        lay.addWidget(self._chev_lbl)

        self.clicked.connect(self._open_popup)
        self.refresh_theme(dark_mode)

    def addItem(self, label: str, data: Any = None, icon: QIcon | None = None) -> None:
        self._items.append((label, data, icon))
        if self._current_index < 0:
            self.setCurrentIndex(0)

    def clear(self) -> None:
        self._items.clear()
        self._current_index = -1
        self._update_trigger_display()

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._current_index

    def currentData(self) -> Any:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][1]
        return None

    def findData(self, value: Any) -> int:
        for i, (_lbl, data, _ic) in enumerate(self._items):
            if data == value:
                return i
        return -1

    def setItemText(self, index: int, label: str) -> None:
        if 0 <= index < len(self._items):
            _, data, icon = self._items[index]
            self._items[index] = (label, data, icon)
            if index == self._current_index:
                self._update_trigger_display()

    def setCurrentIndex(self, index: int) -> None:
        if index < 0 or index >= len(self._items):
            return
        changed = index != self._current_index
        self._current_index = index
        self._update_trigger_display()
        if changed and not self.signalsBlocked():
            self.currentIndexChanged.emit(index)

    def _update_trigger_display(self) -> None:
        if 0 <= self._current_index < len(self._items):
            label, _data, icon = self._items[self._current_index]
            self._text_lbl.setText(label)
            if icon is not None and not icon.isNull():
                self._icon_lbl.setPixmap(icon.pixmap(18, 18))
                self._icon_lbl.show()
            else:
                self._icon_lbl.hide()
        else:
            self._text_lbl.setText("")
            self._icon_lbl.hide()

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        bg = "#3A404B" if dark_mode else "#E8EDF5"
        border = "#495160" if dark_mode else "#C9D3E2"
        hover_border = "#8AB4F8" if dark_mode else "#1A73E8"
        hover_bg = "rgba(138, 180, 248, 0.14)" if dark_mode else "rgba(26, 115, 232, 0.08)"
        text_col = "#E8ECF2" if dark_mode else "#1F242D"
        radius = "19px" if self._pill_style else "12px"
        self.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: {radius};
                padding: 0px;
            }}
            QPushButton:hover {{
                background-color: {hover_bg};
                border-color: {hover_border};
            }}
            """
        )
        self._text_lbl.setStyleSheet(f"background: transparent; color: {text_col}; font-size: 13px; font-weight: 500;")
        chev_col = "#A6B0BF" if dark_mode else "#555E6D"
        self._chev_lbl.setPixmap(make_tool_icon("chevron_down", dark_mode=dark_mode, size=16, color_override=chev_col).pixmap(16, 16))

    def _open_popup(self) -> None:
        if not self._items:
            return
        if self._popup is None:
            self._popup = _MaterialMenuPopup(self._dark_mode, self)
            self._popup.item_chosen.connect(self.setCurrentIndex)
        self._popup.populate(self._items, self._current_index, max(self.width(), 196), self._dark_mode)
        global_pos = self.mapToGlobal(QPoint(-10, self.height() - 2))
        self._popup.move(global_pos)
        self._popup.show()


class MaterialStepper(QFrame):
    """Clean Material 3 `−  18  +` pill stepper replacing ugly Win32 QSpinBox."""

    valueChanged = Signal(int)

    def __init__(
        self,
        minimum: int = 1,
        maximum: int = 100,
        step: int = 1,
        value: int = 14,
        suffix: str = "",
        dark_mode: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("MaterialStepper")
        self._min = minimum
        self._max = maximum
        self._step = max(1, step)
        self._value = max(minimum, min(maximum, value))
        self._suffix = suffix
        self._dark_mode = dark_mode
        self.setFixedHeight(36)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(2)

        self.btn_dec = QToolButton()
        self.btn_dec.setFixedSize(28, 28)
        self.btn_dec.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dec.clicked.connect(lambda: self.setValue(self._value - self._step))
        lay.addWidget(self.btn_dec)

        self.val_lbl = QLabel()
        self.val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.val_lbl.setMinimumWidth(38)
        self.val_lbl.setStyleSheet("background: transparent; font-size: 13px; font-weight: 600;")
        lay.addWidget(self.val_lbl)

        self.btn_inc = QToolButton()
        self.btn_inc.setFixedSize(28, 28)
        self.btn_inc.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inc.clicked.connect(lambda: self.setValue(self._value + self._step))
        lay.addWidget(self.btn_inc)

        self.refresh_theme(dark_mode)
        self._sync_label()

    def value(self) -> int:
        return self._value

    def setValue(self, val: int) -> None:
        clamped = max(self._min, min(self._max, int(val)))
        changed = clamped != self._value
        self._value = clamped
        self._sync_label()
        if changed and not self.signalsBlocked():
            self.valueChanged.emit(self._value)

    def _sync_label(self) -> None:
        self.val_lbl.setText(f"{self._value}{self._suffix}")
        self.btn_dec.setEnabled(self._value > self._min)
        self.btn_inc.setEnabled(self._value < self._max)

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        fg = "#E8ECF2" if dark_mode else "#1F242D"
        self.val_lbl.setStyleSheet(f"background: transparent; color: {fg}; font-size: 13px; font-weight: 600;")
        self.btn_dec.setIcon(make_tool_icon("minus", dark_mode=dark_mode, size=14))
        self.btn_inc.setIcon(make_tool_icon("plus", dark_mode=dark_mode, size=14))
        self.btn_dec.setIconSize(QSize(14, 14))
        self.btn_inc.setIconSize(QSize(14, 14))


class MaterialSwitch(QWidget):
    """Google Material Design 3 pill toggle switch (replaces blank-checked QCheckBox)."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._checked = bool(checked)
        self._dark_mode = dark_mode
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, val: bool) -> None:
        b = bool(val)
        if b != self._checked:
            self._checked = b
            self.update()
            if not self.signalsBlocked():
                self.toggled.emit(self._checked)

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QBrush, QPainter, QPen

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        rad = r.height() * 0.5

        if self._checked:
            track_col = QColor("#8AB4F8") if self._dark_mode else QColor("#1A73E8")
            thumb_col = QColor("#08306B") if self._dark_mode else QColor("#FFFFFF")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(track_col))
            p.drawRoundedRect(r, rad, rad)
            thumb_d = 18.0
            tx = r.right() - thumb_d - 3.0
            ty = (self.height() - thumb_d) * 0.5
            p.setBrush(QBrush(thumb_col))
            p.drawEllipse(QRectF(tx, ty, thumb_d, thumb_d))
        else:
            track_col = QColor("#3A404B") if self._dark_mode else QColor("#DCE2EC")
            border_col = QColor("#7C8799") if self._dark_mode else QColor("#8D99AE")
            thumb_col = QColor("#A6B0BF") if self._dark_mode else QColor("#64748B")
            p.setPen(QPen(border_col, 1.5))
            p.setBrush(QBrush(track_col))
            p.drawRoundedRect(r, rad, rad)
            thumb_d = 14.0
            tx = r.left() + 5.0
            ty = (self.height() - thumb_d) * 0.5
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(thumb_col))
            p.drawEllipse(QRectF(tx, ty, thumb_d, thumb_d))
        p.end()


class _MaterialTabChip(QFrame):
    """Single horizontally-aligned Material 3 browser tab ([Icon] + [Title] + [Circular Close])."""

    clicked = Signal()
    double_clicked = Signal()
    close_clicked = Signal()

    def __init__(
        self,
        title: str,
        icon_name: str,
        closable: bool = True,
        dark_mode: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._icon_name = icon_name
        self._closable = closable
        self._active = False
        self._hovered = False
        self._dark_mode = dark_mode

        self.setFixedHeight(38)
        self.setMinimumWidth(104 if not closable else 132)
        self.setMaximumWidth(260)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 10 if closable else 16, 0)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(18, 18)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._icon_lbl.setStyleSheet("background: transparent;")
        lay.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._title_lbl = QLabel(title)
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._title_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        self._close_btn: QToolButton | None = None
        if closable:
            btn = QToolButton()
            btn.setFixedSize(24, 24)
            btn.setIconSize(QSize(13, 13))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip("Close Tab (Ctrl+W)")
            btn.clicked.connect(self.close_clicked.emit)
            lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
            self._close_btn = btn

        self._apply_style()

    def title(self) -> str:
        return self._title

    def set_title(self, text: str) -> None:
        self._title = text
        self._title_lbl.setText(text)
        self.adjustSize()

    def set_icon_name(self, icon_name: str) -> None:
        self._icon_name = icon_name
        self._apply_style()

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._apply_style()

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        self._apply_style()

    def enterEvent(self, event) -> None:
        self._hovered = True
        if not self._active:
            self._apply_style()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if not self._active:
            self._apply_style()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _apply_style(self) -> None:
        dark = self._dark_mode
        if self._active:
            bg = "#2F343D" if dark else "#F6F8FB"
            fg = "#E8ECF2" if dark else "#1F242D"
            weight = "600"
            icon_col = "#8AB4F8" if (dark and self._icon_name == "board") else ("#1A73E8" if (not dark and self._icon_name == "board") else fg)
        else:
            bg = ("#2C313A" if dark else "#CFD7E4") if self._hovered else "transparent"
            fg = "#A6B0BF" if dark else "#555E6D"
            weight = "500"
            icon_col = fg

        self.setStyleSheet(
            f"""
            _MaterialTabChip {{
                background-color: {bg};
                border: none;
                border-radius: 10px;
            }}
            """
        )
        self._icon_lbl.setPixmap(make_tool_icon(self._icon_name, dark_mode=dark, size=18, color_override=icon_col).pixmap(18, 18))
        self._title_lbl.setStyleSheet(
            f"background: transparent; color: {fg}; font-size: 13px; font-weight: {weight};"
        )
        if self._close_btn is not None:
            c_fg = "#A6B0BF" if dark else "#555E6D"
            c_hover = "rgba(255, 255, 255, 0.14)" if dark else "rgba(15, 23, 42, 0.10)"
            c_press = "rgba(255, 255, 255, 0.22)" if dark else "rgba(15, 23, 42, 0.16)"
            self._close_btn.setIcon(make_tool_icon("close", dark_mode=dark, size=13, color_override=c_fg))
            self._close_btn.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: transparent;
                    border: none;
                    border-radius: 12px;
                    padding: 0px;
                }}
                QToolButton:hover {{ background-color: {c_hover}; }}
                QToolButton:pressed {{ background-color: {c_press}; }}
                """
            )


class MaterialTabStrip(QFrame):
    """Chrome / Google Material 3 top tab strip with inline `+` button right beside the last open tab."""

    current_changed = Signal(int)
    tab_close_requested = Signal(int)
    tab_double_clicked = Signal(int)
    new_tab_clicked = Signal()
    update_clicked = Signal()
    theme_toggle_clicked = Signal()
    settings_clicked = Signal()

    def __init__(self, dark_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._dark_mode = dark_mode
        self._chips: list[_MaterialTabChip] = []
        self._current_idx: int = -1
        self.setFixedHeight(44)

        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(8, 6, 8, 0)
        self._lay.setSpacing(4)
        self._lay.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        # Inline `+` New Board button sits right beside the last tab!
        self.btn_plus = QToolButton()
        self.btn_plus.setFixedSize(34, 34)
        self.btn_plus.setIconSize(QSize(18, 18))
        self.btn_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_plus.clicked.connect(self.new_tab_clicked.emit)
        self._lay.addWidget(self.btn_plus, 0, Qt.AlignmentFlag.AlignVCenter)

        self._lay.addStretch(1)

        # Non-intrusive Material 3 tonal pill shown only when a newer GitHub Release exists
        self.btn_update = QPushButton("Update")
        self.btn_update.setObjectName("UpdatePillBtn")
        self.btn_update.setFixedHeight(28)
        self.btn_update.setIconSize(QSize(15, 15))
        self.btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update.setVisible(False)
        self.btn_update.clicked.connect(self.update_clicked.emit)
        self._lay.addWidget(self.btn_update, 0, Qt.AlignmentFlag.AlignVCenter)

        # Quick Light/Dark Mode toggle button right beside Settings
        self.btn_theme = QToolButton()
        self.btn_theme.setFixedSize(34, 34)
        self.btn_theme.setIconSize(QSize(18, 18))
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.clicked.connect(self.theme_toggle_clicked.emit)
        self._lay.addWidget(self.btn_theme, 0, Qt.AlignmentFlag.AlignVCenter)

        # Settings icon button cleanly anchored on far right
        self.btn_settings = QToolButton()
        self.btn_settings.setFixedSize(34, 34)
        self.btn_settings.setIconSize(QSize(18, 18))
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.clicked.connect(self.settings_clicked.emit)
        self._lay.addWidget(self.btn_settings, 0, Qt.AlignmentFlag.AlignVCenter)

        self.refresh_theme(dark_mode)

    def set_update_available(self, visible: bool, label: str = "", tooltip: str = "") -> None:
        if label:
            self.btn_update.setText(label)
        if tooltip:
            self.btn_update.setToolTip(tooltip)
        self.btn_update.setVisible(visible)

    def add_tab(self, title: str, icon_name: str, closable: bool = True, tooltip: str = "") -> int:
        chip = _MaterialTabChip(title, icon_name, closable=closable, dark_mode=self._dark_mode, parent=self)
        if tooltip:
            chip.setToolTip(tooltip)
        idx = len(self._chips)
        chip.clicked.connect(lambda c=chip: self._on_chip_clicked(c))
        chip.double_clicked.connect(lambda c=chip: self._on_chip_double_clicked(c))
        chip.close_clicked.connect(lambda c=chip: self._on_chip_close_clicked(c))
        self._chips.append(chip)
        # Insert right before the `+` button so `+` always hugs the last open tab!
        self._lay.insertWidget(idx, chip, 0, Qt.AlignmentFlag.AlignBottom)
        if self._current_idx < 0:
            self.set_current_index(0)
        return idx

    def remove_tab(self, index: int) -> None:
        if index < 0 or index >= len(self._chips):
            return
        chip = self._chips.pop(index)
        self._lay.removeWidget(chip)
        chip.deleteLater()
        if self._current_idx >= len(self._chips):
            self._current_idx = len(self._chips) - 1
        elif self._current_idx > index:
            self._current_idx -= 1
        self._sync_active_states()

    def set_current_index(self, index: int) -> None:
        if index < 0 or index >= len(self._chips):
            return
        changed = index != self._current_idx
        self._current_idx = index
        self._sync_active_states()
        if changed:
            self.current_changed.emit(index)

    def current_index(self) -> int:
        return self._current_idx

    def count(self) -> int:
        return len(self._chips)

    def tab_text(self, index: int) -> str:
        if 0 <= index < len(self._chips):
            return self._chips[index].title()
        return ""

    def set_tab_text(self, index: int, text: str) -> None:
        if 0 <= index < len(self._chips):
            self._chips[index].set_title(text)

    def set_tab_icon_name(self, index: int, icon_name: str) -> None:
        if 0 <= index < len(self._chips):
            self._chips[index].set_icon_name(icon_name)

    def tab_chip(self, index: int) -> _MaterialTabChip | None:
        if 0 <= index < len(self._chips):
            return self._chips[index]
        return None

    def _sync_active_states(self) -> None:
        for i, c in enumerate(self._chips):
            c.set_active(i == self._current_idx)

    def _on_chip_clicked(self, chip: _MaterialTabChip) -> None:
        if chip in self._chips:
            self.set_current_index(self._chips.index(chip))

    def _on_chip_double_clicked(self, chip: _MaterialTabChip) -> None:
        if chip in self._chips:
            self.tab_double_clicked.emit(self._chips.index(chip))

    def _on_chip_close_clicked(self, chip: _MaterialTabChip) -> None:
        if chip in self._chips:
            self.tab_close_requested.emit(self._chips.index(chip))

    def refresh_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        bg = "#1F2329" if dark_mode else "#DCE2EC"
        border = "#333A46" if dark_mode else "#C9D3E2"
        hover = "#2C313A" if dark_mode else "#CFD7E4"
        fg = "#E8ECF2" if dark_mode else "#1F242D"
        muted = "#A6B0BF" if dark_mode else "#555E6D"
        self.setStyleSheet(
            f"MaterialTabStrip {{ background-color: {bg}; border: none; }}"
        )
        btn_qss = (
            f"QToolButton {{ background: transparent; border: none; border-radius: 17px; }}"
            f"QToolButton:hover {{ background-color: {hover}; }}"
        )
        self.btn_plus.setStyleSheet(btn_qss)
        self.btn_theme.setStyleSheet(btn_qss)
        self.btn_settings.setStyleSheet(btn_qss)
        upd_bg = "#1E3A5F" if dark_mode else "#D3E3FD"
        upd_hover = "#274B7A" if dark_mode else "#BDD6FC"
        upd_fg = "#A8C7FA" if dark_mode else "#0B57D0"
        upd_bd = "#3B6BA5" if dark_mode else "#9CC0FA"
        self.btn_update.setStyleSheet(
            f"QPushButton#UpdatePillBtn {{ background-color: {upd_bg}; color: {upd_fg}; "
            f"border: 1px solid {upd_bd}; border-radius: 14px; padding: 0 11px 0 9px; "
            f"font-size: 12px; font-weight: 600; }}"
            f"QPushButton#UpdatePillBtn:hover {{ background-color: {upd_hover}; }}"
        )
        self.btn_update.setIcon(make_tool_icon("update", dark_mode=dark_mode, size=15, color_override=upd_fg))
        self.btn_plus.setIcon(make_tool_icon("plus", dark_mode=dark_mode, size=18, color_override=fg))
        theme_icon = "sun" if dark_mode else "moon"
        theme_col = "#FCD34D" if dark_mode else muted
        self.btn_theme.setIcon(make_tool_icon(theme_icon, dark_mode=dark_mode, size=18, color_override=theme_col))
        self.btn_theme.setToolTip("Switch to Light Mode" if dark_mode else "Switch to Dark Mode")
        self.btn_settings.setIcon(make_tool_icon("settings", dark_mode=dark_mode, size=18, color_override=muted))
        for c in self._chips:
            c.refresh_theme(dark_mode)

