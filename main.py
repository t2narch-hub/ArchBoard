"""ArchBoard application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication

from archboard import __app_name__, __org_name__
from archboard.config import AppSettings, get_resource_path
from archboard.ui.main_window import MainWindow


def _set_windows_app_id() -> None:
    """Assign an explicit Windows AppUserModelID so Taskbar always shows ArchBoard's own icon."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("t2narch.ArchBoard.App")
    except Exception:
        pass


def _load_app_icon() -> QIcon:
    """Build a crisp multi-resolution QIcon from assets/app_icon.png (PNG is built into QtGui)."""
    png_path = get_resource_path("assets/app_icon.png")
    if png_path.is_file():
        base = QPixmap(str(png_path))
        if not base.isNull():
            icon = QIcon()
            for sz in (16, 24, 32, 48, 64, 128, 256):
                icon.addPixmap(
                    base.scaled(
                        sz,
                        sz,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            return icon
    ico_path = get_resource_path("assets/app_icon.ico")
    if ico_path.is_file():
        return QIcon(str(ico_path))
    return QIcon()


def main(argv: list[str] | None = None) -> int:
    _set_windows_app_id()
    args = sys.argv if argv is None else argv
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args)
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__org_name__)

    icon = _load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    settings = AppSettings.load()
    window = MainWindow(settings)
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()

    # Optional CLI argument: open a `.wboard` file or `.archboard` folder directly
    for arg in args[1:]:
        p = Path(arg)
        if p.exists():
            window.open_local_board(p)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
