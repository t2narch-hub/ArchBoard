"""Google Material Design 3 themes (Soft Neutral Gray Light Mode & Architectural DarkGrey Dark Mode)."""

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
    "dot_grid": CanvasBackgroundPreset(
        key="dot_grid", bg_hex="#EEF1F6", grid_hex="#B6C2D2", major_grid_hex="#94A3B8", pattern="dots", is_dark=False
    ),
    "plain": CanvasBackgroundPreset(
        key="plain", bg_hex="#F2F4F7", grid_hex="#DCE3EC", major_grid_hex="#CBD5E1", pattern="plain", is_dark=False
    ),
    "plain_grey": CanvasBackgroundPreset(
        key="plain_grey", bg_hex="#D7DBE2", grid_hex="#C4CAD4", major_grid_hex="#B0B8C5", pattern="plain", is_dark=False
    ),
    "square_grid": CanvasBackgroundPreset(
        key="square_grid", bg_hex="#F0F3F7", grid_hex="#DCE3EC", major_grid_hex="#C1CCDC", pattern="grid", is_dark=False
    ),
    "warm_paper": CanvasBackgroundPreset(
        key="warm_paper", bg_hex="#F2EDE4", grid_hex="#CBC0AE", major_grid_hex="#B5A690", pattern="dots", is_dark=False
    ),
    "dark_blueprint": CanvasBackgroundPreset(
        key="dark_blueprint", bg_hex="#252C38", grid_hex="#323C4D", major_grid_hex="#43526B", pattern="grid", is_dark=True
    ),
}


STICKY_NOTE_COLORS: list[tuple[str, str]] = [
    ("#FEF08A", "#CA8A04"),  # Warm Yellow
    ("#FED7AA", "#EA580C"),  # Peach / Orange
    ("#FECDD3", "#E11D48"),  # Rose / Pink
    ("#BBF7D0", "#16A34A"),  # Mint Green
    ("#BFDBFE", "#1A73E8"),  # Material Blue
    ("#DDD6FE", "#7C3AED"),  # Lavender
    ("#E2E8F0", "#475569"),  # Architectural Gray
]

INK_PALETTE: list[str] = [
    "#1E293B",  # Graphite Black
    "#DC2626",  # Markup Red
    "#1A73E8",  # Google Blue
    "#16A34A",  # Structural Green
    "#EA580C",  # MEP Orange
    "#FACC15",  # Highlighter Yellow
    "#9333EA",  # Purple
    "#0891B2",  # Cyan
    "#FFFFFF",  # White (for Dark Blueprint)
]


LIGHT_QSS = """
QMainWindow, QDialog {
    background-color: #EEF1F6;
    color: #1F242D;
    font-family: "Segoe UI", "Roboto", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: none;
    background-color: #EEF1F6;
}
QTabBar {
    background-color: #DCE2EC;
    qproperty-drawBase: 0;
}
QTabBar::tab {
    background-color: transparent;
    color: #555E6D;
    padding: 9px 10px 9px 16px;
    margin-top: 6px;
    margin-left: 4px;
    border-top-left-radius: 12px;
    border-top-right-radius: 12px;
    min-width: 118px;
    max-width: 280px;
    font-size: 13px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background-color: #F6F8FB;
    color: #1F242D;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background-color: #CFD7E4;
}
QFrame#FloatingToolbar, QFrame#ContextBar, QFrame#TopPill {
    background-color: #F6F8FB;
    border: 1.5px solid #BFCBE0;
    border-radius: 26px;
}
QFrame#SideDrawer {
    background-color: rgba(246, 248, 251, 248);
    border: 1px solid #C9D3E2;
    border-radius: 18px;
}
QToolButton {
    background-color: transparent;
    color: #1F242D;
    border: none;
    border-radius: 19px;
    padding: 0px;
}
QToolButton:hover {
    background-color: rgba(26, 115, 232, 0.10);
}
QToolButton:checked {
    background-color: #D0E1FC;
    color: #08306B;
}
QToolButton#TonalPillBtn {
    background-color: #E8EDF5;
    color: #1F242D;
    border-radius: 18px;
    padding: 0px 14px;
    font-weight: 500;
}
QToolButton#TonalPillBtn:hover {
    background-color: #D0E1FC;
    color: #08306B;
}
QToolButton#SwatchBtn {
    background-color: transparent;
    border: none;
    border-radius: 14px;
    padding: 0px;
}
QToolButton#SwatchBtn:hover {
    background-color: rgba(26, 115, 232, 0.12);
}
QPushButton {
    background-color: transparent;
    color: #1F242D;
    border: 1px solid transparent;
    border-radius: 18px;
    padding: 7px 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: rgba(26, 115, 232, 0.09);
}
QPushButton#PrimaryBtn {
    background-color: #1A73E8;
    color: #FFFFFF;
    font-weight: 600;
    min-height: 36px;
    padding: 0px 20px;
    border-radius: 18px;
    border: none;
}
QPushButton#PrimaryBtn:hover {
    background-color: #1557B0;
}
QPushButton#SecondaryBtn {
    background-color: #E8EDF5;
    color: #1F242D;
    border: 1px solid #C9D3E2;
    min-height: 34px;
    padding: 0px 16px;
    border-radius: 17px;
}
QPushButton#SecondaryBtn:hover {
    background-color: #D0E1FC;
    border-color: #1A73E8;
    color: #08306B;
}
QLineEdit, QTextEdit {
    background-color: #E8EDF5;
    color: #1F242D;
    border: 1px solid #C9D3E2;
    border-radius: 12px;
    padding: 8px 12px;
}
QLineEdit:focus, QTextEdit:focus {
    background-color: #F6F8FB;
    border: 1.5px solid #1A73E8;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #C9D3E2;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #1A73E8;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #1A73E8;
    border: 2px solid #F6F8FB;
    width: 14px;
    height: 14px;
    margin: -7px 0;
    border-radius: 7px;
}
QCheckBox {
    spacing: 8px;
    color: #1F242D;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1.5px solid #8D99AE;
    background-color: #F6F8FB;
}
QCheckBox::indicator:checked {
    background-color: #1A73E8;
    border-color: #1A73E8;
}
QGroupBox {
    font-weight: 600;
    border: 1px solid #C9D3E2;
    border-radius: 14px;
    margin-top: 10px;
    padding-top: 10px;
    background-color: #F6F8FB;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
}
QListWidget, QTreeWidget {
    background-color: #F6F8FB;
    color: #1F242D;
    border: 1px solid #C9D3E2;
    border-radius: 14px;
    padding: 6px;
    outline: 0;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 10px;
    outline: 0;
}
QListWidget::item:selected, QTreeWidget::item:selected {
    background-color: #D0E1FC;
    color: #08306B;
    outline: 0;
}
QLabel {
    color: #1F242D;
    background: transparent;
}
QLabel#SectionTitle {
    font-size: 16px;
    font-weight: 700;
    color: #1F242D;
}
QLabel#MutedLabel {
    color: #555E6D;
}
QFrame#SettingsCard {
    background-color: #F6F8FB;
    border: 1px solid #C9D3E2;
    border-radius: 16px;
}
QFrame#BoardCard {
    background-color: #F6F8FB;
    border: 1px solid #C9D3E2;
    border-radius: 16px;
}
QFrame#BoardCard:hover {
    border: 1.5px solid #1A73E8;
}
QFrame#MaterialMenuPopup {
    background-color: #F6F8FB;
    border: 1px solid #C9D3E2;
    border-radius: 16px;
}
QFrame#MaterialStepper {
    background-color: #E8EDF5;
    border: 1px solid #C9D3E2;
    border-radius: 18px;
}
QSplitter::handle {
    background-color: transparent;
}
QSplitter::handle:horizontal {
    width: 6px;
}
QSplitter::handle:hover {
    background-color: rgba(26, 115, 232, 0.16);
    border-radius: 3px;
}
"""

DARK_QSS = """
QMainWindow, QDialog {
    background-color: #41454C;
    color: #F3F5F8;
    font-family: "Segoe UI", "Roboto", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: none;
    background-color: #41454C;
}
QTabBar {
    background-color: #3A3E44;
    qproperty-drawBase: 0;
}
QTabBar::tab {
    background-color: transparent;
    color: #CFD5DF;
    padding: 9px 10px 9px 16px;
    margin-top: 6px;
    margin-left: 4px;
    border-top-left-radius: 12px;
    border-top-right-radius: 12px;
    min-width: 118px;
    max-width: 280px;
    font-size: 13px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background-color: #4B5058;
    color: #F3F5F8;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background-color: #454A52;
}
QFrame#FloatingToolbar, QFrame#ContextBar, QFrame#TopPill {
    background-color: #4B5058;
    border: 1.5px solid #686F7A;
    border-radius: 26px;
}
QFrame#SideDrawer {
    background-color: rgba(75, 80, 88, 248);
    border: 1px solid #686F7A;
    border-radius: 18px;
}
QToolButton {
    background-color: transparent;
    color: #F3F5F8;
    border: none;
    border-radius: 19px;
    padding: 0px;
}
QToolButton:hover {
    background-color: rgba(138, 180, 248, 0.18);
}
QToolButton:checked {
    background-color: #2B5E94;
    color: #E0F0FF;
}
QToolButton#TonalPillBtn {
    background-color: #595F69;
    color: #F3F5F8;
    border-radius: 18px;
    padding: 0px 14px;
    font-weight: 500;
}
QToolButton#TonalPillBtn:hover {
    background-color: #2B5E94;
    color: #E0F0FF;
}
QToolButton#SwatchBtn {
    background-color: transparent;
    border: none;
    border-radius: 14px;
    padding: 0px;
}
QToolButton#SwatchBtn:hover {
    background-color: rgba(138, 180, 248, 0.20);
}
QPushButton {
    background-color: transparent;
    color: #F3F5F8;
    border: 1px solid transparent;
    border-radius: 18px;
    padding: 7px 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: rgba(138, 180, 248, 0.18);
}
QPushButton#PrimaryBtn {
    background-color: #3B82F6;
    color: #FFFFFF;
    font-weight: 600;
    min-height: 36px;
    padding: 0px 20px;
    border-radius: 18px;
    border: none;
}
QPushButton#PrimaryBtn:hover {
    background-color: #2563EB;
}
QPushButton#SecondaryBtn {
    background-color: #595F69;
    color: #F3F5F8;
    border: 1px solid #686F7A;
    min-height: 34px;
    padding: 0px 16px;
    border-radius: 17px;
}
QPushButton#SecondaryBtn:hover {
    background-color: #2B5E94;
    border-color: #8AB4F8;
    color: #E0F0FF;
}
QLineEdit, QTextEdit {
    background-color: #595F69;
    color: #F3F5F8;
    border: 1px solid #686F7A;
    border-radius: 12px;
    padding: 8px 12px;
}
QLineEdit:focus, QTextEdit:focus {
    background-color: #4B5058;
    border: 1.5px solid #8AB4F8;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #686F7A;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #8AB4F8;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #8AB4F8;
    border: 2px solid #4B5058;
    width: 14px;
    height: 14px;
    margin: -7px 0;
    border-radius: 7px;
}
QCheckBox {
    spacing: 8px;
    color: #F3F5F8;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1.5px solid #8D96A4;
    background-color: #4B5058;
}
QCheckBox::indicator:checked {
    background-color: #8AB4F8;
    border-color: #8AB4F8;
}
QGroupBox {
    font-weight: 600;
    color: #F3F5F8;
    border: 1px solid #686F7A;
    border-radius: 14px;
    margin-top: 10px;
    padding-top: 10px;
    background-color: #4B5058;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
}
QListWidget, QTreeWidget {
    background-color: #4B5058;
    color: #F3F5F8;
    border: 1px solid #686F7A;
    border-radius: 14px;
    padding: 6px;
    outline: 0;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 10px;
    outline: 0;
}
QListWidget::item:selected, QTreeWidget::item:selected {
    background-color: #2B5E94;
    color: #E0F0FF;
    outline: 0;
}
QLabel {
    color: #F3F5F8;
    background: transparent;
}
QLabel#SectionTitle {
    font-size: 16px;
    font-weight: 700;
    color: #F3F5F8;
}
QLabel#MutedLabel {
    color: #CFD5DF;
}
QFrame#SettingsCard {
    background-color: #4B5058;
    border: 1px solid #686F7A;
    border-radius: 16px;
}
QFrame#BoardCard {
    background-color: #4B5058;
    border: 1px solid #686F7A;
    border-radius: 16px;
}
QFrame#BoardCard:hover {
    border: 1.5px solid #8AB4F8;
}
QFrame#MaterialMenuPopup {
    background-color: #4B5058;
    border: 1px solid #686F7A;
    border-radius: 16px;
}
QFrame#MaterialStepper {
    background-color: #595F69;
    border: 1px solid #686F7A;
    border-radius: 18px;
}
QSplitter::handle {
    background-color: transparent;
}
QSplitter::handle:horizontal {
    width: 6px;
}
QSplitter::handle:hover {
    background-color: rgba(138, 180, 248, 0.24);
    border-radius: 3px;
}
"""


def get_stylesheet(theme: str) -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
