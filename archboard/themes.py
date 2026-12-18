"""UI themes (Light / Dark QSS) and infinite canvas background presets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CanvasBackgroundPreset:
    key: str
    bg_hex: str
    grid_hex: str
    major_grid_hex: str
    pattern: str  # "plain", "dots", "grid"
    is_dark: bool


CANVAS_BACKGROUNDS: dict[str, CanvasBackgroundPreset] = {
    "plain": CanvasBackgroundPreset(
        key="plain", bg_hex="#FFFFFF", grid_hex="#E5E7EB", major_grid_hex="#D1D5DB", pattern="plain", is_dark=False
    ),
    "dot_grid": CanvasBackgroundPreset(
        key="dot_grid", bg_hex="#FAFBFD", grid_hex="#CBD5E1", major_grid_hex="#94A3B8", pattern="dots", is_dark=False
    ),
    "square_grid": CanvasBackgroundPreset(
        key="square_grid", bg_hex="#FFFFFF", grid_hex="#EDF2F7", major_grid_hex="#CBD5E1", pattern="grid", is_dark=False
    ),
    "warm_paper": CanvasBackgroundPreset(
        key="warm_paper", bg_hex="#FAF6EE", grid_hex="#E5DCCB", major_grid_hex="#D1C3AA", pattern="dots", is_dark=False
    ),
    "dark_blueprint": CanvasBackgroundPreset(
        key="dark_blueprint", bg_hex="#141C2B", grid_hex="#23324D", major_grid_hex="#334B73", pattern="grid", is_dark=True
    ),
}


STICKY_NOTE_COLORS: list[tuple[str, str]] = [
    ("#FEF08A", "#CA8A04"),  # Warm Yellow
    ("#FED7AA", "#EA580C"),  # Peach / Orange
    ("#FECDD3", "#E11D48"),  # Rose / Pink
    ("#BBF7D0", "#16A34A"),  # Mint Green
    ("#BFDBFE", "#2563EB"),  # Sky Blue
    ("#DDD6FE", "#7C3AED"),  # Lavender
    ("#E2E8F0", "#475569"),  # Architectural Gray
]

INK_PALETTE: list[str] = [
    "#1E293B",  # Graphite Black
    "#DC2626",  # Markup Red
    "#2563EB",  # Blueprint Blue
    "#16A34A",  # Structural Green
    "#EA580C",  # MEP Orange
    "#9333EA",  # Purple
    "#0891B2",  # Cyan
    "#FACC15",  # Highlighter Yellow
    "#FFFFFF",  # White (for Dark Blueprint)
]


LIGHT_QSS = """
QMainWindow, QDialog {
    background-color: #F3F5F9;
    color: #1E293B;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: none;
    background-color: #F3F5F9;
}
QTabBar {
    background-color: #E8ECF3;
    qproperty-drawBase: 0;
}
QTabBar::tab {
    background-color: #E8ECF3;
    color: #475569;
    padding: 8px 16px;
    margin-top: 4px;
    margin-left: 3px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    min-width: 110px;
    max-width: 240px;
}
QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #0F172A;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background-color: #DDE3EE;
}
QFrame#FloatingToolbar, QFrame#ContextBar, QFrame#TopPill, QFrame#SideDrawer {
    background-color: rgba(255, 255, 255, 245);
    border: 1px solid #DCE2EC;
    border-radius: 14px;
}
QToolButton, QPushButton {
    background-color: transparent;
    color: #1E293B;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px 9px;
}
QToolButton:hover, QPushButton:hover {
    background-color: #EEF2F8;
}
QToolButton:checked {
    background-color: #DBEAFE;
    color: #1D4ED8;
    border: 1px solid #93C5FD;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    font-weight: 600;
    padding: 8px 16px;
    border-radius: 9px;
}
QPushButton#PrimaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#SecondaryBtn {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    padding: 7px 14px;
    border-radius: 9px;
}
QPushButton#SecondaryBtn:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 10px;
}
QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #2563EB;
}
QListWidget, QTreeWidget {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 4px;
}
QListWidget::item:selected, QTreeWidget::item:selected {
    background-color: #DBEAFE;
    color: #1E3A8A;
    border-radius: 6px;
}
QLabel#SectionTitle {
    font-size: 16px;
    font-weight: 700;
    color: #0F172A;
}
QLabel#MutedLabel {
    color: #64748B;
}
QFrame#BoardCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}
QFrame#BoardCard:hover {
    border: 1.5px solid #2563EB;
}
"""

DARK_QSS = """
QMainWindow, QDialog {
    background-color: #0F172A;
    color: #E2E8F0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: none;
    background-color: #0F172A;
}
QTabBar {
    background-color: #0B1120;
    qproperty-drawBase: 0;
}
QTabBar::tab {
    background-color: #0B1120;
    color: #94A3B8;
    padding: 8px 16px;
    margin-top: 4px;
    margin-left: 3px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    min-width: 110px;
    max-width: 240px;
}
QTabBar::tab:selected {
    background-color: #1E293B;
    color: #F8FAFC;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background-color: #162033;
}
QFrame#FloatingToolbar, QFrame#ContextBar, QFrame#TopPill, QFrame#SideDrawer {
    background-color: rgba(30, 41, 59, 245);
    border: 1px solid #334155;
    border-radius: 14px;
}
QToolButton, QPushButton {
    background-color: transparent;
    color: #E2E8F0;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px 9px;
}
QToolButton:hover, QPushButton:hover {
    background-color: #334155;
}
QToolButton:checked {
    background-color: #1D4ED8;
    color: #FFFFFF;
    border: 1px solid #60A5FA;
}
QPushButton#PrimaryBtn {
    background-color: #3B82F6;
    color: #FFFFFF;
    font-weight: 600;
    padding: 8px 16px;
    border-radius: 9px;
}
QPushButton#PrimaryBtn:hover {
    background-color: #2563EB;
}
QPushButton#SecondaryBtn {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #475569;
    padding: 7px 14px;
    border-radius: 9px;
}
QPushButton#SecondaryBtn:hover {
    background-color: #334155;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 8px;
    padding: 6px 10px;
}
QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #60A5FA;
}
QListWidget, QTreeWidget {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 4px;
}
QListWidget::item:selected, QTreeWidget::item:selected {
    background-color: #1D4ED8;
    color: #FFFFFF;
    border-radius: 6px;
}
QLabel#SectionTitle {
    font-size: 16px;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#MutedLabel {
    color: #94A3B8;
}
QFrame#BoardCard {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 12px;
}
QFrame#BoardCard:hover {
    border: 1.5px solid #60A5FA;
}
"""


def get_stylesheet(theme: str) -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
