"""Tests for Material 3 widgets, English default, Smart Alignment snapping, Ctrl+Drag duplicate, and tab rename."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF

from archboard.canvas.scene import BoardScene
from archboard.config import AppSettings
from archboard.core.models import BoardItem
from archboard.core.package_io import create_board_package
from archboard.ui.main_window import MainWindow
from archboard.ui.material_widgets import MaterialDropdown, MaterialStepper


def test_default_language_is_english(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "appdata"))
    s = AppSettings.load()
    assert s.language == "en"


def test_smart_alignment_outer_edges_and_center_lines(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Align Test")
    scene = BoardScene(doc, board_dir)

    anchor = BoardItem(id="anchor", kind="shape", x=100.0, y=200.0, width=200.0, height=100.0)
    mover = BoardItem(id="mover", kind="shape", x=500.0, y=500.0, width=120.0, height=80.0)
    scene.push_add_command([anchor, mover], "Setup Align")

    # 1. Snap mover's outer left edge (104.0) to anchor's outer left edge (100.0)
    dx, dy, guides = scene.compute_alignment_snap({"mover"}, QRectF(104.0, 420.0, 120.0, 80.0), threshold=8.0)
    assert abs(dx - (-4.0)) < 1e-4
    assert dy == 0.0
    assert any(g[0] == "v" and g[4] == "edge" and abs(g[1] - 100.0) < 1e-4 for g in guides)

    # 2. Snap mover's centerX (203.0) to anchor's centerX (200.0) & centerY (254.0) to anchor's centerY (250.0)
    # Mover width=120 -> left=143 => centerX=203; height=80 -> top=214 => centerY=254
    dx2, dy2, guides2 = scene.compute_alignment_snap({"mover"}, QRectF(143.0, 214.0, 120.0, 80.0), threshold=8.0)
    assert abs(dx2 - (-3.0)) < 1e-4
    assert abs(dy2 - (-4.0)) < 1e-4
    assert any(g[0] == "v" and g[4] == "center" and abs(g[1] - 200.0) < 1e-4 for g in guides2)
    assert any(g[0] == "h" and g[4] == "center" and abs(g[1] - 250.0) < 1e-4 for g in guides2)


def test_ctrl_drag_duplicate_flow(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "CtrlDup Test")
    scene = BoardScene(doc, board_dir)

    orig = BoardItem(id="orig1", kind="sticky", x=100.0, y=100.0, width=200.0, height=150.0, data={"text": "Note"})
    scene.push_add_command([orig], "Add Orig")
    g_orig = scene.graphics_items["orig1"]

    # Simulate Ctrl+Drag duplicate programmatically via item helpers
    g_orig._ctrl_dup_armed = True
    g_orig._ctrl_dup_sources = [orig.clone()]
    g_orig._spawn_ctrl_duplicates()
    assert len(g_orig._ctrl_dup_active) == 1
    g_orig._apply_aligned_drag(g_orig._ctrl_dup_active, QPointF(260.0, 0.0), {g_orig._ctrl_dup_active[0][0].item_id}, alt_free=False)

    final_models = [g.model.clone() for g, _, _ in g_orig._ctrl_dup_active]
    for g, _, _ in g_orig._ctrl_dup_active:
        scene.removeItem(g)
    g_orig._ctrl_dup_active = []
    g_orig._ctrl_dup_armed = False
    scene.push_add_command(final_models, "Ctrl+Drag Duplicate")

    assert len(scene.document.active_items()) == 2
    assert abs(scene.document.get_item("orig1").x - 100.0) < 1e-4
    dup = [it for it in scene.document.active_items() if it.id != "orig1"][0]
    assert abs(dup.x - 360.0) < 1e-4
    # Undo removes the duplicate cleanly while keeping the original
    scene.undo_stack.undo()
    assert len(scene.document.active_items()) == 1


def test_material_widgets_and_tab_rename(qapp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "appdata"))
    dd = MaterialDropdown(pill_style=True)
    dd.addItem("Dot Grid", "dot_grid")
    dd.addItem("Plain White", "plain")
    assert dd.currentData() == "dot_grid"
    dd.setCurrentIndex(1)
    assert dd.currentData() == "plain"

    st = MaterialStepper(minimum=8, maximum=72, step=2, value=18)
    st.btn_inc.click()
    assert st.value() == 20
    st.btn_dec.click()
    assert st.value() == 18

    from archboard.ui.material_widgets import MaterialSwitch

    sw = MaterialSwitch(checked=True)
    assert sw.isChecked() is True
    sw.setChecked(False)
    assert sw.isChecked() is False

    settings = AppSettings.load()
    win = MainWindow(settings)
    board_dir, _doc = create_board_package(tmp_path / "boards", "Initial Name")
    win.open_local_board(board_dir)
    tab = win.tabs.widget(1)
    win.rename_board_tab(tab, "Villa Concept Rev2")
    assert win.tabs.tabText(1) == "Villa Concept Rev2"
    assert tab.scene.document.name == "Villa Concept Rev2"

    # Custom MaterialTabStrip chip has aligned circular close button and inline '+' next to tabs
    chip = win.tabs.tab_strip.tab_chip(1)
    assert chip is not None and chip._close_btn is not None
    assert win.tabs.tab_strip.btn_plus is not None
    chip._close_btn.click()
    assert win.tabs.count() == 1

    # Quick Light/Dark Mode toggle button beside Settings works cleanly
    assert win.settings.theme == "light"
    win.tabs.tab_strip.btn_theme.click()
    assert win.settings.theme == "dark"
    win.tabs.tab_strip.btn_theme.click()
    assert win.settings.theme == "light"

    # Re-open and delete local board directly from Home / MainWindow
    win.open_local_board(board_dir)
    assert win.tabs.count() == 2
    assert win.delete_board("local", str(board_dir), "Villa Concept Rev2", confirm=False) is True
    assert win.tabs.count() == 1
    assert not board_dir.exists()
    win.close()


def test_smart_alignment_during_resize(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Resize Align Test")
    scene = BoardScene(doc, board_dir)

    neighbor = BoardItem(id="nbr", kind="shape", x=100.0, y=100.0, width=250.0, height=180.0)
    target = BoardItem(id="tgt", kind="shape", x=100.0, y=340.0, width=200.0, height=120.0)
    scene.push_add_command([neighbor, target], "Setup Resize Align")

    # Drag right edge ("r") near neighbor's right edge (350.0): proposed right = 346.0 -> snap_dx = +4.0
    dx, dy, guides = scene.compute_resize_snap("tgt", QRectF(100.0, 340.0, 246.0, 120.0), {"r"}, threshold=8.0)
    assert abs(dx - 4.0) < 1e-4
    assert dy == 0.0
    assert len(guides) == 1 and guides[0][0] == "v" and abs(guides[0][1] - 350.0) < 1e-4

    # Drag corner ("br") near another object's right=350 & bottom=500
    other = BoardItem(id="oth", kind="shape", x=420.0, y=340.0, width=140.0, height=160.0)  # bottom=500
    scene.push_add_command([other], "Add Other")
    dx2, dy2, guides2 = scene.compute_resize_snap("tgt", QRectF(100.0, 340.0, 253.0, 156.0), {"r", "b"}, threshold=8.0)
    assert abs(dx2 - (-3.0)) < 1e-4
    assert abs(dy2 - 4.0) < 1e-4
    assert any(g[0] == "v" and abs(g[1] - 350.0) < 1e-4 for g in guides2)
    assert any(g[0] == "h" and abs(g[1] - 500.0) < 1e-4 for g in guides2)


def test_ctrl_f_find_highlight_and_auto_zoom(qapp, tmp_path: Path, monkeypatch):
    import pymupdf as fitz

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "appdata"))
    # Create a real architectural vector PDF with uppercase GR-01 labels
    pdf_path = tmp_path / "drainage_plan.pdf"
    pdoc = fitz.open()
    page = pdoc.new_page(width=842, height=595)
    page.insert_text((90, 120), "300MM WIDE DRAIN GR-01", fontsize=14)
    page.insert_text((560, 460), "PROPOSED OUTLET GR-01", fontsize=14)
    pdoc.save(str(pdf_path))
    pdoc.close()

    settings = AppSettings.load()
    win = MainWindow(settings)
    win.resize(1200, 760)
    board_dir, _doc = create_board_package(tmp_path / "boards", "Find Test")
    win.open_local_board(board_dir)
    tab = win.tabs.widget(1)

    tab.scene.insert_pdf_pages(pdf_path, [0], QPointF(0.0, 0.0))
    sticky = BoardItem(kind="sticky", x=920.0, y=40.0, width=220.0, height=140.0, data={"text": "Check gr-01 invert level"})
    tbox = BoardItem(kind="text", x=920.0, y=240.0, width=220.0, height=50.0, data={"text": "GR-01 Detail Note"})
    tab.scene.push_add_command([sticky, tbox], "Add Notes")

    # Case-insensitive search ("gr-01") finds both PDF vector matches + sticky + text box = 4 hits
    tab.open_find_bar()
    tab.find_bar.input_edit.setText("gr-01")
    tab._on_find_query("gr-01")
    assert len(tab._find_matches) == 4
    assert tab.find_bar.count_lbl.text() == "1 / 4"
    assert len(tab.scene._find_matches) == 4
    assert tab.scene._active_find_index == 0

    first_center = tab.view.mapToScene(tab.view.viewport().rect().center())
    tab.find_next()
    assert tab.find_bar.count_lbl.text() == "2 / 4"
    assert tab.scene._active_find_index == 1
    second_center = tab.view.mapToScene(tab.view.viewport().rect().center())
    # Auto-zoom moved viewport center cleanly to the second match
    assert (second_center - first_center).manhattanLength() > 20.0

    tab.find_prev()
    assert tab.find_bar.count_lbl.text() == "1 / 4"

    tab.find_bar.close_bar()
    assert len(tab.scene._find_matches) == 0
    win.close()

