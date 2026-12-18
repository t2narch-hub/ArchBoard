"""BoardDocument and BoardItem schema with UUIDs, timestamps, tombstones, and geometry helpers."""

from __future__ import annotations

import copy
import math
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any


SCHEMA_VERSION = 1


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def simplify_points(
    points: list[list[float]], epsilon: float = 0.8
) -> list[list[float]]:
    """Ramer-Douglas-Peucker simplification preserving [x, y, pressure] tuples."""
    if len(points) <= 2:
        return points

    def _perp_dist(pt: list[float], start: list[float], end: list[float]) -> float:
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        if dx == 0.0 and dy == 0.0:
            return math.hypot(pt[0] - start[0], pt[1] - start[1])
        t = ((pt[0] - start[0]) * dx + (pt[1] - start[1]) * dy) / (dx * dx + dy * dy)
        proj_x = start[0] + t * dx
        proj_y = start[1] + t * dy
        return math.hypot(pt[0] - proj_x, pt[1] - proj_y)

    max_dist = 0.0
    index = 0
    for i in range(1, len(points) - 1):
        d = _perp_dist(points[i], points[0], points[-1])
        if d > max_dist:
            max_dist = d
            index = i

    if max_dist > epsilon:
        left = simplify_points(points[: index + 1], epsilon)
        right = simplify_points(points[index:], epsilon)
        return left[:-1] + right
    return [points[0], points[-1]]


def split_stroke_by_eraser(
    points: list[list[float]],
    eraser_x: float,
    eraser_y: float,
    radius: float,
) -> list[list[list[float]]] | None:
    """Split a stroke polyline where it intersects the eraser circle.

    Returns None if the eraser did not hit the stroke, or a list of remaining
    sub-stroke point lists (empty list if entire stroke was erased).
    """
    if not points:
        return None
    r_sq = radius * radius
    hit_any = False
    kept_segments: list[list[list[float]]] = []
    current: list[list[float]] = []

    def _pt_hit(p: list[float]) -> bool:
        dx = p[0] - eraser_x
        dy = p[1] - eraser_y
        return (dx * dx + dy * dy) <= r_sq

    def _seg_hit(a: list[float], b: list[float]) -> bool:
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        l2 = dx * dx + dy * dy
        if l2 == 0.0:
            return _pt_hit(a)
        t = max(0.0, min(1.0, ((eraser_x - a[0]) * dx + (eraser_y - a[1]) * dy) / l2))
        px = a[0] + t * dx
        py = a[1] + t * dy
        return ((px - eraser_x) ** 2 + (py - eraser_y) ** 2) <= r_sq

    for i, pt in enumerate(points):
        hit = _pt_hit(pt)
        if not hit and i > 0 and _seg_hit(points[i - 1], pt):
            hit = True
        if hit:
            hit_any = True
            if len(current) >= 2:
                kept_segments.append(current)
            current = []
        else:
            current.append(pt)

    if len(current) >= 2:
        kept_segments.append(current)

    if not hit_any:
        return None
    return kept_segments


@dataclass
class BoardItem:
    """Universal serializable canvas object supporting deterministic 3-way merge.

    Supported `kind` values:
    - "stroke": data={tool: pen|highlighter|pencil, points: [[x,y,p], ...], color, width, opacity}
    - "sticky": data={text, bg_color, border_color, text_color, font_size}
    - "text": data={text, color, font_size, bold, italic, align}
    - "shape": data={shape_type: rect|ellipse|line|arrow, stroke_color, fill_color, stroke_width}
    - "connector": data={start_item_id, end_item_id, start_pt: [x,y], end_pt: [x,y], stroke_color, stroke_width, arrow_end, label}
    - "revcloud": data={stroke_color, fill_color, stroke_width, arc_radius}
    - "callout": data={target_pt: [x,y], box_pt: [x,y], box_w, box_h, text, stroke_color, fill_color, text_color, font_size}
    - "image": data={asset_hash, filename, crop: [cx, cy, cw, ch], orig_w, orig_h}
    - "pdf_page": data={asset_hash, filename, page_index, page_count, page_w_pt, page_h_pt, crop: [cx, cy, cw, ch]}
    - "frame": data={title, preset, bg_color, border_color, order}
    """

    id: str = field(default_factory=new_id)
    kind: str = "shape"
    x: float = 0.0
    y: float = 0.0
    width: float = 200.0
    height: float = 150.0
    rotation: float = 0.0
    z_index: float = 0.0
    opacity: float = 1.0
    locked: bool = False
    data: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    deleted: bool = False

    def touch(self) -> None:
        self.updated_at = utc_now_iso()

    def clone(self, new_uuid: bool = False, dx: float = 0.0, dy: float = 0.0) -> "BoardItem":
        cloned = copy.deepcopy(self)
        if new_uuid:
            cloned.id = new_id()
            cloned.created_at = utc_now_iso()
            cloned.updated_at = cloned.created_at
            cloned.deleted = False
        cloned.x += dx
        cloned.y += dy
        if cloned.kind == "connector" and (dx or dy):
            sp = cloned.data.get("start_pt")
            ep = cloned.data.get("end_pt")
            if sp:
                cloned.data["start_pt"] = [sp[0] + dx, sp[1] + dy]
            if ep:
                cloned.data["end_pt"] = [ep[0] + dx, ep[1] + dy]
            if new_uuid:
                cloned.data["start_item_id"] = ""
                cloned.data["end_item_id"] = ""
        elif cloned.kind == "callout" and (dx or dy):
            tp = cloned.data.get("target_pt")
            bp = cloned.data.get("box_pt")
            if tp:
                cloned.data["target_pt"] = [tp[0] + dx, tp[1] + dy]
            if bp:
                cloned.data["box_pt"] = [bp[0] + dx, bp[1] + dy]
        return cloned

    def bounding_rect(self) -> tuple[float, float, float, float]:
        """Return axis-aligned (min_x, min_y, max_x, max_y) in scene coordinates."""
        if self.kind == "stroke":
            pts = self.data.get("points") or []
            if not pts:
                return (self.x, self.y, self.x + 1.0, self.y + 1.0)
            pad = float(self.data.get("width", 3.0)) * 0.75 + 2.0
            xs = [self.x + p[0] for p in pts]
            ys = [self.y + p[1] for p in pts]
            return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)

        if self.kind == "connector":
            sp = self.data.get("start_pt", [self.x, self.y])
            ep = self.data.get("end_pt", [self.x + self.width, self.y + self.height])
            pad = 16.0
            return (
                min(sp[0], ep[0]) - pad,
                min(sp[1], ep[1]) - pad,
                max(sp[0], ep[0]) + pad,
                max(sp[1], ep[1]) + pad,
            )

        if self.kind == "callout":
            tp = self.data.get("target_pt", [self.x, self.y])
            bp = self.data.get("box_pt", [self.x + 120.0, self.y - 60.0])
            bw = float(self.data.get("box_w", 180.0))
            bh = float(self.data.get("box_h", 64.0))
            return (
                min(tp[0], bp[0]) - 8.0,
                min(tp[1], bp[1]) - 8.0,
                max(tp[0], bp[0] + bw) + 8.0,
                max(tp[1], bp[1] + bh) + 8.0,
            )

        # Standard rectangular items (possibly rotated around center)
        if abs(self.rotation) < 0.01:
            return (self.x, self.y, self.x + self.width, self.y + self.height)
        cx = self.x + self.width * 0.5
        cy = self.y + self.height * 0.5
        rad = math.radians(self.rotation)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        hw = self.width * 0.5
        hh = self.height * 0.5
        corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
        xs = [cx + dx * cos_a - dy * sin_a for dx, dy in corners]
        ys = [cy + dx * sin_a + dy * cos_a for dx, dy in corners]
        return (min(xs), min(ys), max(xs), max(ys))

    def referenced_asset_hash(self) -> str | None:
        if self.kind in ("image", "pdf_page"):
            h = self.data.get("asset_hash")
            return str(h) if h else None
        return None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "BoardItem":
        valid = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in raw.items() if k in valid}
        if "data" not in filtered or not isinstance(filtered["data"], dict):
            filtered["data"] = {}
        return cls(**filtered)


@dataclass
class BoardDocument:
    """Top-level board state stored in `board.json`."""

    schema_version: int = SCHEMA_VERSION
    board_id: str = field(default_factory=new_id)
    name: str = "Untitled Board"
    background: str = "dot_grid"
    revision: int = 1
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    viewport: dict[str, float] = field(
        default_factory=lambda: {"cx": 0.0, "cy": 0.0, "zoom": 1.0}
    )
    items: list[BoardItem] = field(default_factory=list)

    def active_items(self) -> list[BoardItem]:
        return [it for it in self.items if not it.deleted]

    def get_item(self, item_id: str) -> BoardItem | None:
        for it in self.items:
            if it.id == item_id:
                return it
        return None

    def upsert_item(self, item: BoardItem) -> None:
        for idx, existing in enumerate(self.items):
            if existing.id == item.id:
                self.items[idx] = item
                self.touch()
                return
        self.items.append(item)
        self.touch()

    def mark_deleted(self, item_id: str) -> BoardItem | None:
        item = self.get_item(item_id)
        if item is not None:
            item.deleted = True
            item.touch()
            self.touch()
        return item

    def restore_item(self, item_id: str) -> BoardItem | None:
        item = self.get_item(item_id)
        if item is not None:
            item.deleted = False
            item.touch()
            self.touch()
        return item

    def next_z_index(self, is_frame: bool = False) -> float:
        if is_frame:
            frames = [it.z_index for it in self.active_items() if it.kind == "frame"]
            return (min(frames) - 1.0) if frames else -1000.0
        non_frames = [it.z_index for it in self.active_items() if it.kind != "frame"]
        return (max(non_frames) + 1.0) if non_frames else 1.0

    def min_z_index(self, include_frames: bool = False) -> float:
        candidates = [
            it.z_index for it in self.active_items()
            if include_frames or it.kind != "frame"
        ]
        return (min(candidates) - 1.0) if candidates else -10.0

    def frames(self) -> list[BoardItem]:
        frs = [it for it in self.active_items() if it.kind == "frame"]
        frs.sort(key=lambda f: (int(f.data.get("order", 0)), f.created_at))
        return frs

    def referenced_asset_hashes(self) -> set[str]:
        hashes: set[str] = set()
        for it in self.active_items():
            h = it.referenced_asset_hash()
            if h:
                hashes.add(h)
        return hashes

    def content_bounds(self) -> tuple[float, float, float, float] | None:
        active = self.active_items()
        if not active:
            return None
        rects = [it.bounding_rect() for it in active]
        return (
            min(r[0] for r in rects),
            min(r[1] for r in rects),
            max(r[2] for r in rects),
            max(r[3] for r in rects),
        )

    def touch(self, bump_revision: bool = False) -> None:
        self.updated_at = utc_now_iso()
        if bump_revision:
            self.revision += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "board_id": self.board_id,
            "name": self.name,
            "background": self.background,
            "revision": self.revision,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "viewport": dict(self.viewport),
            "items": [it.to_dict() for it in self.items],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "BoardDocument":
        items = [BoardItem.from_dict(d) for d in raw.get("items", []) if isinstance(d, dict)]
        return cls(
            schema_version=int(raw.get("schema_version", SCHEMA_VERSION)),
            board_id=str(raw.get("board_id") or new_id()),
            name=str(raw.get("name") or "Untitled Board"),
            background=str(raw.get("background") or "dot_grid"),
            revision=int(raw.get("revision", 1)),
            created_at=str(raw.get("created_at") or utc_now_iso()),
            updated_at=str(raw.get("updated_at") or utc_now_iso()),
            viewport=dict(raw.get("viewport") or {"cx": 0.0, "cy": 0.0, "zoom": 1.0}),
            items=items,
        )

    def deep_copy(self) -> "BoardDocument":
        return BoardDocument.from_dict(self.to_dict())
