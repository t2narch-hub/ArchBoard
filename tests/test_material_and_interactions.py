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


def test_shape_inline_text_autofit_smart_adaptive_and_search(qapp, tmp_path: Path):
    from archboard.canvas.items import compute_smart_adaptive_font_size
    from archboard.canvas.view import InfiniteCanvasView

    board_dir, doc = create_board_package(tmp_path, "Shape Text Test")
    scene = BoardScene(doc, board_dir)
    view = InfiniteCanvasView(scene)
    view.resize(900, 600)

    shape = BoardItem(
        id="s1",
        kind="shape",
        x=100.0,
        y=100.0,
        width=160.0,
        height=72.0,
        data={"shape_type": "rect", "stroke_color": "#1E293B", "fill_color": "#FFFFFF", "font_size": 14},
    )
    scene.push_add_command([shape], "Add Shape")
    g = scene.graphics_items["s1"]

    # Double-click inline edit -> live autofit expands height first, then width for long text
    view.start_inline_shape_edit(g)
    assert view._inline_editor is not None
    long_text = "Concept Architecture Phase 01\nDetailed Structural Review & MEP Coordination\nClient Sign-off"
    view._inline_editor.setPlainText(long_text)
    assert g.model.height > 72.0
    assert g.model.width >= 160.0
    view.commit_inline_shape_edit()
    assert view._inline_editor is None
    assert g.model.data["text"] == long_text

    # Ctrl+F finds text inside shape (case-insensitive)
    hits = scene.search_text("mep coordination")
    assert len(hits) == 1 and hits[0].item_id == "s1"

    # Smart-adaptive font scaling when user resizes shape smaller or larger
    from archboard.canvas.items import shape_text_inner_rect
    ref_w, ref_h = g.model.data["text_ref_w"], g.model.data["text_ref_h"]
    small_inner = shape_text_inner_rect(QRectF(0, 0, ref_w * 0.55, ref_h * 0.55), "rect")
    large_inner = shape_text_inner_rect(QRectF(0, 0, ref_w * 1.8, ref_h * 1.8), "rect")
    fs_small = compute_smart_adaptive_font_size(long_text, 14, small_inner, scale_hint=0.55)
    fs_large = compute_smart_adaptive_font_size(long_text, 14, large_inner, scale_hint=1.8)
    assert fs_small < 14
    assert fs_large > 14

    # Single Undo restores original empty shape & size
    scene.undo_stack.undo()
    assert g.model.data.get("text", "") == ""
    assert abs(g.model.height - 72.0) < 1e-3


def test_mindmap_quick_connect_four_ports_and_dynamic_anchors(qapp, tmp_path: Path):
    from archboard.canvas.items import CARDINAL_PORTS, cardinal_port_point_for_model
    from archboard.canvas.view import InfiniteCanvasView

    board_dir, doc = create_board_package(tmp_path, "Quick Connect Test")
    scene = BoardScene(doc, board_dir)
    view = InfiniteCanvasView(scene)

    a = BoardItem(id="n1", kind="shape", x=0.0, y=0.0, width=160.0, height=80.0, data={"shape_type": "rect"})
    b = BoardItem(id="n2", kind="shape", x=300.0, y=100.0, width=160.0, height=80.0, data={"shape_type": "rect"})
    scene.push_add_command([a, b], "Add Nodes")
    ga, gb = scene.graphics_items["n1"], scene.graphics_items["n2"]

    # 4 cardinal connect dots outside the bounding box
    dots = ga.connect_dot_rects()
    assert set(dots.keys()) == set(CARDINAL_PORTS)
    assert dots["right"].center().x() > ga.content_rect().right()
    assert dots["left"].center().x() < ga.content_rect().left()
    assert dots["top"].center().y() < ga.content_rect().top()
    assert dots["bottom"].center().y() > ga.content_rect().bottom()

    # Drag Quick Connect from n1:right to n2:left
    target_left = cardinal_port_point_for_model(gb.model, "left")
    view.begin_quick_connect(ga, "right")
    view._update_quick_connect(target_left)
    view._finish_quick_connect()

    connectors = [it for it in doc.active_items() if it.kind == "connector"]
    assert len(connectors) == 1
    c = connectors[0]
    assert c.data["start_item_id"] == "n1" and c.data["start_port"] == "right"
    assert c.data["end_item_id"] == "n2" and c.data["end_port"] == "left"
    assert c.data["curved"] is True

    # Moving n2 updates the connector's end_pt to follow n2's left cardinal port
    gb.model.x += 50.0
    gb.model.y += 40.0
    gb.sync_from_model()
    scene.update_connectors_for("n2")
    expected = cardinal_port_point_for_model(gb.model, "left")
    assert abs(c.data["end_pt"][0] - expected.x()) < 1e-3
    assert abs(c.data["end_pt"][1] - expected.y()) < 1e-3


def test_quick_align_even_spacing_and_undo(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Quick Align Test")
    scene = BoardScene(doc, board_dir)

    items = [
        BoardItem(id="a", kind="shape", x=50.0, y=10.0, width=140.0, height=60.0, data={"shape_type": "rect"}),
        BoardItem(id="b", kind="shape", x=120.0, y=45.0, width=180.0, height=60.0, data={"shape_type": "rect"}),
        BoardItem(id="c", kind="shape", x=85.0, y=70.0, width=120.0, height=60.0, data={"shape_type": "rect"}),
    ]
    scene.push_add_command(items, "Add Boxes")
    for iid in ("a", "b", "c"):
        scene.graphics_items[iid].setSelected(True)

    orig_positions = {iid: (scene.graphics_items[iid].model.x, scene.graphics_items[iid].model.y) for iid in ("a", "b", "c")}

    # Align Left + Even Spacing (items overlapped vertically, so gap expands to >= 24px)
    assert scene.quick_align_selected("left", min_gap=24.0) is True
    xs = [scene.graphics_items[iid].model.x for iid in ("a", "b", "c")]
    assert all(abs(x - 50.0) < 1e-3 for x in xs)
    ys = sorted(scene.graphics_items[iid].model.y for iid in ("a", "b", "c"))
    gap1 = ys[1] - (ys[0] + 60.0)
    gap2 = ys[2] - (ys[1] + 60.0)
    assert abs(gap1 - gap2) < 1e-3
    assert gap1 >= 24.0 - 1e-3

    # Single Ctrl+Z restores all 3 items to exact original positions
    scene.undo_stack.undo()
    for iid, (ox, oy) in orig_positions.items():
        assert abs(scene.graphics_items[iid].model.x - ox) < 1e-3
        assert abs(scene.graphics_items[iid].model.y - oy) < 1e-3

    # Align Horizontal Centerline + Even Horizontal Spacing
    assert scene.quick_align_selected("center_y", min_gap=24.0) is True
    cys = [scene.graphics_items[iid].model.y + 30.0 for iid in ("a", "b", "c")]
    assert abs(cys[0] - cys[1]) < 1e-3 and abs(cys[1] - cys[2]) < 1e-3


def test_quick_arrange_mindmap_lr_and_tb_and_undo(qapp, tmp_path: Path):
    board_dir, doc = create_board_package(tmp_path, "Mindmap Arrange Test")
    scene = BoardScene(doc, board_dir)

    root = BoardItem(id="r", kind="shape", x=100.0, y=260.0, width=160.0, height=64.0, data={"shape_type": "rect", "text": "Root"})
    c1 = BoardItem(id="c1", kind="shape", x=420.0, y=50.0, width=150.0, height=56.0, data={"shape_type": "rect", "text": "Branch 1"})
    c2 = BoardItem(id="c2", kind="shape", x=340.0, y=380.0, width=170.0, height=56.0, data={"shape_type": "rect", "text": "Branch 2"})
    g1 = BoardItem(id="g1", kind="shape", x=760.0, y=20.0, width=140.0, height=48.0, data={"shape_type": "rect", "text": "Leaf 1"})
    g2 = BoardItem(id="g2", kind="shape", x=650.0, y=140.0, width=140.0, height=48.0, data={"shape_type": "rect", "text": "Leaf 2"})
    edges = [
        BoardItem(id="e1", kind="connector", data={"start_item_id": "r", "end_item_id": "c1", "curved": True}),
        BoardItem(id="e2", kind="connector", data={"start_item_id": "r", "end_item_id": "c2", "curved": True}),
        BoardItem(id="e3", kind="connector", data={"start_item_id": "c1", "end_item_id": "g1", "curved": True}),
        BoardItem(id="e4", kind="connector", data={"start_item_id": "c1", "end_item_id": "g2", "curved": True}),
    ]
    scene.push_add_command([root, c1, c2, g1, g2, *edges], "Build Mindmap")
    for iid in ("r", "c1", "c2", "g1", "g2"):
        scene.graphics_items[iid].setSelected(True)

    assert scene.selected_has_mindmap_connections() is True
    assert scene.quick_arrange_mindmap("lr") is True

    mr = scene.graphics_items["r"].model
    mc1 = scene.graphics_items["c1"].model
    mc2 = scene.graphics_items["c2"].model
    mg1 = scene.graphics_items["g1"].model
    mg2 = scene.graphics_items["g2"].model

    # Level columns are left-aligned & strictly increasing left -> right
    assert abs(mc1.x - mc2.x) < 1e-3
    assert abs(mg1.x - mg2.x) < 1e-3
    assert mr.x < mc1.x < mg1.x
    # Connectors updated to right -> left cardinal ports
    e1_m = scene.graphics_items["e1"].model
    assert e1_m.data["start_port"] == "right" and e1_m.data["end_port"] == "left"

    # Undo restores messy positions cleanly in 1 step
    scene.undo_stack.undo()
    assert abs(scene.graphics_items["c1"].model.x - 420.0) < 1e-3
    assert abs(scene.graphics_items["c2"].model.x - 340.0) < 1e-3

    # Top -> Bottom layout aligns rows by top edge & connects bottom -> top
    assert scene.quick_arrange_mindmap("tb") is True
    assert abs(scene.graphics_items["c1"].model.y - scene.graphics_items["c2"].model.y) < 1e-3
    assert scene.graphics_items["r"].model.y < scene.graphics_items["c1"].model.y < scene.graphics_items["g1"].model.y
    assert scene.graphics_items["e1"].model.data["start_port"] == "bottom"
    assert scene.graphics_items["e1"].model.data["end_port"] == "top"


def test_material_color_dialog_light_dark_and_transparent(qapp):
    from archboard.ui.color_dialog import MaterialColorDialog

    dlg_light = MaterialColorDialog("#1A73E8", dark_mode=False, allow_transparent=True)
    assert dlg_light.sv_field.height() == dlg_light.hue_bar.height() == 206
    assert dlg_light.selected_value().lower() == "#1a73e8"

    # Editing HEX updates RGB cleanly
    dlg_light._on_hex_edited("#DC2626")
    assert dlg_light.selected_value().lower() == "#dc2626"
    assert dlg_light._rgb_edits[0].text() == "220"

    # Clicking No Fill returns "transparent"
    dlg_light._select_transparent()
    assert dlg_light.selected_value() == "transparent"

    dlg_dark = MaterialColorDialog("#16A34A", dark_mode=True, allow_transparent=False)
    assert dlg_dark.sv_field.height() == dlg_dark.hue_bar.height() == 206
    assert dlg_dark.selected_value().lower() == "#16a34a"


def test_hyperlink_detection_context_bar_and_vector_pdf_export(qapp, tmp_path: Path):
    import pymupdf as fitz
    from archboard.canvas.items import extract_urls, normalize_url
    from archboard.export.exporter import export_to_vector_pdf, resolve_export_regions
    from archboard.ui.toolbars import ContextSelectionBar

    assert normalize_url("www.google.com/maps") == "https://www.google.com/maps"
    assert extract_urls("Visit https://archboard.app and www.example.com/spec.") == [
        "https://archboard.app",
        "https://www.example.com/spec",
    ]

    board_dir, doc = create_board_package(tmp_path, "Links & Export Test")
    scene = BoardScene(doc, board_dir)
    bar = ContextSelectionBar(scene, dark_mode=False)

    s1 = BoardItem(
        id="s1",
        kind="shape",
        x=40.0,
        y=40.0,
        width=220.0,
        height=90.0,
        data={"shape_type": "rect", "fill_color": "#DBEAFE", "stroke_color": "#2563EB", "text": "Docs: https://github.com/t2narch-hub/ArchBoard"},
    )
    s2 = BoardItem(
        id="s2",
        kind="shape",
        x=380.0,
        y=120.0,
        width=180.0,
        height=80.0,
        data={"shape_type": "ellipse", "fill_color": "#FEF3C7", "stroke_color": "#D97706", "text": "Phase 02"},
    )
    conn = BoardItem(
        id="c1",
        kind="connector",
        data={
            "start_item_id": "s1",
            "start_port": "right",
            "end_item_id": "s2",
            "end_port": "left",
            "curved": True,
            "stroke_color": "#2563EB",
        },
    )
    scene.push_add_command([s1, s2, conn], "Add Linked Shapes")

    g1, g2 = scene.graphics_items["s1"], scene.graphics_items["s2"]
    assert g1.item_urls() == ["https://github.com/t2narch-hub/ArchBoard"]

    # Single shape with URL -> shows Open Link & font stepper, hides Quick Align & Mindmap
    g1.setSelected(True)
    bar.update_for_selection(scene.selected_board_items())
    assert bar.btn_open_link.isHidden() is False
    assert bar.font_stepper.isHidden() is False
    assert bar.btn_quick_align.isHidden() is True
    assert bar.btn_arrange_mindmap.isHidden() is True

    # Selecting both connected shapes -> shows Quick Align AND Arrange Mindmap
    g2.setSelected(True)
    bar.update_for_selection(scene.selected_board_items())
    assert bar.btn_quick_align.isHidden() is False
    assert bar.btn_arrange_mindmap.isHidden() is False

    # Vector PDF export includes shape text & curved Bezier connector cleanly
    pdf_out = tmp_path / "mindmap_export.pdf"
    regions = resolve_export_regions(scene, "all")
    export_to_vector_pdf(doc, scene.asset_store, pdf_out, regions)
    assert pdf_out.is_file() and pdf_out.stat().st_size > 500
    with fitz.open(str(pdf_out)) as exported:
        txt = exported[0].get_text()
        assert "Phase 02" in txt
        assert "github.com" in txt


def test_quick_connect_dot_wins_over_existing_connectors_at_high_zoom(qapp, tmp_path: Path):
    from archboard.canvas.view import InfiniteCanvasView

    board_dir, doc = create_board_package(tmp_path, "Connect Dot Priority")
    scene = BoardScene(doc, board_dir)
    view = InfiniteCanvasView(scene)
    view.resize(1000, 700)

    n1 = BoardItem(id="n1", kind="shape", x=100.0, y=200.0, width=180.0, height=76.0, z_index=1.0, data={"shape_type": "rect", "text": "CPR project"})
    n2 = BoardItem(id="n2", kind="shape", x=420.0, y=80.0, width=160.0, height=64.0, z_index=1.0, data={"shape_type": "rect", "text": "Branch A"})
    n3 = BoardItem(id="n3", kind="shape", x=420.0, y=240.0, width=160.0, height=64.0, z_index=1.0, data={"shape_type": "rect", "text": "Branch B"})
    # Intentionally give existing connectors HIGHER z_index so they overlap the right blue dot directly
    c1 = BoardItem(id="c1", kind="connector", z_index=50.0, data={"start_item_id": "n1", "start_port": "right", "end_item_id": "n2", "end_port": "left", "curved": True})
    c2 = BoardItem(id="c2", kind="connector", z_index=51.0, data={"start_item_id": "n1", "start_port": "right", "end_item_id": "n3", "end_port": "left", "curved": True})
    scene.push_add_command([n1, n2, n3, c1, c2], "Setup Overlapped Port")

    g1 = scene.graphics_items["n1"]
    g1.setSelected(True)
    view.set_zoom(4.65)  # 465% zoom just like user's screenshot

    right_dot_scene = g1.mapToScene(g1.connect_dot_rects()["right"].center())
    hit_item, hit_port = view._find_selected_connect_dot(right_dot_scene)
    assert hit_item is g1 and hit_port == "right"
    assert view._update_connect_dot_hover(right_dot_scene) is True
    assert g1._hovered_connect_port == "right"

    # New mindmap connectors are created below nodes so handles & blue dots remain visually on top
    view.begin_quick_connect(g1, "right")
    assert view._qc_model is not None and view._qc_model.z_index < g1.model.z_index
    view.cancel_active_interactions()


def test_mindmap_select_all_delete_undo_stress_with_sync(qapp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "appdata"))
    settings = AppSettings.load()
    win = MainWindow(settings)
    win.resize(1200, 760)
    board_dir, _ = create_board_package(tmp_path / "boards", "Stress Delete")
    win.open_local_board(board_dir)
    tab = win.tabs.widget(1)

    nodes = [
        BoardItem(
            id=f"node_{i}",
            kind="shape",
            x=(i % 4) * 240.0,
            y=(i // 4) * 140.0,
            width=160.0,
            height=68.0,
            data={"shape_type": "rect", "text": f"Node {i} https://example.com/{i}"},
        )
        for i in range(15)
    ]
    conns = [
        BoardItem(
            id=f"conn_{i}",
            kind="connector",
            data={"start_item_id": f"node_{i // 3}", "start_port": "right", "end_item_id": f"node_{i + 1}", "end_port": "left", "curved": True},
        )
        for i in range(14)
    ]
    tab.scene.push_add_command(nodes + conns, "Build Large Mindmap")

    # Select EVERYTHING (15 nodes + 14 connectors = 29 items), trigger local save + Delete + Undo + Redo rapidly
    for g in list(tab.scene.graphics_items.values()):
        g.setSelected(True)
    qapp.processEvents()
    assert len(tab.scene.selected_board_items()) == 29

    tab.sync.flush_local_save(force=True)
    tab.scene.delete_selected()
    qapp.processEvents()
    assert len(tab.scene.graphics_items) == 0
    assert tab.context_bar.isVisible() is False

    # Undo restores all 29 items cleanly; Redo deletes all 29 again without crashing
    tab.scene.undo_stack.undo()
    qapp.processEvents()
    assert len(tab.scene.graphics_items) == 29

    tab.scene.undo_stack.redo()
    qapp.processEvents()
    assert len(tab.scene.graphics_items) == 0
    win.close()


def test_new_board_dialog_local_and_drive_options(qapp):
    from archboard.ui.dialogs import NewBoardDialog

    # Offline (no Drive client) -> defaults to Local Board, Drive option still selectable
    dlg_offline = NewBoardDialog(drive_client=None, default_drive_root="ArchBoard", dark_mode=False)
    assert dlg_offline.is_drive_selected() is False
    assert dlg_offline.folder_bar.isHidden() is True
    dlg_offline.btn_drive.setChecked(True)
    assert dlg_offline.is_drive_selected() is True
    assert dlg_offline.folder_bar.isHidden() is False
    assert dlg_offline.btn_choose_folder.isHidden() is True

    # Connected (mock Drive client) -> defaults to Google Drive Board inside ArchBoard/ with Choose Folder button
    dlg_online = NewBoardDialog(drive_client=object(), default_drive_root="ArchBoard", dark_mode=True)
    assert dlg_online.is_drive_selected() is True
    assert dlg_online.folder_bar.isHidden() is False
    assert dlg_online.btn_choose_folder.isHidden() is False
    dlg_online.name_edit.setText("Site Masterplan")
    assert dlg_online.board_name() == "Site Masterplan"
    dlg_online.btn_local.setChecked(True)
    assert dlg_online.is_drive_selected() is False
    assert dlg_online.folder_bar.isHidden() is True


def test_inline_textbox_sticky_callout_editing_and_autofit(qapp, tmp_path: Path):
    from PySide6.QtCore import QPointF
    from archboard.canvas.items import CalloutGraphicsItem, StickyNoteItem, TextBoxItem
    from archboard.canvas.scene import BoardScene
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.core.models import BoardDocument
    from archboard.ui.toolbars import ContextSelectionBar

    doc = BoardDocument(name="Inline Text Test")
    scene = BoardScene(doc, tmp_path)
    view = InfiniteCanvasView(scene)
    view.resize(1000, 700)

    # 1. Creating a TextBox starts direct on-canvas inline editing immediately (no popup!)
    view._create_text_at(QPointF(120.0, 140.0))
    assert view._inline_editor is not None
    assert isinstance(view._inline_item, TextBoxItem)
    tb = view._inline_item
    origin_x, origin_y = tb.model.x, tb.model.y
    w_empty, h_empty = tb.model.width, tb.model.height

    # Typing a long single line expands width while keeping top-left anchored
    view._inline_editor.setPlainText("AFC934 - Architectural Revision Note to Update")
    qapp.processEvents()
    assert tb.model.width > w_empty + 150.0
    assert tb.model.x == origin_x
    assert tb.model.y == origin_y

    # Typing multiple lines expands height cleanly
    w_one_line = tb.model.width
    h_one_line = tb.model.height
    view._inline_editor.setPlainText("AFC934 - to update\nSecond line of architectural note\nThird line")
    qapp.processEvents()
    assert tb.model.height > h_one_line + 25.0

    # Shortening text shrinks bounding box tightly back to fit
    view._inline_editor.setPlainText("AFC934")
    qapp.processEvents()
    assert tb.model.width < w_one_line
    assert tb.model.height <= h_one_line + 2.0

    # Commit saves final text and closes editor
    view.commit_inline_text_edit()
    assert view._inline_editor is None
    assert tb._inline_editing is False
    assert tb.model.data["text"] == "AFC934"

    # Re-opening inline edit on existing TextBox works directly without popup
    view.start_inline_text_edit(tb)
    assert view._inline_editor is not None
    assert view._inline_editor.toPlainText() == "AFC934"
    view._inline_editor.setPlainText("AFC934 - to update")
    view.commit_inline_text_edit()
    assert tb.model.data["text"] == "AFC934 - to update"

    # Changing font size via ContextSelectionBar automatically expands TextBox frame to fit
    ctx = ContextSelectionBar(scene, dark_mode=False)
    w_before_fs, h_before_fs = tb.model.width, tb.model.height
    ctx.update_for_selection([tb])
    ctx._change_font_size(32)
    assert tb.model.width > w_before_fs
    assert tb.model.height > h_before_fs

    # 2. Brand-new TextBox left empty is discarded cleanly on commit (no empty ghost items)
    count_before = len(scene.graphics_items)
    view._create_text_at(QPointF(400.0, 200.0))
    assert view._inline_editor is not None
    assert len(scene.graphics_items) == count_before + 1
    view.commit_inline_text_edit()
    assert len(scene.graphics_items) == count_before

    # 3. StickyNoteItem & CalloutGraphicsItem also edit directly inline and auto-expand
    view._create_sticky_at(QPointF(200.0, 380.0))
    assert view._inline_editor is not None and isinstance(view._inline_item, StickyNoteItem)
    sticky = view._inline_item
    view._inline_editor.setPlainText("\n".join(f"Note line {i}" for i in range(12)))
    qapp.processEvents()
    assert sticky.model.height > 180.0
    view.commit_inline_text_edit()
    assert "Note line 11" in sticky.model.data["text"]

    callout_model = BoardItem(
        id="co1",
        kind="callout",
        x=500.0,
        y=300.0,
        width=200.0,
        height=80.0,
        data={
            "target_pt": [500.0, 300.0],
            "box_pt": [620.0, 240.0],
            "box_w": 160.0,
            "box_h": 48.0,
            "text": "Short",
            "font_size": 12,
        },
    )
    scene.push_add_command([callout_model], "Add Callout")
    co = scene.graphics_items["co1"]
    assert isinstance(co, CalloutGraphicsItem)
    view.start_inline_text_edit(co)
    assert view._inline_editor is not None
    view._inline_editor.setPlainText("Check structural clearance at detention tank canopy\nVerify FFL +5.738")
    qapp.processEvents()
    assert float(co.model.data["box_w"]) > 160.0
    assert float(co.model.data["box_h"]) > 48.0
    view.commit_inline_text_edit()
    assert "FFL +5.738" in co.model.data["text"]
    view.close()
    qapp.processEvents()


def test_shape_manual_font_size_stays_fixed_and_refits_frame_on_resize(qapp, tmp_path: Path):
    from archboard.canvas.items import ShapeGraphicsItem
    from archboard.canvas.scene import BoardScene
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.core.models import BoardDocument
    from archboard.ui.toolbars import ContextSelectionBar

    doc = BoardDocument(name="Manual Font Mindmap")
    scene = BoardScene(doc, tmp_path)
    view = InfiniteCanvasView(scene)
    view.resize(1100, 700)

    # 1. Create root mindmap node "CADFlow" and manually set text size to 18
    root_node = BoardItem(
        id="cad_root",
        kind="shape",
        x=80.0,
        y=220.0,
        width=130.0,
        height=56.0,
        data={"shape_type": "rect", "text": "CADFlow", "font_size": 14, "stroke_color": "#1E293B", "fill_color": "#FFFFFF"},
    )
    scene.push_add_command([root_node], "Add Root")
    g_root = scene.graphics_items["cad_root"]
    assert isinstance(g_root, ShapeGraphicsItem)

    ctx = ContextSelectionBar(scene, dark_mode=False)
    ctx.update_for_selection([g_root])
    ctx._change_font_size(18)
    assert g_root.model.data["font_size"] == 18
    assert g_root.model.data.get("font_size_manual") is True

    # 2. Duplicate root node to create child mindmap node -> inherits font_size=18 & font_size_manual=True
    scene.clearSelection()
    g_root.setSelected(True)
    dups = scene.duplicate_selected(offset=220.0)
    assert len(dups) == 1
    g_child = scene.graphics_items[dups[0].id]
    assert isinstance(g_child, ShapeGraphicsItem)
    assert g_child.model.data["font_size"] == 18
    assert g_child.model.data.get("font_size_manual") is True

    # 3. Enter longer text into duplicated node
    long_msg = "Smart scale by 2 point an input real dimension -> convert to 1:1 dwf file"
    view.start_inline_text_edit(g_child)
    view._inline_editor.setPlainText(long_msg)
    view.commit_inline_text_edit()
    assert g_child.model.data["text"] == long_msg
    assert g_child._adaptive_font()[0].pointSize() == 18

    # 4. Scale bounding box much wider & taller -> font MUST stay 18, and release refits frame snugly to text!
    g_child.model.width = 620.0
    g_child.model.height = 240.0
    g_child.sync_from_model()
    assert g_child._adaptive_font()[0].pointSize() == 18

    g_child._on_resize_finished("br")
    assert g_child._adaptive_font()[0].pointSize() == 18
    assert g_child.model.height < 160.0  # excess vertical blank space collapsed cleanly!
    wide_h = g_child.model.height

    # 5. Scale narrower (wrap into more lines) -> font STILL 18, height expands cleanly to fit wrapped lines!
    g_child.model.width = 280.0
    g_child.model.height = 40.0
    g_child.sync_from_model()
    g_child._on_resize_finished("r")
    assert g_child._adaptive_font()[0].pointSize() == 18
    assert g_child.model.width <= 290.0
    assert g_child.model.height > wide_h  # grew vertically to fit wrapped lines without clipping!

    view.close()
    qapp.processEvents()


def test_connector_stays_glued_during_multiselect_drag_and_ctrl_dup(qapp, tmp_path: Path):
    """Multi-selecting nodes + connectors must NOT double-translate connectors while dragging."""
    from archboard.canvas.items import ConnectorGraphicsItem

    board_dir, doc = create_board_package(tmp_path, "Connector Drag Test")
    scene = BoardScene(doc, board_dir)

    parent = BoardItem(id="n_parent", kind="shape", x=100.0, y=200.0, width=120.0, height=60.0, data={"shape_type": "rect", "text": "CADFlow"})
    child = BoardItem(id="n_child", kind="shape", x=340.0, y=180.0, width=220.0, height=60.0, data={"shape_type": "rect", "text": "Child"})
    conn = BoardItem(
        id="c_link",
        kind="connector",
        x=0.0,
        y=0.0,
        width=10.0,
        height=10.0,
        data={
            "start_item_id": "n_parent",
            "end_item_id": "n_child",
            "start_port": "right",
            "end_port": "left",
            "start_pt": [220.0, 230.0],
            "end_pt": [340.0, 210.0],
            "curved": True,
        },
    )
    free_conn = BoardItem(
        id="c_free",
        kind="connector",
        x=0.0,
        y=0.0,
        width=10.0,
        height=10.0,
        data={
            "start_item_id": "",
            "end_item_id": "",
            "start_pt": [10.0, 20.0],
            "end_pt": [90.0, 60.0],
        },
    )
    scene.push_add_command([parent, child, conn, free_conn], "Setup Mindmap")

    g_parent = scene.graphics_items["n_parent"]
    g_child = scene.graphics_items["n_child"]
    g_conn = scene.graphics_items["c_link"]
    g_free = scene.graphics_items["c_free"]
    assert isinstance(g_conn, ConnectorGraphicsItem)

    # Select parent + child + anchored connector together (marquee-select-all scenario)
    g_parent.setSelected(True)
    g_child.setSelected(True)
    g_conn.setSelected(True)
    g_parent._capture_drag_group()
    moving_ids = {g.item_id for g, _, _ in g_parent._drag_group}
    g_parent._apply_aligned_drag(g_parent._drag_group, QPointF(140.0, 90.0), moving_ids, alt_free=True)

    # Connector must remain pinned at scene origin (0, 0) and endpoints must stay pixel-locked to moved ports!
    assert g_conn.pos() == QPointF(0.0, 0.0)
    assert abs(g_parent.model.x - 240.0) < 1e-4 and abs(g_parent.model.y - 290.0) < 1e-4
    assert abs(g_child.model.x - 480.0) < 1e-4 and abs(g_child.model.y - 270.0) < 1e-4
    assert abs(g_conn.model.data["start_pt"][0] - (240.0 + 120.0)) < 1e-4
    assert abs(g_conn.model.data["start_pt"][1] - (290.0 + 30.0)) < 1e-4
    assert abs(g_conn.model.data["end_pt"][0] - 480.0) < 1e-4
    assert abs(g_conn.model.data["end_pt"][1] - (270.0 + 30.0)) < 1e-4

    # Standalone unanchored connector also translates cleanly while keeping pos=(0,0)
    scene.clearSelection()
    g_free.setSelected(True)
    g_free._capture_drag_group()
    g_free._apply_aligned_drag(g_free._drag_group, QPointF(50.0, -10.0), {g_free.item_id}, alt_free=True)
    assert g_free.pos() == QPointF(0.0, 0.0)
    assert abs(g_free.model.data["start_pt"][0] - 60.0) < 1e-4
    assert abs(g_free.model.data["start_pt"][1] - 10.0) < 1e-4
    assert abs(g_free.model.data["end_pt"][0] - 140.0) < 1e-4
    assert abs(g_free.model.data["end_pt"][1] - 50.0) < 1e-4

    # Ctrl+Drag duplicate of connected mindmap remaps start_item_id/end_item_id to cloned nodes
    g_parent._ctrl_dup_sources = [g_parent.model.clone(), g_child.model.clone(), g_conn.model.clone()]
    g_parent._spawn_ctrl_duplicates()
    cloned_items = [g.model for g, _, _ in g_parent._ctrl_dup_active]
    cloned_shapes = [m for m in cloned_items if m.kind == "shape"]
    cloned_conns = [m for m in cloned_items if m.kind == "connector"]
    assert len(cloned_shapes) == 2 and len(cloned_conns) == 1
    assert cloned_conns[0].data["start_item_id"] in {m.id for m in cloned_shapes}
    assert cloned_conns[0].data["end_item_id"] in {m.id for m in cloned_shapes}
    assert cloned_conns[0].data["start_item_id"] != "n_parent"
    for g, _, _ in g_parent._ctrl_dup_active:
        scene.removeItem(g)


def test_shift_geometry_resize_and_match_width(qapp, tmp_path: Path):
    """Holding Shift while resizing a Shape resizes geometry only (keeps font size fixed), and Match Width aligns boxes."""
    from PySide6.QtCore import Qt

    from archboard.canvas.items import ShapeGraphicsItem

    board_dir, doc = create_board_package(tmp_path, "Shift Geometry Resize Test")
    scene = BoardScene(doc, board_dir)

    s1 = BoardItem(
        id="s1",
        kind="shape",
        x=100.0,
        y=100.0,
        width=200.0,
        height=70.0,
        data={"shape_type": "rect", "text": "Short label", "font_size": 14, "text_ref_w": 200.0, "text_ref_h": 70.0},
    )
    s2 = BoardItem(
        id="s2",
        kind="shape",
        x=100.0,
        y=220.0,
        width=420.0,
        height=70.0,
        data={"shape_type": "rect", "text": "Much longer description line", "font_size": 14, "text_ref_w": 420.0, "text_ref_h": 70.0},
    )
    scene.push_add_command([s1, s2], "Add Shapes")

    g1 = scene.graphics_items["s1"]
    g2 = scene.graphics_items["s2"]
    assert isinstance(g1, ShapeGraphicsItem)

    class _FakeMoveEvent:
        def __init__(self, scene_pt: QPointF, mods: Qt.KeyboardModifier):
            self._pt = scene_pt
            self._mods = mods

        def scenePos(self) -> QPointF:
            return self._pt

        def modifiers(self) -> Qt.KeyboardModifier:
            return self._mods

    # 1. Normal adaptive scale grows font size proportionally when scaling shape up
    g1._active_handle = "br"
    g1._drag_start_scene = QPointF(300.0, 170.0)
    g1._before_snapshot = g1.model.clone()
    g1._resize_start_eff_fs = g1._adaptive_font()[0].pointSize()
    g1._handle_transform_drag(_FakeMoveEvent(QPointF(420.0, 230.0), Qt.KeyboardModifier.NoModifier))
    adaptive_fs = g1._adaptive_font()[0].pointSize()
    assert adaptive_fs > 14

    # 2. Shift+Drag resize after adaptive scaling keeps current effective font size FIXED while widening geometry!
    g1._active_handle = "mr"
    g1._drag_start_scene = QPointF(g1.model.x + g1.model.width, g1.model.y + g1.model.height * 0.5)
    g1._before_snapshot = g1.model.clone()
    g1._resize_start_eff_fs = adaptive_fs
    g1._handle_transform_drag(
        _FakeMoveEvent(QPointF(g1.model.x + g1.model.width + 160.0, g1.model.y + g1.model.height * 0.5), Qt.KeyboardModifier.ShiftModifier)
    )
    assert g1.model.width > 450.0
    assert g1._adaptive_font()[0].pointSize() == adaptive_fs
    assert abs(float(g1.model.data["text_ref_w"]) - g1.model.width) < 1e-4
    assert g1._resize_geometry_only is True
    g1._active_handle = None
    g1._before_snapshot = None
    g1._resize_start_eff_fs = None
    g1._resize_geometry_only = False

    # 3. Match Width on multi-select sets both shapes to max width without inflating font size, and supports Undo
    g1.model.width = 220.0
    g1.model.height = 70.0
    g1.model.data["font_size"] = 14
    g1.model.data["text_ref_w"] = 220.0
    g1.model.data["text_ref_h"] = 70.0
    g1.sync_from_model()

    g1.setSelected(True)
    g2.setSelected(True)
    assert scene.match_width_selected() is True
    assert abs(g1.model.width - 420.0) < 1e-4
    assert abs(g2.model.width - 420.0) < 1e-4
    assert g1._adaptive_font()[0].pointSize() == 14

    scene.undo_stack.undo()
    assert abs(g1.model.width - 220.0) < 1e-4


def test_text_alignment_left_center_right_toolbar_inline_and_pdf(qapp, tmp_path: Path):
    """Text alignment supports Left/Center/Right across Shapes (default Center), TextBox, Sticky, Callout, inline editor & PDF."""
    from PySide6.QtCore import Qt

    from archboard.canvas.items import resolve_text_align
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.export.exporter import export_to_vector_pdf, resolve_export_regions
    from archboard.ui.toolbars import ContextSelectionBar

    board_dir, doc = create_board_package(tmp_path, "Text Align Test")
    scene = BoardScene(doc, board_dir)
    view = InfiniteCanvasView(scene)
    view.resize(900, 600)

    shape = BoardItem(
        id="sh1",
        kind="shape",
        x=100.0,
        y=100.0,
        width=300.0,
        height=90.0,
        data={"shape_type": "rect", "text": "Line 1\nLonger line 2", "font_size": 14, "text_ref_w": 300.0, "text_ref_h": 90.0},
    )
    tbox = BoardItem(id="tb1", kind="text", x=100.0, y=240.0, width=240.0, height=60.0, data={"text": "Header\nSub", "font_size": 16})
    scene.push_add_command([shape, tbox], "Add Text Items")

    g_shape = scene.graphics_items["sh1"]
    g_tbox = scene.graphics_items["tb1"]

    # Defaults: Shape = center, TextBox = left
    assert resolve_text_align(g_shape.model)[0] == "center"
    assert resolve_text_align(g_tbox.model)[0] == "left"

    ctx = ContextSelectionBar(scene, dark_mode=False)
    ctx.update_for_selection([g_shape])
    assert ctx.btn_text_left.isVisibleTo(ctx)
    assert ctx.btn_text_center.isChecked() is True
    assert ctx.btn_text_left.isChecked() is False

    # Switch shape text alignment to Left -> Undo restores Center -> switch to Right
    ctx.btn_text_left.click()
    assert resolve_text_align(g_shape.model)[0] == "left"
    scene.undo_stack.undo()
    assert resolve_text_align(g_shape.model)[0] == "center"
    ctx.btn_text_right.click()
    assert resolve_text_align(g_shape.model)[0] == "right"

    # Inline editor honors text alignment
    view.start_inline_text_edit(g_shape)
    assert view._inline_editor is not None
    assert bool(view._inline_editor.alignment() & Qt.AlignmentFlag.AlignRight)
    view.commit_inline_text_edit()

    # Vector PDF export succeeds with aligned text items
    out_pdf = tmp_path / "aligned_export.pdf"
    regions = resolve_export_regions(scene, "all")
    export_to_vector_pdf(doc, scene.asset_store, out_pdf, regions=regions)
    assert out_pdf.is_file() and out_pdf.stat().st_size > 100
    view.close()
    qapp.processEvents()


def test_textbox_resize_wraps_text_and_auto_fits_height(qapp, tmp_path: Path):
    """Scaling a TextBox outer frame wraps text live to box width and auto-adjusts height so text never clips."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtWidgets import QGraphicsSceneMouseEvent, QTextEdit

    from archboard.canvas.items import (
        TextBoxItem,
        compute_textbox_autofit_size,
        compute_textbox_wrapped_size,
    )
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.ui.toolbars import ContextSelectionBar

    board_dir, doc = create_board_package(tmp_path, "TextBox Wrap Resize Test")
    scene = BoardScene(doc, board_dir)
    view = InfiniteCanvasView(scene)
    view.resize(1100, 700)

    sample = "- Ứng dụng cập nhật tự động thông qua lệnh push từ server, không cần phải tải lại"
    tbox = BoardItem(
        id="tb_wrap",
        kind="text",
        x=100.0,
        y=200.0,
        width=200.0,
        height=40.0,
        data={"text": sample, "color": "#0F172A", "font_size": 18, "bold": False, "italic": False},
    )
    scene.push_add_command([tbox], "Add Text")
    g_tb = scene.graphics_items["tb_wrap"]
    assert isinstance(g_tb, TextBoxItem)

    # Start from full single-line auto-fit size (like freshly typed text)
    g_tb.autofit_to_text()
    init_w = float(g_tb.model.width)
    init_h = float(g_tb.model.height)
    assert init_w > 500.0
    assert init_h < 60.0

    def _drag_handle(item: TextBoxItem, handle: str, delta_x: float, delta_y: float = 0.0) -> None:
        item.setSelected(True)
        h_local = item._handle_rects()[handle].center()
        start_scene = item.mapToScene(h_local)
        end_scene = QPointF(start_scene.x() + delta_x, start_scene.y() + delta_y)

        ev_press = QGraphicsSceneMouseEvent(QGraphicsSceneMouseEvent.Type.GraphicsSceneMousePress)
        ev_press.setButton(Qt.MouseButton.LeftButton)
        ev_press.setButtons(Qt.MouseButton.LeftButton)
        ev_press.setPos(h_local)
        ev_press.setScenePos(start_scene)
        ev_press.setModifiers(Qt.KeyboardModifier.NoModifier)
        item.mousePressEvent(ev_press)

        ev_move = QGraphicsSceneMouseEvent(QGraphicsSceneMouseEvent.Type.GraphicsSceneMouseMove)
        ev_move.setButton(Qt.MouseButton.LeftButton)
        ev_move.setButtons(Qt.MouseButton.LeftButton)
        ev_move.setPos(item.mapFromScene(end_scene))
        ev_move.setScenePos(end_scene)
        ev_move.setModifiers(Qt.KeyboardModifier.NoModifier)
        item.mouseMoveEvent(ev_move)

        # Verify height already expanded LIVE during drag (before release)
        _, live_req_h = compute_textbox_wrapped_size(sample, item._text_font(), float(item.model.width))
        assert float(item.model.height) >= live_req_h - 0.5

        ev_rel = QGraphicsSceneMouseEvent(QGraphicsSceneMouseEvent.Type.GraphicsSceneMouseRelease)
        ev_rel.setButton(Qt.MouseButton.LeftButton)
        ev_rel.setButtons(Qt.MouseButton.NoButton)
        ev_rel.setPos(item.mapFromScene(end_scene))
        ev_rel.setScenePos(end_scene)
        ev_rel.setModifiers(Qt.KeyboardModifier.NoModifier)
        item.mouseReleaseEvent(ev_rel)

    # 1. Narrow via middle-right handle 'mr' -> text wraps onto multiple lines and height grows significantly
    narrow_delta = -(init_w - 280.0)
    _drag_handle(g_tb, "mr", narrow_delta, 0.0)
    assert abs(float(g_tb.model.width) - 280.0) < 4.0
    assert float(g_tb.model.height) > init_h * 2.0  # multi-line wrapped height
    assert abs(float(g_tb.model.y) - 200.0) < 1.0  # top anchored
    assert g_tb.model.data.get("fixed_width") is True
    wrapped_h_280 = float(g_tb.model.height)

    # 2. Undo restores exact single-line width/height & clears fixed_width
    scene.undo_stack.undo()
    assert abs(float(g_tb.model.width) - init_w) < 1.0
    assert abs(float(g_tb.model.height) - init_h) < 1.0
    assert not g_tb.model.data.get("fixed_width")

    # 3. Narrow via corner handle 'br' with dy=0 -> height STILL expands automatically so text is never hidden
    _drag_handle(g_tb, "br", narrow_delta, 0.0)
    assert abs(float(g_tb.model.width) - 280.0) < 4.0
    assert float(g_tb.model.height) >= wrapped_h_280 - 1.0

    # 4. Inline re-edit preserves scaled width (WidgetWidth wrap) instead of snapping back to single-line
    view.start_inline_text_edit(g_tb)
    assert view._inline_editor is not None
    assert view._inline_editor.lineWrapMode() == QTextEdit.LineWrapMode.WidgetWidth
    view._inline_editor.setPlainText(sample + " và đồng bộ nhanh chóng.")
    assert abs(float(g_tb.model.width) - 280.0) < 4.0
    assert float(g_tb.model.height) >= wrapped_h_280
    view.commit_inline_text_edit()
    assert abs(float(g_tb.model.width) - 280.0) < 4.0

    # 5. Changing font size on a resized TextBox keeps width and reflows height
    ctx = ContextSelectionBar(scene, dark_mode=False)
    ctx.update_for_selection([g_tb])
    h_before_fs = float(g_tb.model.height)
    ctx._change_font_size(26)
    assert abs(float(g_tb.model.width) - 280.0) < 4.0
    assert float(g_tb.model.height) > h_before_fs

    # 6. Widening back via middle-right handle 'mr' shrinks height cleanly back down
    ctx._change_font_size(18)
    g_tb.model.data["text"] = sample
    g_tb.autofit_to_text()
    _drag_handle(g_tb, "mr", init_w - float(g_tb.model.width), 0.0)
    _, expected_single_h = compute_textbox_autofit_size(sample, g_tb._text_font())
    assert abs(float(g_tb.model.height) - expected_single_h) <= 4.0

    # 6b. Narrowing via middle-left handle 'ml' anchors right edge and grows height live
    right_before_ml = float(g_tb.model.x) + float(g_tb.model.width)
    _drag_handle(g_tb, "ml", init_w - 280.0, 0.0)
    assert abs((float(g_tb.model.x) + float(g_tb.model.width)) - right_before_ml) < 2.0
    assert float(g_tb.model.height) >= wrapped_h_280 - 1.0

    # 7. Match Width on a narrow TextBox widens/wraps and updates height cleanly
    wide_rect = BoardItem(id="r_wide", kind="shape", x=100.0, y=420.0, width=320.0, height=80.0, data={"shape_type": "rect"})
    scene.push_add_command([wide_rect], "Add Wide Rect")
    g_tb.model.width = 160.0
    g_tb.model.height = 180.0
    g_tb.sync_from_model()
    scene.clearSelection()
    g_tb.setSelected(True)
    scene.graphics_items["r_wide"].setSelected(True)
    assert scene.match_width_selected() is True
    _, expected_h_320 = compute_textbox_wrapped_size(sample, g_tb._text_font(), 320.0)
    assert abs(float(g_tb.model.width) - 320.0) < 1.0
    assert abs(float(g_tb.model.height) - expected_h_320) < 1.0

    view.close()
    qapp.processEvents()


def test_context_bar_text_color_for_sticky_shape_and_callout(qapp, tmp_path: Path):
    """Verify ContextSelectionBar shows btn_text_color for Sticky/TextBox, Geometry Shapes, and Callouts,
    updates text_color with Undo/Redo, and hides redundant btn_text_color on plain Text items."""
    from archboard.ui.toolbars import ContextSelectionBar

    board_dir, doc = create_board_package(tmp_path, "Text Color Test")
    scene = BoardScene(doc, board_dir)
    ctx = ContextSelectionBar(scene, dark_mode=False)

    sticky = BoardItem(
        id="st1",
        kind="sticky",
        x=40,
        y=40,
        width=200,
        height=140,
        data={"text": "Note box", "bg_color": "#FEF08A", "border_color": "#EAB308", "text_color": "#1E293B"},
    )
    rect = BoardItem(
        id="sh1",
        kind="shape",
        x=300,
        y=40,
        width=180,
        height=100,
        data={"shape_type": "rect", "text": "Room A", "stroke_color": "#1E293B", "fill_color": "#FFFFFF"},
    )
    callout = BoardItem(
        id="ca1",
        kind="callout",
        x=520,
        y=40,
        width=180,
        height=80,
        data={"text": "Detail 01", "stroke_color": "#1A73E8", "fill_color": "#EFF6FF", "text_color": "#0F172A"},
    )
    txt = BoardItem(
        id="tx1",
        kind="text",
        x=40,
        y=240,
        width=160,
        height=40,
        data={"text": "Plain text", "color": "#1E293B"},
    )
    scene.push_add_command([sticky, rect, callout, txt], "Add Text Items")

    g_st = scene.graphics_items["st1"]
    g_sh = scene.graphics_items["sh1"]
    g_ca = scene.graphics_items["ca1"]
    g_tx = scene.graphics_items["tx1"]

    # Plain Text item uses btn_color -> btn_text_color stays hidden
    ctx.update_for_selection([g_tx])
    assert ctx.btn_color.isVisibleTo(ctx) is True
    assert ctx.btn_text_color.isVisibleTo(ctx) is False

    # Sticky / TextBox shows btn_text_color and updates text_color cleanly with Undo/Redo
    ctx.update_for_selection([g_st])
    assert ctx.btn_text_color.isVisibleTo(ctx) is True
    ctx.apply_text_color("#DC2626")
    assert g_st.model.data["text_color"] == "#DC2626"
    scene.undo_stack.undo()
    assert g_st.model.data["text_color"] == "#1E293B"
    scene.undo_stack.redo()
    assert g_st.model.data["text_color"] == "#DC2626"

    # Geometry Shape (rect) shows btn_text_color and updates _effective_text_colors()
    ctx.update_for_selection([g_sh])
    assert ctx.btn_text_color.isVisibleTo(ctx) is True
    ctx.apply_text_color("#16A34A")
    assert g_sh.model.data["text_color"] == "#16A34A"
    assert g_sh._effective_text_colors()[0].name().lower() == "#16a34a"

    # Multi-selection (Callout + Text) updates both callout.text_color and text.color
    ctx.update_for_selection([g_ca, g_tx])
    assert ctx.btn_text_color.isVisibleTo(ctx) is True
    ctx.apply_text_color("#2563EB")
    assert g_ca.model.data["text_color"] == "#2563EB"
    assert g_tx.model.data["color"] == "#2563EB"


def test_context_bar_bold_underline_typewriter_styles(qapp, tmp_path) -> None:
    from PySide6.QtGui import QColor, QFont
    from archboard.canvas.items import build_link_text_document, font_for_item
    from archboard.canvas.scene import BoardScene
    from archboard.core.models import BoardDocument, BoardItem
    from archboard.ui.toolbars import ContextSelectionBar

    doc = BoardDocument(name="Text Style Test")
    scene = BoardScene(doc, tmp_path)
    ctx = ContextSelectionBar(scene, dark_mode=False)

    txt = BoardItem(
        id="tx_s",
        kind="text",
        x=40,
        y=40,
        width=180,
        height=40,
        data={"text": "ArchBoard Note", "color": "#0F172A", "font_size": 18},
    )
    rect = BoardItem(
        id="sh_s",
        kind="shape",
        x=260,
        y=40,
        width=180,
        height=80,
        data={"shape_type": "rect", "text": "Node Alpha", "font_size": 14},
    )
    sticky = BoardItem(
        id="st_s",
        kind="sticky",
        x=480,
        y=40,
        width=200,
        height=180,
        data={"text": "Sticky Memo", "font_size": 14},
    )
    scene.push_add_command([txt, rect, sticky], "Add Styled Items")

    g_tx = scene.graphics_items["tx_s"]
    g_sh = scene.graphics_items["sh_s"]
    g_st = scene.graphics_items["st_s"]

    ctx.update_for_selection([g_tx, g_sh, g_st])
    assert ctx.btn_text_bold.isVisibleTo(ctx) is True
    assert ctx.btn_text_underline.isVisibleTo(ctx) is True
    assert ctx.btn_text_typewriter.isVisibleTo(ctx) is True
    assert ctx.btn_text_bold.isChecked() is False
    assert ctx.btn_text_underline.isChecked() is False
    assert ctx.btn_text_typewriter.isChecked() is False

    # Toggle Bold -> applies to all 3 items + checked state + font_for_item weight Bold
    ctx.toggle_text_style("bold")
    assert all(g.model.data.get("bold") is True for g in (g_tx, g_sh, g_st))
    assert ctx.btn_text_bold.isChecked() is True
    assert font_for_item(g_sh.model).bold() is True

    # Toggle Underline -> applies + rich-text HTML includes text-decoration:underline
    ctx.toggle_text_style("underline")
    assert all(g.model.data.get("underline") is True for g in (g_tx, g_sh, g_st))
    f_tx = font_for_item(g_tx.model)
    assert f_tx.underline() is True
    rich_doc = build_link_text_document("Visit https://example.com", f_tx, QColor("#0F172A"), QColor("#1A73E8"), 300.0)
    assert "underline" in rich_doc.toHtml()

    # Toggle Typewriter -> switches QFont to American Typewriter / bundled Aleo
    from archboard.canvas.items import resolve_typewriter_font_family
    ctx.toggle_text_style("typewriter")
    assert all(g.model.data.get("typewriter") is True for g in (g_tx, g_sh, g_st))
    f_tw = font_for_item(g_st.model)
    assert f_tw.family() == resolve_typewriter_font_family()
    assert f_tw.family() in ("American Typewriter", "Aleo", "Courier New")

    # Undo reverts Typewriter cleanly
    scene.undo_stack.undo()
    assert all(g.model.data.get("typewriter") is not True for g in (g_tx, g_sh, g_st))
    assert font_for_item(g_st.model).family() == "Segoe UI"


def test_partial_inline_text_selection_bold_underline_typewriter(qapp, tmp_path) -> None:
    from PySide6.QtGui import QColor, QTextCursor
    from archboard.canvas.items import build_link_text_document, font_for_item, resolve_typewriter_font_family
    from archboard.canvas.scene import BoardScene
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.core.models import BoardDocument, BoardItem
    from archboard.ui.toolbars import ContextSelectionBar

    doc = BoardDocument(name="Partial Style Test")
    scene = BoardScene(doc, tmp_path)
    view = InfiniteCanvasView(scene)
    ctx = ContextSelectionBar(scene, dark_mode=False)
    view.inline_style_changed.connect(ctx.sync_inline_style_buttons)

    txt = BoardItem(
        id="tx_partial",
        kind="text",
        x=60,
        y=60,
        width=280,
        height=44,
        data={"text": "Hello ArchBoard World", "color": "#0F172A", "font_size": 18},
    )
    scene.push_add_command([txt], "Add Text")
    g_tx = scene.graphics_items["tx_partial"]
    g_tx.setSelected(True)
    ctx.update_for_selection([g_tx])

    # Enter live inline editing and select ONLY "Hello" [0..5]
    view.start_inline_text_edit(g_tx)
    assert view._inline_editor is not None
    cursor = view._inline_editor.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
    view._inline_editor.setTextCursor(cursor)

    # Clicking Bold + Underline styles ONLY [0..5], keeping whole-item base False
    ctx.toggle_text_style("bold")
    ctx.toggle_text_style("underline")
    assert g_tx.model.data.get("bold") is not True
    assert g_tx.model.data.get("underline") is not True
    assert ctx.btn_text_bold.isChecked() is True
    assert ctx.btn_text_underline.isChecked() is True

    # Select ONLY "ArchBoard" [6..15] and apply Typewriter style
    cursor = view._inline_editor.textCursor()
    cursor.setPosition(6)
    cursor.setPosition(15, QTextCursor.MoveMode.KeepAnchor)
    view._inline_editor.setTextCursor(cursor)
    assert ctx.btn_text_bold.isChecked() is False
    ctx.toggle_text_style("typewriter")
    assert ctx.btn_text_typewriter.isChecked() is True

    # Commit inline edit and verify persisted text_runs schema & rich HTML rendering
    view.commit_inline_text_edit()
    runs = g_tx.model.data.get("text_runs")
    assert runs == [
        {"start": 0, "end": 5, "bold": True, "underline": True},
        {"start": 6, "end": 15, "typewriter": True},
    ]

    rich_doc = build_link_text_document(
        g_tx.model.data["text"],
        font_for_item(g_tx.model),
        QColor("#0F172A"),
        QColor("#1A73E8"),
        320.0,
        text_runs=runs,
        base_bold=False,
        base_underline=False,
        base_typewriter=False,
    )
    html = rich_doc.toHtml()
    assert "font-weight:700" in html
    assert "text-decoration: underline" in html or "text-decoration:underline" in html
    assert resolve_typewriter_font_family() in html

    # Undo reverts partial runs cleanly
    scene.undo_stack.undo()
    assert not g_tx.model.data.get("text_runs")

    # Cleanly tear down Qt widgets & flush deferred deletes before next test
    view.inline_style_changed.disconnect(ctx.sync_inline_style_buttons)
    ctx.close()
    view.close()
    ctx.deleteLater()
    view.deleteLater()
    qapp.processEvents()


def test_inline_text_edit_focused_zoom_and_wheel_interception(qapp, tmp_path) -> None:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from archboard.canvas.scene import BoardScene
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.core.models import BoardDocument, BoardItem

    doc = BoardDocument(name="Inline Zoom Focus Test")
    scene = BoardScene(doc, tmp_path)
    view = InfiniteCanvasView(scene)
    view.resize(1000, 700)
    view.show()
    qapp.processEvents()
    view.centerOn(0.0, 0.0)

    # Place a Sticky Note off-center at (120, 40) -> center (230, 130), comfortably inside viewport safe zone
    sticky = BoardItem(
        id="st_zoom",
        kind="sticky",
        x=120,
        y=40,
        width=220,
        height=180,
        data={"text": "Line 1\nLine 2\nLine 3", "font_size": 14},
    )
    scene.push_add_command([sticky], "Add Sticky")
    g_st = scene.graphics_items["st_zoom"]

    view.start_inline_text_edit(g_st)
    assert view._inline_editor is not None
    assert view._inline_proxy is not None
    assert g_st._inline_editing is True
    # Scene-space QGraphicsProxyWidget keeps exact 1:1 scene font size (zoomed natively by QGraphicsView!)
    assert abs(view._inline_editor.font().pointSizeF() - 14.0) < 0.1

    item_center = view._inline_edit_scene_center()
    assert item_center is not None
    before_vp = view.mapFromScene(item_center)

    # Simulate mouse wheel scroll inside the QTextEdit viewport -> must zoom focused on the sticky note!
    wheel_ev = QWheelEvent(
        QPointF(20.0, 20.0),
        QPointF(20.0, 20.0),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    handled = view.eventFilter(view._inline_editor.viewport(), wheel_ev)
    assert handled is True
    assert view.current_zoom() > 1.10

    # After zooming in, the edited sticky note center remains anchored at its exact screen spot (not drifted off-screen!)
    after_vp = view.mapFromScene(item_center)
    assert abs(after_vp.x() - before_vp.x()) <= 3.0
    assert abs(after_vp.y() - before_vp.y()) <= 3.0
    # Scene-space font remains exact 14.0pt while QGraphicsView scales the proxy with the exact same transform
    assert abs(view._inline_editor.font().pointSizeF() - 14.0) < 0.1

    view.commit_inline_text_edit()
    assert g_st._inline_editing is False
    assert view._inline_proxy is None
    view.close()
    view.deleteLater()
    qapp.processEvents()


def test_unselected_neighbor_never_steals_selected_scale_handle(qapp, tmp_path) -> None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from archboard.canvas.scene import BoardScene
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.core.models import BoardDocument, BoardItem

    doc = BoardDocument(name="Handle Precision Test")
    scene = BoardScene(doc, tmp_path)
    view = InfiniteCanvasView(scene)
    view.resize(1200, 800)
    view.show()
    qapp.processEvents()
    view.set_zoom(1.32)
    view.centerOn(250.0, 260.0)

    # Reproduce exact layout from user screenshot:
    # top_img selected, bot_img only 25px below with HIGHER z_index (previously its 55px invisible halo stole br clicks!)
    top_img = BoardItem(
        id="img_top",
        kind="image",
        x=40.0,
        y=40.0,
        width=360.0,
        height=260.0,
        z_index=1.0,
        data={"filename": "top.png"},
    )
    bot_img = BoardItem(
        id="img_bot",
        kind="image",
        x=40.0,
        y=325.0,
        width=360.0,
        height=260.0,
        z_index=2.0,
        data={"filename": "bot.png"},
    )
    scene.push_add_command([top_img, bot_img], "Add Stacked Images")
    g_top = scene.graphics_items["img_top"]
    g_bot = scene.graphics_items["img_bot"]

    # 1. Unselected bot_img.shape() must NOT extend 25px above its top edge (no phantom 55px halo!)
    br_scene = QPointF(400.0, 300.0)
    assert g_bot.shape().contains(g_bot.mapFromScene(br_scene)) is False
    assert g_bot.shape().contains(g_bot.mapFromScene(QPointF(200.0, 310.0))) is False
    assert g_bot.shape().contains(g_bot.mapFromScene(QPointF(200.0, 350.0))) is True

    # 2. Select top_img -> clicking & dragging its bottom-right corner scales top_img and NEVER selects bot_img
    g_top.setSelected(True)
    vp_br = QPointF(view.mapFromScene(br_scene))
    vp_drag = QPointF(view.mapFromScene(QPointF(460.0, 345.0)))

    press_ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        vp_br,
        vp_br,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    view.mousePressEvent(press_ev)
    assert view._active_handle_item is g_top
    assert g_top.isSelected() is True
    assert g_bot.isSelected() is False

    move_ev = QMouseEvent(
        QEvent.Type.MouseMove,
        vp_drag,
        vp_drag,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    view.mouseMoveEvent(move_ev)

    rel_ev = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        vp_drag,
        vp_drag,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    view.mouseReleaseEvent(rel_ev)
    assert view._active_handle_item is None
    assert g_top.isSelected() is True
    assert g_bot.isSelected() is False
    assert g_top.model.width > 410.0
    assert g_bot.model.width == 360.0

    # 3. Even if a higher-z unselected item physically overlaps top_img's br corner, top_img's handle STILL wins!
    overlap_img = BoardItem(
        id="img_over",
        kind="image",
        x=g_top.model.x + g_top.model.width - 20.0,
        y=g_top.model.y + g_top.model.height - 20.0,
        width=200.0,
        height=160.0,
        z_index=5.0,
        data={"filename": "over.png"},
    )
    scene.push_add_command([overlap_img], "Add Overlapping Image")
    new_br = QPointF(g_top.model.x + g_top.model.width, g_top.model.y + g_top.model.height)
    hit_item, hit_handle = view._find_selected_handle(new_br)
    assert hit_item is g_top
    assert hit_handle == "br"

    view.close()
    view.deleteLater()
    qapp.processEvents()


def test_inline_editor_matches_canvas_layout_zero_overflow_at_zoom(qapp, tmp_path) -> None:
    from PySide6.QtGui import QColor, QFont
    from archboard.canvas.items import build_link_text_document, compute_textbox_wrapped_size
    from archboard.canvas.scene import BoardScene
    from archboard.canvas.view import InfiniteCanvasView
    from archboard.core.models import BoardDocument, BoardItem

    sample_text = (
        "Đài quan sát Núi Voi (Xiangshan Viewing Platform / 象山親山步道)\n"
        "Sàn gỗ ngắm cảnh nổi tiếng nằm trên đường mòn leo Núi Voi (Elephant Mountain), "
        "nơi có góc nhìn trực diện ra tòa tháp Taipei 101 và toàn cảnh khu Xinyi.\n"
        "- Địa chỉ: Lane 342, Alley 22, Section 5, Xinyi Rd, Xinyi District, Taipei "
        "(cách ga MRT Xiangshan Exit 2 khoảng 10 phút đi bộ tới chân núi)\n"
        "- Giờ mở cửa: Mở cửa cả ngày (24/24)\n"
        "- Giá tham khảo: Miễn phí vào cổng\n"
        "- Điểm cộng / lưu ý: Ngắm hoàng hôn và thành phố lên đèn rất đẹp, "
        "nhưng đường lên là dốc đứng và nhiều bậc thang, không đẩy được xe nôi "
        "và có nhiều muỗi—nếu đi cùng bé 3 tuổi bạn nên mang theo địu."
    )
    runs = [{"start": 0, "end": 64, "bold": True}]
    box_w = 680.0
    fit_w, fit_h = compute_textbox_wrapped_size(sample_text, QFont("Segoe UI", 18), box_w, text_runs=runs)

    doc = BoardDocument(name="1:1 Inline Parity")
    scene = BoardScene(doc, tmp_path)
    view = InfiniteCanvasView(scene)
    view.resize(1200, 800)
    view.show()
    qapp.processEvents()
    view.set_zoom(1.32)

    tb = BoardItem(
        id="tb_vn",
        kind="text",
        x=40.0,
        y=40.0,
        width=fit_w,
        height=fit_h,
        data={
            "text": sample_text,
            "font_size": 18,
            "color": "#0F172A",
            "fixed_width": True,
            "text_runs": runs,
        },
    )
    scene.push_add_command([tb], "Add Multi-line VN/CJK Text")
    g_tb = scene.graphics_items["tb_vn"]

    # Reference canvas rich-text document height
    ref_doc = build_link_text_document(
        sample_text,
        g_tb._text_font(),
        QColor("#0F172A"),
        QColor("#1A73E8"),
        fit_w - 12.0,
        text_runs=runs,
    )

    view.start_inline_text_edit(g_tb)
    qapp.processEvents()
    assert view._inline_editor is not None
    assert view._inline_proxy is not None
    # Exact 1:1 scene-space font & document height parity with canvas paint (zero zoom inflation!)
    assert abs(view._inline_editor.font().pointSizeF() - 18.0) < 0.1
    assert abs(view._inline_editor.document().size().height() - ref_doc.size().height()) <= 1.0
    # Top line NEVER scrolled off top edge when select-all opens
    assert view._inline_editor.verticalScrollBar().value() == 0
    assert view._inline_editor.verticalScrollBar().maximum() == 0

    view.commit_inline_text_edit()
    assert g_tb.model.width == fit_w
    assert g_tb.model.height == fit_h
    view.close()
    view.deleteLater()
    qapp.processEvents()




