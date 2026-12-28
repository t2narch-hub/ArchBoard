import { BoardDocument, BoardItem, CardinalPort, TextAlignMode } from '../types/board';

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

const URL_RE = /\b(?:https?:\/\/|www\.)[^\s<>()]+/gi;

export function extractUrls(text: string): string[] {
  if (!text) return [];
  const matches = text.match(URL_RE);
  return matches ? matches.map((m) => m.replace(/[.,;:!?)'"]+$/, '')) : [];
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

export function buildCssFont(fontSize: number, bold = false, italic = false, weight?: number): string {
  const style = italic ? 'italic' : 'normal';
  const w = weight ?? (bold ? 700 : 400);
  // Desktop Qt uses point size (~1.333px on 96dpi Windows); scale cleanly for readable parity
  const px = Math.round(fontSize * 1.25);
  return `${style} ${w} ${px}px "Inter", "Segoe UI", system-ui, -apple-system, sans-serif`;
}

export function measureTextWidth(text: string, fontCss: string, fallbackPx = 18): number {
  const ctx = getMeasureCtx();
  if (ctx) {
    ctx.font = fontCss;
    return ctx.measureText(text).width;
  }
  // Fallback in non-DOM test environments (vitest node)
  return text.length * fallbackPx * 0.56;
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
): { w: number; h: number } {
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const padX = 20;
  const padY = 12;
  const baseMinH = Math.max(minH, Math.ceil(lh) + padY);
  if (!text) return { w: minW, h: baseMinH };
  const fontCss = buildCssFont(fontSize, bold, italic);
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
): { w: number; h: number } {
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const padX = 12;
  const padY = 12;
  const boxW = Math.max(minW, targetW);
  const baseMinH = Math.max(minH, Math.ceil(lh) + padY);
  if (!text) return { w: Math.round(boxW), h: baseMinH };
  const fontCss = buildCssFont(fontSize, bold, italic);
  const lines = wrapTextLines(text, Math.max(16, boxW - padX - 2), fontCss, px);
  return {
    w: Math.round(boxW),
    h: Math.round(Math.max(baseMinH, Math.ceil(lines.length * lh) + padY)),
  };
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
