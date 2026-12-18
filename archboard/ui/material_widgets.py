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
        self.btn_dec.setIcon(make_tool_icon("minus", dark_mode=dark_mode, size=14))
        self.btn_inc.setIcon(make_tool_icon("plus", dark_mode=dark_mode, size=14))
        self.btn_dec.setIconSize(QSize(14, 14))
        self.btn_inc.setIconSize(QSize(14, 14))
