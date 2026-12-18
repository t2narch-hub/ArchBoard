"""Tests for Vector PDF, Hi-Res PNG, and .wboard export across All / Viewport / Frames / Selection."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRectF

from archboard.canvas.scene import BoardScene
from archboard.core.models import BoardItem
from archboard.core.package_io import create_board_package
from archboard.export.exporter import (
    export_board_wboard,
    export_to_png,
    export_to_vector_pdf,
    resolve_export_regions,
)


def _create_sample_pdf(path: Path) -> Path:
    doc = fitz.open()
    for i in range(2):
        page = doc.new_page(width=842, height=595)  # A4 landscape
        page.draw_rect(fitz.Rect(40, 40, 800, 555), color=(0, 0, 0), width=2)
        page.insert_text((80, 100), f"ARCH PLAN SHEET {i + 1}", fontsize=24)
    doc.save(str(path))
    doc.close()
    return path


def test_export_vector_pdf_png_and_scopes(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Export Board")
    scene = BoardScene(doc, board_dir)

    sample_pdf = _create_sample_pdf(tmp_path / "floorplan.pdf")
    placed = scene.insert_pdf_pages(sample_pdf, [0, 1], QPointF(0, 0), layout="row", lock_items=True)
    assert len(placed) == 2

    # Add 2 presentation frames, vector stroke, revcloud, and callout
    f1 = BoardItem(kind="frame", x=-20, y=-20, width=960, height=700, z_index=-100, data={"title": "Sheet 1", "order": 1})
    f2 = BoardItem(kind="frame", x=960, y=-20, width=960, height=700, z_index=-99, data={"title": "Sheet 2", "order": 2})
    stroke = BoardItem(kind="stroke", x=100, y=100, data={"tool": "pen", "color": "#DC2626", "width": 4.0, "points": [[0, 0, 1], [180, 120, 1]]})
    cloud = BoardItem(kind="revcloud", x=220, y=160, width=180, height=110, data={"stroke_color": "#DC2626", "stroke_width": 2.5})
    callout = BoardItem(
        kind="callout",
        x=300,
        y=300,
        data={"target_pt": [300, 300], "box_pt": [440, 240], "box_w": 180, "box_h": 60, "text": "Check beam depth"},
    )
    scene.push_add_command([f1, f2, stroke, cloud, callout], "Add Markup & Frames")

    # 1. Frames scope -> 2-page Vector PDF
    frame_regions = resolve_export_regions(scene, scope="frames")
    assert len(frame_regions) == 2
    pdf_frames_out = export_to_vector_pdf(scene.document, scene.asset_store, tmp_path / "frames.pdf", frame_regions)
    with fitz.open(str(pdf_frames_out)) as out:
        assert len(out) == 2
        assert "ARCH PLAN SHEET 1" in out[0].get_text()
        assert "ARCH PLAN SHEET 2" in out[1].get_text()

    # 2. Current Viewport scope -> 1-page Vector PDF
    vp_rect = QRectF(50, 50, 500, 400)
    vp_regions = resolve_export_regions(scene, scope="viewport", viewport_rect=vp_rect)
    assert len(vp_regions) == 1
    assert vp_regions[0][1] == vp_rect
    pdf_vp_out = export_to_vector_pdf(scene.document, scene.asset_store, tmp_path / "viewport.pdf", vp_regions)
    assert pdf_vp_out.is_file() and pdf_vp_out.stat().st_size > 500

    # 3. Entire Board (All) -> Hi-Res PNG
    png_files = export_to_png(scene, tmp_path / "all.png", scope="all", scale=1.0)
    assert len(png_files) == 1 and png_files[0].is_file()

    # 4. Selection scope -> PNG
    scene.graphics_items[cloud.id].setSelected(True)
    sel_regions = resolve_export_regions(scene, scope="selection")
    assert len(sel_regions) == 1 and sel_regions[0][0] == "Selection"

    # 5. Single-file .wboard bundle
    wb = export_board_wboard(board_dir, tmp_path / "bundle.wboard", scene.document)
    assert wb.is_file() and wb.stat().st_size > 200
