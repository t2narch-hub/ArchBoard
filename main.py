"""ArchBoard application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from archboard import __app_name__, __org_name__
from archboard.config import AppSettings
from archboard.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    args = sys.argv if argv is None else argv
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args)
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__org_name__)

    settings = AppSettings.load()
    window = MainWindow(settings)
    window.show()

    # Optional CLI argument: open a `.wboard` file or `.archboard` folder directly
    for arg in args[1:]:
        p = Path(arg)
        if p.exists():
            window.open_local_board(p)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
