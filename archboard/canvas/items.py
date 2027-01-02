"""QGraphicsItem implementations for all ArchBoard canvas objects."""

from __future__ import annotations

import copy
import html
import math
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextOption,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsSceneMouseEvent,
    QInputDialog,
    QStyleOptionGraphicsItem,
    QWidget,
)

from archboard.core.models import BoardItem

if TYPE_CHECKING:
    from archboard.canvas.scene import BoardScene


HANDLE_SIZE = 9.0
ROTATE_OFFSET = 38.0
CONNECT_DOT_OFFSET = 18.0
CONNECT_DOT_RADIUS = 5.5

CARDINAL_PORTS = ("top", "left", "bottom", "right")
PORT_NORMALS = {
    "top": QPointF(0.0, -1.0),
    "left": QPointF(-1.0, 0.0),
    "bottom": QPointF(0.0, 1.0),
    "right": QPointF(1.0, 0.0),
}

_URL_RE = re.compile(r"(https?://[^\s<>\"']+|www\.[^\s<>\"']+)", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?)]}>"


def normalize_url(raw: str) -> str:
    url = raw.strip().rstrip(_TRAILING_PUNCT)
    if url.lower().startswith("www."):
        return "https://" + url
    return url


def extract_urls(text: str) -> list[str]:
    """Return deduplicated list of normalized URLs found inside `text`."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for m in _URL_RE.finditer(text):
        u = normalize_url(m.group(0))
        if u and u not in seen:
            seen.add(u)
            found.append(u)
    return found


def resolve_text_align(model: BoardItem) -> tuple[str, Qt.AlignmentFlag]:
    """Return normalized ('left'|'center'|'right', Qt.AlignmentFlag) for any text-bearing item."""
    default_val = "center" if model.kind == "shape" else "left"
    raw = str(model.data.get("text_align") or model.data.get("align") or default_val).strip().lower()
    if raw == "right":
        return "right", Qt.AlignmentFlag.AlignRight
    if raw == "center":
        return "center", Qt.AlignmentFlag.AlignCenter
    return "left", Qt.AlignmentFlag.AlignLeft


_TYPEWRITER_FONT_FAMILY: str | None = None
_BUNDLED_ALEO_LOADED: bool = False


def resolve_typewriter_font_family() -> str:
    """Return 'American Typewriter' if installed on OS, else bundled SIL OFL 'Aleo', else 'Courier New'."""
    global _TYPEWRITER_FONT_FAMILY, _BUNDLED_ALEO_LOADED
    if _TYPEWRITER_FONT_FAMILY is not None:
        return _TYPEWRITER_FONT_FAMILY

    try:
        if not _BUNDLED_ALEO_LOADED:
            _BUNDLED_ALEO_LOADED = True
            candidates: list[Path] = []
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "assets" / "fonts" / "Aleo-Variable.ttf")
            candidates.append(Path(__file__).resolve().parents[2] / "assets" / "fonts" / "Aleo-Variable.ttf")
            for cand in candidates:
                if cand.is_file():
                    QFontDatabase.addApplicationFont(str(cand))
                    break

        fams = {f.lower(): f for f in QFontDatabase.families()}
        if "american typewriter" in fams:
            _TYPEWRITER_FONT_FAMILY = fams["american typewriter"]
        elif "aleo" in fams:
            _TYPEWRITER_FONT_FAMILY = fams["aleo"]
        else:
            _TYPEWRITER_FONT_FAMILY = "Courier New"
    except Exception:
        _TYPEWRITER_FONT_FAMILY = "Courier New"
    return _TYPEWRITER_FONT_FAMILY


def build_text_font(
    font_size: int,
    *,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    typewriter: bool = False,
    default_weight: QFont.Weight = QFont.Weight.Normal,
) -> QFont:
    """Build a QFont honoring Bold, Italic, Underline, and American Typewriter / Aleo style."""
    sz = max(8, int(font_size))
    if typewriter:
        fam = resolve_typewriter_font_family()
        font = QFont(fam, sz)
        if fam == "Courier New":
            font.setStyleHint(QFont.StyleHint.TypeWriter)
    else:
        font = QFont("Segoe UI", sz)
    font.setWeight(QFont.Weight.Bold if bold else default_weight)
    font.setItalic(bool(italic))
    font.setUnderline(bool(underline))
    return font


def font_for_item(
    model: BoardItem,
    font_size: int | None = None,
    default_weight: QFont.Weight | None = None,
) -> QFont:
    """Construct the styled QFont for any text-bearing BoardItem (text, sticky, shape, callout)."""
    if font_size is None:
        default_fs = 18 if model.kind == "text" else (12 if model.kind == "callout" else 14)
        font_size = int(model.data.get("font_size", default_fs))
    if default_weight is None:
        default_weight = (
            QFont.Weight.Medium if model.kind in ("shape", "callout") else QFont.Weight.Normal
        )
    return build_text_font(
        font_size,
        bold=bool(model.data.get("bold", False)),
        italic=bool(model.data.get("italic", False)),
        underline=bool(model.data.get("underline", False)),
        typewriter=bool(model.data.get("typewriter", False)),
        default_weight=default_weight,
    )


def normalize_text_runs(
    raw_runs: Any,
    text_len: int,
    *,
    base_bold: bool = False,
    base_underline: bool = False,
    base_typewriter: bool = False,
) -> list[dict[str, Any]]:
    """Normalize arbitrary inline style runs into sorted, non-overlapping minimal offset ranges."""
    if not raw_runs or not isinstance(raw_runs, list) or text_len <= 0:
        return []

    # Collect per-character effective overrides cleanly via boundary splitting
    parsed: list[tuple[int, int, dict[str, bool]]] = []
    bounds: set[int] = {0, text_len}
    for r in raw_runs:
        if not isinstance(r, dict):
            continue
        try:
            s = max(0, min(text_len, int(r.get("start", 0))))
            e = max(0, min(text_len, int(r.get("end", 0))))
        except Exception:
            continue
        if e <= s:
            continue
        attrs: dict[str, bool] = {}
        for k in ("bold", "underline", "typewriter"):
            if k in r and r[k] is not None:
                attrs[k] = bool(r[k])
        if not attrs:
            continue
        parsed.append((s, e, attrs))
        bounds.add(s)
        bounds.add(e)

    if not parsed:
        return []

    pts = sorted(bounds)
    out: list[dict[str, Any]] = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        if b <= a:
            continue
        eff_b = base_bold
        eff_u = base_underline
        eff_t = base_typewriter
        for s, e, attrs in parsed:
            if s <= a and b <= e:
                if "bold" in attrs:
                    eff_b = attrs["bold"]
                if "underline" in attrs:
                    eff_u = attrs["underline"]
                if "typewriter" in attrs:
                    eff_t = attrs["typewriter"]
        diff: dict[str, Any] = {}
        if eff_b != base_bold:
            diff["bold"] = eff_b
        if eff_u != base_underline:
            diff["underline"] = eff_u
        if eff_t != base_typewriter:
            diff["typewriter"] = eff_t
        if not diff:
            continue
        if (
            out
            and out[-1]["end"] == a
            and out[-1].get("bold") == diff.get("bold")
            and out[-1].get("underline") == diff.get("underline")
            and out[-1].get("typewriter") == diff.get("typewriter")
        ):
            out[-1]["end"] = b
        else:
            entry: dict[str, Any] = {"start": a, "end": b}
            entry.update(diff)
            out.append(entry)
    return out


def strip_run_attribute(raw_runs: Any, style_key: str) -> list[dict[str, Any]]:
    """Remove per-range overrides for `style_key` when applying a whole-item style toggle."""
    if not raw_runs or not isinstance(raw_runs, list):
        return []
    cleaned: list[dict[str, Any]] = []
    for r in raw_runs:
        if not isinstance(r, dict):
            continue
        nr = {k: v for k, v in r.items() if k != style_key}
        if any(k in nr for k in ("bold", "underline", "typewriter")):
            cleaned.append(nr)
    return cleaned


def apply_text_runs_to_qtextdocument(
    doc: QTextDocument,
    text_runs: Any,
    *,
    base_weight: QFont.Weight = QFont.Weight.Normal,
    base_bold: bool = False,
    base_underline: bool = False,
    base_typewriter: bool = False,
) -> None:
    """Apply canonical `text_runs` character formatting onto a QTextDocument (e.g. live QTextEdit)."""
    plain_len = len(doc.toPlainText())
    runs = normalize_text_runs(
        text_runs,
        plain_len,
        base_bold=base_bold,
        base_underline=base_underline,
        base_typewriter=base_typewriter,
    )
    if not runs:
        return
    tw_fam = resolve_typewriter_font_family()
    for r in runs:
        cur = QTextCursor(doc)
        cur.setPosition(int(r["start"]))
        cur.setPosition(int(r["end"]), QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        if "bold" in r:
            fmt.setFontWeight(QFont.Weight.Bold if r["bold"] else base_weight)
        if "underline" in r:
            fmt.setFontUnderline(bool(r["underline"]))
        if "typewriter" in r:
            fmt.setFontFamilies([tw_fam] if r["typewriter"] else ["Segoe UI"])
        cur.mergeCharFormat(fmt)


def extract_text_runs_from_qtextdocument(
    doc: QTextDocument,
    *,
    base_bold: bool = False,
    base_underline: bool = False,
    base_typewriter: bool = False,
) -> list[dict[str, Any]]:
    """Extract canonical `text_runs` by inspecting character formats across all QTextDocument fragments."""
    tw_names = {resolve_typewriter_font_family().lower(), "american typewriter", "aleo", "courier new"}
    raw_runs: list[dict[str, Any]] = []
    block = doc.begin()
    offset = 0
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                ftxt = frag.text()
                flen = len(ftxt)
                if flen > 0:
                    cf = frag.charFormat()
                    # Resolve weight/bold
                    if cf.hasProperty(QTextCharFormat.Property.FontWeight):
                        is_bold = cf.fontWeight() >= int(QFont.Weight.DemiBold)
                    else:
                        is_bold = base_bold
                    # Resolve underline (Qt6 stores setFontUnderline via TextUnderlineStyle)
                    if (
                        cf.hasProperty(QTextCharFormat.Property.TextUnderlineStyle)
                        or cf.hasProperty(QTextCharFormat.Property.FontUnderline)
                    ):
                        is_ul = bool(cf.fontUnderline())
                    else:
                        is_ul = base_underline
                    # Resolve typewriter family
                    if cf.hasProperty(QTextCharFormat.Property.FontFamilies):
                        fams = cf.fontFamilies() or []
                        first_fam = str(fams[0]).lower() if fams else ""
                        is_tw = first_fam in tw_names
                    elif cf.hasProperty(QTextCharFormat.Property.FontFamily):
                        is_tw = str(cf.fontFamily()).lower() in tw_names
                    else:
                        is_tw = base_typewriter

                    diff: dict[str, Any] = {}
                    if is_bold != base_bold:
                        diff["bold"] = is_bold
                    if is_ul != base_underline:
                        diff["underline"] = is_ul
                    if is_tw != base_typewriter:
                        diff["typewriter"] = is_tw
                    if diff:
                        diff["start"] = offset
                        diff["end"] = offset + flen
                        raw_runs.append(diff)
                offset += flen
            it += 1
        block = block.next()
        if block.isValid():
            offset += 1  # '\n' separator between QTextBlocks
    return normalize_text_runs(
        raw_runs,
        len(doc.toPlainText()),
        base_bold=base_bold,
        base_underline=base_underline,
        base_typewriter=base_typewriter,
    )


def build_link_text_document(
    text: str,
    font: QFont,
    text_color: QColor,
    link_color: QColor,
    width: float,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
    *,
    text_runs: Any = None,
    base_bold: bool | None = None,
    base_underline: bool | None = None,
    base_typewriter: bool | None = None,
) -> QTextDocument:
    """Build a QTextDocument with inline Bold/Underline/Typewriter `text_runs` and clickable URLs."""
    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    doc.setDefaultFont(font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    opt.setAlignment(align)
    doc.setDefaultTextOption(opt)
    doc.setTextWidth(max(12.0, width))

    b_bold = font.bold() if base_bold is None else bool(base_bold)
    b_ul = font.underline() if base_underline is None else bool(base_underline)
    tw_fam = resolve_typewriter_font_family()
    if base_typewriter is None:
        b_tw = font.family().lower() in {tw_fam.lower(), "american typewriter", "aleo", "courier new"}
    else:
        b_tw = bool(base_typewriter)
    base_w_css = 700 if b_bold else (500 if int(font.weight()) >= int(QFont.Weight.Medium) else 400)
    normal_w_css = 500 if int(font.weight()) >= int(QFont.Weight.Medium) and not b_bold else 400

    runs = normalize_text_runs(
        text_runs,
        len(text),
        base_bold=b_bold,
        base_underline=b_ul,
        base_typewriter=b_tw,
    )

    # Collect URL ranges
    url_spans: list[tuple[int, int, str]] = []
    for m in _URL_RE.finditer(text):
        raw = m.group(0)
        trimmed = raw.rstrip(_TRAILING_PUNCT)
        if trimmed:
            url_spans.append((m.start(), m.start() + len(trimmed), normalize_url(trimmed)))

    # Split text at every style-run and URL boundary so tags never conflict
    bounds: set[int] = {0, len(text)}
    for r in runs:
        bounds.add(int(r["start"]))
        bounds.add(int(r["end"]))
    for s, e, _ in url_spans:
        bounds.add(s)
        bounds.add(e)
    pts = sorted(bounds)

    parts: list[str] = []
    lhex = link_color.name()
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        if b <= a:
            continue
        seg = text[a:b]
        seg_bold = b_bold
        seg_ul = b_ul
        seg_tw = b_tw
        for r in runs:
            if r["start"] <= a and b <= r["end"]:
                if "bold" in r:
                    seg_bold = bool(r["bold"])
                if "underline" in r:
                    seg_ul = bool(r["underline"])
                if "typewriter" in r:
                    seg_tw = bool(r["typewriter"])
                break
        seg_href: str | None = None
        for us, ue, href in url_spans:
            if us <= a and b <= ue:
                seg_href = href
                break

        esc = html.escape(seg).replace("\n", "<br/>")
        styles: list[str] = []
        if seg_bold != b_bold:
            styles.append(f"font-weight:{700 if seg_bold else normal_w_css};")
        if seg_ul != b_ul and not seg_href:
            styles.append("text-decoration:underline;" if seg_ul else "text-decoration:none;")
        if seg_tw != b_tw:
            fam_css = tw_fam if seg_tw else "Segoe UI"
            styles.append(f"font-family:'{html.escape(fam_css, quote=True)}';")

        if seg_href:
            href_esc = html.escape(seg_href, quote=True)
            a_style = f"color:{lhex}; text-decoration:underline;" + ("".join(styles))
            parts.append(f'<a href="{href_esc}" style="{a_style}">{esc}</a>')
        elif styles:
            parts.append(f'<span style="{"".join(styles)}">{esc}</span>')
        else:
            parts.append(esc)

    body_html = "".join(parts)
    tcol = text_color.name()
    css_align = "center" if (align & Qt.AlignmentFlag.AlignHCenter) else ("right" if (align & Qt.AlignmentFlag.AlignRight) else "left")
    root_style = f"color:{tcol}; text-align:{css_align}; font-weight:{base_w_css};"
    if b_ul:
        root_style += " text-decoration:underline;"
    doc.setHtml(f'<div style="{root_style}">{body_html}</div>')
    return doc


def paint_rich_text(
    painter: QPainter,
    rect: QRectF,
    text: str,
    font: QFont,
    text_color: QColor,
    link_color: QColor,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
    valign_center: bool = False,
    *,
    text_runs: Any = None,
    base_bold: bool | None = None,
    base_underline: bool | None = None,
    base_typewriter: bool | None = None,
) -> None:
    """Paint multi-line wrapped text with inline styles and underlined hyperlinks inside `rect`."""
    if not text:
        return
    doc = build_link_text_document(
        text,
        font,
        text_color,
        link_color,
        rect.width(),
        align=align,
        text_runs=text_runs,
        base_bold=base_bold,
        base_underline=base_underline,
        base_typewriter=base_typewriter,
    )
    doc_h = doc.size().height()
    dy = max(0.0, (rect.height() - doc_h) * 0.5) if valign_center else 0.0
    painter.save()
    painter.setClipRect(rect)
    painter.translate(rect.left(), rect.top() + dy)
    doc.drawContents(painter)
    painter.restore()


def hit_test_hyperlink(
    rect: QRectF,
    local_pos: QPointF,
    text: str,
    font: QFont,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
    valign_center: bool = False,
    *,
    text_runs: Any = None,
) -> str | None:
    """Return normalized URL if `local_pos` lands on a rendered hyperlink inside `rect`."""
    if not text or not rect.contains(local_pos) or not extract_urls(text):
        return None
    doc = build_link_text_document(
        text, font, QColor("#0F172A"), QColor("#1A73E8"), rect.width(), align=align, text_runs=text_runs
    )
    doc_h = doc.size().height()
    dy = max(0.0, (rect.height() - doc_h) * 0.5) if valign_center else 0.0
    rel = QPointF(local_pos.x() - rect.left(), local_pos.y() - (rect.top() + dy))
    if rel.y() < 0 or rel.y() > doc_h + 4.0:
        return None
    anchor = doc.documentLayout().anchorAt(rel)
    return anchor if anchor else None


def shape_text_inner_rect(content_rect: QRectF, shape_type: str) -> QRectF:
    """Usable inscribed text rectangle inside a rect or ellipse geometry."""
    if shape_type == "ellipse":
        # Inscribed rectangle inside an ellipse (~72% width/height) with clean padding
        mx = max(16.0, content_rect.width() * 0.16)
        my = max(12.0, content_rect.height() * 0.16)
        return content_rect.adjusted(mx, my, -mx, -my)
    return content_rect.adjusted(14.0, 10.0, -14.0, -10.0)


def compute_shape_autofit_size(
    text: str,
    font_size: int,
    cur_w: float,
    cur_h: float,
    shape_type: str = "rect",
    *,
    bold: bool = False,
    typewriter: bool = False,
) -> tuple[float, float]:
    """Auto-expand geometry to fit typed text: wrap lines first -> grow vertically, then horizontally."""
    w = max(80.0, float(cur_w))
    h = max(48.0, float(cur_h))
    if not text.strip():
        return w, h

    font = build_text_font(
        font_size, bold=bold, typewriter=typewriter, default_weight=QFont.Weight.Medium
    )
    fm = QFontMetricsF(font)

    pad_x = max(32.0, w * 0.32) if shape_type == "ellipse" else 28.0
    pad_y = max(24.0, h * 0.32) if shape_type == "ellipse" else 20.0

    # Measure required vertical height when wrapped at current width
    def _measure_h(target_w: float) -> float:
        px = max(32.0, target_w * 0.32) if shape_type == "ellipse" else 28.0
        inner_w = max(36.0, target_w - px)
        doc = QTextDocument()
        doc.setDocumentMargin(0.0)
        doc.setDefaultFont(font)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(opt)
        doc.setTextWidth(inner_w)
        doc.setPlainText(text)
        return doc.size().height()

    # Step 1: wrap text at current width -> grow vertically first!
    req_h = _measure_h(w)
    needed_h = req_h / 0.68 if shape_type == "ellipse" else (req_h + pad_y)
    if needed_h > h:
        h = needed_h

    # Step 2: if vertical growth makes geometry overly tall/narrow, expand horizontally too
    max_ratio = 0.85 if shape_type == "ellipse" else 0.92
    longest_word = max((fm.horizontalAdvance(tok) for tok in re.split(r"\s+", text) if tok), default=0.0)
    min_w_for_word = longest_word / 0.68 + 12.0 if shape_type == "ellipse" else longest_word + 34.0
    if min_w_for_word > w:
        w = min(640.0, min_w_for_word)
        req_h = _measure_h(w)
        h = max(cur_h, req_h / 0.68 if shape_type == "ellipse" else (req_h + pad_y))

    while h > w * max_ratio and w < 560.0:
        w = min(560.0, w + 36.0)
        req_h = _measure_h(w)
        h = max(cur_h, req_h / 0.68 if shape_type == "ellipse" else (req_h + pad_y))

    return round(w, 1), round(h, 1)


def compute_shape_fit_to_text_at_width(
    text: str,
    font_size: int,
    target_w: float,
    shape_type: str = "rect",
    min_w: float = 72.0,
    min_h: float = 40.0,
    *,
    bold: bool = False,
    typewriter: bool = False,
) -> tuple[float, float]:
    """Fit a geometry frame snugly to `text` at fixed `font_size`, respecting `target_w` as the wrap width.

    - Keeps `font_size` strictly unchanged (no text scaling).
    - Wraps text at `target_w` (ensuring at least the longest word fits).
    - Shrinks excess empty horizontal & vertical space so the bounding box hugs the text cleanly.
    """
    font = build_text_font(
        font_size, bold=bold, typewriter=typewriter, default_weight=QFont.Weight.Medium
    )
    fm = QFontMetricsF(font)
    lh = max(fm.lineSpacing(), fm.height(), 16.0)
    is_ellipse = shape_type == "ellipse"
    pad_x = 34.0
    pad_y = 24.0

    if not text.strip():
        return round(max(min_w, float(target_w)), 1), round(max(min_h, lh + pad_y), 1)

    # Ensure wrap width can at least hold the longest unbroken token
    longest_word = max((fm.horizontalAdvance(tok) for tok in re.split(r"\s+", text) if tok), default=0.0)
    min_inner_for_word = math.ceil(longest_word) + 6.0

    # Derive inner wrap width from user's dragged target_w
    raw_w = max(min_w, float(target_w))
    if is_ellipse:
        wrap_inner_w = max(min_inner_for_word, raw_w * 0.68)
    else:
        wrap_inner_w = max(min_inner_for_word, raw_w - pad_x)

    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    doc.setDefaultFont(font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(opt)
    doc.setTextWidth(wrap_inner_w)
    doc.setPlainText(text)

    # idealWidth() gives the tightest actual wrapped line width (<= wrap_inner_w)
    actual_inner_w = max(min_inner_for_word, math.ceil(float(doc.idealWidth())) + 4.0)
    actual_inner_h = max(math.ceil(lh), math.ceil(float(doc.size().height())))

    if is_ellipse:
        fit_w = max(min_w, math.ceil(actual_inner_w / 0.68) + 8.0)
        fit_h = max(min_h, math.ceil(actual_inner_h / 0.68) + 8.0)
    else:
        fit_w = max(min_w, actual_inner_w + pad_x)
        fit_h = max(min_h, actual_inner_h + pad_y)
    return round(fit_w, 1), round(fit_h, 1)


def compute_textbox_autofit_size(
    text: str,
    font: QFont,
    min_w: float = 64.0,
    min_h: float = 34.0,
    *,
    text_runs: Any = None,
) -> tuple[float, float]:
    """Compute exact bounding box (width, height) for a TextBoxItem to fit typed text tightly without clipping."""
    fm = QFontMetricsF(font)
    lh = max(fm.lineSpacing(), fm.height(), 16.0)
    pad_x = 20.0  # 6px left + 6px right + 8px cursor/kerning buffer
    pad_y = 12.0  # 4px top + 4px bottom + 4px breathing room
    base_min_h = max(min_h, math.ceil(lh) + pad_y)
    if not text:
        return round(min_w, 1), round(base_min_h, 1)

    lines = text.split("\n")
    max_line_w = max((fm.horizontalAdvance(line) for line in lines), default=0.0)

    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    doc.setDefaultFont(font)
    doc.setTextWidth(-1.0)
    doc.setPlainText(text)
    if text_runs:
        apply_text_runs_to_qtextdocument(
            doc,
            text_runs,
            base_weight=QFont.Weight.Normal,
            base_bold=font.bold(),
            base_underline=font.underline(),
            base_typewriter=font.family().lower()
            in {resolve_typewriter_font_family().lower(), "american typewriter", "aleo", "courier new"},
        )

    content_w = max(max_line_w, float(doc.idealWidth()))
    content_h = max(len(lines) * lh, float(doc.size().height()))
    fit_w = max(min_w, math.ceil(content_w) + pad_x)
    fit_h = max(base_min_h, math.ceil(content_h) + pad_y)
    return round(fit_w, 1), round(fit_h, 1)


def compute_textbox_wrapped_size(
    text: str,
    font: QFont,
    target_w: float,
    min_w: float = 48.0,
    min_h: float = 34.0,
    *,
    text_runs: Any = None,
) -> tuple[float, float]:
    """Compute bounding box (width, height) for a TextBoxItem wrapped to `target_w` so text never clips."""
    fm = QFontMetricsF(font)
    lh = max(fm.lineSpacing(), fm.height(), 16.0)
    pad_x = 12.0  # matches TextBoxItem.paint() r.adjusted(6, 4, -6, -4)
    pad_y = 12.0  # 4px top + 4px bottom + 4px descender/diacritic cushion
    box_w = max(min_w, float(target_w))
    base_min_h = max(min_h, math.ceil(lh) + pad_y)
    if not text:
        return round(box_w, 1), round(base_min_h, 1)

    inner_w = max(16.0, box_w - pad_x)
    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    doc.setDefaultFont(font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(opt)
    doc.setTextWidth(inner_w)
    doc.setPlainText(text)
    if text_runs:
        apply_text_runs_to_qtextdocument(
            doc,
            text_runs,
            base_weight=QFont.Weight.Normal,
            base_bold=font.bold(),
            base_underline=font.underline(),
            base_typewriter=font.family().lower()
            in {resolve_typewriter_font_family().lower(), "american typewriter", "aleo", "courier new"},
        )

    doc_h = float(doc.size().height())
    line_count = max(
        1,
        sum(max(1, doc.findBlockByNumber(i).layout().lineCount()) for i in range(doc.blockCount())),
    )
    content_h = max(doc_h, line_count * lh)
    fit_h = max(base_min_h, math.ceil(content_h) + pad_y)
    return round(box_w, 1), round(fit_h, 1)


def compute_callout_autofit_size(
    text: str,
    font_size: int,
    min_w: float = 160.0,
    min_h: float = 48.0,
    max_single_line_w: float = 440.0,
    *,
    bold: bool = False,
    typewriter: bool = False,
) -> tuple[float, float]:
    """Compute bounding box (box_w, box_h) for a CalloutItem so typed notes never clip."""
    font = build_text_font(
        font_size, bold=bold, typewriter=typewriter, default_weight=QFont.Weight.Medium
    )
    fm = QFontMetricsF(font)
    lh = max(fm.lineSpacing(), fm.height(), 14.0)
    pad_x = 26.0
    pad_y = 16.0
    if not text:
        return round(min_w, 1), round(max(min_h, lh + pad_y), 1)

    lines = text.split("\n")
    raw_w = max((fm.horizontalAdvance(line) for line in lines), default=0.0) + pad_x
    box_w = max(min_w, min(max_single_line_w, math.ceil(raw_w)))

    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    doc.setDefaultFont(font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(opt)
    doc.setTextWidth(max(40.0, box_w - pad_x + 4.0))
    doc.setPlainText(text)
    box_h = max(min_h, math.ceil(doc.size().height()) + pad_y)
    return round(box_w, 1), round(box_h, 1)


def compute_sticky_autofit_height(
    text: str,
    font_size: int,
    width: float,
    min_h: float = 180.0,
    *,
    bold: bool = False,
    typewriter: bool = False,
) -> float:
    """Expand StickyNoteItem height vertically when multi-line note text grows beyond current height."""
    if not text:
        return round(min_h, 1)
    font = build_text_font(font_size, bold=bold, typewriter=typewriter)
    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    doc.setDefaultFont(font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(opt)
    doc.setTextWidth(max(40.0, float(width) - 28.0))
    doc.setPlainText(text)
    return round(max(min_h, math.ceil(doc.size().height()) + 36.0), 1)


def compute_smart_adaptive_font_size(
    text: str,
    base_font_size: int,
    inner_rect: QRectF,
    scale_hint: float = 1.0,
    *,
    bold: bool = False,
    typewriter: bool = False,
) -> int:
    """Compute smart-adaptive font size so text reflows and scales smoothly inside `inner_rect`."""
    if not text.strip():
        return max(8, int(base_font_size))
    iw = max(24.0, inner_rect.width())
    ih = max(18.0, inner_rect.height())

    # Target size adapts gently with user's manual scale ratio, bounded [9..56]
    target = max(9, min(56, int(round(base_font_size * max(0.55, min(2.8, scale_hint))))))

    def _fits(sz: int) -> bool:
        f = build_text_font(
            sz, bold=bold, typewriter=typewriter, default_weight=QFont.Weight.Medium
        )
        doc = QTextDocument()
        doc.setDocumentMargin(0.0)
        doc.setDefaultFont(f)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(opt)
        doc.setTextWidth(iw)
        doc.setPlainText(text)
        return doc.size().height() <= ih + 2.0

    sz = target
    while sz > 8 and not _fits(sz):
        sz -= 1
    return sz


def cardinal_port_point_for_model(model: BoardItem, port: str) -> QPointF:
    """Return scene coordinate of cardinal port ('top', 'left', 'bottom', 'right') on `model`."""
    r = model.bounding_rect()
    cx = (r[0] + r[2]) * 0.5
    cy = (r[1] + r[3]) * 0.5
    if port == "top":
        return QPointF(cx, r[1])
    if port == "bottom":
        return QPointF(cx, r[3])
    if port == "left":
        return QPointF(r[0], cy)
    if port == "right":
        return QPointF(r[2], cy)
    return QPointF(cx, cy)


def build_mindmap_bezier_path(
    p1: QPointF,
    p2: QPointF,
    start_port: str = "",
    end_port: str = "",
) -> tuple[QPainterPath, QPointF, QPointF]:
    """Build a smooth cubic Bezier curve between two cardinal ports, returning (path, c1, c2)."""
    dist = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
    ctrl_len = max(42.0, min(220.0, dist * 0.45))

    n1 = PORT_NORMALS.get(start_port)
    if n1 is None:
        n1 = QPointF(1.0 if p2.x() >= p1.x() else -1.0, 0.0)
    n2 = PORT_NORMALS.get(end_port)
    if n2 is None:
        n2 = QPointF(-1.0 if p2.x() >= p1.x() else 1.0, 0.0)

    c1 = QPointF(p1.x() + n1.x() * ctrl_len, p1.y() + n1.y() * ctrl_len)
    c2 = QPointF(p2.x() + n2.x() * ctrl_len, p2.y() + n2.y() * ctrl_len)
    path = QPainterPath(p1)
    path.cubicTo(c1, c2, p2)
    return path, c1, c2


def build_revcloud_path(rect: QRectF, arc_radius: float = 16.0) -> QPainterPath:
    """Build an architectural scalloped revision cloud around `rect`."""
    path = QPainterPath()
    w = max(rect.width(), 20.0)
    h = max(rect.height(), 20.0)
    r = max(8.0, min(arc_radius, min(w, h) * 0.25))

    def _scalloped_edge(p1: QPointF, p2: QPointF, start_new: bool) -> None:
        dx = p2.x() - p1.x()
        dy = p2.y() - p1.y()
        dist = math.hypot(dx, dy)
        if dist < 1e-3:
            return
        count = max(1, int(round(dist / (r * 1.75))))
        # Outward normal (assuming clockwise rect traversal: top->right->bottom->left)
        nx = dy / dist
        ny = -dx / dist
        bulge = r * 0.65
        if start_new:
            path.moveTo(p1)
        for i in range(count):
            t0 = i / count
            t1 = (i + 1) / count
            tm = (t0 + t1) * 0.5
            ex = p1.x() + dx * t1
            ey = p1.y() + dy * t1
            cx = p1.x() + dx * tm + nx * bulge
            cy = p1.y() + dy * tm + ny * bulge
            path.quadTo(QPointF(cx, cy), QPointF(ex, ey))

    tl = rect.topLeft()
    tr = rect.topRight()
    br = rect.bottomRight()
    bl = rect.bottomLeft()
    _scalloped_edge(tl, tr, True)
    _scalloped_edge(tr, br, False)
    _scalloped_edge(br, bl, False)
    _scalloped_edge(bl, tl, False)
    path.closeSubpath()
    return path


def build_arrow_head(p1: QPointF, p2: QPointF, size: float = 14.0) -> QPolygonF:
    angle = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
    spread = math.radians(26.0)
    left = QPointF(p2.x() - size * math.cos(angle - spread), p2.y() - size * math.sin(angle - spread))
    right = QPointF(p2.x() - size * math.cos(angle + spread), p2.y() - size * math.sin(angle + spread))
    return QPolygonF([p2, left, right])


class BaseBoardGraphicsItem(QGraphicsObject):
    """Base interactive canvas item with selection, resize, rotate, lock, and undo snapshots."""

    def __init__(self, model: BoardItem, board_scene: "BoardScene") -> None:
        super().__init__()
        self.model = model
        self.board_scene = board_scene
        self._active_handle: str | None = None
        self._drag_start_scene: QPointF | None = None
        self._before_snapshot: BoardItem | None = None
        self._resize_start_eff_fs: int | None = None
        self._resize_geometry_only: bool = False
        self._frame_children_before: list[tuple[str, BoardItem, QPointF]] = []
        self._drag_group: list[tuple["BaseBoardGraphicsItem", BoardItem, QPointF]] = []
        self._drag_started: bool = False
        self._ctrl_dup_armed: bool = False
        self._ctrl_dup_sources: list[BoardItem] = []
        self._ctrl_dup_active: list[tuple["BaseBoardGraphicsItem", BoardItem, QPointF]] = []
        self._crop_mode: bool = False
        self._hovered_connect_port: str | None = None
        self._highlight_connect_port: str | None = None
        self._pressed_url: str | None = None
        self._press_pos_local: QPointF | None = None
        self._inline_editing: bool = False

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.sync_from_model()

    @property
    def item_id(self) -> str:
        return self.model.id

    def supports_resize(self) -> bool:
        return self.model.kind not in ("stroke", "connector", "callout")

    def supports_rotate(self) -> bool:
        return self.model.kind not in ("stroke", "connector", "callout", "frame")

    def supports_crop(self) -> bool:
        return self.model.kind in ("image", "pdf_page")

    def supports_quick_connect(self) -> bool:
        if self.model.kind == "shape":
            return self.model.data.get("shape_type", "rect") in ("rect", "ellipse")
        return self.model.kind in ("sticky", "text")

    def set_highlight_connect_port(self, port: str | None) -> None:
        if self._highlight_connect_port != port:
            self._highlight_connect_port = port
            self.update()

    def set_crop_mode(self, enabled: bool) -> None:
        if not self.supports_crop():
            enabled = False
        self._crop_mode = enabled
        self.update()

    def is_crop_mode(self) -> bool:
        return self._crop_mode

    def sync_from_model(self) -> None:
        self.prepareGeometryChange()
        self.setPos(self.model.x, self.model.y)
        self.setZValue(self.model.z_index)
        self.setOpacity(max(0.05, min(1.0, float(self.model.opacity))))
        self.setTransformOriginPoint(self.model.width * 0.5, self.model.height * 0.5)
        self.setRotation(self.model.rotation)
        movable = not self.model.locked
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, movable)
        self.update()

    def content_rect(self) -> QRectF:
        return QRectF(0.0, 0.0, max(10.0, self.model.width), max(10.0, self.model.height))

    def boundingRect(self) -> QRectF:
        r = self.content_rect()
        margin = max(HANDLE_SIZE + 8.0, ROTATE_OFFSET + HANDLE_SIZE + 8.0, CONNECT_DOT_OFFSET + CONNECT_DOT_RADIUS + 10.0)
        return r.adjusted(-margin, -margin, margin, margin)

    def _view_zoom(self) -> float:
        views = self.board_scene.views()
        if views:
            z = float(views[0].transform().m11())
            if z > 0:
                return z
        return 1.0

    def shape(self) -> QPainterPath:
        """Exact collision shape: content_rect only when unselected (no phantom 55px halo stealing neighbor clicks!)."""
        path = QPainterPath()
        path.addRect(self.content_rect())
        if self.isSelected() and not self.model.locked:
            zoom = max(0.2, self._view_zoom())
            h_pad = max(4.5, 9.0 / zoom)
            for rect in self._handle_rects().values():
                path.addRect(rect.adjusted(-h_pad, -h_pad, h_pad, h_pad))
            c_pad = max(5.0, 10.0 / zoom)
            for rect in self.connect_dot_rects().values():
                path.addRect(rect.adjusted(-c_pad, -c_pad, c_pad, c_pad))
        return path

    def _handle_rects(self) -> dict[str, QRectF]:
        r = self.content_rect()
        hs = HANDLE_SIZE
        hh = hs * 0.5
        handles: dict[str, QRectF] = {}
        if self.supports_resize():
            pts = {
                "tl": r.topLeft(),
                "tm": QPointF(r.center().x(), r.top()),
                "tr": r.topRight(),
                "mr": QPointF(r.right(), r.center().y()),
                "br": r.bottomRight(),
                "bm": QPointF(r.center().x(), r.bottom()),
                "bl": r.bottomLeft(),
                "ml": QPointF(r.left(), r.center().y()),
            }
            for k, pt in pts.items():
                handles[k] = QRectF(pt.x() - hh, pt.y() - hh, hs, hs)
        if self.supports_rotate() and not self._crop_mode:
            rot_pt = QPointF(r.center().x(), r.top() - ROTATE_OFFSET)
            handles["rot"] = QRectF(rot_pt.x() - hh - 1, rot_pt.y() - hh - 1, hs + 2, hs + 2)
        return handles

    def connect_dot_rects(self) -> dict[str, QRectF]:
        """Return 4 outer circular Quick-Connect dots at cardinal anchors 1=Top, 2=Left, 3=Bottom, 4=Right."""
        if not self.supports_quick_connect() or self._crop_mode:
            return {}
        r = self.content_rect()
        d = CONNECT_DOT_RADIUS * 2.0
        off = CONNECT_DOT_OFFSET
        centers = {
            "top": QPointF(r.center().x(), r.top() - off),
            "left": QPointF(r.left() - off, r.center().y()),
            "bottom": QPointF(r.center().x(), r.bottom() + off),
            "right": QPointF(r.right() + off, r.center().y()),
        }
        return {k: QRectF(pt.x() - CONNECT_DOT_RADIUS, pt.y() - CONNECT_DOT_RADIUS, d, d) for k, pt in centers.items()}

    def _hit_connect_dot(self, local_pos: QPointF) -> str | None:
        if not self.isSelected() or self.model.locked or self._crop_mode:
            return None
        pad = max(5.0, 10.0 / max(0.2, self._view_zoom()))
        for port, rect in self.connect_dot_rects().items():
            if rect.adjusted(-pad, -pad, pad, pad).contains(local_pos):
                return port
        return None

    def _hit_handle(self, local_pos: QPointF) -> str | None:
        if not self.isSelected() or self.model.locked:
            return None
        pad = max(4.5, 9.0 / max(0.2, self._view_zoom()))
        best_name: str | None = None
        best_dist = float("inf")
        for name, rect in self._handle_rects().items():
            if rect.adjusted(-pad, -pad, pad, pad).contains(local_pos):
                c = rect.center()
                d = math.hypot(local_pos.x() - c.x(), local_pos.y() - c.y())
                if d < best_dist:
                    best_dist = d
                    best_name = name
        return best_name

    # --- Hyperlink hooks (overridden by text-bearing items) ---

    def _hyperlink_spec(self) -> tuple[str, QRectF, QFont, Qt.AlignmentFlag, bool] | None:
        return None

    def item_urls(self) -> list[str]:
        spec = self._hyperlink_spec()
        if not spec:
            return []
        return extract_urls(spec[0])

    def _url_at_local_pos(self, local_pos: QPointF) -> str | None:
        spec = self._hyperlink_spec()
        if not spec:
            return None
        text, rect, font, align, valign_center = spec
        return hit_test_hyperlink(rect, local_pos, text, font, align=align, valign_center=valign_center)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            pos = self.pos()
            self.model.x = float(pos.x())
            self.model.y = float(pos.y())
            self.board_scene.update_connectors_for(self.item_id)
        elif change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self.prepareGeometryChange()
            if not bool(value):
                self._crop_mode = False
                self._hovered_connect_port = None
        return super().itemChange(change, value)

    def hoverMoveEvent(self, event) -> None:
        port = self._hit_connect_dot(event.pos())
        if port != self._hovered_connect_port:
            self._hovered_connect_port = port
            self.update()
        if port is not None:
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.setToolTip("Drag to connect (Mindmap)")
            super().hoverMoveEvent(event)
            return

        h = self._hit_handle(event.pos())
        if h == "rot":
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.setToolTip("")
        elif h in ("tl", "br"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            self.setToolTip("Drag to scale (Hold Shift: resize geometry only, keep font size)" if isinstance(self, ShapeGraphicsItem) and self.supports_text() else "")
        elif h in ("tr", "bl"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
            self.setToolTip("Drag to scale (Hold Shift: resize geometry only, keep font size)" if isinstance(self, ShapeGraphicsItem) and self.supports_text() else "")
        elif h in ("tm", "bm"):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
            self.setToolTip("Drag to scale (Hold Shift: resize geometry only, keep font size)" if isinstance(self, ShapeGraphicsItem) and self.supports_text() else "")
        elif h in ("ml", "mr"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self.setToolTip("Drag to scale (Hold Shift: resize geometry only, keep font size)" if isinstance(self, ShapeGraphicsItem) and self.supports_text() else "")
        else:
            url = self._url_at_local_pos(event.pos())
            if url:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                self.setToolTip(f"Open link: {url}")
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.setToolTip("")
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        if self._hovered_connect_port is not None:
            self._hovered_connect_port = None
            self.update()
        super().hoverLeaveEvent(event)

    def _view_snap_threshold(self) -> float:
        views = self.board_scene.views()
        zoom = float(views[0].transform().m11()) if views else 1.0
        return 8.5 / max(0.15, zoom)

    def _combined_bounding_rect(self, models: list[BoardItem], dx: float, dy: float) -> QRectF:
        rects = [m.bounding_rect() for m in models]
        min_x = min(r[0] for r in rects) + dx
        min_y = min(r[1] for r in rects) + dy
        max_x = max(r[2] for r in rects) + dx
        max_y = max(r[3] for r in rects) + dy
        return QRectF(min_x, min_y, max(1.0, max_x - min_x), max(1.0, max_y - min_y))

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self._pressed_url = None
        self._press_pos_local = event.pos()
        if event.button() == Qt.MouseButton.LeftButton:
            # 1. Check 4 outer Quick-Connect dots first!
            port = self._hit_connect_dot(event.pos())
            if port is not None:
                views = self.board_scene.views()
                if views and hasattr(views[0], "begin_quick_connect"):
                    views[0].begin_quick_connect(self, port)
                    event.accept()
                    return

            # 2. Check existing 8 resize handles & rotate handle
            h = self._hit_handle(event.pos())
            if h is not None:
                self._active_handle = h
                self._drag_start_scene = event.scenePos()
                self._before_snapshot = copy.deepcopy(self.model)
                self._resize_geometry_only = False
                if isinstance(self, ShapeGraphicsItem) and self.supports_text():
                    self._resize_start_eff_fs = self._adaptive_font()[0].pointSize()
                else:
                    self._resize_start_eff_fs = None
                event.accept()
                return

            # 3. Record clickable hyperlink under cursor (opened on clean release without drag)
            self._pressed_url = self._url_at_local_pos(event.pos())

            if not self.model.locked:
                ctrl_held = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                if ctrl_held:
                    # Arm Ctrl+Drag Duplicate (if released <4px, fall back to Ctrl+Click multi-select!)
                    self._ctrl_dup_armed = True
                    self._ctrl_dup_active = []
                    self._drag_start_scene = event.scenePos()
                    selected = [g for g in self.board_scene.selected_board_items() if not g.model.locked]
                    if self.isSelected() and selected:
                        self._ctrl_dup_sources = [copy.deepcopy(g.model) for g in selected]
                    else:
                        self._ctrl_dup_sources = [copy.deepcopy(self.model)]
                    event.accept()
                    return

                super().mousePressEvent(event)
                self._drag_started = False
                self._drag_start_scene = event.scenePos()
                self._before_snapshot = copy.deepcopy(self.model)
                self._capture_drag_group()
                return
        super().mousePressEvent(event)

    def _capture_drag_group(self) -> None:
        """Capture all unlocked selected items (plus contained frame children) for aligned dragging."""
        self._drag_group = []
        seen: set[str] = set()
        selected = [g for g in self.board_scene.selected_board_items() if not g.model.locked]
        if not any(g.item_id == self.item_id for g in selected):
            selected.append(self)

        for g in selected:
            if g.item_id not in seen:
                seen.add(g.item_id)
                self._drag_group.append((g, copy.deepcopy(g.model), g.pos()))
            if g.model.kind == "frame":
                frect = QRectF(g.model.x, g.model.y, g.model.width, g.model.height)
                for gid, child in self.board_scene.graphics_items.items():
                    if gid in seen or child.model.kind == "frame" or child.model.locked:
                        continue
                    r = child.model.bounding_rect()
                    center = QPointF((r[0] + r[2]) * 0.5, (r[1] + r[3]) * 0.5)
                    if frect.contains(center):
                        seen.add(gid)
                        self._drag_group.append((child, copy.deepcopy(child.model), child.pos()))

    def _spawn_ctrl_duplicates(self) -> None:
        base_z = self.board_scene.document.next_z_index()
        self._ctrl_dup_active = []
        id_map: dict[str, str] = {}
        clones: list[BoardItem] = []
        for idx, src_model in enumerate(self._ctrl_dup_sources):
            cloned = src_model.clone(new_uuid=True)
            cloned.locked = False
            cloned.z_index = (
                self.board_scene.document.next_z_index(is_frame=True)
                if cloned.kind == "frame"
                else base_z + idx * 0.1
            )
            id_map[src_model.id] = cloned.id
            clones.append(cloned)

        # Preserve live mindmap connections when both endpoints were duplicated together
        for src_model, cloned in zip(self._ctrl_dup_sources, clones):
            if cloned.kind == "connector":
                orig_s = str(src_model.data.get("start_item_id", ""))
                orig_e = str(src_model.data.get("end_item_id", ""))
                cloned.data["start_item_id"] = id_map.get(orig_s, "")
                cloned.data["end_item_id"] = id_map.get(orig_e, "")

        for cloned in clones:
            gitem = create_graphics_item(cloned, self.board_scene)
            self.board_scene.addItem(gitem)
            self._ctrl_dup_active.append((gitem, copy.deepcopy(cloned), gitem.pos()))

    def _apply_aligned_drag(
        self,
        group: list[tuple["BaseBoardGraphicsItem", BoardItem, QPointF]],
        delta: QPointF,
        moving_ids: set[str],
        alt_free: bool,
    ) -> None:
        if not group:
            return
        dx, dy = delta.x(), delta.y()
        non_conn_snaps = [snap for g, snap, _ in group if g.model.kind != "connector"]
        snap_models = non_conn_snaps if non_conn_snaps else [snap for _, snap, _ in group]

        if not alt_free:
            proposed = self._combined_bounding_rect(snap_models, dx, dy)
            snap_dx, snap_dy, guides = self.board_scene.compute_alignment_snap(
                moving_ids, proposed, threshold=self._view_snap_threshold()
            )
            dx += snap_dx
            dy += snap_dy
            self.board_scene.set_alignment_guides(guides)
        else:
            self.board_scene.clear_alignment_guides()

        # Pass 1: move all non-connector items (shapes, stickies, text, callouts, images, frames)
        moved_non_conn_map: dict[str, BoardItem] = {}
        connectors_in_group: list[tuple["BaseBoardGraphicsItem", BoardItem]] = []
        for gitem, snap, start_pos in group:
            if gitem.model.kind == "connector":
                connectors_in_group.append((gitem, snap))
            elif gitem.model.kind == "callout":
                tp = snap.data.get("target_pt", [snap.x, snap.y])
                bp = snap.data.get("box_pt", [snap.x + 120.0, snap.y - 70.0])
                gitem.model.data["target_pt"] = [tp[0] + dx, tp[1] + dy]
                gitem.model.data["box_pt"] = [bp[0] + dx, bp[1] + dy]
                gitem.model.x = snap.x + dx
                gitem.model.y = snap.y + dy
                gitem.sync_from_model()
                moved_non_conn_map[gitem.item_id] = gitem.model
            else:
                gitem.setPos(start_pos.x() + dx, start_pos.y() + dy)
                moved_non_conn_map[gitem.item_id] = gitem.model

        # Pass 2: update selected connectors WITHOUT calling setPos(dx, dy) (prevents 2x detachment!)
        for gitem, snap in connectors_in_group:
            if gitem.pos().x() != 0.0 or gitem.pos().y() != 0.0:
                gitem.setPos(0.0, 0.0)
            s_id = str(gitem.model.data.get("start_item_id", ""))
            e_id = str(gitem.model.data.get("end_item_id", ""))
            s_port = str(gitem.model.data.get("start_port", ""))
            e_port = str(gitem.model.data.get("end_port", ""))

            # Start endpoint: follow anchored node if present, else translate free endpoint
            s_model = moved_non_conn_map.get(s_id) or (self.board_scene.document.get_item(s_id) if s_id else None)
            if s_model is not None and not s_model.deleted:
                pt = cardinal_port_point_for_model(s_model, s_port)
                gitem.model.data["start_pt"] = [pt.x(), pt.y()]
            else:
                sp = snap.data.get("start_pt", [snap.x, snap.y])
                gitem.model.data["start_pt"] = [float(sp[0]) + dx, float(sp[1]) + dy]

            # End endpoint: follow anchored node if present, else translate free endpoint
            e_model = moved_non_conn_map.get(e_id) or (self.board_scene.document.get_item(e_id) if e_id else None)
            if e_model is not None and not e_model.deleted:
                pt = cardinal_port_point_for_model(e_model, e_port)
                gitem.model.data["end_pt"] = [pt.x(), pt.y()]
            else:
                ep = snap.data.get("end_pt", [snap.x + 150.0, snap.y + 60.0])
                gitem.model.data["end_pt"] = [float(ep[0]) + dx, float(ep[1]) + dy]

            gitem.prepareGeometryChange()
            gitem.update()

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self._active_handle is not None and self._before_snapshot is not None:
            self._handle_transform_drag(event)
            event.accept()
            return

        if self._ctrl_dup_armed and self._drag_start_scene is not None:
            delta = event.scenePos() - self._drag_start_scene
            if not self._ctrl_dup_active:
                if math.hypot(delta.x(), delta.y()) < 3.5:
                    event.accept()
                    return
                self._spawn_ctrl_duplicates()
            alt_free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            moving_ids = {g.item_id for g, _, _ in self._ctrl_dup_active}
            self._apply_aligned_drag(self._ctrl_dup_active, delta, moving_ids, alt_free)
            event.accept()
            return

        if self._drag_group and self._drag_start_scene is not None and not self.model.locked:
            delta = event.scenePos() - self._drag_start_scene
            if not self._drag_started:
                views = self.board_scene.views()
                zoom = max(0.25, float(views[0].transform().m11())) if views else 1.0
                if math.hypot(delta.x(), delta.y()) * zoom < 4.0:
                    event.accept()
                    return
                self._drag_started = True
            alt_free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            moving_ids = {g.item_id for g, _, _ in self._drag_group}
            self._apply_aligned_drag(self._drag_group, delta, moving_ids, alt_free)
            event.accept()
            return

        super().mouseMoveEvent(event)

    def begin_handle_drag(self, handle: str, scene_pos: QPointF) -> None:
        """Start a resize, crop, or rotate drag from `handle` at `scene_pos`."""
        self._active_handle = handle
        self._drag_start_scene = QPointF(scene_pos)
        self._before_snapshot = copy.deepcopy(self.model)
        self._resize_geometry_only = False
        if isinstance(self, ShapeGraphicsItem) and self.supports_text():
            self._resize_start_eff_fs = self._adaptive_font()[0].pointSize()
        else:
            self._resize_start_eff_fs = None

    def _handle_transform_drag(self, event: QGraphicsSceneMouseEvent) -> None:
        self.update_handle_drag(event.scenePos(), event.modifiers())

    def update_handle_drag(self, scene_pos: QPointF, modifiers: Qt.KeyboardModifier) -> None:
        snap = self._before_snapshot
        if snap is None:
            return
        h = self._active_handle

        if h == "rot":
            center_scene = self.mapToScene(QPointF(snap.width * 0.5, snap.height * 0.5))
            vec = scene_pos - center_scene
            ang = math.degrees(math.atan2(vec.y(), vec.x())) + 90.0
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                ang = round(ang / 15.0) * 15.0
            self.model.rotation = ang % 360.0
            self.sync_from_model()
            return

        # Resize or Crop in item-local coordinates
        delta_scene = scene_pos - (self._drag_start_scene or scene_pos)
        rad = math.radians(-snap.rotation)
        dx = delta_scene.x() * math.cos(rad) - delta_scene.y() * math.sin(rad)
        dy = delta_scene.x() * math.sin(rad) + delta_scene.y() * math.cos(rad)

        if self._crop_mode and self.supports_crop():
            crop = list(snap.data.get("crop", [0.0, 0.0, 1.0, 1.0]))
            cx, cy, cw, ch = float(crop[0]), float(crop[1]), float(crop[2]), float(crop[3])
            scale_x = cw / max(snap.width, 1.0)
            scale_y = ch / max(snap.height, 1.0)
            new_x, new_y, new_w, new_h = snap.x, snap.y, snap.width, snap.height
            if "l" in (h or ""):
                d_norm = max(-cx, min(cw - 0.08, dx * scale_x))
                cx += d_norm
                cw -= d_norm
                shift_px = d_norm / scale_x
                new_x += shift_px
                new_w -= shift_px
            if "r" in (h or ""):
                d_norm = max(-(cw - 0.08), min(1.0 - (cx + cw), dx * scale_x))
                cw += d_norm
                new_w += d_norm / scale_x
            if "t" in (h or ""):
                d_norm = max(-cy, min(ch - 0.08, dy * scale_y))
                cy += d_norm
                ch -= d_norm
                shift_px = d_norm / scale_y
                new_y += shift_px
                new_h -= shift_px
            if "b" in (h or ""):
                d_norm = max(-(ch - 0.08), min(1.0 - (cy + ch), dy * scale_y))
                ch += d_norm
                new_h += d_norm / scale_y
            self.model.x = new_x
            self.model.y = new_y
            self.model.width = max(24.0, new_w)
            self.model.height = max(24.0, new_h)
            self.model.data["crop"] = [round(cx, 5), round(cy, 5), round(cw, 5), round(ch, 5)]
            self.sync_from_model()
            return

        min_size = 24.0
        new_x, new_y, new_w, new_h = snap.x, snap.y, snap.width, snap.height
        shift_held = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        keep_aspect = (
            self.model.kind in ("image", "pdf_page")
            and h in ("tl", "tr", "bl", "br")
            and not shift_held
        )
        aspect = snap.width / max(snap.height, 1.0)

        if "r" in (h or ""):
            new_w = max(min_size, snap.width + dx)
        if "b" in (h or ""):
            new_h = max(min_size, snap.height + dy)
        if "l" in (h or ""):
            new_w = max(min_size, snap.width - dx)
            new_x = snap.x + (snap.width - new_w)
        if "t" in (h or ""):
            new_h = max(min_size, snap.height - dy)
            new_y = snap.y + (snap.height - new_h)

        if keep_aspect:
            if abs(dx) >= abs(dy):
                new_h = max(min_size, new_w / aspect)
                if "t" in (h or ""):
                    new_y = snap.y + (snap.height - new_h)
            else:
                new_w = max(min_size, new_h * aspect)
                if "l" in (h or ""):
                    new_x = snap.x + (snap.width - new_w)

        # Smart bounding-box alignment snapping while scaling/resizing (hold Alt to disable)
        alt_free = bool(modifiers & Qt.KeyboardModifier.AltModifier)
        if not alt_free and abs(snap.rotation % 360.0) < 0.5:
            active_edges = {c for c in ("l", "r", "t", "b") if c in (h or "")}
            snap_dx, snap_dy, guides = self.board_scene.compute_resize_snap(
                self.item_id,
                QRectF(new_x, new_y, new_w, new_h),
                active_edges,
                threshold=self._view_snap_threshold(),
            )
            has_x = any(g[0] == "v" for g in guides)
            has_y = any(g[0] == "h" for g in guides)

            if keep_aspect and (has_x or has_y):
                # Snap along the closer axis and preserve exact aspect ratio from the opposite corner
                use_x = has_x and (not has_y or abs(snap_dx) <= abs(snap_dy))
                if use_x:
                    if "r" in active_edges:
                        new_w = max(min_size, new_w + snap_dx)
                    elif "l" in active_edges:
                        old_r = new_x + new_w
                        new_w = max(min_size, old_r - (new_x + snap_dx))
                        new_x = old_r - new_w
                    new_h = max(min_size, new_w / aspect)
                    if "t" in active_edges:
                        new_y = snap.y + (snap.height - new_h)
                    guides = [g for g in guides if g[0] == "v"]
                else:
                    if "b" in active_edges:
                        new_h = max(min_size, new_h + snap_dy)
                    elif "t" in active_edges:
                        old_b = new_y + new_h
                        new_h = max(min_size, old_b - (new_y + snap_dy))
                        new_y = old_b - new_h
                    new_w = max(min_size, new_h * aspect)
                    if "l" in active_edges:
                        new_x = snap.x + (snap.width - new_w)
                    guides = [g for g in guides if g[0] == "h"]
            elif has_x or has_y:
                if has_x:
                    if "r" in active_edges:
                        new_w = max(min_size, new_w + snap_dx)
                    elif "l" in active_edges:
                        old_r = new_x + new_w
                        new_w = max(min_size, old_r - (new_x + snap_dx))
                        new_x = old_r - new_w
                if has_y:
                    if "b" in active_edges:
                        new_h = max(min_size, new_h + snap_dy)
                    elif "t" in active_edges:
                        old_b = new_y + new_h
                        new_h = max(min_size, old_b - (new_y + snap_dy))
                        new_y = old_b - new_h
            self.board_scene.set_alignment_guides(guides)
        else:
            self.board_scene.clear_alignment_guides()

        if isinstance(self, TextBoxItem):
            if new_w < 48.0:
                if "l" in (h or ""):
                    new_x = (new_x + new_w) - 48.0
                new_w = 48.0
            text = str(self.model.data.get("text", ""))
            _, req_h = compute_textbox_wrapped_size(text, self._text_font(), new_w)
            if h in ("ml", "mr", "l", "r"):
                new_h = req_h
                new_y = snap.y
            elif new_h < req_h:
                if "t" in (h or ""):
                    new_y = (new_y + new_h) - req_h
                new_h = req_h
            self.model.data["fixed_width"] = True

        self.model.x = new_x
        self.model.y = new_y
        self.model.width = new_w
        self.model.height = new_h

        # Shift+Drag on text-bearing Shapes = Geometry-only resize (keep current font size fixed, reflow only)
        self._resize_geometry_only = shift_held
        if isinstance(self, ShapeGraphicsItem) and self.supports_text():
            if shift_held:
                if self._resize_start_eff_fs is not None:
                    self.model.data["font_size"] = self._resize_start_eff_fs
                self.model.data["text_ref_w"] = float(new_w)
                self.model.data["text_ref_h"] = float(new_h)
            else:
                if "font_size" in snap.data:
                    self.model.data["font_size"] = snap.data["font_size"]
                else:
                    self.model.data.pop("font_size", None)
                if "text_ref_w" in snap.data:
                    self.model.data["text_ref_w"] = snap.data["text_ref_w"]
                else:
                    self.model.data.pop("text_ref_w", None)
                if "text_ref_h" in snap.data:
                    self.model.data["text_ref_h"] = snap.data["text_ref_h"]
                else:
                    self.model.data.pop("text_ref_h", None)

        self.sync_from_model()
        self.board_scene.update_connectors_for(self.item_id)

    def _on_resize_finished(self, handle: str) -> None:
        """Hook for subclasses (e.g., ShapeGraphicsItem with manual font size) to refit frame after resize."""

    def finish_handle_drag(self, modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> bool:
        """Finish active resize/crop/rotate drag, commit Undo command, and clear alignment guides."""
        self.board_scene.clear_alignment_guides()
        if self._active_handle is None or self._before_snapshot is None:
            return False
        handle = self._active_handle
        before = self._before_snapshot
        geom_only = self._resize_geometry_only or bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        self._active_handle = None
        self._before_snapshot = None
        self._resize_start_eff_fs = None
        self._resize_geometry_only = False
        self._drag_start_scene = None
        if handle not in ("rot", "rotate") and not geom_only:
            self._on_resize_finished(handle)
        after = copy.deepcopy(self.model)
        if before.to_dict() != after.to_dict():
            self.board_scene.push_modify_command([before], [after], "Transform Item")
        return True

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self.board_scene.clear_alignment_guides()

        pressed_url = self._pressed_url
        press_local = self._press_pos_local
        self._pressed_url = None
        self._press_pos_local = None

        if self._active_handle is not None and self._before_snapshot is not None:
            self.finish_handle_drag(event.modifiers())
            event.accept()
            return

        if self._ctrl_dup_armed:
            self._ctrl_dup_armed = False
            self._drag_start_scene = None
            self._ctrl_dup_sources = []
            if self._ctrl_dup_active:
                final_models: list[BoardItem] = []
                for gitem, _, _ in self._ctrl_dup_active:
                    final_models.append(copy.deepcopy(gitem.model))
                    self.board_scene.removeItem(gitem)
                self._ctrl_dup_active = []
                self.board_scene.push_add_command(final_models, "Ctrl+Drag Duplicate")
                self.board_scene.clearSelection()
                for m in final_models:
                    gi = self.board_scene.graphics_items.get(m.id)
                    if gi:
                        gi.setSelected(True)
            else:
                # Was a quick Ctrl+Click without drag -> toggle multi-selection cleanly
                self.setSelected(not self.isSelected())
            event.accept()
            return

        moved_any = False
        if self._drag_group:
            before_list = [snap for _, snap, _ in self._drag_group]
            after_list = [copy.deepcopy(g.model) for g, _, _ in self._drag_group]
            self._drag_group = []
            self._drag_started = False
            self._before_snapshot = None
            self._drag_start_scene = None
            if any(b.to_dict() != a.to_dict() for b, a in zip(before_list, after_list)):
                moved_any = True
                self.board_scene.push_modify_command(before_list, after_list, "Move Item")
            super().mouseReleaseEvent(event)
        else:
            super().mouseReleaseEvent(event)

        # Open clicked hyperlink if it was a true click (no drag movement)
        if pressed_url and not moved_any and press_local is not None:
            dist = math.hypot(event.pos().x() - press_local.x(), event.pos().y() - press_local.y())
            if dist < 4.0 and event.button() == Qt.MouseButton.LeftButton:
                QDesktopServices.openUrl(QUrl(pressed_url))

    def paint_selection_overlay(self, painter: QPainter) -> None:
        show_target_port = self._highlight_connect_port is not None
        if not self.isSelected() and not show_target_port:
            return
        painter.save()
        r = self.content_rect()

        if self.isSelected():
            if self._crop_mode:
                pen = QPen(QColor("#F97316"), 2.0, Qt.PenStyle.DashLine)
            elif self.model.locked:
                pen = QPen(QColor("#D93025"), 1.6, Qt.PenStyle.DotLine)
            else:
                pen = QPen(QColor("#1A73E8"), 1.8, Qt.PenStyle.SolidLine)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(r)

            if self.model.locked:
                badge = QRectF(r.right() - 22, r.top() + 4, 18, 18)
                painter.setBrush(QBrush(QColor(217, 48, 37, 225)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(badge, 4, 4)
                painter.setPen(QColor("#FFFFFF"))
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "L")
            else:
                handles = self._handle_rects()
                if "rot" in handles:
                    rot_center = handles["rot"].center()
                    line_pen = QPen(QColor("#1A73E8"), 1.3)
                    line_pen.setCosmetic(True)
                    painter.setPen(line_pen)
                    painter.drawLine(QPointF(r.center().x(), r.top()), rot_center)
                for name, hrect in handles.items():
                    painter.setBrush(QBrush(QColor("#FFFFFF")))
                    border = QColor("#F97316") if self._crop_mode else QColor("#1A73E8")
                    hpen = QPen(border, 1.6)
                    hpen.setCosmetic(True)
                    painter.setPen(hpen)
                    if name == "rot":
                        painter.drawEllipse(hrect)
                    else:
                        painter.drawRoundedRect(hrect, 2, 2)

                # 4 outer circular Quick-Connect Mindmap dots (1=Top, 2=Left, 3=Bottom, 4=Right)
                for port, drect in self.connect_dot_rects().items():
                    is_hi = port in (self._hovered_connect_port, self._highlight_connect_port)
                    center = drect.center()
                    rad = CONNECT_DOT_RADIUS + (2.0 if is_hi else 0.5)
                    if is_hi:
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        halo = QPen(QColor(56, 189, 248, 165), 2.8)
                        halo.setCosmetic(True)
                        painter.setPen(halo)
                        painter.drawEllipse(center, rad + 4.5, rad + 4.5)
                    painter.setBrush(QBrush(QColor("#0EA5E9" if is_hi else "#1A73E8")))
                    dpen = QPen(QColor("#FFFFFF"), 1.8)
                    dpen.setCosmetic(True)
                    painter.setPen(dpen)
                    painter.drawEllipse(center, rad, rad)
                    if is_hi:
                        plus_pen = QPen(QColor("#FFFFFF"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                        plus_pen.setCosmetic(True)
                        painter.setPen(plus_pen)
                        arm = rad * 0.48
                        painter.drawLine(QPointF(center.x() - arm, center.y()), QPointF(center.x() + arm, center.y()))
                        painter.drawLine(QPointF(center.x(), center.y() - arm), QPointF(center.x(), center.y() + arm))
        elif show_target_port:
            # Show snap target indicator on unselected destination shape during Quick Connect drag
            dots = self.connect_dot_rects()
            for port, drect in dots.items():
                is_hi = port == self._highlight_connect_port
                center = drect.center()
                rad = (CONNECT_DOT_RADIUS + 2.0) if is_hi else (CONNECT_DOT_RADIUS - 0.5)
                if is_hi:
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    halo = QPen(QColor(56, 189, 248, 175), 3.0)
                    halo.setCosmetic(True)
                    painter.setPen(halo)
                    painter.drawEllipse(center, rad + 5.0, rad + 5.0)
                painter.setBrush(QBrush(QColor("#38BDF8" if is_hi else "#1A73E8")))
                dpen = QPen(QColor("#FFFFFF"), 1.8)
                dpen.setCosmetic(True)
                painter.setPen(dpen)
                painter.drawEllipse(center, rad, rad)

        painter.restore()


class StrokeGraphicsItem(BaseBoardGraphicsItem):
    """Smooth freehand stroke supporting Pen, Highlighter, and Pressure-sensitive Pencil."""

    def __init__(self, model: BoardItem, board_scene: "BoardScene") -> None:
        self._cached_path = QPainterPath()
        self._cached_rect = QRectF(0, 0, 2, 2)
        super().__init__(model, board_scene)

    def sync_from_model(self) -> None:
        self._rebuild_path()
        super().sync_from_model()

    def _rebuild_path(self) -> None:
        pts = self.model.data.get("points") or []
        path = QPainterPath()
        if len(pts) == 1:
            path.moveTo(pts[0][0], pts[0][1])
            path.lineTo(pts[0][0] + 0.1, pts[0][1] + 0.1)
        elif len(pts) >= 2:
            path.moveTo(pts[0][0], pts[0][1])
            for i in range(1, len(pts) - 1):
                mx = (pts[i][0] + pts[i + 1][0]) * 0.5
                my = (pts[i][1] + pts[i + 1][1]) * 0.5
                path.quadTo(pts[i][0], pts[i][1], mx, my)
            path.lineTo(pts[-1][0], pts[-1][1])
        self._cached_path = path
        w = float(self.model.data.get("width", 3.0))
        pad = w + 6.0
        self._cached_rect = path.boundingRect().adjusted(-pad, -pad, pad, pad)
        if self._cached_rect.isEmpty():
            self._cached_rect = QRectF(-pad, -pad, pad * 2, pad * 2)

    def content_rect(self) -> QRectF:
        return self._cached_rect

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(max(12.0, float(self.model.data.get("width", 3.0)) + 8.0))
        return stroker.createStroke(self._cached_path)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        tool = self.model.data.get("tool", "pen")
        color = QColor(self.model.data.get("color", "#1E293B"))
        width = float(self.model.data.get("width", 3.0))
        pts = self.model.data.get("points") or []

        if tool == "highlighter":
            color.setAlphaF(min(color.alphaF(), 0.36))
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(self._cached_path)
        elif tool == "pencil" and len(pts) >= 2 and any(abs((p[2] if len(p) > 2 else 1.0) - 1.0) > 0.05 for p in pts):
            # Variable-width pressure-sensitive rendering
            for i in range(1, len(pts)):
                p0 = pts[i - 1]
                p1 = pts[i]
                pr = ((p0[2] if len(p0) > 2 else 0.7) + (p1[2] if len(p1) > 2 else 0.7)) * 0.5
                seg_w = max(0.8, width * (0.35 + 1.15 * pr))
                seg_color = QColor(color)
                seg_color.setAlphaF(min(1.0, 0.55 + 0.45 * pr))
                pen = QPen(seg_color, seg_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.drawLine(QPointF(p0[0], p0[1]), QPointF(p1[0], p1[1]))
        else:
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(self._cached_path)

        painter.restore()
        self.paint_selection_overlay(painter)


class StickyNoteItem(BaseBoardGraphicsItem):
    """Architectural pastel sticky note with direct on-canvas inline editing and clickable hyperlinks."""

    def _hyperlink_spec(self) -> tuple[str, QRectF, QFont, Qt.AlignmentFlag, bool] | None:
        if self._inline_editing:
            return None
        text = self.model.data.get("text", "")
        if not text:
            return None
        _, qt_align = resolve_text_align(self.model)
        return (text, self.content_rect().adjusted(14, 18, -14, -12), font_for_item(self.model), qt_align, False)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.model.locked:
            return
        views = self.board_scene.views()
        if views and hasattr(views[0], "start_inline_text_edit"):
            views[0].start_inline_text_edit(self)
            event.accept()
            return
        before = copy.deepcopy(self.model)
        text, ok = QInputDialog.getMultiLineText(
            None, "Sticky Note", "Note text:", self.model.data.get("text", "")
        )
        if ok and text != self.model.data.get("text", ""):
            self.model.data["text"] = text
            self.model.height = compute_sticky_autofit_height(
                text,
                int(self.model.data.get("font_size", 14)),
                self.model.width,
                min_h=max(180.0, self.model.height),
                bold=bool(self.model.data.get("bold", False)),
                typewriter=bool(self.model.data.get("typewriter", False)),
            )
            self.sync_from_model()
            self.board_scene.push_modify_command([before], [copy.deepcopy(self.model)], "Edit Sticky Note")

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.content_rect()
        bg = QColor(self.model.data.get("bg_color", "#FEF08A"))
        border = QColor(self.model.data.get("border_color", "#CA8A04"))
        text_color = QColor(self.model.data.get("text_color", "#1E293B"))

        # Subtle drop shadow
        painter.setBrush(QBrush(QColor(15, 23, 42, 28)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(r.translated(4, 5), 10, 10)

        # Sticky body
        painter.setBrush(QBrush(bg))
        painter.setPen(QPen(border, 1.5))
        painter.drawRoundedRect(r, 10, 10)

        # Top subtle accent bar
        bar = QRectF(r.left() + 1, r.top() + 1, r.width() - 2, 10)
        accent = QColor(border)
        accent.setAlpha(45)
        painter.setBrush(QBrush(accent))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(bar, 8, 8)

        # Text with hyperlink styling (hidden while live inline QTextEdit overlays it)
        if not self._inline_editing:
            text_rect = r.adjusted(14, 18, -14, -12)
            text = self.model.data.get("text", "")
            font = font_for_item(self.model)
            _, qt_align = resolve_text_align(self.model)
            if not text:
                muted = QColor(text_color)
                muted.setAlpha(110)
                painter.setPen(muted)
                painter.setFont(font)
                painter.drawText(text_rect, qt_align | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, "Double-click to edit...")
            elif extract_urls(text) or self.model.data.get("text_runs"):
                link_col = QColor("#60A5FA") if bg.lightness() < 120 else QColor("#0B57D0")
                paint_rich_text(
                    painter,
                    text_rect,
                    text,
                    font,
                    text_color,
                    link_col,
                    align=qt_align,
                    valign_center=False,
                    text_runs=self.model.data.get("text_runs"),
                )
            else:
                painter.setPen(text_color)
                painter.setFont(font)
                painter.drawText(text_rect, qt_align | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, text)
        painter.restore()
        self.paint_selection_overlay(painter)


class TextBoxItem(BaseBoardGraphicsItem):
    """Direct on-canvas editable text box with live auto-expanding frame and clickable hyperlinks."""

    def _text_font(self) -> QFont:
        return font_for_item(self.model)

    def autofit_to_text(self, text: str | None = None) -> None:
        """Expand or shrink bounding box around `text`; preserves fixed wrap width if manually resized."""
        txt = str(self.model.data.get("text", "")) if text is None else text
        if self.model.data.get("fixed_width"):
            fw, fh = compute_textbox_wrapped_size(txt, self._text_font(), float(self.model.width))
        else:
            fw, fh = compute_textbox_autofit_size(txt, self._text_font())
        self.model.width = fw
        self.model.height = fh
        self.sync_from_model()
        self.board_scene.update_connectors_for(self.item_id)

    def _on_resize_finished(self, handle: str) -> None:
        """Refit TextBox bounding box height cleanly to wrapped text after scaling the outer frame."""
        text = str(self.model.data.get("text", ""))
        self.model.data["fixed_width"] = True
        old_y = float(self.model.y)
        old_h = float(self.model.height)
        fit_w, fit_h = compute_textbox_wrapped_size(text, self._text_font(), float(self.model.width))
        if "t" in handle and "b" not in handle:
            new_y = (old_y + old_h) - fit_h
        else:
            new_y = old_y
        self.model.width = fit_w
        self.model.height = fit_h
        self.model.y = round(new_y, 1)
        self.sync_from_model()
        self.board_scene.update_connectors_for(self.item_id)

    def _hyperlink_spec(self) -> tuple[str, QRectF, QFont, Qt.AlignmentFlag, bool] | None:
        if self._inline_editing:
            return None
        text = str(self.model.data.get("text", ""))
        if not text:
            return None
        _, qt_align = resolve_text_align(self.model)
        return (text, self.content_rect().adjusted(6, 4, -6, -4), self._text_font(), qt_align, False)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.model.locked:
            return
        views = self.board_scene.views()
        if views and hasattr(views[0], "start_inline_text_edit"):
            views[0].start_inline_text_edit(self)
            event.accept()
            return
        before = copy.deepcopy(self.model)
        text, ok = QInputDialog.getMultiLineText(
            None, "Text Box", "Text:", self.model.data.get("text", "")
        )
        if ok and text != self.model.data.get("text", ""):
            self.model.data["text"] = text
            self.autofit_to_text(text)
            self.board_scene.push_modify_command([before], [copy.deepcopy(self.model)], "Edit Text")

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.content_rect()
        if self._inline_editing:
            # Crisp focus border showing the live auto-expanding text frame while typing
            painter.setBrush(QBrush(QColor(26, 115, 232, 12)))
            painter.setPen(QPen(QColor("#1A73E8"), 1.5))
            painter.drawRoundedRect(r, 6, 6)
        else:
            color = QColor(self.model.data.get("color", "#0F172A"))
            font = self._text_font()
            text = str(self.model.data.get("text", ""))
            text_rect = r.adjusted(6, 4, -6, -4)
            _, qt_align = resolve_text_align(self.model)
            if extract_urls(text) or self.model.data.get("text_runs"):
                link_col = QColor("#60A5FA") if color.lightness() > 160 else QColor("#1A73E8")
                paint_rich_text(
                    painter,
                    text_rect,
                    text,
                    font,
                    color,
                    link_col,
                    align=qt_align,
                    valign_center=False,
                    text_runs=self.model.data.get("text_runs"),
                )
            elif text:
                opt = QTextOption()
                opt.setAlignment(qt_align | Qt.AlignmentFlag.AlignTop)
                opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
                painter.setFont(font)
                painter.setPen(color)
                painter.drawText(text_rect, text, opt)
        painter.restore()
        self.paint_selection_overlay(painter)


class ShapeGraphicsItem(BaseBoardGraphicsItem):
    """Vector geometric shapes (rect, ellipse, line, arrow) with inline quick text & smart-adaptive scaling."""

    def supports_text(self) -> bool:
        return self.model.data.get("shape_type", "rect") in ("rect", "ellipse")

    def _effective_text_colors(self) -> tuple[QColor, QColor]:
        fill_hex = str(self.model.data.get("fill_color", "transparent"))
        explicit = self.model.data.get("text_color")
        if fill_hex and fill_hex != "transparent":
            fc = QColor(fill_hex)
            is_dark_bg = fc.isValid() and fc.lightness() < 125
        else:
            is_dark_bg = self.board_scene.document.background == "dark_blueprint"

        text_col = QColor(explicit) if explicit else QColor("#F8FAFC" if is_dark_bg else "#0F172A")
        link_col = QColor("#93C5FD" if is_dark_bg else "#0B57D0")
        return text_col, link_col

    def _adaptive_font(self) -> tuple[QFont, QRectF]:
        r = self.content_rect()
        stype = self.model.data.get("shape_type", "rect")
        inner = shape_text_inner_rect(r, stype)
        text = str(self.model.data.get("text", ""))
        base_fs = int(self.model.data.get("font_size", 14))
        is_bold = bool(self.model.data.get("bold", False))
        is_tw = bool(self.model.data.get("typewriter", False))
        if self.model.data.get("font_size_manual"):
            # Prioritize fixed manual font size: never auto-scale text when resizing the frame
            eff_sz = max(8, base_fs)
        else:
            ref_w = float(self.model.data.get("text_ref_w", 0.0) or 0.0)
            ref_h = float(self.model.data.get("text_ref_h", 0.0) or 0.0)
            if ref_w > 10.0 and ref_h > 10.0:
                scale_hint = math.sqrt((r.width() * r.height()) / max(1.0, ref_w * ref_h))
            else:
                scale_hint = 1.0
            eff_sz = compute_smart_adaptive_font_size(
                text, base_fs, inner, scale_hint=scale_hint, bold=is_bold, typewriter=is_tw
            )
        font = font_for_item(self.model, font_size=eff_sz, default_weight=QFont.Weight.Medium)
        return font, inner

    def _on_resize_finished(self, handle: str) -> None:
        """When font size was manually set, refit the bounding box snugly to wrapped text after resize."""
        if not self.supports_text() or not self.model.data.get("font_size_manual"):
            return
        text = str(self.model.data.get("text", ""))
        if not text.strip():
            return
        stype = str(self.model.data.get("shape_type", "rect"))
        fs = int(self.model.data.get("font_size", 14))

        old_x = float(self.model.x)
        old_y = float(self.model.y)
        old_w = float(self.model.width)
        old_h = float(self.model.height)
        fit_w, fit_h = compute_shape_fit_to_text_at_width(
            text,
            fs,
            old_w,
            stype,
            bold=bool(self.model.data.get("bold", False)),
            typewriter=bool(self.model.data.get("typewriter", False)),
        )

        # Anchor opposite edge of the handle dragged; center vertically on pure horizontal drags
        if "l" in handle:
            new_x = (old_x + old_w) - fit_w
        elif "r" in handle:
            new_x = old_x
        else:
            new_x = old_x + (old_w - fit_w) * 0.5

        if "t" in handle:
            new_y = (old_y + old_h) - fit_h
        elif "b" in handle:
            new_y = old_y
        else:
            new_y = old_y + (old_h - fit_h) * 0.5

        self.model.x = round(new_x, 1)
        self.model.y = round(new_y, 1)
        self.model.width = fit_w
        self.model.height = fit_h
        self.model.data["text_ref_w"] = fit_w
        self.model.data["text_ref_h"] = fit_h
        self.sync_from_model()
        self.board_scene.update_connectors_for(self.item_id)

    def _hyperlink_spec(self) -> tuple[str, QRectF, QFont, Qt.AlignmentFlag, bool] | None:
        if not self.supports_text() or self._inline_editing:
            return None
        text = str(self.model.data.get("text", ""))
        if not text:
            return None
        font, inner = self._adaptive_font()
        _, qt_align = resolve_text_align(self.model)
        return (text, inner, font, qt_align, True)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.model.locked or not self.supports_text():
            return
        views = self.board_scene.views()
        if views and hasattr(views[0], "start_inline_shape_edit"):
            views[0].start_inline_shape_edit(self)
            event.accept()
            return
        # Fallback if edited without a view attached
        before = copy.deepcopy(self.model)
        text, ok = QInputDialog.getMultiLineText(None, "Shape Text", "Text:", str(self.model.data.get("text", "")))
        if ok:
            self.apply_text_with_autofit(text, before=before)

    def apply_text_with_autofit(self, text: str, before: BoardItem | None = None) -> None:
        """Set text on this shape, auto-expanding vertically then horizontally, and record Undo if `before` given."""
        stype = str(self.model.data.get("shape_type", "rect"))
        fs = int(self.model.data.get("font_size", 14))
        self.model.data["text"] = text
        if text.strip():
            new_w, new_h = compute_shape_autofit_size(
                text,
                fs,
                self.model.width,
                self.model.height,
                stype,
                bold=bool(self.model.data.get("bold", False)),
                typewriter=bool(self.model.data.get("typewriter", False)),
            )
            # Expand centered cleanly
            cx = self.model.x + self.model.width * 0.5
            cy = self.model.y + self.model.height * 0.5
            self.model.width = new_w
            self.model.height = new_h
            self.model.x = cx - new_w * 0.5
            self.model.y = cy - new_h * 0.5
            self.model.data["text_ref_w"] = new_w
            self.model.data["text_ref_h"] = new_h
        self.sync_from_model()
        self.board_scene.update_connectors_for(self.item_id)
        if before is not None and before.to_dict() != self.model.to_dict():
            self.board_scene.push_modify_command([before], [copy.deepcopy(self.model)], "Edit Shape Text")

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.content_rect()
        stype = self.model.data.get("shape_type", "rect")
        stroke_col = QColor(self.model.data.get("stroke_color", "#1E293B"))
        fill_hex = self.model.data.get("fill_color", "transparent")
        sw = float(self.model.data.get("stroke_width", 2.5))

        pen = QPen(stroke_col, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        if fill_hex and fill_hex != "transparent":
            painter.setBrush(QBrush(QColor(fill_hex)))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)

        if stype == "rect":
            painter.drawRoundedRect(r, 8, 8)
        elif stype == "ellipse":
            painter.drawEllipse(r)
        elif stype == "line":
            painter.drawLine(r.topLeft(), r.bottomRight())
        elif stype == "arrow":
            p1, p2 = r.topLeft(), r.bottomRight()
            painter.drawLine(p1, p2)
            painter.setBrush(QBrush(stroke_col))
            painter.drawPolygon(build_arrow_head(p1, p2, max(12.0, sw * 4.2)))

        # Smart-adaptive aligned text + hyperlink rendering inside rect / ellipse (default center)
        if self.supports_text() and not self._inline_editing:
            text = str(self.model.data.get("text", ""))
            if text:
                font, inner = self._adaptive_font()
                text_col, link_col = self._effective_text_colors()
                _, qt_align = resolve_text_align(self.model)
                paint_rich_text(
                    painter,
                    inner,
                    text,
                    font,
                    text_col,
                    link_col,
                    align=qt_align,
                    valign_center=True,
                    text_runs=self.model.data.get("text_runs"),
                )

        painter.restore()
        self.paint_selection_overlay(painter)


class RevCloudGraphicsItem(BaseBoardGraphicsItem):
    """Architectural Revision Cloud (scalloped arcs around perimeter)."""

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.content_rect()
        stroke_col = QColor(self.model.data.get("stroke_color", "#DC2626"))
        fill_hex = self.model.data.get("fill_color", "transparent")
        sw = float(self.model.data.get("stroke_width", 2.5))
        arc_r = float(self.model.data.get("arc_radius", 16.0))

        path = build_revcloud_path(r, arc_r)
        painter.setPen(QPen(stroke_col, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if fill_hex and fill_hex != "transparent":
            painter.setBrush(QBrush(QColor(fill_hex)))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()
        self.paint_selection_overlay(painter)


class ConnectorGraphicsItem(BaseBoardGraphicsItem):
    """Smart connector arrow between two items or arbitrary points (straight or curved Bezier mindmap)."""

    def sync_from_model(self) -> None:
        self.prepareGeometryChange()
        self.setPos(0.0, 0.0)
        self.setZValue(self.model.z_index)
        self.setOpacity(max(0.05, min(1.0, float(self.model.opacity))))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        self.update_endpoints_from_anchors()
        self.update()

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        # Connectors render directly in scene coordinates via start_pt/end_pt; keep pos pinned at (0, 0)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            if self.pos().x() != 0.0 or self.pos().y() != 0.0:
                self.setPos(0.0, 0.0)
            return value
        return super().itemChange(change, value)

    def update_endpoints_from_anchors(self) -> None:
        s_id = self.model.data.get("start_item_id", "")
        e_id = self.model.data.get("end_item_id", "")
        s_port = str(self.model.data.get("start_port", ""))
        e_port = str(self.model.data.get("end_port", ""))
        if s_id:
            s_model = self.board_scene.document.get_item(s_id)
            if s_model and not s_model.deleted:
                pt = cardinal_port_point_for_model(s_model, s_port)
                self.model.data["start_pt"] = [pt.x(), pt.y()]
        if e_id:
            e_model = self.board_scene.document.get_item(e_id)
            if e_model and not e_model.deleted:
                pt = cardinal_port_point_for_model(e_model, e_port)
                self.model.data["end_pt"] = [pt.x(), pt.y()]
        self.prepareGeometryChange()
        self.update()

    def _pts(self) -> tuple[QPointF, QPointF]:
        sp = self.model.data.get("start_pt", [self.model.x, self.model.y])
        ep = self.model.data.get("end_pt", [self.model.x + 150.0, self.model.y + 60.0])
        return QPointF(sp[0], sp[1]), QPointF(ep[0], ep[1])

    def _is_curved(self) -> bool:
        return bool(
            self.model.data.get("curved", False)
            or self.model.data.get("start_port")
            or self.model.data.get("end_port")
        )

    def _curve_path(self) -> tuple[QPainterPath, QPointF, QPointF]:
        p1, p2 = self._pts()
        if self._is_curved():
            return build_mindmap_bezier_path(
                p1,
                p2,
                str(self.model.data.get("start_port", "")),
                str(self.model.data.get("end_port", "")),
            )
        path = QPainterPath(p1)
        path.lineTo(p2)
        return path, p1, p1

    def content_rect(self) -> QRectF:
        path, _, _ = self._curve_path()
        return path.boundingRect().adjusted(-20, -20, 20, 20)

    def shape(self) -> QPainterPath:
        path, _, _ = self._curve_path()
        stroker = QPainterPathStroker()
        stroker.setWidth(16.0)
        return stroker.createStroke(path)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p1, p2 = self._pts()
        path, _, c2 = self._curve_path()
        col = QColor(self.model.data.get("stroke_color", "#2563EB"))
        sw = float(self.model.data.get("stroke_width", 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(col, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(path)

        # Start anchor dot & directional arrowhead
        painter.setBrush(QBrush(col))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(p1, 4.0, 4.0)
        if self.model.data.get("arrow_end", True):
            tail_ref = c2 if (self._is_curved() and math.hypot(p2.x() - c2.x(), p2.y() - c2.y()) > 1e-2) else p1
            painter.drawPolygon(build_arrow_head(tail_ref, p2, max(12.0, sw * 4.4)))

        if self.isSelected():
            sel_pen = QPen(QColor("#38BDF8"), 1.6, Qt.PenStyle.DashLine)
            sel_pen.setCosmetic(True)
            painter.setPen(sel_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.restore()


class CalloutGraphicsItem(BaseBoardGraphicsItem):
    """Architectural leader callout (target dot -> elbow leader -> editable label box with hyperlinks)."""

    def sync_from_model(self) -> None:
        self.prepareGeometryChange()
        self.setPos(0.0, 0.0)
        self.setZValue(self.model.z_index)
        self.setOpacity(max(0.05, min(1.0, float(self.model.opacity))))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not self.model.locked)
        self.update()

    def _geom(self) -> tuple[QPointF, QRectF]:
        tp = self.model.data.get("target_pt", [self.model.x, self.model.y])
        bp = self.model.data.get("box_pt", [self.model.x + 120.0, self.model.y - 70.0])
        bw = float(self.model.data.get("box_w", 190.0))
        bh = float(self.model.data.get("box_h", 64.0))
        return QPointF(tp[0], tp[1]), QRectF(bp[0], bp[1], bw, bh)

    def _hyperlink_spec(self) -> tuple[str, QRectF, QFont, Qt.AlignmentFlag, bool] | None:
        if self._inline_editing:
            return None
        _, box = self._geom()
        text = str(self.model.data.get("text", "Callout"))
        _, qt_align = resolve_text_align(self.model)
        return (text, box.adjusted(10, 6, -10, -6), font_for_item(self.model), qt_align, True)

    def content_rect(self) -> QRectF:
        tp, box = self._geom()
        return box.united(QRectF(tp.x() - 10, tp.y() - 10, 20, 20)).adjusted(-6, -6, 6, 6)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.model.locked:
            return
        views = self.board_scene.views()
        if views and hasattr(views[0], "start_inline_text_edit"):
            views[0].start_inline_text_edit(self)
            event.accept()
            return
        before = copy.deepcopy(self.model)
        text, ok = QInputDialog.getMultiLineText(
            None, "Callout Note", "Callout text:", self.model.data.get("text", "")
        )
        if ok and text != self.model.data.get("text", ""):
            self.model.data["text"] = text
            bw, bh = compute_callout_autofit_size(
                text,
                int(self.model.data.get("font_size", 12)),
                bold=bool(self.model.data.get("bold", False)),
                typewriter=bool(self.model.data.get("typewriter", False)),
            )
            self.model.data["box_w"] = bw
            self.model.data["box_h"] = bh
            self.sync_from_model()
            self.board_scene.push_modify_command([before], [copy.deepcopy(self.model)], "Edit Callout")

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            delta = self.pos()
            if delta.x() != 0.0 or delta.y() != 0.0:
                tp = self.model.data.get("target_pt", [self.model.x, self.model.y])
                bp = self.model.data.get("box_pt", [self.model.x + 120.0, self.model.y - 70.0])
                self.model.data["target_pt"] = [tp[0] + delta.x(), tp[1] + delta.y()]
                self.model.data["box_pt"] = [bp[0] + delta.x(), bp[1] + delta.y()]
                self.model.x += delta.x()
                self.model.y += delta.y()
                self.setPos(0.0, 0.0)
                self.prepareGeometryChange()
                self.update()
        return QGraphicsObject.itemChange(self, change, value)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        tp, box = self._geom()
        stroke_col = QColor(self.model.data.get("stroke_color", "#DC2626"))
        fill_col = QColor(self.model.data.get("fill_color", "#FFFBEB"))
        text_col = QColor(self.model.data.get("text_color", "#0F172A"))

        # Elbow leader line
        attach = QPointF(box.left() if tp.x() < box.center().x() else box.right(), box.center().y())
        elbow = QPointF((tp.x() + attach.x()) * 0.5, attach.y())
        painter.setPen(QPen(stroke_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(tp, elbow)
        painter.drawLine(elbow, attach)

        # Target dot & arrowhead
        painter.setBrush(QBrush(stroke_col))
        painter.drawPolygon(build_arrow_head(elbow, tp, 11.0))

        # Callout box
        painter.setBrush(QBrush(fill_col))
        painter.setPen(QPen(stroke_col, 1.8))
        painter.drawRoundedRect(box, 8, 8)

        if not self._inline_editing:
            text = str(self.model.data.get("text", "Callout"))
            font = font_for_item(self.model)
            text_rect = box.adjusted(10, 6, -10, -6)
            _, qt_align = resolve_text_align(self.model)
            if extract_urls(text) or self.model.data.get("text_runs"):
                link_col = QColor("#60A5FA") if fill_col.lightness() < 120 else QColor("#0B57D0")
                paint_rich_text(
                    painter,
                    text_rect,
                    text,
                    font,
                    text_col,
                    link_col,
                    align=qt_align,
                    valign_center=True,
                    text_runs=self.model.data.get("text_runs"),
                )
            else:
                painter.setPen(text_col)
                painter.setFont(font)
                painter.drawText(
                    text_rect,
                    qt_align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                    text,
                )
        painter.restore()
        self.paint_selection_overlay(painter)


class ImageGraphicsItem(BaseBoardGraphicsItem):
    """High-resolution pinned reference image with non-destructive crop."""

    def __init__(self, model: BoardItem, board_scene: "BoardScene") -> None:
        self._pixmap: QPixmap | None = None
        self._loaded_hash: str = ""
        super().__init__(model, board_scene)

    def _ensure_pixmap(self) -> QPixmap | None:
        h = self.model.data.get("asset_hash", "")
        if self._pixmap is not None and self._loaded_hash == h:
            return self._pixmap
        path = self.board_scene.asset_store.resolve(h)
        if path and path.is_file():
            pm = QPixmap(str(path))
            if not pm.isNull():
                self._pixmap = pm
                self._loaded_hash = h
                return pm
        return None

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = self.content_rect()
        pm = self._ensure_pixmap()
        if pm is not None:
            cx, cy, cw, ch = self.model.data.get("crop", [0.0, 0.0, 1.0, 1.0])
            src = QRectF(cx * pm.width(), cy * pm.height(), cw * pm.width(), ch * pm.height())
            painter.drawPixmap(r, pm, src)
        else:
            painter.setBrush(QBrush(QColor("#E2E8F0")))
            painter.setPen(QPen(QColor("#94A3B8"), 1.5, Qt.PenStyle.DashLine))
            painter.drawRect(r)
            painter.setPen(QColor("#475569"))
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, f"Missing image\n{self.model.data.get('filename', '')}")
        painter.restore()
        self.paint_selection_overlay(painter)


class PdfPageGraphicsItem(BaseBoardGraphicsItem):
    """Pinned architectural PDF drawing page with progressive async LOD rendering."""

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = self.content_rect()

        # Subtle paper shadow & white sheet background
        painter.setBrush(QBrush(QColor(15, 23, 42, 24)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(r.translated(4, 5))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.setPen(QPen(QColor("#CBD5E1"), 1.0))
        painter.drawRect(r)

        h = self.model.data.get("asset_hash", "")
        page_idx = int(self.model.data.get("page_index", 0))
        pdf_path = self.board_scene.asset_store.resolve(h)
        if pdf_path and pdf_path.is_file():
            # Compute screen-effective DPI dynamically from current view zoom
            lod = option.levelOfDetailFromTransform(painter.worldTransform())
            page_w_pt = max(1.0, float(self.model.data.get("page_w_pt", r.width())))
            screen_px_w = r.width() * lod
            desired_dpi = max(72.0, min(480.0, (screen_px_w / page_w_pt) * 72.0 * 1.25))
            pm = self.board_scene.pdf_cache.get_best_pixmap(pdf_path, h, page_idx, desired_dpi)
            if pm is not None:
                cx, cy, cw, ch = self.model.data.get("crop", [0.0, 0.0, 1.0, 1.0])
                src = QRectF(cx * pm.width(), cy * pm.height(), cw * pm.width(), ch * pm.height())
                painter.drawPixmap(r, pm, src)
        else:
            painter.setPen(QColor("#64748B"))
            painter.drawText(
                r,
                Qt.AlignmentFlag.AlignCenter,
                f"PDF Page {page_idx + 1}\n{self.model.data.get('filename', '')}",
            )
        painter.restore()
        self.paint_selection_overlay(painter)


class FrameGraphicsItem(BaseBoardGraphicsItem):
    """Presentation Artboard / Frame that groups regions and exports as individual PDF pages."""

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.model.locked:
            return
        before = copy.deepcopy(self.model)
        title, ok = QInputDialog.getText(
            None, "Frame Title", "Tên Frame / Frame Title:", text=self.model.data.get("title", "Frame")
        )
        if ok and title.strip():
            self.model.data["title"] = title.strip()
            self.sync_from_model()
            self.board_scene.push_modify_command([before], [copy.deepcopy(self.model)], "Rename Frame")

    def boundingRect(self) -> QRectF:
        r = super().boundingRect()
        return r.adjusted(0, -34, 0, 0)

    def shape(self) -> QPainterPath:
        path = super().shape()
        r = self.content_rect()
        title = self.model.data.get("title", "Frame")
        pill_w = max(110.0, min(360.0, len(title) * 9.5 + 32.0))
        path.addRect(QRectF(r.left(), r.top() - 28.0, pill_w, 24.0))
        return path

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.content_rect()
        bg_hex = self.model.data.get("bg_color", "#FFFFFF")
        border_hex = self.model.data.get("border_color", "#3B82F6")
        title = self.model.data.get("title", "Frame")

        # Frame board surface
        bg = QColor(bg_hex)
        bg.setAlpha(235)
        painter.setBrush(QBrush(bg))
        border_pen = QPen(QColor(border_hex), 2.0, Qt.PenStyle.SolidLine)
        border_pen.setCosmetic(True)
        painter.setPen(border_pen)
        painter.drawRoundedRect(r, 4, 4)

        # Top-left title pill above frame
        pill_w = max(110.0, min(360.0, len(title) * 9.5 + 32.0))
        pill = QRectF(r.left(), r.top() - 28.0, pill_w, 24.0)
        painter.setBrush(QBrush(QColor(border_hex)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(pill, 6, 6)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        painter.drawText(pill.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
        painter.restore()
        self.paint_selection_overlay(painter)


def create_graphics_item(model: BoardItem, scene: "BoardScene") -> BaseBoardGraphicsItem:
    mapping: dict[str, type[BaseBoardGraphicsItem]] = {
        "stroke": StrokeGraphicsItem,
        "sticky": StickyNoteItem,
        "text": TextBoxItem,
        "shape": ShapeGraphicsItem,
        "revcloud": RevCloudGraphicsItem,
        "connector": ConnectorGraphicsItem,
        "callout": CalloutGraphicsItem,
        "image": ImageGraphicsItem,
        "pdf_page": PdfPageGraphicsItem,
        "frame": FrameGraphicsItem,
    }
    cls = mapping.get(model.kind, ShapeGraphicsItem)
    return cls(model, scene)
