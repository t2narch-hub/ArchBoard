import {
  BoardDocument,
  BoardItem,
  CANVAS_BACKGROUNDS,
  CardinalPort,
} from '../types/board';
import {
  AlignGuide,
  FindMatch,
  Point,
  Rect,
  StrokePoint,
  TextStyleRun,
  anchorPointForItem,
  buildCssFont,
  buildMindmapBezier,
  extractUrls,
  itemBoundingRect,
  layoutLineLinkSpans,
  resolveConnectorEndpoints,
  resolveShapeFontSize,
  resolveTextAlign,
  shapeTextInnerRect,
  wrapStyledTextLines,
  wrapTextLines,
} from '../core/geometry';

export interface RenderViewport {
  cx: number;
  cy: number;
  zoom: number;
  width: number;
  height: number;
}

export interface HandleHit {
  handle: 'tl' | 'tm' | 'tr' | 'mr' | 'br' | 'bm' | 'bl' | 'ml' | 'rot';
  worldPt: Point;
}

export interface ConnectDotHit {
  port: CardinalPort;
  worldPt: Point;
}

export interface RenderOverlayState {
  selectedIds: Set<string>;
  inlineEditItemId: string | null;
  marqueeRect: Rect | null;
  alignGuides: AlignGuide[];
  findMatches: FindMatch[];
  activeFindIndex: number;
  hoverConnectDot?: { itemId: string; port: CardinalPort } | null;
  draftConnector?: {
    start: Point;
    end: Point;
    startPort?: CardinalPort;
    endPort?: CardinalPort;
    snappedTarget?: Point;
  } | null;
  eraserCursor?: { worldPt: Point; radius: number } | null;
}

export function worldToScreen(pt: Point, vp: RenderViewport): Point {
  return {
    x: (pt.x - vp.cx) * vp.zoom + vp.width * 0.5,
    y: (pt.y - vp.cy) * vp.zoom + vp.height * 0.5,
  };
}

export function screenToWorld(pt: Point, vp: RenderViewport): Point {
  return {
    x: (pt.x - vp.width * 0.5) / vp.zoom + vp.cx,
    y: (pt.y - vp.height * 0.5) / vp.zoom + vp.cy,
  };
}

export function supportsResize(item: BoardItem): boolean {
  return item.kind !== 'stroke' && item.kind !== 'connector' && item.kind !== 'callout';
}

export function supportsQuickConnect(item: BoardItem): boolean {
  return item.kind !== 'stroke' && item.kind !== 'connector' && item.kind !== 'callout' && item.kind !== 'frame';
}

export function getItemHandleWorldPoints(item: BoardItem, zoom: number): HandleHit[] {
  if (!supportsResize(item)) return [];
  const w = item.width;
  const h = item.height;
  const rotOffset = 26 / Math.max(0.25, zoom);
  const cx = item.x + w * 0.5;
  const cy = item.y + h * 0.5;
  const rad = (item.rotation * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const toWorld = (lx: number, ly: number): Point => {
    const dx = lx - w * 0.5;
    const dy = ly - h * 0.5;
    return { x: cx + dx * cos - dy * sin, y: cy + dx * sin + dy * cos };
  };
  return [
    { handle: 'tl', worldPt: toWorld(0, 0) },
    { handle: 'tm', worldPt: toWorld(w * 0.5, 0) },
    { handle: 'tr', worldPt: toWorld(w, 0) },
    { handle: 'mr', worldPt: toWorld(w, h * 0.5) },
    { handle: 'br', worldPt: toWorld(w, h) },
    { handle: 'bm', worldPt: toWorld(w * 0.5, h) },
    { handle: 'bl', worldPt: toWorld(0, h) },
    { handle: 'ml', worldPt: toWorld(0, h * 0.5) },
    { handle: 'rot', worldPt: toWorld(w * 0.5, -rotOffset) },
  ];
}

export function getItemConnectDotWorldPoints(item: BoardItem, zoom: number): ConnectDotHit[] {
  if (!supportsQuickConnect(item)) return [];
  const gap = 16 / Math.max(0.25, zoom);
  const w = item.width;
  const h = item.height;
  const cx = item.x + w * 0.5;
  const cy = item.y + h * 0.5;
  const rad = (item.rotation * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const toWorld = (lx: number, ly: number): Point => {
    const dx = lx - w * 0.5;
    const dy = ly - h * 0.5;
    return { x: cx + dx * cos - dy * sin, y: cy + dx * sin + dy * cos };
  };
  return [
    { port: 'top', worldPt: toWorld(w * 0.5, -gap) },
    { port: 'right', worldPt: toWorld(w + gap, h * 0.5) },
    { port: 'bottom', worldPt: toWorld(w * 0.5, h + gap) },
    { port: 'left', worldPt: toWorld(-gap, h * 0.5) },
  ];
}

function drawRoundedRectPath(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  const rad = Math.max(0, Math.min(r, w * 0.5, h * 0.5));
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.lineTo(x + w - rad, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
  ctx.lineTo(x + w, y + h - rad);
  ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
  ctx.lineTo(x + rad, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
  ctx.lineTo(x, y + rad);
  ctx.quadraticCurveTo(x, y, x + rad, y);
  ctx.closePath();
}

function drawArrowhead(
  ctx: CanvasRenderingContext2D,
  from: Point,
  to: Point,
  color: string,
  size: number,
): void {
  const angle = Math.atan2(to.y - from.y, to.x - from.x);
  const spread = (26 * Math.PI) / 180;
  const lx = to.x - size * Math.cos(angle - spread);
  const ly = to.y - size * Math.sin(angle - spread);
  const rx = to.x - size * Math.cos(angle + spread);
  const ry = to.y - size * Math.sin(angle + spread);
  ctx.save();
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(to.x, to.y);
  ctx.lineTo(lx, ly);
  ctx.lineTo(rx, ry);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function isDarkHex(hex: string): boolean {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return false;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return 0.299 * r + 0.587 * g + 0.114 * b < 130;
}

function drawWrappedText(
  ctx: CanvasRenderingContext2D,
  text: string,
  rect: Rect,
  fontSize: number,
  color: string,
  opts: {
    align: 'left' | 'center' | 'right';
    valignCenter?: boolean;
    bold?: boolean;
    italic?: boolean;
    underline?: boolean;
    typewriter?: boolean;
    textRuns?: TextStyleRun[] | unknown;
    weight?: number;
    highlightLinks?: boolean;
    linkColor?: string;
  },
): void {
  if (!text) return;
  const px = Math.round(fontSize * 1.25);
  const lh = Math.max(px * 1.35, 20);
  const linkHex = opts.linkColor || '#1A73E8';
  const hasRuns = Array.isArray(opts.textRuns) && opts.textRuns.length > 0;

  ctx.save();
  ctx.beginPath();
  ctx.rect(rect.x - 2, rect.y - 2, rect.w + 4, rect.h + 4);
  ctx.clip();

  ctx.textBaseline = 'top';
  ctx.textAlign = 'left';

  if (hasRuns) {
    const styledLines = wrapStyledTextLines(text, Math.max(16, rect.w), fontSize, {
      baseBold: opts.bold,
      baseItalic: opts.italic,
      baseUnderline: opts.underline,
      baseTypewriter: opts.typewriter,
      weight: opts.weight,
      textRuns: opts.textRuns,
      highlightLinks: opts.highlightLinks,
    });
    const totalH = styledLines.length * lh;
    const startY = opts.valignCenter ? rect.y + Math.max(0, (rect.h - totalH) * 0.5) : rect.y;

    for (let i = 0; i < styledLines.length; i++) {
      const line = styledLines[i];
      const y = startY + i * lh;
      let curX =
        opts.align === 'center'
          ? rect.x + Math.max(0, (rect.w - line.totalWidth) * 0.5)
          : opts.align === 'right'
            ? rect.x + Math.max(0, rect.w - line.totalWidth)
            : rect.x;
      for (const seg of line.segments) {
        if (!seg.text) continue;
        const segFont = buildCssFont(fontSize, seg.bold, opts.italic, opts.weight, seg.typewriter);
        ctx.font = segFont;
        const measuredW = ctx.measureText(seg.text).width;
        const ulThick = Math.max(1.25, px * (seg.bold ? 0.085 : 0.068));
        if (seg.url) {
          ctx.fillStyle = linkHex;
          ctx.fillText(seg.text, curX, y);
          ctx.fillRect(curX, y + px + 1.2, measuredW, Math.max(1.35, ulThick));
        } else {
          ctx.fillStyle = color;
          ctx.fillText(seg.text, curX, y);
          if (seg.underline && seg.text.trim().length > 0) {
            ctx.fillRect(curX, y + px + 1.2, measuredW, ulThick);
          }
        }
        curX += measuredW;
      }
    }
    ctx.restore();
    return;
  }

  const fontCss = buildCssFont(fontSize, opts.bold, opts.italic, opts.weight, opts.typewriter);
  const lines = wrapTextLines(text, Math.max(16, rect.w), fontCss, px);
  ctx.font = fontCss;

  const totalH = lines.length * lh;
  const startY = opts.valignCenter ? rect.y + Math.max(0, (rect.h - totalH) * 0.5) : rect.y;
  const hasUrl = Boolean(opts.highlightLinks && extractUrls(text).length > 0);
  const ulThick = Math.max(1.25, px * (opts.bold ? 0.085 : 0.068));

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const y = startY + i * lh;
    if (hasUrl) {
      const spans = layoutLineLinkSpans(line, fontCss, px, rect.x, rect.w, opts.align);
      for (const span of spans) {
        if (!span.text) continue;
        if (span.url) {
          ctx.fillStyle = linkHex;
          ctx.fillText(span.text, span.x, y);
          ctx.fillRect(span.x, y + px + 1.2, span.w, Math.max(1.35, ulThick));
        } else {
          ctx.fillStyle = color;
          ctx.fillText(span.text, span.x, y);
          if (opts.underline && span.text.trim().length > 0) {
            ctx.fillRect(span.x, y + px + 1.2, span.w, ulThick);
          }
        }
      }
    } else {
      ctx.textAlign = opts.align;
      const drawX =
        opts.align === 'center' ? rect.x + rect.w * 0.5 : opts.align === 'right' ? rect.x + rect.w : rect.x;
      ctx.fillStyle = color;
      ctx.fillText(line, drawX, y);
      if (opts.underline && line.trim().length > 0) {
        const lineW = ctx.measureText(line).width;
        const ulX =
          opts.align === 'center'
            ? rect.x + (rect.w - lineW) * 0.5
            : opts.align === 'right'
              ? rect.x + rect.w - lineW
              : rect.x;
        ctx.fillRect(ulX, y + px + 1.2, lineW, ulThick);
      }
      ctx.textAlign = 'left';
    }
  }
  ctx.restore();
}

function drawBackground(ctx: CanvasRenderingContext2D, vp: RenderViewport, bgKey: string): void {
  const preset = CANVAS_BACKGROUNDS[bgKey] ?? CANVAS_BACKGROUNDS.dot_grid;
  ctx.fillStyle = preset.bgHex;
  ctx.fillRect(0, 0, vp.width, vp.height);

  if (preset.pattern === 'plain') return;

  const baseStep = 32;
  let step = baseStep;
  while (step * vp.zoom < 14) step *= 2;
  while (step * vp.zoom > 120) step /= 2;

  const topLeft = screenToWorld({ x: 0, y: 0 }, vp);
  const botRight = screenToWorld({ x: vp.width, y: vp.height }, vp);
  const startX = Math.floor(topLeft.x / step) * step;
  const startY = Math.floor(topLeft.y / step) * step;

  ctx.save();
  if (preset.pattern === 'dots') {
    const r = Math.max(1.0, Math.min(2.1, 1.35 * Math.sqrt(vp.zoom)));
    ctx.fillStyle = preset.gridHex;
    for (let x = startX; x <= botRight.x; x += step) {
      const sx = (x - vp.cx) * vp.zoom + vp.width * 0.5;
      for (let y = startY; y <= botRight.y; y += step) {
        const sy = (y - vp.cy) * vp.zoom + vp.height * 0.5;
        ctx.fillRect(sx - r * 0.5, sy - r * 0.5, r, r);
      }
    }
  } else {
    const majorEvery = step * 5;
    for (let x = startX; x <= botRight.x; x += step) {
      const sx = (x - vp.cx) * vp.zoom + vp.width * 0.5;
      const isMajor = Math.abs(Math.round(x / majorEvery) * majorEvery - x) < 0.5;
      ctx.strokeStyle = isMajor ? preset.majorGridHex : preset.gridHex;
      ctx.lineWidth = isMajor ? 1.1 : 0.7;
      ctx.beginPath();
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, vp.height);
      ctx.stroke();
    }
    for (let y = startY; y <= botRight.y; y += step) {
      const sy = (y - vp.cy) * vp.zoom + vp.height * 0.5;
      const isMajor = Math.abs(Math.round(y / majorEvery) * majorEvery - y) < 0.5;
      ctx.strokeStyle = isMajor ? preset.majorGridHex : preset.gridHex;
      ctx.lineWidth = isMajor ? 1.1 : 0.7;
      ctx.beginPath();
      ctx.moveTo(0, sy);
      ctx.lineTo(vp.width, sy);
      ctx.stroke();
    }
  }
  ctx.restore();
}

function drawItem(
  ctx: CanvasRenderingContext2D,
  item: BoardItem,
  doc: BoardDocument,
  byId: Map<string, BoardItem>,
  imageCache: Map<string, HTMLImageElement>,
  inlineEditItemId: string | null,
): void {
  if (item.deleted) return;
  const isEditing = item.id === inlineEditItemId;
  const preset = CANVAS_BACKGROUNDS[doc.background] ?? CANVAS_BACKGROUNDS.dot_grid;

  ctx.save();
  ctx.globalAlpha = Math.max(0.05, Math.min(1, item.opacity ?? 1));

  if (item.kind === 'stroke') {
    const pts = (item.data.points as StrokePoint[] | undefined) ?? [];
    if (pts.length >= 2) {
      const tool = String(item.data.tool ?? 'pen');
      const col = String(item.data.color ?? '#1E293B');
      const width = Math.max(1, Number(item.data.width ?? 3));
      ctx.strokeStyle = col;
      ctx.lineWidth = width;
      ctx.lineCap = tool === 'highlighter' ? 'butt' : 'round';
      ctx.lineJoin = 'round';
      if (tool === 'highlighter') ctx.globalAlpha *= 0.36;
      ctx.beginPath();
      ctx.moveTo(item.x + pts[0][0], item.y + pts[0][1]);
      for (let i = 1; i < pts.length - 1; i++) {
        const xc = item.x + (pts[i][0] + pts[i + 1][0]) * 0.5;
        const yc = item.y + (pts[i][1] + pts[i + 1][1]) * 0.5;
        ctx.quadraticCurveTo(item.x + pts[i][0], item.y + pts[i][1], xc, yc);
      }
      const last = pts[pts.length - 1];
      ctx.lineTo(item.x + last[0], item.y + last[1]);
      ctx.stroke();
    }
    ctx.restore();
    return;
  }

  if (item.kind === 'connector') {
    const { p1, p2 } = resolveConnectorEndpoints(item, byId);
    const col = String(item.data.stroke_color ?? '#2563EB');
    const sw = Math.max(1.2, Number(item.data.stroke_width ?? 2.5));
    const isCurved = Boolean(item.data.curved || item.data.start_port || item.data.end_port);

    ctx.strokeStyle = col;
    ctx.lineWidth = sw;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    let tailRef = p1;
    if (isCurved) {
      const { c1, c2 } = buildMindmapBezier(
        p1,
        p2,
        item.data.start_port as string | undefined,
        item.data.end_port as string | undefined,
      );
      ctx.bezierCurveTo(c1.x, c1.y, c2.x, c2.y, p2.x, p2.y);
      if (Math.hypot(p2.x - c2.x, p2.y - c2.y) > 0.5) tailRef = c2;
    } else {
      ctx.lineTo(p2.x, p2.y);
    }
    ctx.stroke();

    // Start anchor dot & directional arrowhead (matches Desktop items.py:1864-1870)
    ctx.fillStyle = col;
    ctx.beginPath();
    ctx.arc(p1.x, p1.y, 4, 0, Math.PI * 2);
    ctx.fill();
    if (item.data.arrow_end !== false) {
      drawArrowhead(ctx, tailRef, p2, col, Math.max(11, sw * 4.4));
    }
    ctx.restore();
    return;
  }

  if (item.kind === 'callout') {
    const tp = (item.data.target_pt as [number, number] | undefined) ?? [item.x, item.y];
    const bp = (item.data.box_pt as [number, number] | undefined) ?? [item.x + 120, item.y - 60];
    const bw = Number(item.data.box_w ?? 190);
    const bh = Number(item.data.box_h ?? 64);
    const scol = String(item.data.stroke_color ?? '#DC2626');
    const fcol = String(item.data.fill_color ?? '#FFFBEB');
    const tcol = String(item.data.text_color ?? '#0F172A');
    const fs = Number(item.data.font_size ?? 12);

    const attachX = tp[0] < bp[0] + bw * 0.5 ? bp[0] : bp[0] + bw;
    const attachY = bp[1] + bh * 0.5;
    const elbowX = (tp[0] + attachX) * 0.5;

    ctx.strokeStyle = scol;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(tp[0], tp[1]);
    ctx.lineTo(elbowX, attachY);
    ctx.lineTo(attachX, attachY);
    ctx.stroke();
    drawArrowhead(ctx, { x: elbowX, y: attachY }, { x: tp[0], y: tp[1] }, scol, 10);

    drawRoundedRectPath(ctx, bp[0], bp[1], bw, bh, 8);
    ctx.fillStyle = fcol;
    ctx.fill();
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = scol;
    ctx.stroke();

    if (!isEditing) {
      drawWrappedText(ctx, String(item.data.text ?? ''), { x: bp[0] + 10, y: bp[1] + 6, w: bw - 20, h: bh - 12 }, fs, tcol, {
        align: resolveTextAlign(item),
        valignCenter: true,
        bold: Boolean(item.data.bold),
        italic: Boolean(item.data.italic),
        underline: Boolean(item.data.underline),
        typewriter: Boolean(item.data.typewriter),
        textRuns: item.data.text_runs,
        weight: 500,
        highlightLinks: true,
      });
    }
    ctx.restore();
    return;
  }

  // Standard rectangular items with optional rotation around center
  const cx = item.x + item.width * 0.5;
  const cy = item.y + item.height * 0.5;
  ctx.translate(cx, cy);
  if (Math.abs(item.rotation) >= 0.01) {
    ctx.rotate((item.rotation * Math.PI) / 180);
  }
  ctx.translate(-item.width * 0.5, -item.height * 0.5);

  const w = item.width;
  const h = item.height;

  if (item.kind === 'frame') {
    const bg = String(item.data.bg_color ?? '#FFFFFF');
    const border = String(item.data.border_color ?? '#3B82F6');
    const title = String(item.data.title ?? 'Frame');
    drawRoundedRectPath(ctx, 0, 0, w, h, 10);
    ctx.fillStyle = bg;
    ctx.globalAlpha *= 0.92;
    ctx.fill();
    ctx.globalAlpha = Math.max(0.05, Math.min(1, item.opacity ?? 1));
    ctx.strokeStyle = border;
    ctx.lineWidth = 1.8;
    ctx.stroke();

    ctx.font = '600 13px "Inter", "Segoe UI", sans-serif';
    const tw = ctx.measureText(title).width + 18;
    drawRoundedRectPath(ctx, 0, -28, tw, 24, 8);
    ctx.fillStyle = border;
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    ctx.fillText(title, 9, -16);
  } else if (item.kind === 'image') {
    const hash = String(item.data.asset_hash ?? '');
    const img = hash ? imageCache.get(hash) : undefined;
    if (img && img.complete && img.naturalWidth > 0) {
      const crop = (item.data.crop as [number, number, number, number] | undefined) ?? [0, 0, 1, 1];
      const sx = crop[0] * img.naturalWidth;
      const sy = crop[1] * img.naturalHeight;
      const sw = Math.max(1, crop[2] * img.naturalWidth);
      const sh = Math.max(1, crop[3] * img.naturalHeight);
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, w, h);
    } else {
      drawRoundedRectPath(ctx, 0, 0, w, h, 8);
      ctx.fillStyle = preset.isDark ? '#2F3643' : '#E5EAF2';
      ctx.fill();
      ctx.strokeStyle = preset.isDark ? '#4B5568' : '#B9C4D6';
      ctx.lineWidth = 1.5;
      ctx.setLineDash([6, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = preset.isDark ? '#A6B0BF' : '#555E6D';
      ctx.font = '500 13px "Inter", "Segoe UI", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(item.data.filename ?? 'Loading image...'), w * 0.5, h * 0.5);
    }
  } else if (item.kind === 'pdf_page') {
    // Clean blueprint placeholder preserving Desktop PDF items safely without mutating them
    drawRoundedRectPath(ctx, 0, 0, w, h, 10);
    ctx.fillStyle = preset.isDark ? '#2B3340' : '#FFFFFF';
    ctx.fill();
    ctx.strokeStyle = '#1A73E8';
    ctx.lineWidth = 1.6;
    ctx.setLineDash([8, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
    const fname = String(item.data.filename ?? 'Document.pdf');
    const pIdx = Number(item.data.page_index ?? 0) + 1;
    const pCnt = Number(item.data.page_count ?? 1);
    ctx.fillStyle = '#1A73E8';
    ctx.font = '700 15px "Inter", "Segoe UI", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(`PDF · Page ${pIdx} / ${pCnt}`, w * 0.5, h * 0.5 - 12);
    ctx.fillStyle = preset.isDark ? '#CBD5E1' : '#475569';
    ctx.font = '500 12px "Inter", "Segoe UI", sans-serif';
    ctx.fillText(fname, w * 0.5, h * 0.5 + 10);
    ctx.fillStyle = preset.isDark ? '#8B97AB' : '#64748B';
    ctx.font = '400 11px "Inter", "Segoe UI", sans-serif';
    ctx.fillText('Preserved for ArchBoard Desktop sync', w * 0.5, h * 0.5 + 28);
  } else if (item.kind === 'sticky') {
    const bg = String(item.data.bg_color ?? '#FEF08A');
    const border = String(item.data.border_color ?? '#CA8A04');
    const tcol = String(item.data.text_color ?? '#1E293B');
    const fs = Number(item.data.font_size ?? 14);
    ctx.save();
    ctx.shadowColor = 'rgba(15, 23, 42, 0.14)';
    ctx.shadowBlur = 12;
    ctx.shadowOffsetY = 4;
    drawRoundedRectPath(ctx, 0, 0, w, h, 10);
    ctx.fillStyle = bg;
    ctx.fill();
    ctx.restore();
    drawRoundedRectPath(ctx, 0, 0, w, h, 10);
    ctx.strokeStyle = border;
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // Subtle top accent bar
    ctx.save();
    drawRoundedRectPath(ctx, 1, 1, w - 2, 10, 8);
    ctx.fillStyle = border;
    ctx.globalAlpha *= 0.22;
    ctx.fill();
    ctx.restore();

    if (!isEditing) {
      const txt = String(item.data.text ?? '');
      drawWrappedText(
        ctx,
        txt || 'Double-click to edit...',
        { x: 14, y: 18, w: Math.max(20, w - 28), h: Math.max(20, h - 30) },
        fs,
        txt ? tcol : 'rgba(30,41,59,0.45)',
        {
          align: resolveTextAlign(item),
          valignCenter: false,
          bold: Boolean(item.data.bold),
          italic: Boolean(item.data.italic),
          underline: Boolean(txt && item.data.underline),
          typewriter: Boolean(item.data.typewriter),
          textRuns: txt ? item.data.text_runs : undefined,
          highlightLinks: Boolean(txt),
        },
      );
    }
  } else if (item.kind === 'text') {
    if (isEditing) {
      drawRoundedRectPath(ctx, 0, 0, w, h, 6);
      ctx.fillStyle = 'rgba(26, 115, 232, 0.06)';
      ctx.fill();
      ctx.strokeStyle = '#1A73E8';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    } else {
      const col = String(item.data.color ?? (preset.isDark ? '#F1F5F9' : '#0F172A'));
      const fs = Number(item.data.font_size ?? 18);
      const txt = String(item.data.text ?? '');
      drawWrappedText(ctx, txt, { x: 6, y: 4, w: Math.max(16, w - 12), h: Math.max(16, h - 8) }, fs, col, {
        align: resolveTextAlign(item),
        valignCenter: false,
        bold: Boolean(item.data.bold),
        italic: Boolean(item.data.italic),
        underline: Boolean(item.data.underline),
        typewriter: Boolean(item.data.typewriter),
        textRuns: item.data.text_runs,
        highlightLinks: true,
        linkColor: isDarkHex(col) ? '#1A73E8' : '#60A5FA',
      });
    }
  } else if (item.kind === 'shape') {
    const stype = String(item.data.shape_type ?? 'rect');
    const scol = String(item.data.stroke_color ?? '#1E293B');
    const fcol = String(item.data.fill_color ?? 'transparent');
    const sw = Math.max(1, Number(item.data.stroke_width ?? 2.5));
    ctx.strokeStyle = scol;
    ctx.lineWidth = sw;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    if (stype === 'rect') {
      drawRoundedRectPath(ctx, 0, 0, w, h, 8);
      if (fcol && fcol !== 'transparent') {
        ctx.fillStyle = fcol;
        ctx.fill();
      }
      ctx.stroke();
    } else if (stype === 'ellipse') {
      ctx.beginPath();
      ctx.ellipse(w * 0.5, h * 0.5, Math.max(1, w * 0.5), Math.max(1, h * 0.5), 0, 0, Math.PI * 2);
      if (fcol && fcol !== 'transparent') {
        ctx.fillStyle = fcol;
        ctx.fill();
      }
      ctx.stroke();
    } else if (stype === 'line' || stype === 'arrow') {
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(w, h);
      ctx.stroke();
      if (stype === 'arrow') {
        drawArrowhead(ctx, { x: 0, y: 0 }, { x: w, y: h }, scol, Math.max(10, sw * 4));
      }
    }

    if ((stype === 'rect' || stype === 'ellipse') && !isEditing) {
      const txt = String(item.data.text ?? '');
      if (txt) {
        const fs = resolveShapeFontSize(item);
        const bgIsDark = fcol && fcol !== 'transparent' ? isDarkHex(fcol) : preset.isDark;
        const tcol = String(item.data.text_color ?? (bgIsDark ? '#F8FAFC' : '#0F172A'));
        const inner = shapeTextInnerRect(w, h, stype);
        drawWrappedText(
          ctx,
          txt,
          inner,
          fs,
          tcol,
          {
            align: resolveTextAlign(item),
            valignCenter: true,
            bold: Boolean(item.data.bold),
            italic: Boolean(item.data.italic),
            underline: Boolean(item.data.underline),
            typewriter: Boolean(item.data.typewriter),
            textRuns: item.data.text_runs,
            weight: 500,
            highlightLinks: true,
            linkColor: bgIsDark ? '#93C5FD' : '#0B57D0',
          },
        );
      }
    }
  } else if (item.kind === 'revcloud') {
    const scol = String(item.data.stroke_color ?? '#DC2626');
    const fcol = String(item.data.fill_color ?? 'transparent');
    const sw = Math.max(1.2, Number(item.data.stroke_width ?? 2.5));
    const arcR = Math.max(8, Number(item.data.arc_radius ?? 16));
    const corners: Point[] = [
      { x: 0, y: 0 },
      { x: w, y: 0 },
      { x: w, y: h },
      { x: 0, y: h },
    ];
    ctx.beginPath();
    ctx.moveTo(0, 0);
    for (let idx = 0; idx < 4; idx++) {
      const p1 = corners[idx];
      const p2 = corners[(idx + 1) % 4];
      const dx = p2.x - p1.x;
      const dy = p2.y - p1.y;
      const dist = Math.hypot(dx, dy);
      if (dist < 1) continue;
      const count = Math.max(1, Math.round(dist / Math.max(8, arcR * 1.75)));
      const nx = dy / dist;
      const ny = -dx / dist;
      const bulge = arcR * 0.65;
      for (let i = 0; i < count; i++) {
        const t0 = i / count;
        const t1 = (i + 1) / count;
        const tm = (t0 + t1) * 0.5;
        const bx = p1.x + dx * t1;
        const by = p1.y + dy * t1;
        const cxp = p1.x + dx * tm + nx * bulge;
        const cyp = p1.y + dy * tm + ny * bulge;
        ctx.quadraticCurveTo(cxp, cyp, bx, by);
      }
    }
    ctx.closePath();
    if (fcol && fcol !== 'transparent') {
      ctx.fillStyle = fcol;
      ctx.fill();
    }
    ctx.strokeStyle = scol;
    ctx.lineWidth = sw;
    ctx.stroke();
  }

  ctx.restore();
}

export function renderBoardCanvas(
  ctx: CanvasRenderingContext2D,
  vp: RenderViewport,
  doc: BoardDocument,
  imageCache: Map<string, HTMLImageElement>,
  overlay: RenderOverlayState,
): void {
  drawBackground(ctx, vp, doc.background);

  ctx.save();
  ctx.translate(vp.width * 0.5, vp.height * 0.5);
  ctx.scale(vp.zoom, vp.zoom);
  ctx.translate(-vp.cx, -vp.cy);

  const activeItems = doc.items
    .filter((it) => !it.deleted)
    .sort((a, b) => a.z_index - b.z_index);
  const byId = new Map<string, BoardItem>(doc.items.map((it) => [it.id, it]));

  for (const it of activeItems) {
    drawItem(ctx, it, doc, byId, imageCache, overlay.inlineEditItemId);
  }

  // Search Highlights (Ctrl+F)
  if (overlay.findMatches.length > 0) {
    for (let i = 0; i < overlay.findMatches.length; i++) {
      const m = overlay.findMatches[i];
      const isAct = i === overlay.activeFindIndex;
      const pad = 4 / vp.zoom;
      ctx.save();
      drawRoundedRectPath(ctx, m.rect.x - pad, m.rect.y - pad, m.rect.w + pad * 2, m.rect.h + pad * 2, 6 / vp.zoom);
      ctx.fillStyle = isAct ? 'rgba(249, 115, 22, 0.24)' : 'rgba(250, 204, 21, 0.22)';
      ctx.fill();
      ctx.strokeStyle = isAct ? '#EA580C' : '#EAB308';
      ctx.lineWidth = (isAct ? 2.6 : 1.6) / vp.zoom;
      ctx.stroke();
      ctx.restore();
    }
  }

  // Smart Alignment Guides
  if (overlay.alignGuides.length > 0) {
    ctx.save();
    for (const g of overlay.alignGuides) {
      ctx.strokeStyle = g.kind === 'center' ? '#EC4899' : '#1A73E8';
      ctx.lineWidth = 1.25 / vp.zoom;
      ctx.setLineDash(g.kind === 'center' ? [6 / vp.zoom, 4 / vp.zoom] : []);
      ctx.beginPath();
      if (g.orient === 'v') {
        ctx.moveTo(g.coord, g.spanA);
        ctx.lineTo(g.coord, g.spanB);
      } else {
        ctx.moveTo(g.spanA, g.coord);
        ctx.lineTo(g.spanB, g.coord);
      }
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  // Draft Mindmap Connector preview + magnetic snap-port highlight ring
  if (overlay.draftConnector) {
    const { start, end, startPort, endPort, snappedTarget } = overlay.draftConnector;
    const { c1, c2 } = buildMindmapBezier(start, end, startPort, endPort);
    const invZ = 1 / Math.max(0.5, vp.zoom);
    ctx.save();
    ctx.strokeStyle = '#1A73E8';
    ctx.lineWidth = 2.5 * invZ;
    ctx.setLineDash([6 * invZ, 4 * invZ]);
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    ctx.bezierCurveTo(c1.x, c1.y, c2.x, c2.y, end.x, end.y);
    ctx.stroke();
    ctx.setLineDash([]);
    drawArrowhead(ctx, c2, end, '#1A73E8', 11 * invZ);
    if (snappedTarget) {
      ctx.beginPath();
      ctx.arc(snappedTarget.x, snappedTarget.y, 10 * invZ, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(26, 115, 232, 0.22)';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(snappedTarget.x, snappedTarget.y, 5.5 * invZ, 0, Math.PI * 2);
      ctx.fillStyle = '#1A73E8';
      ctx.fill();
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 2 * invZ;
      ctx.stroke();
    }
    ctx.restore();
  }

  // Selection Bounding Boxes, Handles & Mindmap Quick-Connect Dots
  const selectedItems = activeItems.filter((it) => overlay.selectedIds.has(it.id));
  const singleSelected = selectedItems.length === 1;
  for (const it of selectedItems) {
    if (it.id === overlay.inlineEditItemId) continue;
    ctx.save();
    const invZ = 1 / vp.zoom;
    if (supportsResize(it)) {
      const cx = it.x + it.width * 0.5;
      const cy = it.y + it.height * 0.5;
      ctx.translate(cx, cy);
      if (Math.abs(it.rotation) >= 0.01) ctx.rotate((it.rotation * Math.PI) / 180);
      ctx.translate(-it.width * 0.5, -it.height * 0.5);

      ctx.strokeStyle = it.locked ? '#94A3B8' : '#1A73E8';
      ctx.lineWidth = 1.6 * invZ;
      if (it.locked) ctx.setLineDash([5 * invZ, 4 * invZ]);
      ctx.strokeRect(0, 0, it.width, it.height);
      ctx.setLineDash([]);

      if (singleSelected && !it.locked) {
        // Stem to rotation handle
        const rotY = -26 * invZ;
        ctx.beginPath();
        ctx.moveTo(it.width * 0.5, 0);
        ctx.lineTo(it.width * 0.5, rotY);
        ctx.stroke();

        // 8 square resize handles
        const hs = 8 * invZ;
        const pts: Point[] = [
          { x: 0, y: 0 },
          { x: it.width * 0.5, y: 0 },
          { x: it.width, y: 0 },
          { x: it.width, y: it.height * 0.5 },
          { x: it.width, y: it.height },
          { x: it.width * 0.5, y: it.height },
          { x: 0, y: it.height },
          { x: 0, y: it.height * 0.5 },
        ];
        for (const pt of pts) {
          ctx.fillStyle = '#FFFFFF';
          ctx.strokeStyle = '#1A73E8';
          ctx.lineWidth = 1.6 * invZ;
          ctx.fillRect(pt.x - hs * 0.5, pt.y - hs * 0.5, hs, hs);
          ctx.strokeRect(pt.x - hs * 0.5, pt.y - hs * 0.5, hs, hs);
        }

        // Circular rotation handle
        ctx.beginPath();
        ctx.arc(it.width * 0.5, rotY, 5 * invZ, 0, Math.PI * 2);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.stroke();

        // 4 Outer Blue Mindmap Quick-Connect Dots
        if (supportsQuickConnect(it)) {
          const gap = 16 * invZ;
          const dotSpecs: Array<{ port: CardinalPort; x: number; y: number }> = [
            { port: 'top', x: it.width * 0.5, y: -gap },
            { port: 'right', x: it.width + gap, y: it.height * 0.5 },
            { port: 'bottom', x: it.width * 0.5, y: it.height + gap },
            { port: 'left', x: -gap, y: it.height * 0.5 },
          ];
          for (const d of dotSpecs) {
            const isHover =
              overlay.hoverConnectDot?.itemId === it.id && overlay.hoverConnectDot.port === d.port;
            const r = (isHover ? 6.5 : 4.6) * invZ;
            ctx.beginPath();
            ctx.arc(d.x, d.y, r, 0, Math.PI * 2);
            ctx.fillStyle = isHover ? '#0B57D0' : '#1A73E8';
            ctx.fill();
            ctx.strokeStyle = '#FFFFFF';
            ctx.lineWidth = 1.6 * invZ;
            ctx.stroke();
          }
        }
      }
    } else {
      const r = itemBoundingRect(it);
      ctx.strokeStyle = '#1A73E8';
      ctx.lineWidth = 1.5 * invZ;
      ctx.setLineDash([5 * invZ, 4 * invZ]);
      ctx.strokeRect(r.x, r.y, r.w, r.h);
      ctx.setLineDash([]);
    }
    ctx.restore();
  }

  // Marquee Selection Rect
  if (overlay.marqueeRect) {
    const m = overlay.marqueeRect;
    ctx.save();
    ctx.fillStyle = 'rgba(26, 115, 232, 0.10)';
    ctx.strokeStyle = '#1A73E8';
    ctx.lineWidth = 1.25 / vp.zoom;
    ctx.fillRect(m.x, m.y, m.w, m.h);
    ctx.strokeRect(m.x, m.y, m.w, m.h);
    ctx.restore();
  }

  // Eraser cursor ring
  if (overlay.eraserCursor) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(overlay.eraserCursor.worldPt.x, overlay.eraserCursor.worldPt.y, overlay.eraserCursor.radius, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(239, 68, 68, 0.12)';
    ctx.fill();
    ctx.strokeStyle = '#EF4444';
    ctx.lineWidth = 1.5 / vp.zoom;
    ctx.stroke();
    ctx.restore();
  }

  ctx.restore();
}

export function renderBoardThumbnail(
  doc: BoardDocument,
  imageCache: Map<string, HTMLImageElement>,
  thumbW = 480,
  thumbH = 270,
): string {
  const canvas = document.createElement('canvas');
  canvas.width = thumbW;
  canvas.height = thumbH;
  const ctx = canvas.getContext('2d');
  if (!ctx) return '';

  const active = doc.items.filter((i) => !i.deleted);
  let cx = 0;
  let cy = 0;
  let zoom = 0.6;
  if (active.length > 0) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const it of active) {
      const r = itemBoundingRect(it);
      minX = Math.min(minX, r.x);
      minY = Math.min(minY, r.y);
      maxX = Math.max(maxX, r.x + r.w);
      maxY = Math.max(maxY, r.y + r.h);
    }
    cx = (minX + maxX) * 0.5;
    cy = (minY + maxY) * 0.5;
    const bw = Math.max(120, maxX - minX + 96);
    const bh = Math.max(80, maxY - minY + 96);
    zoom = Math.min(thumbW / bw, thumbH / bh, 1.25);
  }

  renderBoardCanvas(
    ctx,
    { cx, cy, zoom, width: thumbW, height: thumbH },
    doc,
    imageCache,
    {
      selectedIds: new Set(),
      inlineEditItemId: null,
      marqueeRect: null,
      alignGuides: [],
      findMatches: [],
      activeFindIndex: -1,
    },
  );
  return canvas.toDataURL('image/png');
}

export function updateAttachedConnectors(items: BoardItem[], movedIds?: Set<string>): BoardItem[] {
  const byId = new Map(items.map((it) => [it.id, it]));
  return items.map((it) => {
    if (it.deleted || it.kind !== 'connector') return it;
    const sid = String(it.data.start_item_id ?? '');
    const eid = String(it.data.end_item_id ?? '');
    if (movedIds && !movedIds.has(it.id) && !movedIds.has(sid) && !movedIds.has(eid)) {
      return it;
    }

    let changed = false;
    const nextData = { ...it.data };
    if (sid) {
      const src = byId.get(sid);
      if (src && !src.deleted) {
        const pt = anchorPointForItem(src, String(it.data.start_port ?? ''));
        nextData.start_pt = [Math.round(pt.x * 10) / 10, Math.round(pt.y * 10) / 10];
        changed = true;
      }
    }
    if (eid) {
      const dst = byId.get(eid);
      if (dst && !dst.deleted) {
        const pt = anchorPointForItem(dst, String(it.data.end_port ?? ''));
        nextData.end_pt = [Math.round(pt.x * 10) / 10, Math.round(pt.y * 10) / 10];
        changed = true;
      }
    }
    if (!changed) return it;
    return { ...it, data: nextData };
  });
}
