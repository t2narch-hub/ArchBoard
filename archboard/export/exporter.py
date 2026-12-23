"""Export Board / Viewport / Frames / Selection to crisp Vector PDF, Hi-Res PNG, or .wboard."""

from __future__ import annotations

import math
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from archboard.canvas.scene import BoardScene
from archboard.core.asset_store import AssetStore
from archboard.core.models import BoardDocument, BoardItem
from archboard.core.package_io import pack_wboard
from archboard.themes import CANVAS_BACKGROUNDS


def _hex_to_rgb01(hex_str: str) -> tuple[float, float, float]:
    c = QColor(hex_str)
    if not c.isValid():
        return (0.12, 0.16, 0.23)
    return (c.redF(), c.greenF(), c.blueF())


def resolve_export_regions(
    scene: BoardScene,
    scope: str,
    viewport_rect: QRectF | None = None,
    frame_ids: list[str] | None = None,
    margin: float = 40.0,
) -> list[tuple[str, QRectF]]:
    """Return list of (region_label, scene_QRectF) for the requested export scope.

    Supported scopes:
    - "all": Entire board content bounding box + margin
    - "viewport": Exact visible viewport rectangle
    - "frames": One region per selected Frame (in Frame order)
    - "selection": Bounding box of currently selected items + margin
    """
    doc = scene.document
    if scope == "viewport" and viewport_rect is not None and not viewport_rect.isEmpty():
        return [("Viewport", QRectF(viewport_rect))]

    if scope == "frames":
        frames = doc.frames()
        if frame_ids:
            id_set = set(frame_ids)
            frames = [f for f in frames if f.id in id_set]
        regions: list[tuple[str, QRectF]] = []
        for f in frames:
            regions.append(
                (str(f.data.get("title", "Frame")), QRectF(f.x, f.y, f.width, f.height))
            )
        if regions:
            return regions

    if scope == "selection":
        sel = scene.selected_board_items()
        if sel:
            rects = [g.model.bounding_rect() for g in sel]
            r = QRectF(
                min(x[0] for x in rects) - margin,
                min(x[1] for x in rects) - margin,
                max(20.0, max(x[2] for x in rects) - min(x[0] for x in rects) + margin * 2),
                max(20.0, max(x[3] for x in rects) - min(x[1] for x in rects) + margin * 2),
            )
            return [("Selection", r)]

    # Default / "all"
    bounds = doc.content_bounds()
    if bounds is None:
        return [("Board", QRectF(-400, -300, 800, 600))]
    return [
        (
            doc.name or "Board",
            QRectF(
                bounds[0] - margin,
                bounds[1] - margin,
                max(100.0, bounds[2] - bounds[0] + margin * 2),
                max(100.0, bounds[3] - bounds[1] + margin * 2),
            ),
        )
    ]


def export_to_png(
    scene: BoardScene,
    output_path: Path,
    scope: str = "all",
    viewport_rect: QRectF | None = None,
    frame_ids: list[str] | None = None,
    scale: float = 2.0,
    include_background: bool = True,
) -> list[Path]:
    """Export one or more regions as high-resolution PNG files."""
    regions = resolve_export_regions(scene, scope, viewport_rect=viewport_rect, frame_ids=frame_ids)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    was_ruler = scene.ruler.isVisible()
    scene.ruler.setVisible(False)
    selected = scene.selectedItems()
    for s in selected:
        s.setSelected(False)

    bg_preset = CANVAS_BACKGROUNDS.get(scene.document.background, CANVAS_BACKGROUNDS["dot_grid"])
    try:
        for idx, (label, rect) in enumerate(regions):
            w_px = int(max(64, min(12_000, round(rect.width() * scale))))
            h_px = int(max(64, min(12_000, round(rect.height() * scale))))
            img = QImage(w_px, h_px, QImage.Format.Format_ARGB32)
            if include_background:
                img.fill(QColor(bg_preset.bg_hex))
            else:
                img.fill(Qt.GlobalColor.transparent)

            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            scene.render(painter, QRectF(0, 0, w_px, h_px), rect, Qt.AspectRatioMode.IgnoreAspectRatio)
            painter.end()

            if len(regions) == 1:
                dest = output_path if output_path.suffix.lower() == ".png" else output_path.with_suffix(".png")
            else:
                safe_label = "".join(c if c.isalnum() or c in "-_ " else "_" for c in label).strip() or f"frame_{idx+1}"
                dest = output_path.with_name(f"{output_path.stem}_{idx+1:02d}_{safe_label}.png")
            img.save(str(dest), "PNG")
            written.append(dest)
    finally:
        scene.ruler.setVisible(was_ruler)
        for s in selected:
            s.setSelected(True)

    return written


def export_to_vector_pdf(
    doc: BoardDocument,
    asset_store: AssetStore,
    output_path: Path,
    regions: list[tuple[str, QRectF]],
    include_background: bool = True,
) -> Path:
    """Export BoardDocument regions to crisp Vector PDF using PyMuPDF.

    Original PDF pages are embedded natively via `show_pdf_page` (preserving vector CAD lines),
    while strokes, shapes, revision clouds, callouts, sticky notes, and text are rendered
    directly as PDF vectors on top.
    """
    output_path = Path(output_path)
    if output_path.suffix.lower() != ".pdf":
        output_path = output_path.with_suffix(".pdf")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    out_pdf = fitz.open()
    open_src_pdfs: dict[str, fitz.Document] = {}
    bg_preset = CANVAS_BACKGROUNDS.get(doc.background, CANVAS_BACKGROUNDS["dot_grid"])
    items_sorted = sorted(doc.active_items(), key=lambda it: it.z_index)

    try:
        for _label, region in regions:
            # Convert scene pixels to PDF points (0.75 pt per scene px, clamped nicely)
            px_to_pt = 0.75
            page_w = max(72.0, region.width() * px_to_pt)
            page_h = max(72.0, region.height() * px_to_pt)
            page = out_pdf.new_page(width=page_w, height=page_h)

            def to_pt(sx: float, sy: float) -> fitz.Point:
                return fitz.Point((sx - region.left()) * px_to_pt, (sy - region.top()) * px_to_pt)

            def rect_to_pt(x: float, y: float, w: float, h: float) -> fitz.Rect:
                return fitz.Rect(
                    (x - region.left()) * px_to_pt,
                    (y - region.top()) * px_to_pt,
                    (x + w - region.left()) * px_to_pt,
                    (y + h - region.top()) * px_to_pt,
                )

            if include_background:
                page.draw_rect(
                    fitz.Rect(0, 0, page_w, page_h),
                    color=None,
                    fill=_hex_to_rgb01(bg_preset.bg_hex),
                )

            for item in items_sorted:
                ib = item.bounding_rect()
                item_qrect = QRectF(ib[0], ib[1], max(1.0, ib[2] - ib[0]), max(1.0, ib[3] - ib[1]))
                if not item_qrect.intersects(region):
                    continue

                _draw_item_to_pdf_page(
                    page=page,
                    item=item,
                    asset_store=asset_store,
                    open_src_pdfs=open_src_pdfs,
                    to_pt=to_pt,
                    rect_to_pt=rect_to_pt,
                    px_to_pt=px_to_pt,
                )

        out_pdf.save(str(output_path), garbage=3, deflate=True)
    finally:
        out_pdf.close()
        for src_doc in open_src_pdfs.values():
            src_doc.close()

    return output_path


def _draw_item_to_pdf_page(
    page: fitz.Page,
    item: BoardItem,
    asset_store: AssetStore,
    open_src_pdfs: dict[str, fitz.Document],
    to_pt,
    rect_to_pt,
    px_to_pt: float,
) -> None:
    kind = item.kind
    d = item.data
    opacity = max(0.05, min(1.0, float(item.opacity)))

    if kind == "frame":
        r = rect_to_pt(item.x, item.y, item.width, item.height)
        page.draw_rect(
            r,
            color=_hex_to_rgb01(d.get("border_color", "#3B82F6")),
            fill=_hex_to_rgb01(d.get("bg_color", "#FFFFFF")),
            width=1.2,
            fill_opacity=0.92 * opacity,
        )
        return

    if kind == "pdf_page":
        h = d.get("asset_hash", "")
        p_idx = int(d.get("page_index", 0))
        pdf_path = asset_store.resolve(h)
        if not pdf_path or not pdf_path.is_file():
            return
        if h not in open_src_pdfs:
            open_src_pdfs[h] = fitz.open(str(pdf_path))
        src_doc = open_src_pdfs[h]
        if p_idx < 0 or p_idx >= len(src_doc):
            return
        src_rect_full = src_doc[p_idx].rect
        cx, cy, cw, ch = d.get("crop", [0.0, 0.0, 1.0, 1.0])
        clip = fitz.Rect(
            src_rect_full.x0 + cx * src_rect_full.width,
            src_rect_full.y0 + cy * src_rect_full.height,
            src_rect_full.x0 + (cx + cw) * src_rect_full.width,
            src_rect_full.y0 + (cy + ch) * src_rect_full.height,
        )
        target = rect_to_pt(item.x, item.y, item.width, item.height)
        rot_int = int(round(item.rotation / 90.0) * 90) % 360
        page.show_pdf_page(target, src_doc, p_idx, clip=clip, rotate=rot_int)
        return

    if kind == "image":
        h = d.get("asset_hash", "")
        img_path = asset_store.resolve(h)
        if not img_path or not img_path.is_file():
            return
        target = rect_to_pt(item.x, item.y, item.width, item.height)
        rot_int = int(round(item.rotation / 90.0) * 90) % 360
        cx, cy, cw, ch = d.get("crop", [0.0, 0.0, 1.0, 1.0])
        if abs(cx) < 1e-3 and abs(cy) < 1e-3 and abs(cw - 1.0) < 1e-3 and abs(ch - 1.0) < 1e-3:
            page.insert_image(target, filename=str(img_path), rotate=rot_int, keep_proportion=False)
        else:
            from PIL import Image
            import io

            with Image.open(img_path) as pil_im:
                iw, ih = pil_im.size
                cropped = pil_im.crop((int(cx * iw), int(cy * ih), int((cx + cw) * iw), int((cy + ch) * ih)))
                buf = io.BytesIO()
                cropped.save(buf, format="PNG")
                page.insert_image(target, stream=buf.getvalue(), rotate=rot_int, keep_proportion=False)
        return

    if kind == "stroke":
        pts = d.get("points") or []
        if len(pts) < 2:
            return
        tool = d.get("tool", "pen")
        col = _hex_to_rgb01(d.get("color", "#1E293B"))
        w = max(0.5, float(d.get("width", 3.0)) * px_to_pt)
        stroke_op = (0.36 if tool == "highlighter" else 1.0) * opacity
        shape = page.new_shape()
        fpts = [to_pt(item.x + p[0], item.y + p[1]) for p in pts]
        shape.draw_polyline(fpts)
        shape.finish(
            color=col,
            width=w,
            lineCap=0 if tool == "highlighter" else 1,
            lineJoin=1,
            stroke_opacity=stroke_op,
        )
        shape.commit()
        return

    if kind == "shape":
        stype = d.get("shape_type", "rect")
        scol = _hex_to_rgb01(d.get("stroke_color", "#1E293B"))
        fhex = d.get("fill_color", "transparent")
        fcol = _hex_to_rgb01(fhex) if fhex and fhex != "transparent" else None
        sw = max(0.5, float(d.get("stroke_width", 2.5)) * px_to_pt)
        r = rect_to_pt(item.x, item.y, item.width, item.height)
        shape = page.new_shape()
        if stype == "rect":
            shape.draw_rect(r)
            shape.finish(color=scol, fill=fcol, width=sw, stroke_opacity=opacity, fill_opacity=opacity)
        elif stype == "ellipse":
            shape.draw_oval(r)
            shape.finish(color=scol, fill=fcol, width=sw, stroke_opacity=opacity, fill_opacity=opacity)
        elif stype in ("line", "arrow"):
            p1, p2 = fitz.Point(r.x0, r.y0), fitz.Point(r.x1, r.y1)
            shape.draw_line(p1, p2)
            shape.finish(color=scol, width=sw, stroke_opacity=opacity)
            if stype == "arrow":
                _draw_pdf_arrowhead(shape, p1, p2, scol, max(8.0, sw * 4.0), opacity)
        shape.commit()

        # Render adaptive centered text inside rect / ellipse shapes
        txt = str(d.get("text", "")).strip()
        if txt and stype in ("rect", "ellipse"):
            from archboard.canvas.items import compute_smart_adaptive_font_size, shape_text_inner_rect

            inner_local = shape_text_inner_rect(QRectF(0.0, 0.0, item.width, item.height), stype)
            base_fs = int(d.get("font_size", 14))
            if d.get("font_size_manual"):
                fs_px = max(8, base_fs)
            else:
                ref_w = max(1.0, float(d.get("text_ref_w", item.width)))
                ref_h = max(1.0, float(d.get("text_ref_h", item.height)))
                scale_hint = math.sqrt((item.width / ref_w) * (item.height / ref_h))
                fs_px = compute_smart_adaptive_font_size(
                    txt,
                    base_fs,
                    inner_local,
                    scale_hint=scale_hint,
                )
            tbox = rect_to_pt(
                item.x + inner_local.x(),
                item.y + inner_local.y(),
                inner_local.width(),
                inner_local.height(),
            )
            custom_tc = d.get("text_color")
            if custom_tc:
                tcol = _hex_to_rgb01(str(custom_tc))
            elif fhex and fhex != "transparent" and QColor(fhex).lightness() < 120:
                tcol = (0.97, 0.98, 0.99)
            else:
                tcol = (0.06, 0.09, 0.16)
            from archboard.canvas.items import resolve_text_align

            align_name, _ = resolve_text_align(item)
            pdf_align = {
                "left": fitz.TEXT_ALIGN_LEFT,
                "center": fitz.TEXT_ALIGN_CENTER,
                "right": fitz.TEXT_ALIGN_RIGHT,
            }.get(align_name, fitz.TEXT_ALIGN_CENTER)
            page.insert_textbox(
                tbox,
                txt,
                fontsize=max(6.5, fs_px * px_to_pt),
                color=tcol,
                align=pdf_align,
            )
        return

    if kind == "revcloud":
        scol = _hex_to_rgb01(d.get("stroke_color", "#DC2626"))
        sw = max(0.5, float(d.get("stroke_width", 2.5)) * px_to_pt)
        arc_r = float(d.get("arc_radius", 16.0)) * px_to_pt
        r = rect_to_pt(item.x, item.y, item.width, item.height)
        shape = page.new_shape()
        corners = [
            fitz.Point(r.x0, r.y0),
            fitz.Point(r.x1, r.y0),
            fitz.Point(r.x1, r.y1),
            fitz.Point(r.x0, r.y1),
        ]
        for idx in range(4):
            p1 = corners[idx]
            p2 = corners[(idx + 1) % 4]
            dx = p2.x - p1.x
            dy = p2.y - p1.y
            dist = math.hypot(dx, dy)
            if dist < 1e-3:
                continue
            count = max(1, int(round(dist / max(6.0, arc_r * 1.75))))
            nx, ny = dy / dist, -dx / dist
            bulge = arc_r * 0.65
            for i in range(count):
                t0, t1 = i / count, (i + 1) / count
                tm = (t0 + t1) * 0.5
                a = fitz.Point(p1.x + dx * t0, p1.y + dy * t0)
                b = fitz.Point(p1.x + dx * t1, p1.y + dy * t1)
                c = fitz.Point(p1.x + dx * tm + nx * bulge, p1.y + dy * tm + ny * bulge)
                shape.draw_bezier(a, c, c, b)
        shape.finish(color=scol, width=sw, stroke_opacity=opacity)
        shape.commit()
        return

    if kind == "connector":
        sp = d.get("start_pt", [item.x, item.y])
        ep = d.get("end_pt", [item.x + 100, item.y])
        p1, p2 = to_pt(sp[0], sp[1]), to_pt(ep[0], ep[1])
        col = _hex_to_rgb01(d.get("stroke_color", "#2563EB"))
        sw = max(0.5, float(d.get("stroke_width", 2.5)) * px_to_pt)
        shape = page.new_shape()
        is_curved = bool(d.get("curved", False) or d.get("start_port") or d.get("end_port"))
        tail_ref = p1
        if is_curved:
            from PySide6.QtCore import QPointF
            from archboard.canvas.items import build_mindmap_bezier_path

            _, c1_s, c2_s = build_mindmap_bezier_path(
                QPointF(sp[0], sp[1]),
                QPointF(ep[0], ep[1]),
                str(d.get("start_port", "")),
                str(d.get("end_port", "")),
            )
            c1, c2 = to_pt(c1_s.x(), c1_s.y()), to_pt(c2_s.x(), c2_s.y())
            shape.draw_bezier(p1, c1, c2, p2)
            if math.hypot(p2.x - c2.x, p2.y - c2.y) > 1e-2:
                tail_ref = c2
        else:
            shape.draw_line(p1, p2)
        shape.finish(color=col, width=sw, stroke_opacity=opacity)
        if d.get("arrow_end", True):
            _draw_pdf_arrowhead(shape, tail_ref, p2, col, max(8.0, sw * 4.2), opacity)
        shape.commit()
        return

    if kind == "callout":
        from archboard.canvas.items import resolve_text_align

        tp = d.get("target_pt", [item.x, item.y])
        bp = d.get("box_pt", [item.x + 120, item.y - 60])
        bw = float(d.get("box_w", 190))
        bh = float(d.get("box_h", 64))
        tpt = to_pt(tp[0], tp[1])
        box = rect_to_pt(bp[0], bp[1], bw, bh)
        attach = fitz.Point(box.x0 if tpt.x < (box.x0 + box.x1) * 0.5 else box.x1, (box.y0 + box.y1) * 0.5)
        elbow = fitz.Point((tpt.x + attach.x) * 0.5, attach.y)
        scol = _hex_to_rgb01(d.get("stroke_color", "#DC2626"))
        fcol = _hex_to_rgb01(d.get("fill_color", "#FFFBEB"))
        tcol = _hex_to_rgb01(d.get("text_color", "#0F172A"))
        shape = page.new_shape()
        shape.draw_polyline([tpt, elbow, attach])
        shape.finish(color=scol, width=1.6, stroke_opacity=opacity)
        _draw_pdf_arrowhead(shape, elbow, tpt, scol, 8.0, opacity)
        shape.draw_rect(box)
        shape.finish(color=scol, fill=fcol, width=1.3, stroke_opacity=opacity, fill_opacity=opacity)
        shape.commit()
        align_name, _ = resolve_text_align(item)
        pdf_align = {
            "left": fitz.TEXT_ALIGN_LEFT,
            "center": fitz.TEXT_ALIGN_CENTER,
            "right": fitz.TEXT_ALIGN_RIGHT,
        }.get(align_name, fitz.TEXT_ALIGN_LEFT)
        page.insert_textbox(
            fitz.Rect(box.x0 + 6, box.y0 + 4, box.x1 - 6, box.y1 - 4),
            d.get("text", ""),
            fontsize=max(7.0, float(d.get("font_size", 12)) * px_to_pt),
            color=tcol,
            align=pdf_align,
        )
        return

    if kind == "sticky":
        from archboard.canvas.items import resolve_text_align

        r = rect_to_pt(item.x, item.y, item.width, item.height)
        page.draw_rect(
            r,
            color=_hex_to_rgb01(d.get("border_color", "#CA8A04")),
            fill=_hex_to_rgb01(d.get("bg_color", "#FEF08A")),
            width=1.1,
            fill_opacity=opacity,
            stroke_opacity=opacity,
        )
        align_name, _ = resolve_text_align(item)
        pdf_align = {
            "left": fitz.TEXT_ALIGN_LEFT,
            "center": fitz.TEXT_ALIGN_CENTER,
            "right": fitz.TEXT_ALIGN_RIGHT,
        }.get(align_name, fitz.TEXT_ALIGN_LEFT)
        page.insert_textbox(
            fitz.Rect(r.x0 + 8, r.y0 + 10, r.x1 - 8, r.y1 - 8),
            d.get("text", ""),
            fontsize=max(8.0, float(d.get("font_size", 14)) * px_to_pt),
            color=_hex_to_rgb01(d.get("text_color", "#1E293B")),
            align=pdf_align,
        )
        return

    if kind == "text":
        from archboard.canvas.items import resolve_text_align

        r = rect_to_pt(item.x, item.y, item.width, item.height)
        align_name, _ = resolve_text_align(item)
        pdf_align = {
            "left": fitz.TEXT_ALIGN_LEFT,
            "center": fitz.TEXT_ALIGN_CENTER,
            "right": fitz.TEXT_ALIGN_RIGHT,
        }.get(align_name, fitz.TEXT_ALIGN_LEFT)
        page.insert_textbox(
            r,
            d.get("text", ""),
            fontsize=max(8.0, float(d.get("font_size", 18)) * px_to_pt),
            color=_hex_to_rgb01(d.get("color", "#0F172A")),
            align=pdf_align,
        )


def _draw_pdf_arrowhead(
    shape: fitz.Shape,
    p1: fitz.Point,
    p2: fitz.Point,
    color: tuple[float, float, float],
    size: float,
    opacity: float,
) -> None:
    ang = math.atan2(p2.y - p1.y, p2.x - p1.x)
    spread = math.radians(26.0)
    left = fitz.Point(p2.x - size * math.cos(ang - spread), p2.y - size * math.sin(ang - spread))
    right = fitz.Point(p2.x - size * math.cos(ang + spread), p2.y - size * math.sin(ang + spread))
    shape.draw_polyline([p2, left, right, p2])
    shape.finish(color=color, fill=color, width=0.5, fill_opacity=opacity, stroke_opacity=opacity)


def export_board_wboard(board_dir: Path, output_path: Path, doc: BoardDocument) -> Path:
    return pack_wboard(board_dir, output_path, doc=doc)
