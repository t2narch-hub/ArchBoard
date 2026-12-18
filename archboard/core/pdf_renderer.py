"""PyMuPDF-based PDF metadata inspection, thumbnails, and async progressive LOD renderer."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pymupdf as fitz  # PyMuPDF
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage, QPixmap


ISO_SIZES_MM: list[tuple[str, float, float]] = [
    ("A0", 841, 1189),
    ("A1", 594, 841),
    ("A2", 420, 594),
    ("A3", 297, 420),
    ("A4", 210, 297),
    ("A5", 148, 210),
    ("Letter", 216, 279),
    ("Arch D", 610, 914),
    ("Arch E", 914, 1219),
]


def detect_paper_size_label(width_pt: float, height_pt: float) -> str:
    w_mm = width_pt * 25.4 / 72.0
    h_mm = height_pt * 25.4 / 72.0
    short_s, long_s = sorted((w_mm, h_mm))
    orient = "L" if w_mm >= h_mm else "P"
    for name, s_mm, l_mm in ISO_SIZES_MM:
        if abs(short_s - s_mm) <= 18.0 and abs(long_s - l_mm) <= 22.0:
            return f"{name} ({orient}) · {w_mm:.0f}×{h_mm:.0f}mm"
    return f"{w_mm:.0f}×{h_mm:.0f}mm"


@dataclass
class PdfPageInfo:
    page_index: int
    width_pt: float
    height_pt: float
    size_label: str


def inspect_pdf_pages(pdf_path: Path) -> list[PdfPageInfo]:
    infos: list[PdfPageInfo] = []
    with fitz.open(str(pdf_path)) as doc:
        for i in range(len(doc)):
            rect = doc[i].rect
            infos.append(
                PdfPageInfo(
                    page_index=i,
                    width_pt=float(rect.width),
                    height_pt=float(rect.height),
                    size_label=detect_paper_size_label(rect.width, rect.height),
                )
            )
    return infos


def render_pdf_page_qimage(
    pdf_path: Path,
    page_index: int,
    target_dpi: float = 144.0,
    max_pixels_side: int = 3600,
) -> QImage:
    """Render a PDF page cleanly into a QImage (clamping max dimension to keep RAM safe)."""
    with fitz.open(str(pdf_path)) as doc:
        page = doc[page_index]
        scale = target_dpi / 72.0
        rect = page.rect
        max_dim = max(rect.width * scale, rect.height * scale, 1.0)
        if max_dim > max_pixels_side:
            scale *= max_pixels_side / max_dim
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        fmt = QImage.Format.Format_RGB888
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, fmt).copy()
        return img


class _RenderSignals(QObject):
    finished = Signal(str, int, int, QImage)  # asset_hash, page_index, dpi_bucket, image


class _PdfRenderTask(QRunnable):
    def __init__(
        self,
        pdf_path: Path,
        asset_hash: str,
        page_index: int,
        dpi_bucket: int,
        signals: _RenderSignals,
    ) -> None:
        super().__init__()
        self.pdf_path = pdf_path
        self.asset_hash = asset_hash
        self.page_index = page_index
        self.dpi_bucket = dpi_bucket
        self.signals = signals

    def run(self) -> None:
        try:
            img = render_pdf_page_qimage(
                self.pdf_path,
                self.page_index,
                target_dpi=float(self.dpi_bucket),
                max_pixels_side=4096,
            )
            self.signals.finished.emit(self.asset_hash, self.page_index, self.dpi_bucket, img)
        except Exception:
            pass


class PdfLodCache(QObject):
    """LRU cache + background thread pool for crisp progressive LOD PDF rendering."""

    page_ready = Signal(str, int, int)  # asset_hash, page_index, dpi_bucket

    DPI_BUCKETS = (72, 144, 240, 360, 480)

    def __init__(self, max_entries: int = 48, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._max_entries = max_entries
        self._cache: OrderedDict[tuple[str, int, int], QPixmap] = OrderedDict()
        self._inflight: set[tuple[str, int, int]] = set()
        self._pool = QThreadPool.globalInstance()

    @classmethod
    def quantize_dpi(cls, desired_dpi: float) -> int:
        for b in cls.DPI_BUCKETS:
            if desired_dpi <= b:
                return b
        return cls.DPI_BUCKETS[-1]

    def get_best_pixmap(
        self, pdf_path: Path, asset_hash: str, page_index: int, desired_dpi: float
    ) -> QPixmap | None:
        bucket = self.quantize_dpi(desired_dpi)
        exact_key = (asset_hash, page_index, bucket)
        if exact_key in self._cache:
            self._cache.move_to_end(exact_key)
            return self._cache[exact_key]

        # Request async render for exact bucket if not already queued
        if exact_key not in self._inflight and pdf_path.is_file():
            self._inflight.add(exact_key)
            sig = _RenderSignals()
            sig.finished.connect(self._on_rendered)
            task = _PdfRenderTask(pdf_path, asset_hash, page_index, bucket, sig)
            # Keep signal object alive via task reference
            task._sig_ref = sig  # type: ignore[attr-defined]
            self._pool.start(task)

        # Return closest cached LOD while waiting, or fast synchronous 72 DPI bootstrap
        best_pm: QPixmap | None = None
        best_diff = 10_000
        for (h, p, b), pm in self._cache.items():
            if h == asset_hash and p == page_index:
                diff = abs(b - bucket)
                if diff < best_diff:
                    best_diff = diff
                    best_pm = pm
        if best_pm is not None:
            return best_pm

        if pdf_path.is_file():
            try:
                img = render_pdf_page_qimage(pdf_path, page_index, target_dpi=96.0, max_pixels_side=1200)
                pm = QPixmap.fromImage(img)
                self._store((asset_hash, page_index, 72), pm)
                return pm
            except Exception:
                return None
        return None

    def _store(self, key: tuple[str, int, int], pm: QPixmap) -> None:
        self._cache[key] = pm
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_entries:
            self._cache.popitem(last=False)

    def _on_rendered(self, asset_hash: str, page_index: int, dpi_bucket: int, img: QImage) -> None:
        key = (asset_hash, page_index, dpi_bucket)
        self._inflight.discard(key)
        if not img.isNull():
            self._store(key, QPixmap.fromImage(img))
            self.page_ready.emit(asset_hash, page_index, dpi_bucket)
