"""Pytest fixtures for offscreen PySide6 testing."""

from __future__ import annotations

import encodings.idna  # noqa: F401 - prevent PySide6 shiboken import hook off-main-thread race
import os
import ssl  # noqa: F401
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    yield app
    QThreadPool.globalInstance().waitForDone(3000)


@pytest.fixture(autouse=True)
def _drain_threadpool():
    yield
    QThreadPool.globalInstance().waitForDone(2000)
