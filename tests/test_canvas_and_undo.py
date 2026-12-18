"""Offscreen PySide6 tests for BoardScene, InfiniteCanvasView, Undo/Redo, Connectors, Cross-Tab Paste, and Ruler."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage

from archboard.canvas.scene import BoardScene
from archboard.canvas.view import InfiniteCanvasView
from archboard.core.models import BoardDocument, BoardItem
from archboard.core.package_io import create_board_package


def test_scene_undo_redo_connectors_and_cross_tab_paste(qapp, tmp_path: Path):
    dir_a, doc_a = create_board_package(tmp_path, "Board A")
    dir_b, doc_b = create_board_package(tmp_path, "Board B")

    scene_a = BoardScene(doc_a, dir_a)
    scene_b = BoardScene(doc_b, dir_b)

    # Insert an image into Board A
    img = QImage(120, 80, QImage.Format.Format_ARGB32)
    img.fill(QColor("#3B82F6"))
    img_item = scene_a.insert_qimage(img, QPointF(100, 100), filename="sketch.png")
    assert img_item is not None
    assert len(scene_a.document.active_items()) == 1

    # Add sticky note + connector linking image -> sticky
    sticky = BoardItem(kind="sticky", x=400, y=100, width=200, height=160, data={"text": "Review"})
    scene_a.push_add_command([sticky], "Add Sticky")
    conn = BoardItem(
        kind="connector",
        data={
            "start_item_id": img_item.id,
            "end_item_id": sticky.id,
            "start_pt": [0, 0],
            "end_pt": [0, 0],
            "stroke_color": "#2563EB",
            "stroke_width": 2.5,
            "arrow_end": True,
        },
    )
    scene_a.push_add_command([conn], "Add Connector")
    assert len(scene_a.document.active_items()) == 3

    # Undo & Redo
    scene_a.undo_stack.undo()
    assert len(scene_a.document.active_items()) == 2
    scene_a.undo_stack.redo()
    assert len(scene_a.document.active_items()) == 3

    # Cross-tab copy-paste from Board A -> Board B transfers binary asset!
    scene_a.graphics_items[img_item.id].setSelected(True)
    payload = scene_a.serialize_selection_for_clipboard()
    assert payload is not None
    pasted = scene_b.paste_from_clipboard_payload(payload, QPointF(0, 0))
    assert len(pasted) == 1
    pasted_hash = pasted[0].referenced_asset_hash()
    assert pasted_hash is not None
    assert scene_b.asset_store.resolve(pasted_hash) is not None

    # Render thumbnail
    thumb = scene_a.render_thumbnail(dir_a / "thumbnail.png")
    assert thumb.is_file() and thumb.stat().st_size > 100


def test_view_tools_and_ruler_snapping(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Ruler Test")
    scene = BoardScene(doc, board_dir)
    view = InfiniteCanvasView(scene)

    assert view.toggle_ruler() is True
    scene.ruler.setPos(0.0, 0.0)
    scene.ruler.set_angle_deg(0.0)

    # Top edge is at y = -34.0; point at y = -40.0 should snap cleanly onto y = -34.0
    snapped = scene.ruler.snap_scene_point(QPointF(50.0, -40.0))
    assert snapped is not None
    assert abs(snapped.x() - 50.0) < 0.01
    assert abs(snapped.y() - (-34.0)) < 0.01

    view.set_tool("pen")
    assert view.current_tool == "pen"
    view.set_zoom(2.0)
    assert abs(view.current_zoom() - 2.0) < 0.05
