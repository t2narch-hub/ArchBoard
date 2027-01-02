import { BoardDocument, BoardItem, CardinalPort, TextAlignMode, utcNowIso } from '../types/board';

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Point {
  x: number;
  y: number;
}

export type StrokePoint = [number, number, number];

export interface AlignGuide {
  orient: 'v' | 'h';
  coord: number;
  spanA: number;
  spanB: number;
  kind: 'edge' | 'center';
}

export interface FindMatch {
  itemId: string;
  kind: string;
  rect: Rect;
  snippet: string;
}

const URL_RE =
  /(?:https?:\/\/[^\s<>"']+|www\.[^\s<>"']+|(?<![@\w/.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|net|org|io|vn|dev|app|co|edu|gov|ai|me|so|gg|info|biz|tv|xyz)(?:\/[^\s<>"']*)?)/gi;

function trimUrlTrailingPunct(raw: string): string {
  let s = raw;
  while (s.length > 0 && /[.,;:!?'"\]]$/.test(s)) {
    s = s.slice(0, -1);
  }
  while (s.endsWith(')') && (s.match(/\(/g)?.length ?? 0) < (s.match(/\)/g)?.length ?? 0)) {
    s = s.slice(0, -1);
  }
  return s;
}

export interface TextLinkSegment {
  text: string;
  url: string | null;
}

export function splitLineIntoLinkSegments(line: string): TextLinkSegment[] {
  if (!line) return [{ text: '', url: null }];
  const re = new RegExp(URL_RE.source, 'gi');
  const segments: TextLinkSegment[] = [];
  let lastIdx = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line)) !== null) {
    const start = m.index;
    const rawMatch = m[0];
    const clean = trimUrlTrailingPunct(rawMatch);
    if (!clean) continue;
    if (start > lastIdx) {
      segments.push({ text: line.slice(lastIdx, start), url: null });
    }
    segments.push({ text: clean, url: normalizeUrl(clean) });
    lastIdx = start + clean.length;
    re.lastIndex = lastIdx;
  }
  if (lastIdx < line.length) {
    segments.push({ text: line.slice(lastIdx), url: null });
  }
  return segments.length ? segments : [{ text: line, url: null }];
}

export function extractUrls(text: string): string[] {
  if (!text) return [];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const seg of splitLineIntoLinkSegments(text)) {
    if (seg.url && !seen.has(seg.url)) {
      seen.add(seg.url);
      out.push(seg.url);
    }
  }
  return out;
}

export function normalizeUrl(raw: string): string {
  if (/^https?:\/\//i.test(raw)) return raw;
  return `https://${raw}`;
}

export function resolveTextAlign(item: BoardItem): TextAlignMode {
  const raw = (item.data.text_align ?? item.data.align) as string | undefined;
  if (raw === 'left' || raw === 'center' || raw === 'right') return raw;
  return item.kind === 'shape' ? 'center' : 'left';
}

export function simplifyPoints(points: StrokePoint[], epsilon = 0.8): StrokePoint[] {
  if (points.length <= 2) return points;
  const start = points[0];
  const end = points[points.length - 1];
  const dx = end[0] - start[0];
  const dy = end[1] - start[1];
  const l2 = dx * dx + dy * dy;

  let maxDist = 0;
  let index = 0;
  for (let i = 1; i < points.length - 1; i++) {
    const pt = points[i];
    let d: number;
    if (l2 === 0) {
      d = Math.hypot(pt[0] - start[0], pt[1] - start[1]);
    } else {
      const t = ((pt[0] - start[0]) * dx + (pt[1] - start[1]) * dy) / l2;
      const projX = start[0] + t * dx;
      const projY = start[1] + t * dy;
      d = Math.hypot(pt[0] - projX, pt[1] - projY);
    }
    if (d > maxDist) {
      maxDist = d;
      index = i;
    }
  }
  if (maxDist > epsilon) {
    const left = simplifyPoints(points.slice(0, index + 1), epsilon);
    const right = simplifyPoints(points.slice(index), epsilon);
    return [...left.slice(0, -1), ...right];
  }
  return [start, end];
}

export function splitStrokeByEraser(
  points: StrokePoint[],
  eraserX: number,
  eraserY: number,
  radius: number,
): StrokePoint[][] | null {
  if (!points.length) return null;
  const rSq = radius * radius;
  let hitAny = false;
  const kept: StrokePoint[][] = [];
  let current: StrokePoint[] = [];

  const ptHit = (p: StrokePoint) => {
    const dx = p[0] - eraserX;
    const dy = p[1] - eraserY;
    return dx * dx + dy * dy <= rSq;
  };
  const segHit = (a: StrokePoint, b: StrokePoint) => {
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const l2 = dx * dx + dy * dy;
    if (l2 === 0) return ptHit(a);
    const t = Math.max(0, Math.min(1, ((eraserX - a[0]) * dx + (eraserY - a[1]) * dy) / l2));
    const px = a[0] + t * dx;
    const py = a[1] + t * dy;
    return (px - eraserX) ** 2 + (py - eraserY) ** 2 <= rSq;
  };

  for (let i = 0; i < points.length; i++) {
    const pt = points[i];
    const hit = ptHit(pt) || (i > 0 && segHit(points[i - 1], pt));
    if (hit) {
      hitAny = true;
      if (current.length >= 2) kept.push(current);
      current = [];
    } else {
      current.push(pt);
    }
  }
  if (current.length >= 2) kept.push(current);
  return hitAny ? kept : null;
}

export function itemBoundingRect(item: BoardItem): Rect {
  if (item.kind === 'stroke') {
    const pts = (item.data.points as StrokePoint[] | undefined) ?? [];
    if (!pts.length) return { x: item.x, y: item.y, w: 4, h: 4 };
    const pad = Number(item.data.width ?? 3) * 0.75 + 2;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of pts) {
      const px = item.x + p[0];
      const py = item.y + p[1];
      if (px < minX) minX = px;
      if (py < minY) minY = py;
      if (px > maxX) maxX = px;
      if (py > maxY) maxY = py;
    }
    return { x: minX - pad, y: minY - pad, w: Math.max(4, maxX - minX + pad * 2), h: Math.max(4, maxY - minY + pad * 2) };
  }

  if (item.kind === 'connector') {
    const sp = (item.data.start_pt as [number, number] | undefined) ?? [item.x, item.y];
    const ep = (item.data.end_pt as [number, number] | undefined) ?? [item.x + item.width, item.y + item.height];
    const pad = 16;
    const minX = Math.min(sp[0], ep[0]) - pad;
    const minY = Math.min(sp[1], ep[1]) - pad;
    const maxX = Math.max(sp[0], ep[0]) + pad;
    const maxY = Math.max(sp[1], ep[1]) + pad;
    return { x: minX, y: minY, w: maxX - minX, h: maxY - minY };
  }

  if (item.kind === 'callout') {
    const tp = (item.data.target_pt as [number, number] | undefined) ?? [item.x, item.y];
    const bp = (item.data.box_pt as [number, number] | undefined) ?? [item.x + 120, item.y - 60];
    const bw = Number(item.data.box_w ?? 190);
    const bh = Number(item.data.box_h ?? 64);
    const minX = Math.min(tp[0], bp[0]) - 8;
    const minY = Math.min(tp[1], bp[1]) - 8;
    const maxX = Math.max(tp[0], bp[0] + bw) + 8;
    const maxY = Math.max(tp[1], bp[1] + bh) + 8;
    return { x: minX, y: minY, w: maxX - minX, h: maxY - minY };
  }

  if (Math.abs(item.rotation) < 0.01) {
    return { x: item.x, y: item.y, w: item.width, h: item.height };
  }
  const cx = item.x + item.width * 0.5;
  const cy = item.y + item.height * 0.5;
  const rad = (item.rotation * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const hw = item.width * 0.5;
  const hh = item.height * 0.5;
  const corners = [
    [-hw, -hh],
    [hw, -hh],
    [hw, hh],
    [-hw, hh],
  ];
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const [dx, dy] of corners) {
    const wx = cx + dx * cos - dy * sin;
    const wy = cy + dx * sin + dy * cos;
    if (wx < minX) minX = wx;
    if (wy < minY) minY = wy;
    if (wx > maxX) maxX = wx;
    if (wy > maxY) maxY = wy;
  }
  return { x: minX, y: minY, w: maxX - minX, h: maxY - minY };
}

export function rectsIntersect(a: Rect, b: Rect): boolean {
  return a.x <= b.x + b.w && a.x + a.w >= b.x && a.y <= b.y + b.h && a.y + a.h >= b.y;
}

export function worldToItemLocal(item: BoardItem, pt: Point): Point {
  const cx = item.x + item.width * 0.5;
  const cy = item.y + item.height * 0.5;
  const dx = pt.x - cx;
  const dy = pt.y - cy;
  const rad = (-item.rotation * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  return {
    x: dx * cos - dy * sin + item.width * 0.5,
    y: dx * sin + dy * cos + item.height * 0.5,
  };
}

export function itemLocalToWorld(item: BoardItem, local: Point): Point {
  const cx = item.x + item.width * 0.5;
  const cy = item.y + item.height * 0.5;
  const dx = local.x - item.width * 0.5;
  const dy = local.y - item.height * 0.5;
  const rad = (item.rotation * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  return {
    x: cx + dx * cos - dy * sin,
    y: cy + dx * sin + dy * cos,
  };
}

export function supportsConnect(item: BoardItem): boolean {
  return (
    !item.deleted &&
    item.kind !== 'connector' &&
    item.kind !== 'stroke' &&
    item.kind !== 'frame' &&
    item.kind !== 'callout'
  );
}

export function cardinalPortPoint(item: BoardItem, port: CardinalPort): Point {
  const w = item.width;
  const h = item.height;
  const localMap: Record<CardinalPort, Point> = {
    top: { x: w * 0.5, y: 0 },
    right: { x: w, y: h * 0.5 },
    bottom: { x: w * 0.5, y: h },
    left: { x: 0, y: h * 0.5 },
  };
  return itemLocalToWorld(item, localMap[port]);
}

export function anchorPointForItem(item: BoardItem, port?: string): Point {
  if (port === 'top' || port === 'right' || port === 'bottom' || port === 'left') {
    return cardinalPortPoint(item, port);
  }
  return itemLocalToWorld(item, { x: item.width * 0.5, y: item.height * 0.5 });
}

export function nearestCardinalPort(item: BoardItem, targetWorld: Point): { port: CardinalPort; pt: Point } {
  const ports: CardinalPort[] = ['top', 'right', 'bottom', 'left'];
  let bestPort: CardinalPort = 'right';
  let bestPt = cardinalPortPoint(item, 'right');
  let bestDist = Infinity;
  for (const p of ports) {
    const pt = cardinalPortPoint(item, p);
    const d = Math.hypot(pt.x - targetWorld.x, pt.y - targetWorld.y);
    if (d < bestDist) {
      bestDist = d;
      bestPort = p;
      bestPt = pt;
    }
  }
  return { port: bestPort, pt: bestPt };
}

/**
 * Find the nearest connectable item's cardinal port within magnetic snap radius (or directly inside bounds).
 * Mirrors Desktop `view.py:_find_nearest_connect_port` so connectors snap effortlessly to boxes.
 */
export function findNearestConnectPort(
  doc: BoardDocument,
  worldPt: Point,
  zoom = 1.0,
  excludeIds?: Set<string>,
): { item: BoardItem; port: CardinalPort; pt: Point } | null {
  const snapR = Math.max(32, 28 / Math.max(0.25, zoom));
  const edgePad = Math.max(16, 14 / Math.max(0.25, zoom));
  const ports: CardinalPort[] = ['top', 'right', 'bottom', 'left'];
  let bestItem: BoardItem | null = null;
  let bestPort: CardinalPort = 'left';
  let bestPt: Point | null = null;
  let bestDist = snapR + 1;

  // Iterate highest z_index first so top-most overlapping box wins
  const candidates = doc.items
    .filter((it) => supportsConnect(it) && (!excludeIds || !excludeIds.has(it.id)))
    .sort((a, b) => b.z_index - a.z_index);

  for (const it of candidates) {
    const b = itemBoundingRect(it);
    if (
      worldPt.x < b.x - snapR - 24 ||
      worldPt.x > b.x + b.w + snapR + 24 ||
      worldPt.y < b.y - snapR - 24 ||
      worldPt.y > b.y + b.h + snapR + 24
    ) {
      continue;
    }
    const nearBox =
      worldPt.x >= b.x - edgePad &&
      worldPt.x <= b.x + b.w + edgePad &&
      worldPt.y >= b.y - edgePad &&
      worldPt.y <= b.y + b.h + edgePad;

    for (const port of ports) {
      const pt = cardinalPortPoint(it, port);
      const d = Math.hypot(worldPt.x - pt.x, worldPt.y - pt.y);
      if (d <= snapR && d < bestDist) {
        bestDist = d;
        bestItem = it;
        bestPort = port;
        bestPt = pt;
      }
    }

    if (nearBox && bestItem === null) {
      const nearest = nearestCardinalPort(it, worldPt);
      bestItem = it;
      bestPort = nearest.port;
      bestPt = nearest.pt;
      bestDist = 0;
    }
  }

  return bestItem && bestPt ? { item: bestItem, port: bestPort, pt: bestPt } : null;
}

export function connectorZIndex(doc: BoardDocument): number {
  const nonFrameZs = doc.items
    .filter((i) => !i.deleted && i.kind !== 'frame' && i.kind !== 'connector')
    .map((i) => i.z_index);
  if (!nonFrameZs.length) return 0;
  return Math.min(...nonFrameZs) - 0.05;
}

export function resolveConnectorEndpoints(
  conn: BoardItem,
  byId: Map<string, BoardItem>,
): { p1: Point; p2: Point; startAnchored: boolean; endAnchored: boolean } {
  const sp = (conn.data.start_pt as [number, number] | undefined) ?? [conn.x, conn.y];
  const ep = (conn.data.end_pt as [number, number] | undefined) ?? [conn.x + 120, conn.y];
  let p1: Point = { x: sp[0], y: sp[1] };
  let p2: Point = { x: ep[0], y: ep[1] };
  let startAnchored = false;
  let endAnchored = false;

  const sid = String(conn.data.start_item_id ?? '');
  if (sid) {
    const src = byId.get(sid);
    if (src && !src.deleted) {
      p1 = anchorPointForItem(src, String(conn.data.start_port ?? ''));
      startAnchored = true;
    }
  }
  const eid = String(conn.data.end_item_id ?? '');
  if (eid) {
    const dst = byId.get(eid);
    if (dst && !dst.deleted) {
      p2 = anchorPointForItem(dst, String(conn.data.end_port ?? ''));
      endAnchored = true;
    }
  }
  return { p1, p2, startAnchored, endAnchored };
}

export function buildMindmapBezier(
  start: Point,
  end: Point,
  startPort?: string,
  endPort?: string,
): { c1: Point; c2: Point } {
  const dist = Math.hypot(end.x - start.x, end.y - start.y);
  const handle = Math.max(38, Math.min(200, dist * 0.42));
  const dirVec = (port?: string): Point => {
    if (port === 'top') return { x: 0, y: -1 };
    if (port === 'bottom') return { x: 0, y: 1 };
    if (port === 'left') return { x: -1, y: 0 };
    if (port === 'right') return { x: 1, y: 0 };
    return Math.abs(end.x - start.x) >= Math.abs(end.y - start.y)
      ? { x: end.x >= start.x ? 1 : -1, y: 0 }
      : { x: 0, y: end.y >= start.y ? 1 : -1 };
  };
  const v1 = dirVec(startPort);
  const v2 = endPort
    ? dirVec(endPort)
    : { x: -v1.x, y: -v1.y };
  return {
    c1: { x: start.x + v1.x * handle, y: start.y + v1.y * handle },
    c2: { x: end.x + v2.x * handle, y: end.y + v2.y * handle },
  };
}

function pointToSegmentDist(p: Point, a: Point, b: Point): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const l2 = dx * dx + dy * dy;
  if (l2 === 0) return Math.hypot(p.x - a.x, p.y - a.y);
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}

export function hitTestItem(item: BoardItem, worldPt: Point, hitTolerance = 8): boolean {
  if (item.deleted) return false;

  if (item.kind === 'stroke') {
    const pts = (item.data.points as StrokePoint[] | undefined) ?? [];
    const tol = Math.max(hitTolerance, Number(item.data.width ?? 3) * 0.7 + 5);
    for (let i = 1; i < pts.length; i++) {
      const a = { x: item.x + pts[i - 1][0], y: item.y + pts[i - 1][1] };
      const b = { x: item.x + pts[i][0], y: item.y + pts[i][1] };
      if (pointToSegmentDist(worldPt, a, b) <= tol) return true;
    }
    return false;
  }

  if (item.kind === 'connector') {
    const sp = (item.data.start_pt as [number, number] | undefined) ?? [item.x, item.y];
    const ep = (item.data.end_pt as [number, number] | undefined) ?? [item.x + item.width, item.y + item.height];
    const p1 = { x: sp[0], y: sp[1] };
    const p2 = { x: ep[0], y: ep[1] };
    const isCurved = Boolean(item.data.curved || item.data.start_port || item.data.end_port);
    if (!isCurved) {
      return pointToSegmentDist(worldPt, p1, p2) <= hitTolerance + 4;
    }
    const { c1, c2 } = buildMindmapBezier(
      p1,
      p2,
      item.data.start_port as string | undefined,
      item.data.end_port as string | undefined,
    );
    let prev = p1;
    for (let i = 1; i <= 16; i++) {
      const t = i / 16;
      const mt = 1 - t;
      const cur = {
        x: mt ** 3 * p1.x + 3 * mt ** 2 * t * c1.x + 3 * mt * t ** 2 * c2.x + t ** 3 * p2.x,
        y: mt ** 3 * p1.y + 3 * mt ** 2 * t * c1.y + 3 * mt * t ** 2 * c2.y + t ** 3 * p2.y,
      };
      if (pointToSegmentDist(worldPt, prev, cur) <= hitTolerance + 4) return true;
      prev = cur;
    }
    return false;
  }

  if (item.kind === 'callout') {
    const bp = (item.data.box_pt as [number, number] | undefined) ?? [item.x + 120, item.y - 60];
    const bw = Number(item.data.box_w ?? 190);
    const bh = Number(item.data.box_h ?? 64);
    if (
      worldPt.x >= bp[0] - 4 &&
      worldPt.x <= bp[0] + bw + 4 &&
      worldPt.y >= bp[1] - 4 &&
      worldPt.y <= bp[1] + bh + 4
    ) {
      return true;
    }
    const tp = (item.data.target_pt as [number, number] | undefined) ?? [item.x, item.y];
    const attachX = tp[0] < bp[0] + bw * 0.5 ? bp[0] : bp[0] + bw;
    const attachY = bp[1] + bh * 0.5;
    const elbow = { x: (tp[0] + attachX) * 0.5, y: attachY };
    return (
      pointToSegmentDist(worldPt, { x: tp[0], y: tp[1] }, elbow) <= hitTolerance + 3 ||
      pointToSegmentDist(worldPt, elbow, { x: attachX, y: attachY }) <= hitTolerance + 3
    );
  }

  const local = worldToItemLocal(item, worldPt);

  if (item.kind === 'shape') {
    const stype = String(item.data.shape_type ?? 'rect');
    if (stype === 'line' || stype === 'arrow') {
      return (
        pointToSegmentDist(local, { x: 0, y: 0 }, { x: item.width, y: item.height }) <= hitTolerance + 4
      );
    }
    if (stype === 'ellipse') {
      const rx = Math.max(1, item.width * 0.5);
      const ry = Math.max(1, item.height * 0.5);
      const nx = (local.x - rx) / rx;
      const ny = (local.y - ry) / ry;
      return nx * nx + ny * ny <= 1.15;
    }
  }

  return local.x >= -4 && local.x <= item.width + 4 && local.y >= -4 && local.y <= item.height + 4;
}

// ------------------------------------------------------------------
// Text Measurement & Word-Wrap (matches ArchBoard Desktop TextBox wrap!)
// ------------------------------------------------------------------

let _measureCtx: CanvasRenderingContext2D | null = null;

function getMeasureCtx(): CanvasRenderingContext2D | null {
  if (_measureCtx) return _measureCtx;
  if (typeof document !== 'undefined') {
    const canvas = document.createElement('canvas');
    _measureCtx = canvas.getContext('2d');
  }
  return _measureCtx;
}

export const DEFAULT_FONT_FAMILY = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif';
export const TYPEWRITER_FONT_FAMILY =
  '"American Typewriter", "Aleo", "Courier New", Georgia, serif';

export function buildCssFont(
  fontSize: number,
  bold = false,
  italic = false,
  weight?: number,
  typewriter = false,
): string {
  const style = italic ? 'italic' : 'normal';
  const w = bold ? 700 : (weight ?? 400);
  // Desktop Qt uses point size (~1.333px on 96dpi Windows); scale cleanly for readable parity
  const px = Math.round(fontSize * 1.25);
  const family = typewriter ? TYPEWRITER_FONT_FAMILY : DEFAULT_FONT_FAMILY;
  return `${style} ${w} ${px}px ${family}`;
}

export function measureTextWidth(text: string, fontCss: string, fallbackPx = 18): number {
  const ctx = getMeasureCtx();
  if (ctx) {
    ctx.font = fontCss;
    return ctx.measureText(text).width;
  }
  // Fallback in non-DOM test environments (vitest node)
  const factor =
    fontCss.includes('American Typewriter') || fontCss.includes('Aleo') || fontCss.includes('Courier New')
      ? 0.62
      : fontCss.includes(' 700 ')
        ? 0.6
        : 0.56;
  return text.length * fallbackPx * factor;
}

export interface TextStyleRun {
  start: number;
  end: number;
  bold?: boolean;
  underline?: boolean;
  typewriter?: boolean;
}

export type InlineStyleKey = 'bold' | 'underline' | 'typewriter';

/**
 * Normalize inline formatting runs into sorted, non-overlapping minimal offset ranges
 * matching Desktop `normalize_text_runs` 1-to-1 for lossless 2-way Google Drive sync.
 */
export function normalizeTextRuns(
  rawRuns: unknown,
  textLen: number,
  baseBold = false,
  baseUnderline = false,
  baseTypewriter = false,
): TextStyleRun[] {
  if (!Array.isArray(rawRuns) || textLen <= 0) return [];

  const parsed: Array<{ s: number; e: number; bold?: boolean; underline?: boolean; typewriter?: boolean }> = [];
  const bounds = new Set<number>([0, textLen]);

  for (const item of rawRuns) {
    if (!item || typeof item !== 'object') continue;
    const r = item as Record<string, unknown>;
    const s = Math.max(0, Math.min(textLen, Math.floor(Number(r.start ?? 0))));
    const e = Math.max(0, Math.min(textLen, Math.floor(Number(r.end ?? 0))));
    if (!Number.isFinite(s) || !Number.isFinite(e) || e <= s) continue;
    const entry: { s: number; e: number; bold?: boolean; underline?: boolean; typewriter?: boolean } = { s, e };
    let hasAny = false;
    if (typeof r.bold === 'boolean') {
      entry.bold = r.bold;
      hasAny = true;
    }
    if (typeof r.underline === 'boolean') {
      entry.underline = r.underline;
      hasAny = true;
    }
    if (typeof r.typewriter === 'boolean') {
      entry.typewriter = r.typewriter;
      hasAny = true;
    }
    if (!hasAny) continue;
    parsed.push(entry);
    bounds.add(s);
    bounds.add(e);
  }

  if (!parsed.length) return [];
  const pts = Array.from(bounds).sort((a, b) => a - b);
  const out: TextStyleRun[] = [];

  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i];
    const b = pts[i + 1];
    if (b <= a) continue;
    let effB = baseBold;
    let effU = baseUnderline;
    let effT = baseTypewriter;
    for (const p of parsed) {
      if (p.s <= a && b <= p.e) {
        if (p.bold !== undefined) effB = p.bold;
        if (p.underline !== undefined) effU = p.underline;
        if (p.typewriter !== undefined) effT = p.typewriter;
      }
    }
    const diff: TextStyleRun = { start: a, end: b };
    let changed = false;
    if (effB !== baseBold) {
      diff.bold = effB;
      changed = true;
    }
    if (effU !== baseUnderline) {
      diff.underline = effU;
      changed = true;
    }
    if (effT !== baseTypewriter) {
      diff.typewriter = effT;
      changed = true;
    }
    if (!changed) continue;
    const prev = out[out.length - 1];
    if (
      prev &&
      prev.end === a &&
      prev.bold === diff.bold &&
      prev.underline === diff.underline &&
      prev.typewriter === diff.typewriter
    ) {
      prev.end = b;
    } else {
      out.push(diff);
    }
  }
  return out;
}

export function stripRunAttribute(rawRuns: unknown, styleKey: InlineStyleKey): TextStyleRun[] {
  if (!Array.isArray(rawRuns)) return [];
  const out: TextStyleRun[] = [];
  for (const item of rawRuns) {
    if (!item || typeof item !== 'object') continue;
    const r = { ...(item as TextStyleRun) };
    delete r[styleKey];
    if (r.bold !== undefined || r.underline !== undefined || r.typewriter !== undefined) {
      out.push(r);
    }
  }
  return out;
}

export function resolveStyleAtRange(
  rawRuns: unknown,
  textLen: number,
  selStart: number,
  selEnd: number,
  baseBold = false,
  baseUnderline = false,
  baseTypewriter = false,
): { bold: boolean; underline: boolean; typewriter: boolean } {
  const runs = normalizeTextRuns(rawRuns, textLen, baseBold, baseUnderline, baseTypewriter);
  const probeIdx = selEnd > selStart ? selStart : Math.max(0, selStart - 1);
  let bold = baseBold;
  let underline = baseUnderline;
  let typewriter = baseTypewriter;
  for (const r of runs) {
    if (r.start <= probeIdx && probeIdx < r.end) {
      if (r.bold !== undefined) bold = r.bold;
      if (r.underline !== undefined) underline = r.underline;
      if (r.typewriter !== undefined) typewriter = r.typewriter;
      break;
    }
  }
  return { bold, underline, typewriter };
}

export function toggleRangeInTextRuns(
  rawRuns: unknown,
  textLen: number,
  selStart: number,
  selEnd: number,
  styleKey: InlineStyleKey,
  baseBold = false,
  baseUnderline = false,
  baseTypewriter = false,
): { runs: TextStyleRun[]; appliedValue: boolean } {
  const s = Math.max(0, Math.min(textLen, Math.min(selStart, selEnd)));
  const e = Math.max(0, Math.min(textLen, Math.max(selStart, selEnd)));
  const existing = normalizeTextRuns(rawRuns, textLen, baseBold, baseUnderline, baseTypewriter);
  if (e <= s) {
    const cur = resolveStyleAtRange(existing, textLen, s, e, baseBold, baseUnderline, baseTypewriter);
    return { runs: existing, appliedValue: cur[styleKey] };
  }
  const cur = resolveStyleAtRange(existing, textLen, s, e, baseBold, baseUnderline, baseTypewriter);
  const nextVal = !cur[styleKey];
  const updated = normalizeTextRuns(
    [...existing, { start: s, end: e, [styleKey]: nextVal }],
    textLen,
    baseBold,
    baseUnderline,
    baseTypewriter,
  );
  return { runs: updated, appliedValue: nextVal };
}

export interface StyledTextSegment {
  text: string;
  width: number;
  bold: boolean;
  underline: boolean;
  typewriter: boolean;
  url: string | null;
}

export interface StyledTextLine {
  segments: StyledTextSegment[];
  totalWidth: number;
}

/**
 * Wrap text containing mixed per-character Bold / Underline / Typewriter runs and URLs
 * into exact styled lines for Canvas 2D rendering.
 */
export function wrapStyledTextLines(
  text: string,
  maxInnerWidth: number,
  fontSize: number,
  opts: {
    baseBold?: boolean;
    baseItalic?: boolean;
    baseUnderline?: boolean;
    baseTypewriter?: boolean;
    weight?: number;
    textRuns?: unknown;
    highlightLinks?: boolean;
  },
): StyledTextLine[] {
  const safeW = Math.max(16, maxInnerWidth);
  const px = Math.round(fontSize * 1.25);
  const bBold = Boolean(opts.baseBold);
  const bItalic = Boolean(opts.baseItalic);
  const bUl = Boolean(opts.baseUnderline);
  const bTw = Boolean(opts.baseTypewriter);
  const runs = normalizeTextRuns(opts.textRuns, text.length, bBold, bUl, bTw);

  // Collect URL ranges across full text
  const urlRanges: Array<{ start: number; end: number; url: string }> = [];
  if (opts.highlightLinks) {
    let m: RegExpExecArray | null;
    const re = new RegExp(URL_RE.source, 'gi');
    while ((m = re.exec(text)) !== null) {
      const trimmed = trimUrlTrailingPunct(m[0]);
      if (trimmed) {
        urlRanges.push({ start: m.index, end: m.index + trimmed.length, url: normalizeUrl(trimmed) });
      }
    }
  }

  const charStyle = (idx: number): { bold: boolean; underline: boolean; typewriter: boolean; url: string | null } => {
    let bold = bBold;
    let underline = bUl;
    let typewriter = bTw;
    for (const r of runs) {
      if (r.start <= idx && idx < r.end) {
        if (r.bold !== undefined) bold = r.bold;
        if (r.underline !== undefined) underline = r.underline;
        if (r.typewriter !== undefined) typewriter = r.typewriter;
        break;
      }
    }
    let url: string | null = null;
    for (const u of urlRanges) {
      if (u.start <= idx && idx < u.end) {
        url = u.url;
        break;
      }
    }
    return { bold, underline, typewriter, url };
  };

  const measureStyled = (str: string, bold: boolean, typewriter: boolean): number => {
    const f = buildCssFont(fontSize, bold, bItalic, opts.weight, typewriter);
    return measureTextWidth(str, f, px);
  };

  const lines: StyledTextLine[] = [];
  let paraStart = 0;

  while (paraStart <= text.length) {
    const nlIdx = text.indexOf('\n', paraStart);
    const paraEnd = nlIdx === -1 ? text.length : nlIdx;

    if (paraEnd === paraStart) {
      lines.push({ segments: [], totalWidth: 0 });
    } else {
      // Split paragraph into atomic tokens (whitespace runs vs word runs) preserving global indices
      const para = text.slice(paraStart, paraEnd);
      const tokenMatches = para.matchAll(/(\s+|\S+)/g);
      let curSegs: StyledTextSegment[] = [];
      let curW = 0;

      const pushSeg = (seg: StyledTextSegment) => {
        if (!seg.text) return;
        const prev = curSegs[curSegs.length - 1];
        if (
          prev &&
          prev.bold === seg.bold &&
          prev.underline === seg.underline &&
          prev.typewriter === seg.typewriter &&
          prev.url === seg.url
        ) {
          prev.text += seg.text;
          prev.width = measureStyled(prev.text, prev.bold, prev.typewriter);
        } else {
          curSegs.push(seg);
        }
        curW = curSegs.reduce((acc, s) => acc + s.width, 0);
      };

      const flushLine = () => {
        // Trim trailing whitespace segment width cleanly
        while (curSegs.length > 0 && /^\s+$/.test(curSegs[curSegs.length - 1].text)) {
          curSegs.pop();
        }
        const totalWidth = curSegs.reduce((acc, s) => acc + s.width, 0);
        lines.push({ segments: curSegs, totalWidth });
        curSegs = [];
        curW = 0;
      };

      const sliceStyledToken = (absStart: number, absEnd: number): StyledTextSegment[] => {
        const segs: StyledTextSegment[] = [];
        for (let i = absStart; i < absEnd; i++) {
          const ch = text[i];
          const st = charStyle(i);
          const prev = segs[segs.length - 1];
          if (
            prev &&
            prev.bold === st.bold &&
            prev.underline === st.underline &&
            prev.typewriter === st.typewriter &&
            prev.url === st.url
          ) {
            prev.text += ch;
          } else {
            segs.push({ text: ch, width: 0, ...st });
          }
        }
        for (const s of segs) {
          s.width = measureStyled(s.text, s.bold, s.typewriter);
        }
        return segs;
      };

      for (const tm of tokenMatches) {
        const tokText = tm[0];
        const absStart = paraStart + (tm.index ?? 0);
        const absEnd = absStart + tokText.length;
        const isWs = /^\s+$/.test(tokText);
        const tokSegs = sliceStyledToken(absStart, absEnd);
        const tokW = tokSegs.reduce((acc, s) => acc + s.width, 0);

        if (isWs) {
          if (curSegs.length === 0 || curW + tokW <= safeW) {
            for (const s of tokSegs) pushSeg(s);
          } else {
            flushLine();
          }
          continue;
        }

        if (curW + tokW <= safeW) {
          for (const s of tokSegs) pushSeg(s);
        } else if (curSegs.length > 0 && tokW <= safeW) {
          flushLine();
          for (const s of tokSegs) pushSeg(s);
        } else {
          if (curSegs.length > 0) flushLine();
          // Break super-long unbroken token char-by-char
          for (let i = absStart; i < absEnd; i++) {
            const ch = text[i];
            const st = charStyle(i);
            const chW = measureStyled(ch, st.bold, st.typewriter);
            if (curSegs.length > 0 && curW + chW > safeW) {
              flushLine();
            }
            pushSeg({ text: ch, width: chW, ...st });
          }
        }
      }
      flushLine();
    }

    if (nlIdx === -1) break;
    paraStart = nlIdx + 1;
  }

  return lines.length ? lines : [{ segments: [], totalWidth: 0 }];
}

/**
 * Word-wrap text into lines fitting inside `maxInnerWidth`, breaking long unbroken tokens
 * cleanly (matches Qt's `QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere`).
 */
export function wrapTextLines(
  text: string,
  maxInnerWidth: number,
  fontCss: string,
  fallbackPx = 18,
): string[] {
  const safeW = Math.max(16, maxInnerWidth);
  const paragraphs = text.split('\n');
  const lines: string[] = [];

  for (const para of paragraphs) {
    if (!para) {
      lines.push('');
      continue;
    }
    const tokens = para.split(/(\s+)/);
    let current = '';
    for (const tok of tokens) {
      if (!tok) continue;
      const candidate = current ? current + tok : tok.trimStart();
      if (!current && tok.trim() === '') {
        current = tok;
        continue;
      }
      const candW = measureTextWidth(candidate, fontCss, fallbackPx);
      if (candW <= safeW) {
        current = candidate;
      } else if (current) {
        lines.push(current.trimEnd());
        const nextTok = tok.trimStart();
        if (!nextTok) {
          current = '';
        } else if (measureTextWidth(nextTok, fontCss, fallbackPx) <= safeW) {
          current = nextTok;
        } else {
          // Break single super-long word character-by-character
          let chunk = '';
          for (const ch of nextTok) {
            if (chunk && measureTextWidth(chunk + ch, fontCss, fallbackPx) > safeW) {
              lines.push(chunk);
              chunk = ch;
            } else {
              chunk += ch;
            }
          }
          current = chunk;
        }
      } else {
        // First token itself exceeds safeW
        let chunk = '';
        for (const ch of tok) {
          if (chunk && measureTextWidth(chunk + ch, fontCss, fallbackPx) > safeW) {
            lines.push(chunk);
            chunk = ch;
          } else {
            chunk += ch;
          }
        }
        current = chunk;
      }
    }
    lines.push(current);
  }
  return lines.length ? lines : [''];
}

export function computeTextboxAutofitSize(
  text: string,
  fontSize: number,
  bold = false,
  italic = false,
  minW = 64,
  minH = 34,
  typewriter = false,
): { w: number; h: number } {
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const padX = 20;
  const padY = 12;
  const baseMinH = Math.max(minH, Math.ceil(lh) + padY);
  if (!text) return { w: minW, h: baseMinH };
  const fontCss = buildCssFont(fontSize, bold, italic, undefined, typewriter);
  const rawLines = text.split('\n');
  let maxW = 0;
  for (const line of rawLines) {
    maxW = Math.max(maxW, measureTextWidth(line, fontCss, px));
  }
  return {
    w: Math.round(Math.max(minW, Math.ceil(maxW) + padX)),
    h: Math.round(Math.max(baseMinH, Math.ceil(rawLines.length * lh) + padY)),
  };
}

export function computeTextboxWrappedSize(
  text: string,
  fontSize: number,
  targetW: number,
  bold = false,
  italic = false,
  minW = 48,
  minH = 34,
  typewriter = false,
): { w: number; h: number } {
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const padX = 12;
  const padY = 12;
  const boxW = Math.max(minW, targetW);
  const baseMinH = Math.max(minH, Math.ceil(lh) + padY);
  if (!text) return { w: Math.round(boxW), h: baseMinH };
  const fontCss = buildCssFont(fontSize, bold, italic, undefined, typewriter);
  const lines = wrapTextLines(text, Math.max(16, boxW - padX - 2), fontCss, px);
  return {
    w: Math.round(boxW),
    h: Math.round(Math.max(baseMinH, Math.ceil(lines.length * lh) + padY)),
  };
}

export function computeStickyAutofitHeight(
  text: string,
  fontSize: number,
  width: number,
  minH = 180,
  bold = false,
  typewriter = false,
): number {
  if (!text) return Math.round(minH);
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const fontCss = buildCssFont(fontSize, bold, false, undefined, typewriter);
  const lines = wrapTextLines(text, Math.max(40, width - 28), fontCss, px);
  return Math.round(Math.max(minH, Math.ceil(lines.length * lh) + 38));
}

// ------------------------------------------------------------------
// Shape / Geometry Text Adaptive Scaling & Fit-to-Text (Desktop Parity)
// ------------------------------------------------------------------

export function shapeTextInnerRect(w: number, h: number, shapeType = 'rect'): Rect {
  if (shapeType === 'ellipse') {
    const mx = Math.max(16, w * 0.16);
    const my = Math.max(12, h * 0.16);
    return { x: mx, y: my, w: Math.max(20, w - mx * 2), h: Math.max(18, h - my * 2) };
  }
  return { x: 14, y: 10, w: Math.max(20, w - 28), h: Math.max(18, h - 20) };
}

export function computeSmartAdaptiveFontSize(
  text: string,
  baseFontSize: number,
  innerW: number,
  innerH: number,
  scaleHint = 1.0,
  bold = false,
  typewriter = false,
): number {
  if (!text.trim()) return Math.max(8, Math.round(baseFontSize));
  const iw = Math.max(24, innerW);
  const ih = Math.max(18, innerH);
  const target = Math.max(9, Math.min(56, Math.round(baseFontSize * Math.max(0.55, Math.min(2.8, scaleHint)))));

  const fits = (sz: number): boolean => {
    const px = Math.round(sz * 1.25);
    const lh = Math.max(px * 1.35, 20);
    const fontCss = buildCssFont(sz, bold, false, 500, typewriter);
    const lines = wrapTextLines(text, iw, fontCss, px);
    return lines.length * lh <= ih + 2;
  };

  let sz = target;
  while (sz > 8 && !fits(sz)) {
    sz -= 1;
  }
  return sz;
}

export function resolveShapeFontSize(item: BoardItem): number {
  const baseFs = Math.max(8, Math.round(Number(item.data.font_size ?? 14)));
  if (item.data.font_size_manual) {
    return baseFs;
  }
  const text = String(item.data.text ?? '');
  if (!text.trim()) return baseFs;
  const stype = String(item.data.shape_type ?? 'rect');
  const inner = shapeTextInnerRect(item.width, item.height, stype);
  const refW = Number(item.data.text_ref_w ?? 0);
  const refH = Number(item.data.text_ref_h ?? 0);
  const scaleHint =
    refW > 10 && refH > 10 ? Math.sqrt((item.width * item.height) / Math.max(1, refW * refH)) : 1.0;
  return computeSmartAdaptiveFontSize(
    text,
    baseFs,
    inner.w,
    inner.h,
    scaleHint,
    Boolean(item.data.bold),
    Boolean(item.data.typewriter),
  );
}

/**
 * Auto-expand a Shape geometry when typing text: wraps at current width -> grows vertically,
 * then horizontally if overly tall/narrow (matches Desktop `compute_shape_autofit_size`).
 */
export function computeShapeAutofitSize(
  text: string,
  fontSize: number,
  curW: number,
  curH: number,
  shapeType = 'rect',
  bold = false,
  typewriter = false,
): { w: number; h: number } {
  let w = Math.max(80, curW);
  let h = Math.max(48, curH);
  if (!text.trim()) return { w: Math.round(w * 10) / 10, h: Math.round(h * 10) / 10 };

  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const fontCss = buildCssFont(fontSize, bold, false, 500, typewriter);
  const isEllipse = shapeType === 'ellipse';
  const padY = 20;

  const measureH = (targetW: number): number => {
    const pxPad = isEllipse ? Math.max(32, targetW * 0.32) : 28;
    const innerW = Math.max(36, targetW - pxPad);
    const lines = wrapTextLines(text, innerW, fontCss, px);
    return lines.length * lh;
  };

  let reqH = measureH(w);
  const neededH = isEllipse ? reqH / 0.68 : reqH + padY;
  if (neededH > h) h = neededH;

  const words = text.split(/\s+/).filter(Boolean);
  let longestWord = 0;
  for (const tok of words) {
    longestWord = Math.max(longestWord, measureTextWidth(tok, fontCss, px));
  }
  const minWForWord = isEllipse ? longestWord / 0.68 + 14 : longestWord + 34;
  if (minWForWord > w) {
    w = Math.min(640, minWForWord);
    reqH = measureH(w);
    h = Math.max(curH, isEllipse ? reqH / 0.68 : reqH + padY);
  }

  const maxRatio = isEllipse ? 0.85 : 0.92;
  while (h > w * maxRatio && w < 560) {
    w = Math.min(560, w + 36);
    reqH = measureH(w);
    h = Math.max(curH, isEllipse ? reqH / 0.68 : reqH + padY);
  }

  return { w: Math.round(w * 10) / 10, h: Math.round(h * 10) / 10 };
}

/**
 * Fit a Shape frame snugly to wrapped `text` at fixed `fontSize`, respecting `targetW` as wrap width.
 * Mirrors Desktop `compute_shape_fit_to_text_at_width` — shrinks excess padding and hugs text cleanly.
 */
export function computeShapeFitToTextAtWidth(
  text: string,
  fontSize: number,
  targetW: number,
  shapeType = 'rect',
  minW = 72,
  minH = 40,
  bold = false,
  typewriter = false,
): { w: number; h: number } {
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const fontCss = buildCssFont(fontSize, bold, false, 500, typewriter);
  const isEllipse = shapeType === 'ellipse';
  const padX = 34;
  const padY = 24;

  if (!text.trim()) {
    return {
      w: Math.round(Math.max(minW, targetW) * 10) / 10,
      h: Math.round(Math.max(minH, lh + padY) * 10) / 10,
    };
  }

  const words = text.split(/\s+/).filter(Boolean);
  let longestWord = 0;
  for (const tok of words) {
    longestWord = Math.max(longestWord, measureTextWidth(tok, fontCss, px));
  }
  const minInnerForWord = Math.ceil(longestWord) + 6;
  const rawW = Math.max(minW, targetW);
  const wrapInnerW = isEllipse ? Math.max(minInnerForWord, rawW * 0.68) : Math.max(minInnerForWord, rawW - padX);

  const lines = wrapTextLines(text, wrapInnerW, fontCss, px);
  let maxLineW = 0;
  for (const line of lines) {
    maxLineW = Math.max(maxLineW, measureTextWidth(line, fontCss, px));
  }
  const actualInnerW = Math.max(minInnerForWord, Math.ceil(maxLineW) + 4);
  const actualInnerH = Math.max(Math.ceil(lh), Math.ceil(lines.length * lh));

  const fitW = isEllipse ? Math.max(minW, Math.ceil(actualInnerW / 0.68) + 8) : Math.max(minW, actualInnerW + padX);
  const fitH = isEllipse ? Math.max(minH, Math.ceil(actualInnerH / 0.68) + 8) : Math.max(minH, actualInnerH + padY);
  return { w: Math.round(fitW * 10) / 10, h: Math.round(fitH * 10) / 10 };
}

// ------------------------------------------------------------------
// Exact Hyperlink Span Layout & Hit-Testing (Desktop Parity)
// ------------------------------------------------------------------

export interface PositionedLinkSpan {
  text: string;
  url: string | null;
  x: number;
  w: number;
}

export function layoutLineLinkSpans(
  line: string,
  fontCss: string,
  fallbackPx: number,
  rectX: number,
  rectW: number,
  align: TextAlignMode,
): PositionedLinkSpan[] {
  const segments = splitLineIntoLinkSegments(line);
  const widths = segments.map((s) => measureTextWidth(s.text, fontCss, fallbackPx));
  const totalW = widths.reduce((a, b) => a + b, 0);
  let curX = align === 'center' ? rectX + (rectW - totalW) * 0.5 : align === 'right' ? rectX + (rectW - totalW) : rectX;
  return segments.map((seg, idx) => {
    const span: PositionedLinkSpan = { text: seg.text, url: seg.url, x: curX, w: widths[idx] };
    curX += widths[idx];
    return span;
  });
}

export function hitTestHyperlink(
  item: BoardItem,
  worldPt: Point,
): { url: string; raw: string } | null {
  if (item.deleted) return null;
  const text = String(item.data.text ?? '');
  if (!text || extractUrls(text).length === 0) return null;

  let localPt: Point;
  let rect: Rect;
  let fontSize: number;
  const bold = Boolean(item.data.bold);
  const italic = Boolean(item.data.italic);
  const typewriter = Boolean(item.data.typewriter);
  let weight: number | undefined;
  let valignCenter = false;

  if (item.kind === 'text') {
    localPt = worldToItemLocal(item, worldPt);
    rect = { x: 6, y: 4, w: Math.max(16, item.width - 12), h: Math.max(16, item.height - 8) };
    fontSize = Number(item.data.font_size ?? 18);
  } else if (item.kind === 'sticky') {
    localPt = worldToItemLocal(item, worldPt);
    rect = { x: 14, y: 18, w: Math.max(20, item.width - 28), h: Math.max(20, item.height - 30) };
    fontSize = Number(item.data.font_size ?? 14);
  } else if (item.kind === 'callout') {
    localPt = worldPt;
    const bp = (item.data.box_pt as [number, number] | undefined) ?? [item.x + 120, item.y - 60];
    const bw = Number(item.data.box_w ?? 190);
    const bh = Number(item.data.box_h ?? 64);
    rect = { x: bp[0] + 10, y: bp[1] + 6, w: Math.max(20, bw - 20), h: Math.max(16, bh - 12) };
    fontSize = Number(item.data.font_size ?? 12);
    weight = 500;
    valignCenter = true;
  } else if (item.kind === 'shape' && ['rect', 'ellipse'].includes(String(item.data.shape_type ?? 'rect'))) {
    localPt = worldToItemLocal(item, worldPt);
    rect = shapeTextInnerRect(item.width, item.height, String(item.data.shape_type ?? 'rect'));
    fontSize = resolveShapeFontSize(item);
    weight = 500;
    valignCenter = true;
  } else {
    return null;
  }

  if (
    localPt.x < rect.x - 4 ||
    localPt.x > rect.x + rect.w + 4 ||
    localPt.y < rect.y - 4 ||
    localPt.y > rect.y + rect.h + 4
  ) {
    return null;
  }

  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const fontCss = buildCssFont(fontSize, bold, italic, weight, typewriter);
  const align = resolveTextAlign(item);
  const lines = wrapTextLines(text, Math.max(16, rect.w), fontCss, px);
  const totalH = lines.length * lh;
  const startY = valignCenter ? rect.y + Math.max(0, (rect.h - totalH) * 0.5) : rect.y;

  const rowIdx = Math.floor((localPt.y - startY) / lh);
  if (rowIdx < 0 || rowIdx >= lines.length) return null;

  const spans = layoutLineLinkSpans(lines[rowIdx], fontCss, px, rect.x, rect.w, align);
  for (const span of spans) {
    if (!span.url) continue;
    if (localPt.x >= span.x - 3 && localPt.x <= span.x + span.w + 3) {
      return { url: span.url, raw: span.text };
    }
  }
  return null;
}

// ------------------------------------------------------------------
// Smart Alignment Snapping (Outer Edges + Horizontal/Vertical Center)
// ------------------------------------------------------------------

export function computeMoveSnap(
  doc: BoardDocument,
  movingIds: Set<string>,
  proposedRect: Rect,
  threshold = 8,
): { dx: number; dy: number; guides: AlignGuide[] } {
  const mLeft = proposedRect.x;
  const mRight = proposedRect.x + proposedRect.w;
  const mCx = proposedRect.x + proposedRect.w * 0.5;
  const mTop = proposedRect.y;
  const mBottom = proposedRect.y + proposedRect.h;
  const mCy = proposedRect.y + proposedRect.h * 0.5;

  let bestDx = 0;
  let bestXDist = threshold + 0.001;
  let bestXGuide: AlignGuide | null = null;

  let bestDy = 0;
  let bestYDist = threshold + 0.001;
  let bestYGuide: AlignGuide | null = null;

  for (const it of doc.items) {
    if (it.deleted || movingIds.has(it.id) || it.kind === 'connector' || it.kind === 'stroke') continue;
    const r = itemBoundingRect(it);
    const tLeft = r.x;
    const tRight = r.x + r.w;
    const tCx = r.x + r.w * 0.5;
    const tTop = r.y;
    const tBottom = r.y + r.h;
    const tCy = r.y + r.h * 0.5;

    const xPairs: Array<[number, number, 'edge' | 'center']> = [
      [mLeft, tLeft, 'edge'],
      [mLeft, tRight, 'edge'],
      [mRight, tLeft, 'edge'],
      [mRight, tRight, 'edge'],
      [mCx, tCx, 'center'],
    ];
    for (const [mVal, tVal, kind] of xPairs) {
      const diff = tVal - mVal;
      const dist = Math.abs(diff);
      if (dist < bestXDist) {
        bestXDist = dist;
        bestDx = diff;
        bestXGuide = {
          orient: 'v',
          coord: tVal,
          spanA: Math.min(mTop, tTop) - 24,
          spanB: Math.max(mBottom, tBottom) + 24,
          kind,
        };
      }
    }

    const yPairs: Array<[number, number, 'edge' | 'center']> = [
      [mTop, tTop, 'edge'],
      [mTop, tBottom, 'edge'],
      [mBottom, tTop, 'edge'],
      [mBottom, tBottom, 'edge'],
      [mCy, tCy, 'center'],
    ];
    for (const [mVal, tVal, kind] of yPairs) {
      const diff = tVal - mVal;
      const dist = Math.abs(diff);
      if (dist < bestYDist) {
        bestYDist = dist;
        bestDy = diff;
        bestYGuide = {
          orient: 'h',
          coord: tVal,
          spanA: Math.min(mLeft, tLeft) - 24,
          spanB: Math.max(mRight, tRight) + 24,
          kind,
        };
      }
    }
  }

  const guides: AlignGuide[] = [];
  if (bestXGuide) guides.push(bestXGuide);
  if (bestYGuide) guides.push(bestYGuide);
  return { dx: bestDx, dy: bestDy, guides };
}

/**
 * Smart bounding-box alignment snapping while scaling/resizing an object.
 * Snaps active dragged edges ('l', 'r', 't', 'b') against surrounding objects'
 * outer edges (left/right/top/bottom) and center lines (cx/cy).
 */
export function computeResizeSnap(
  doc: BoardDocument,
  resizingId: string,
  proposedRect: Rect,
  activeEdges: Set<'l' | 'r' | 't' | 'b'>,
  threshold = 8,
): { dx: number; dy: number; guides: AlignGuide[] } {
  const mLeft = proposedRect.x;
  const mRight = proposedRect.x + proposedRect.w;
  const mTop = proposedRect.y;
  const mBottom = proposedRect.y + proposedRect.h;

  let bestDx = 0;
  let bestXDist = threshold + 0.001;
  let bestXGuide: AlignGuide | null = null;

  let bestDy = 0;
  let bestYDist = threshold + 0.001;
  let bestYGuide: AlignGuide | null = null;

  const snapX = activeEdges.has('l') || activeEdges.has('r');
  const snapY = activeEdges.has('t') || activeEdges.has('b');

  for (const it of doc.items) {
    if (it.deleted || it.id === resizingId || it.kind === 'connector' || it.kind === 'stroke') continue;
    const r = itemBoundingRect(it);
    const tLeft = r.x;
    const tRight = r.x + r.w;
    const tCx = r.x + r.w * 0.5;
    const tTop = r.y;
    const tBottom = r.y + r.h;
    const tCy = r.y + r.h * 0.5;

    if (snapX) {
      const mEdge = activeEdges.has('r') ? mRight : mLeft;
      const targets: Array<[number, 'edge' | 'center']> = [
        [tLeft, 'edge'],
        [tRight, 'edge'],
        [tCx, 'center'],
      ];
      for (const [tVal, kind] of targets) {
        const diff = tVal - mEdge;
        const dist = Math.abs(diff);
        if (dist < bestXDist) {
          bestXDist = dist;
          bestDx = diff;
          bestXGuide = {
            orient: 'v',
            coord: tVal,
            spanA: Math.min(mTop, tTop) - 24,
            spanB: Math.max(mBottom, tBottom) + 24,
            kind,
          };
        }
      }
    }

    if (snapY) {
      const mEdge = activeEdges.has('b') ? mBottom : mTop;
      const targets: Array<[number, 'edge' | 'center']> = [
        [tTop, 'edge'],
        [tBottom, 'edge'],
        [tCy, 'center'],
      ];
      for (const [tVal, kind] of targets) {
        const diff = tVal - mEdge;
        const dist = Math.abs(diff);
        if (dist < bestYDist) {
          bestYDist = dist;
          bestDy = diff;
          bestYGuide = {
            orient: 'h',
            coord: tVal,
            spanA: Math.min(mLeft, tLeft) - 24,
            spanB: Math.max(mRight, tRight) + 24,
            kind,
          };
        }
      }
    }
  }

  const guides: AlignGuide[] = [];
  if (bestXGuide) guides.push(bestXGuide);
  if (bestYGuide) guides.push(bestYGuide);
  return { dx: bestDx, dy: bestDy, guides };
}

export function findMatchesInDocument(doc: BoardDocument, query: string): FindMatch[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const matches: FindMatch[] = [];
  for (const it of doc.items) {
    if (it.deleted) continue;
    let raw = '';
    if (it.kind === 'frame') raw = String(it.data.title ?? '');
    else if (it.kind === 'sticky' || it.kind === 'text' || it.kind === 'callout' || it.kind === 'shape') {
      raw = String(it.data.text ?? '');
    } else if (it.kind === 'image' || it.kind === 'pdf_page') {
      raw = String(it.data.filename ?? '');
    }
    if (raw && raw.toLowerCase().includes(q)) {
      matches.push({
        itemId: it.id,
        kind: it.kind,
        rect: itemBoundingRect(it),
        snippet: raw.slice(0, 64),
      });
    }
  }
  matches.sort((a, b) => a.rect.y - b.rect.y || a.rect.x - b.rect.x);
  return matches;
}

// ------------------------------------------------------------------
// Quick Arrange Mindmap (Exact Port of Desktop `scene.py:quick_arrange_mindmap`)
// ------------------------------------------------------------------

export function extractMindmapSelectionGraph(
  doc: BoardDocument,
  selectedIds: Set<string>,
): { nodes: Map<string, BoardItem>; connectors: BoardItem[] } {
  const nodes = new Map<string, BoardItem>();
  if (!selectedIds.size) return { nodes, connectors: [] };

  const activeById = new Map<string, BoardItem>();
  for (const it of doc.items) {
    if (!it.deleted) activeById.set(it.id, it);
  }

  for (const id of selectedIds) {
    const it = activeById.get(id);
    if (!it) continue;
    if (it.kind !== 'connector') {
      nodes.set(it.id, it);
    } else {
      // If user selected connectors directly, include their live endpoint nodes
      for (const key of ['start_item_id', 'end_item_id'] as const) {
        const eid = String(it.data[key] ?? '');
        const endItem = eid ? activeById.get(eid) : undefined;
        if (endItem && endItem.kind !== 'connector') {
          nodes.set(endItem.id, endItem);
        }
      }
    }
  }

  if (nodes.size < 2) return { nodes, connectors: [] };

  const connectors: BoardItem[] = [];
  for (const it of activeById.values()) {
    if (it.kind !== 'connector') continue;
    const sid = String(it.data.start_item_id ?? '');
    const eid = String(it.data.end_item_id ?? '');
    if (nodes.has(sid) && nodes.has(eid) && sid !== eid) {
      connectors.push(it);
    }
  }

  return { nodes, connectors };
}

export function selectionHasMindmapConnections(doc: BoardDocument, selectedIds: Set<string>): boolean {
  const { nodes, connectors } = extractMindmapSelectionGraph(doc, selectedIds);
  return nodes.size >= 2 && connectors.length >= 1;
}

export function arrangeMindmapLayout(
  doc: BoardDocument,
  selectedIds: Set<string>,
  direction: 'lr' | 'tb' = 'lr',
  hGap = 96,
  vGap = 34,
): { items: BoardItem[]; changed: boolean; movedIds: Set<string> } {
  const { nodes, connectors } = extractMindmapSelectionGraph(doc, selectedIds);
  if (nodes.size < 2 || connectors.length === 0) {
    return { items: doc.items, changed: false, movedIds: new Set() };
  }

  const bounds = new Map<string, Rect>();
  const sizes = new Map<string, [number, number]>();
  for (const [nid, item] of nodes.entries()) {
    const b = itemBoundingRect(item);
    bounds.set(nid, b);
    sizes.set(nid, [b.w, b.h]);
  }

  const adj = new Map<string, string[]>();
  const inDeg = new Map<string, number>();
  for (const nid of nodes.keys()) {
    adj.set(nid, []);
    inDeg.set(nid, 0);
  }
  for (const conn of connectors) {
    const u = String(conn.data.start_item_id ?? '');
    const v = String(conn.data.end_item_id ?? '');
    const list = adj.get(u);
    if (list && !list.includes(v)) {
      list.push(v);
      inDeg.set(v, (inDeg.get(v) ?? 0) + 1);
    }
  }

  // Preserve natural spatial order of siblings
  const cmpSibling = (a: string, b: string): number => {
    const ba = bounds.get(a)!;
    const bb = bounds.get(b)!;
    return direction === 'lr' ? ba.y - bb.y || ba.x - bb.x : ba.x - bb.x || ba.y - bb.y;
  };
  const cmpFallback = (a: string, b: string): number => {
    const ba = bounds.get(a)!;
    const bb = bounds.get(b)!;
    return direction === 'lr' ? ba.x - bb.x || ba.y - bb.y : ba.y - bb.y || ba.x - bb.x;
  };

  for (const list of adj.values()) {
    list.sort(cmpSibling);
  }

  let roots = Array.from(nodes.keys())
    .filter((nid) => (inDeg.get(nid) ?? 0) === 0)
    .sort(cmpSibling);
  if (!roots.length) {
    roots = [Array.from(nodes.keys()).sort(cmpFallback)[0]];
  }

  // Build cycle-safe spanning forest with BFS levels
  const visited = new Set<string>();
  const depth = new Map<string, number>();
  const treeChildren = new Map<string, string[]>();
  for (const nid of nodes.keys()) treeChildren.set(nid, []);
  const forestRoots: string[] = [];

  const visitTree = (rootId: string) => {
    forestRoots.push(rootId);
    visited.add(rootId);
    depth.set(rootId, 0);
    const queue = [rootId];
    while (queue.length > 0) {
      const u = queue.shift()!;
      for (const v of adj.get(u) ?? []) {
        if (!visited.has(v)) {
          visited.add(v);
          depth.set(v, (depth.get(u) ?? 0) + 1);
          treeChildren.get(u)!.push(v);
          queue.push(v);
        }
      }
    }
  };

  for (const r of roots) {
    if (!visited.has(r)) visitTree(r);
  }
  for (const rem of Array.from(nodes.keys()).sort(cmpFallback)) {
    if (!visited.has(rem)) visitTree(rem);
  }

  const maxDepth = Math.max(0, ...Array.from(depth.values()));
  const newPos = new Map<string, [number, number]>();

  const allBounds = Array.from(bounds.values());
  const anchorX = Math.min(...allBounds.map((b) => b.x));
  const anchorY = Math.min(...allBounds.map((b) => b.y));

  if (direction === 'lr') {
    // Left -> Right: exact left-edge alignment per depth column, uniform vertical spacing
    const colW = new Array<number>(maxDepth + 1).fill(0);
    for (const [nid, d] of depth.entries()) {
      colW[d] = Math.max(colW[d], sizes.get(nid)![0]);
    }
    const colX = new Array<number>(maxDepth + 1).fill(anchorX);
    for (let d = 1; d <= maxDepth; d++) {
      colX[d] = colX[d - 1] + colW[d - 1] + hGap;
    }

    const subH = new Map<string, number>();
    const calcSubH = (u: string): number => {
      const ch = treeChildren.get(u) ?? [];
      const h = sizes.get(u)![1];
      if (!ch.length) {
        subH.set(u, h);
        return h;
      }
      const total = ch.reduce((acc, c) => acc + calcSubH(c), 0) + vGap * (ch.length - 1);
      const val = Math.max(h, total);
      subH.set(u, val);
      return val;
    };

    const placeLR = (u: string, yStart: number) => {
      const ch = treeChildren.get(u) ?? [];
      const h = sizes.get(u)![1];
      const x = colX[depth.get(u) ?? 0];
      if (!ch.length) {
        newPos.set(u, [x, yStart + ((subH.get(u) ?? h) - h) * 0.5]);
        return;
      }
      const childrenTotal = ch.reduce((acc, c) => acc + (subH.get(c) ?? 0), 0) + vGap * (ch.length - 1);
      let cy = yStart + Math.max(0, ((subH.get(u) ?? h) - childrenTotal) * 0.5);
      for (const c of ch) {
        placeLR(c, cy);
        cy += (subH.get(c) ?? 0) + vGap;
      }
      const firstTop = newPos.get(ch[0])![1];
      const lastChild = ch[ch.length - 1];
      const lastBot = newPos.get(lastChild)![1] + sizes.get(lastChild)![1];
      newPos.set(u, [x, (firstTop + lastBot) * 0.5 - h * 0.5]);
    };

    let curY = anchorY;
    const treeGap = vGap * 1.6;
    for (const r of forestRoots) {
      calcSubH(r);
      placeLR(r, curY);
      curY += (subH.get(r) ?? 0) + treeGap;
    }
  } else {
    // Top -> Bottom: exact top-edge alignment per depth row, uniform horizontal spacing
    const tierGap = Math.max(68, hGap * 0.8);
    const sibGap = Math.max(28, vGap * 1.15);

    const rowH = new Array<number>(maxDepth + 1).fill(0);
    for (const [nid, d] of depth.entries()) {
      rowH[d] = Math.max(rowH[d], sizes.get(nid)![1]);
    }
    const rowY = new Array<number>(maxDepth + 1).fill(anchorY);
    for (let d = 1; d <= maxDepth; d++) {
      rowY[d] = rowY[d - 1] + rowH[d - 1] + tierGap;
    }

    const subW = new Map<string, number>();
    const calcSubW = (u: string): number => {
      const ch = treeChildren.get(u) ?? [];
      const w = sizes.get(u)![0];
      if (!ch.length) {
        subW.set(u, w);
        return w;
      }
      const total = ch.reduce((acc, c) => acc + calcSubW(c), 0) + sibGap * (ch.length - 1);
      const val = Math.max(w, total);
      subW.set(u, val);
      return val;
    };

    const placeTB = (u: string, xStart: number) => {
      const ch = treeChildren.get(u) ?? [];
      const w = sizes.get(u)![0];
      const y = rowY[depth.get(u) ?? 0];
      if (!ch.length) {
        newPos.set(u, [xStart + ((subW.get(u) ?? w) - w) * 0.5, y]);
        return;
      }
      const childrenTotal = ch.reduce((acc, c) => acc + (subW.get(c) ?? 0), 0) + sibGap * (ch.length - 1);
      let cx = xStart + Math.max(0, ((subW.get(u) ?? w) - childrenTotal) * 0.5);
      for (const c of ch) {
        placeTB(c, cx);
        cx += (subW.get(c) ?? 0) + sibGap;
      }
      const firstL = newPos.get(ch[0])![0];
      const lastChild = ch[ch.length - 1];
      const lastR = newPos.get(lastChild)![0] + sizes.get(lastChild)![0];
      newPos.set(u, [(firstL + lastR) * 0.5 - w * 0.5, y]);
    };

    let curX = anchorX;
    const treeGap = sibGap * 1.6;
    for (const r of forestRoots) {
      calcSubW(r);
      placeTB(r, curX);
      curX += (subW.get(r) ?? 0) + treeGap;
    }
  }

  const now = utcNowIso();
  const updatedMap = new Map<string, BoardItem>();
  const movedIds = new Set<string>();

  for (const [nid, item] of nodes.entries()) {
    if (item.locked) {
      updatedMap.set(nid, item);
      continue;
    }
    const bOrig = bounds.get(nid)!;
    const [nx, ny] = newPos.get(nid)!;
    const dx = Math.round((nx - bOrig.x) * 10) / 10;
    const dy = Math.round((ny - bOrig.y) * 10) / 10;
    const nextItem: BoardItem = {
      ...item,
      x: Math.round((item.x + dx) * 10) / 10,
      y: Math.round((item.y + dy) * 10) / 10,
      updated_at: now,
      data: { ...item.data },
    };
    if (item.kind === 'callout') {
      const tp = item.data.target_pt as [number, number] | undefined;
      const bp = item.data.box_pt as [number, number] | undefined;
      if (tp) nextItem.data.target_pt = [tp[0] + dx, tp[1] + dy];
      if (bp) nextItem.data.box_pt = [bp[0] + dx, bp[1] + dy];
    }
    updatedMap.set(nid, nextItem);
    movedIds.add(nid);
  }

  for (const conn of connectors) {
    if (conn.locked) continue;
    const u = String(conn.data.start_item_id ?? '');
    const v = String(conn.data.end_item_id ?? '');
    const src = updatedMap.get(u);
    const dst = updatedMap.get(v);
    if (!src || !dst) continue;

    const forward = (depth.get(v) ?? 0) >= (depth.get(u) ?? 0);
    const sPort: CardinalPort = direction === 'lr' ? (forward ? 'right' : 'left') : (forward ? 'bottom' : 'top');
    const ePort: CardinalPort = direction === 'lr' ? (forward ? 'left' : 'right') : (forward ? 'top' : 'bottom');
    const sp = cardinalPortPoint(src, sPort);
    const ep = cardinalPortPoint(dst, ePort);

    updatedMap.set(conn.id, {
      ...conn,
      updated_at: now,
      data: {
        ...conn.data,
        curved: true,
        start_port: sPort,
        end_port: ePort,
        start_pt: [Math.round(sp.x * 10) / 10, Math.round(sp.y * 10) / 10],
        end_pt: [Math.round(ep.x * 10) / 10, Math.round(ep.y * 10) / 10],
      },
    });
    movedIds.add(conn.id);
  }

  const nextItems = doc.items.map((it) => updatedMap.get(it.id) ?? it);
  return { items: nextItems, changed: movedIds.size > 0, movedIds };
}

export function inlineEditWorldCenter(item: BoardItem): Point {
  if (item.kind === 'callout') {
    const bp = (item.data.box_pt as [number, number] | undefined) ?? [item.x + 120, item.y - 60];
    const bw = Number(item.data.box_w ?? 190);
    const bh = Number(item.data.box_h ?? 64);
    return { x: bp[0] + bw * 0.5, y: bp[1] + bh * 0.5 };
  }
  return { x: item.x + item.width * 0.5, y: item.y + item.height * 0.5 };
}

/**
 * Compute next viewport (cx, cy, zoom) anchored on the active text item being edited
 * rather than drifting toward the mouse cursor. When zooming in on an edge-hugging box,
 * softly pulls it into the comfortable inner viewport region.
 */
export function computeInlineFocusedZoom(
  curVp: { cx: number; cy: number; zoom: number; width: number; height: number },
  anchorWorld: Point,
  factor: number,
  minZoom = 0.08,
  maxZoom = 8.0,
): { cx: number; cy: number; zoom: number } {
  const nextZoom = Math.max(minZoom, Math.min(maxZoom, curVp.zoom * factor));
  const anchorScreenX = (anchorWorld.x - curVp.cx) * curVp.zoom + curVp.width * 0.5;
  const anchorScreenY = (anchorWorld.y - curVp.cy) * curVp.zoom + curVp.height * 0.5;

  let targetScreenX = anchorScreenX;
  let targetScreenY = anchorScreenY;

  if (nextZoom > curVp.zoom) {
    const mx = curVp.width * 0.18;
    const my = curVp.height * 0.18;
    if (targetScreenX < mx || targetScreenX > curVp.width - mx) {
      targetScreenX += (curVp.width * 0.5 - targetScreenX) * 0.25;
    }
    if (targetScreenY < my || targetScreenY > curVp.height - my) {
      targetScreenY += (curVp.height * 0.5 - targetScreenY) * 0.25;
    }
  }

  const nextCx = anchorWorld.x - (targetScreenX - curVp.width * 0.5) / nextZoom;
  const nextCy = anchorWorld.y - (targetScreenY - curVp.height * 0.5) / nextZoom;
  return { cx: nextCx, cy: nextCy, zoom: nextZoom };
}

