import React, {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from 'react';
import {
  BoardDocument,
  BoardItem,
  CANVAS_BACKGROUNDS,
  CardinalPort,
  STICKY_NOTE_COLORS,
  ToolId,
  cloneItem,
  newId,
  nextZIndex,
  utcNowIso,
} from '../types/board';
import {
  AlignGuide,
  FindMatch,
  Point,
  Rect,
  StrokePoint,
  TYPEWRITER_FONT_FAMILY,
  cardinalPortPoint,
  computeInlineFocusedZoom,
  computeMoveSnap,
  computeResizeSnap,
  computeShapeAutofitSize,
  computeShapeFitToTextAtWidth,
  computeTextboxAutofitSize,
  computeTextboxWrappedSize,
  connectorZIndex,
  extractUrls,
  findNearestConnectPort,
  hitTestHyperlink,
  hitTestItem,
  inlineEditWorldCenter,
  InlineStyleKey,
  TextStyleRun,
  computeStickyAutofitHeight,
  itemBoundingRect,
  normalizeTextRuns,
  normalizeUrl,
  rectsIntersect,
  resolveShapeFontSize,
  resolveStyleAtRange,
  resolveTextAlign,
  simplifyPoints,
  splitStrokeByEraser,
  toggleRangeInTextRuns,
} from '../core/geometry';
import {
  extractTextAndRunsFromElement,
  getSelectionCharRange,
  renderTextRunsToElement,
  selectAllInElement,
  setSelectionCharRange,
} from './richInlineDom';
import { getAsset, ingestAssetBlob } from '../core/storage';
import {
  RenderViewport,
  getItemConnectDotWorldPoints,
  getItemHandleWorldPoints,
  renderBoardCanvas,
  renderBoardThumbnail,
  screenToWorld,
  updateAttachedConnectors,
  worldToScreen,
} from './renderer';

export interface InfiniteCanvasHandle {
  fitToContent: () => void;
  resetZoom: () => void;
  stepZoom: (factor: number) => void;
  zoomToRect: (rect: Rect) => void;
  insertImageFiles: (files: FileList | File[], worldDropPt?: Point) => Promise<void>;
  captureThumbnail: () => string;
  exportPngDataUrl: () => string;
  applyInlineTextStyle: (styleKey: InlineStyleKey) => boolean;
}

interface InfiniteCanvasProps {
  doc: BoardDocument;
  tool: ToolId;
  onToolChange: (tool: ToolId) => void;
  strokeColor: string;
  strokeWidth: number;
  selectedIds: Set<string>;
  onSelectionChange: (ids: Set<string>) => void;
  onCommitDoc: (nextDoc: BoardDocument, label: string) => void;
  onLiveDocChange: (nextDoc: BoardDocument) => void;
  findMatches: FindMatch[];
  activeFindIndex: number;
  onZoomChanged?: (zoom: number) => void;
  onStatusToast?: (msg: string) => void;
  onInlineEditingChange?: (editing: boolean) => void;
  onInlineStyleStateChange?: (state: { bold: boolean; underline: boolean; typewriter: boolean } | null) => void;
}

type InteractionMode =
  | { type: 'idle' }
  | { type: 'pan'; startScreen: Point; startCx: number; startCy: number }
  | { type: 'marquee'; startWorld: Point; curWorld: Point }
  | {
      type: 'move';
      startWorld: Point;
      originItems: Map<string, BoardItem>;
      ctrlDuplicated: boolean;
      moved: boolean;
      pressedUrl?: string;
      pressScreen?: Point;
    }
  | {
      type: 'link_click';
      url: string;
      pressScreen: Point;
    }
  | {
      type: 'resize';
      itemId: string;
      handle: 'tl' | 'tm' | 'tr' | 'mr' | 'br' | 'bm' | 'bl' | 'ml' | 'rot';
      startWorld: Point;
      originItem: BoardItem;
      startEffFontSize?: number;
      shiftGeometryOnly: boolean;
    }
  | { type: 'stroke'; itemId: string }
  | { type: 'erase'; changed: boolean }
  | { type: 'create'; itemId: string; startWorld: Point }
  | {
      type: 'quick_connect';
      sourceItemId: string;
      startPort: CardinalPort;
      startWorld: Point;
      curWorld: Point;
      targetItemId?: string;
      targetPort?: CardinalPort;
    };

export const InfiniteCanvas = forwardRef<InfiniteCanvasHandle, InfiniteCanvasProps>(function InfiniteCanvas(
  {
    doc,
    tool,
    onToolChange,
    strokeColor,
    strokeWidth,
    selectedIds,
    onSelectionChange,
    onCommitDoc,
    onLiveDocChange,
    findMatches,
    activeFindIndex,
    onZoomChanged,
    onStatusToast,
    onInlineEditingChange,
    onInlineStyleStateChange,
  },
  ref,
) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imageCacheRef = useRef<Map<string, HTMLImageElement>>(new Map());
  const loadingHashesRef = useRef<Set<string>>(new Set());

  const [size, setSize] = useState({ width: 1200, height: 760 });
  const [vp, setVp] = useState<{ cx: number; cy: number; zoom: number }>({
    cx: doc.viewport?.cx ?? 0,
    cy: doc.viewport?.cy ?? 0,
    zoom: doc.viewport?.zoom ?? 1,
  });
  const [spacePressed, setSpacePressed] = useState(false);
  const [marqueeRect, setMarqueeRect] = useState<Rect | null>(null);
  const [alignGuides, setAlignGuides] = useState<AlignGuide[]>([]);
  const [hoverConnectDot, setHoverConnectDot] = useState<{ itemId: string; port: CardinalPort } | null>(null);
  const [hoverLink, setHoverLink] = useState<{ url: string; raw: string; screenX: number; screenY: number } | null>(null);
  const [draftConnector, setDraftConnector] = useState<{
    start: Point;
    end: Point;
    startPort?: CardinalPort;
    endPort?: CardinalPort;
    snappedTarget?: Point;
  } | null>(null);
  const [eraserCursor, setEraserCursor] = useState<{ worldPt: Point; radius: number } | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  // Direct On-Canvas Rich Inline Text Editing state (uncontrolled contentEditable div + synchronous ref guard
  // so Vietnamese IME/UniKey/Telex never jumps while supporting per-selection Bold, Underline, and Typewriter)
  const [inlineEdit, setInlineEdit] = useState<{
    sessionId: number;
    itemId: string;
    initialText: string;
    initialRuns: TextStyleRun[];
    isNew: boolean;
    beforeDoc: BoardDocument;
  } | null>(null);
  const inlineEditRef = useRef<{
    sessionId: number;
    itemId: string;
    text: string;
    runs: TextStyleRun[];
    isNew: boolean;
    beforeDoc: BoardDocument;
  } | null>(null);
  const inlineSessionCounterRef = useRef(0);
  const inlineEditorRef = useRef<HTMLDivElement | null>(null);

  const docRef = useRef(doc);
  docRef.current = doc;
  const vpRef = useRef(vp);
  vpRef.current = vp;
  const sizeRef = useRef(size);
  sizeRef.current = size;
  const selectedIdsRef = useRef(selectedIds);
  selectedIdsRef.current = selectedIds;
  const onInlineEditingChangeRef = useRef(onInlineEditingChange);
  onInlineEditingChangeRef.current = onInlineEditingChange;
  const onInlineStyleStateChangeRef = useRef(onInlineStyleStateChange);
  onInlineStyleStateChangeRef.current = onInlineStyleStateChange;
  const interactionRef = useRef<InteractionMode>({ type: 'idle' });
  const stickyIdxRef = useRef(0);
  const [imgTick, setImgTick] = useState(0);

  // Sync viewport when switching boards
  const lastBoardIdRef = useRef(doc.board_id);
  useEffect(() => {
    if (lastBoardIdRef.current !== doc.board_id) {
      lastBoardIdRef.current = doc.board_id;
      const nextVp = {
        cx: doc.viewport?.cx ?? 0,
        cy: doc.viewport?.cy ?? 0,
        zoom: Math.max(0.1, Math.min(8, doc.viewport?.zoom ?? 1)),
      };
      setVp(nextVp);
      onZoomChanged?.(nextVp.zoom);
      inlineEditRef.current = null;
      setInlineEdit(null);
      onInlineEditingChangeRef.current?.(false);
      onInlineStyleStateChangeRef.current?.(null);
    }
  }, [doc.board_id, doc.viewport, onZoomChanged]);

  // True unmount cleanup only (empty deps so parent re-renders NEVER wipe inlineEditRef!)
  useEffect(() => {
    return () => {
      inlineEditRef.current = null;
      onInlineEditingChangeRef.current?.(false);
      onInlineStyleStateChangeRef.current?.(null);
    };
  }, []);

  // ResizeObserver for crisp container tracking
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.max(100, Math.floor(entry.contentRect.width));
        const h = Math.max(100, Math.floor(entry.contentRect.height));
        setSize({ width: w, height: h });
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Load any referenced image assets from IndexedDB into HTMLImageElement cache
  useEffect(() => {
    for (const it of doc.items) {
      if (it.deleted || it.kind !== 'image') continue;
      const hash = String(it.data.asset_hash ?? '');
      if (!hash || imageCacheRef.current.has(hash) || loadingHashesRef.current.has(hash)) continue;
      loadingHashesRef.current.add(hash);
      void getAsset(hash).then((asset) => {
        loadingHashesRef.current.delete(hash);
        if (!asset) return;
        const url = URL.createObjectURL(asset.blob);
        const img = new Image();
        img.onload = () => {
          imageCacheRef.current.set(hash, img);
          setImgTick((t) => t + 1);
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
        };
        img.src = url;
      });
    }
  }, [doc.items]);

  // High-DPI Synchronous Canvas Render (useLayoutEffect guarantees 0-frame mismatch with inline DOM editor!)
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const targetW = Math.floor(size.width * dpr);
    const targetH = Math.floor(size.height * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.save();
    ctx.scale(dpr, dpr);
    renderBoardCanvas(
      ctx,
      { cx: vp.cx, cy: vp.cy, zoom: vp.zoom, width: size.width, height: size.height },
      doc,
      imageCacheRef.current,
      {
        selectedIds,
        inlineEditItemId: inlineEdit?.itemId ?? null,
        marqueeRect,
        alignGuides,
        findMatches,
        activeFindIndex,
        hoverConnectDot,
        draftConnector,
        eraserCursor,
      },
    );
    ctx.restore();
  }, [
    doc,
    vp,
    size,
    selectedIds,
    inlineEdit?.itemId,
    marqueeRect,
    alignGuides,
    findMatches,
    activeFindIndex,
    hoverConnectDot,
    draftConnector,
    eraserCursor,
    imgTick,
  ]);

  const updateViewport = useCallback(
    (next: { cx: number; cy: number; zoom: number }) => {
      const clamped = {
        cx: next.cx,
        cy: next.cy,
        zoom: Math.max(0.08, Math.min(8.0, next.zoom)),
      };
      setVp(clamped);
      onZoomChanged?.(clamped.zoom);
    },
    [onZoomChanged],
  );

  const insertImageFiles = useCallback(
    async (files: FileList | File[], worldDropPt?: Point) => {
      const list = Array.from(files).filter((f) => f.type.startsWith('image/'));
      if (!list.length) return;
      const curDoc = docRef.current;
      const basePt = worldDropPt ?? { x: vpRef.current.cx, y: vpRef.current.cy };
      const added: BoardItem[] = [];
      let offset = 0;

      for (const file of list) {
        const asset = await ingestAssetBlob(file, file.name || 'screenshot.png');
        const url = URL.createObjectURL(asset.blob);
        const dims = await new Promise<{ w: number; h: number }>((resolve) => {
          const img = new Image();
          img.onload = () => {
            imageCacheRef.current.set(asset.hash, img);
            resolve({ w: img.naturalWidth || 480, h: img.naturalHeight || 320 });
          };
          img.onerror = () => resolve({ w: 480, h: 320 });
          img.src = url;
        });

        let w = dims.w;
        let h = dims.h;
        const maxSide = 680;
        if (Math.max(w, h) > maxSide) {
          const scale = maxSide / Math.max(w, h);
          w = Math.round(w * scale);
          h = Math.round(h * scale);
        }

        const now = utcNowIso();
        added.push({
          id: newId(),
          kind: 'image',
          x: Math.round(basePt.x - w * 0.5 + offset),
          y: Math.round(basePt.y - h * 0.5 + offset),
          width: w,
          height: h,
          rotation: 0,
          z_index: nextZIndex(curDoc) + added.length,
          opacity: 1,
          locked: false,
          data: {
            asset_hash: asset.hash,
            filename: file.name || 'screenshot.png',
            crop: [0, 0, 1, 1],
            orig_w: dims.w,
            orig_h: dims.h,
          },
          created_at: now,
          updated_at: now,
          deleted: false,
        });
        offset += 28;
      }

      if (added.length > 0) {
        const nextDoc: BoardDocument = {
          ...curDoc,
          updated_at: utcNowIso(),
          items: [...curDoc.items, ...added],
        };
        onCommitDoc(nextDoc, added.length === 1 ? 'Insert Image' : 'Insert Images');
        onSelectionChange(new Set(added.map((a) => a.id)));
        onToolChange('select');
        setImgTick((t) => t + 1);
        onStatusToast?.(added.length === 1 ? 'Image added to canvas' : `${added.length} images added`);
      }
    },
    [onCommitDoc, onSelectionChange, onToolChange, onStatusToast],
  );

  // Imperative methods for toolbar / FindBar / Export
  useImperativeHandle(
    ref,
    () => ({
      fitToContent() {
        const active = docRef.current.items.filter((i) => !i.deleted);
        if (!active.length) {
          updateViewport({ cx: 0, cy: 0, zoom: 1 });
          return;
        }
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        for (const it of active) {
          const r = itemBoundingRect(it);
          minX = Math.min(minX, r.x);
          minY = Math.min(minY, r.y);
          maxX = Math.max(maxX, r.x + r.w);
          maxY = Math.max(maxY, r.y + r.h);
        }
        const bw = Math.max(120, maxX - minX + 140);
        const bh = Math.max(90, maxY - minY + 160);
        const z = Math.min(sizeRef.current.width / bw, sizeRef.current.height / bh, 1.5);
        updateViewport({ cx: (minX + maxX) * 0.5, cy: (minY + maxY) * 0.5, zoom: z });
      },
      resetZoom() {
        updateViewport({ ...vpRef.current, zoom: 1 });
      },
      stepZoom(factor: number) {
        const activeEdit = inlineEditRef.current;
        if (activeEdit) {
          const editingItem = docRef.current.items.find((i) => i.id === activeEdit.itemId && !i.deleted);
          if (editingItem) {
            const curVp = { ...vpRef.current, width: sizeRef.current.width, height: sizeRef.current.height };
            updateViewport(computeInlineFocusedZoom(curVp, inlineEditWorldCenter(editingItem), factor));
            return;
          }
        }
        updateViewport({ ...vpRef.current, zoom: vpRef.current.zoom * factor });
      },
      zoomToRect(rect: Rect) {
        const pad = 120;
        const bw = Math.max(180, rect.w + pad * 2);
        const bh = Math.max(120, rect.h + pad * 2);
        const z = Math.max(0.65, Math.min(sizeRef.current.width / bw, sizeRef.current.height / bh, 2.2));
        updateViewport({ cx: rect.x + rect.w * 0.5, cy: rect.y + rect.h * 0.5, zoom: z });
      },
      insertImageFiles,
      captureThumbnail() {
        return renderBoardThumbnail(docRef.current, imageCacheRef.current);
      },
      exportPngDataUrl() {
        const active = docRef.current.items.filter((i) => !i.deleted);
        let minX = -400, minY = -300, maxX = 400, maxY = 300;
        if (active.length) {
          minX = Infinity; minY = Infinity; maxX = -Infinity; maxY = -Infinity;
          for (const it of active) {
            const r = itemBoundingRect(it);
            minX = Math.min(minX, r.x);
            minY = Math.min(minY, r.y);
            maxX = Math.max(maxX, r.x + r.w);
            maxY = Math.max(maxY, r.y + r.h);
          }
          minX -= 48; minY -= 48; maxX += 48; maxY += 48;
        }
        const bw = Math.max(400, Math.min(4096, Math.round((maxX - minX) * 2)));
        const bh = Math.max(300, Math.min(4096, Math.round((maxY - minY) * 2)));
        const z = Math.min(bw / (maxX - minX), bh / (maxY - minY));
        const canvas = document.createElement('canvas');
        canvas.width = bw;
        canvas.height = bh;
        const ctx = canvas.getContext('2d');
        if (!ctx) return '';
        renderBoardCanvas(
          ctx,
          { cx: (minX + maxX) * 0.5, cy: (minY + maxY) * 0.5, zoom: z, width: bw, height: bh },
          docRef.current,
          imageCacheRef.current,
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
      },
      applyInlineTextStyle: (styleKey: InlineStyleKey) => {
        return applyInlineTextStyleRef.current(styleKey);
      },
    }),
    [insertImageFiles, updateViewport],
  );

  const getItemBaseStyle = useCallback((item: BoardItem) => {
    return {
      bold: Boolean(item.data.bold),
      underline: Boolean(item.data.underline),
      typewriter: Boolean(item.data.typewriter),
      baseWeight: item.kind === 'shape' || item.kind === 'callout' ? 500 : 400,
    };
  }, []);

  const syncInlineStyleButtons = useCallback(() => {
    const active = inlineEditRef.current;
    const el = inlineEditorRef.current;
    if (!active || !el) return;
    const item = docRef.current.items.find((i) => i.id === active.itemId);
    if (!item) return;
    const base = getItemBaseStyle(item);
    const { text, runs } = extractTextAndRunsFromElement(el, base);
    active.text = text;
    active.runs = runs;
    const selRange = getSelectionCharRange(el);
    if (!selRange) return;
    const st = resolveStyleAtRange(
      runs,
      text.length,
      selRange.start,
      selRange.end,
      base.bold,
      base.underline,
      base.typewriter,
    );
    onInlineStyleStateChangeRef.current?.(st);
  }, [getItemBaseStyle]);

  // Listen for selection changes inside the rich inline editor so B / U / T highlights stay live
  useEffect(() => {
    if (!inlineEdit) return;
    const onSelChange = () => {
      const el = inlineEditorRef.current;
      if (!el) return;
      const sel = window.getSelection();
      if (sel && sel.rangeCount > 0 && el.contains(sel.anchorNode)) {
        syncInlineStyleButtons();
      }
    };
    document.addEventListener('selectionchange', onSelChange);
    return () => document.removeEventListener('selectionchange', onSelChange);
  }, [inlineEdit, syncInlineStyleButtons]);

  // Live resize of TextBox/Sticky while typing inline (uncontrolled contentEditable -> IME-safe!)
  const handleInlineDomSync = useCallback(() => {
    const active = inlineEditRef.current;
    const el = inlineEditorRef.current;
    if (!active || !el) return;
    const curDoc = docRef.current;
    const item = curDoc.items.find((it) => it.id === active.itemId);
    if (!item) return;

    const base = getItemBaseStyle(item);
    const { text: newText, runs: newRuns } = extractTextAndRunsFromElement(el, base);
    active.text = newText;
    active.runs = newRuns;

    const hasBoldRun = base.bold || newRuns.some((r) => r.bold === true);
    const hasTwRun = base.typewriter || newRuns.some((r) => r.typewriter === true);

    if (item.kind === 'text') {
      const fs = Number(item.data.font_size ?? 18);
      const italic = Boolean(item.data.italic);
      const dims = item.data.fixed_width
        ? computeTextboxWrappedSize(newText, fs, item.width, hasBoldRun, italic, 48, 34, hasTwRun)
        : computeTextboxAutofitSize(newText, fs, hasBoldRun, italic, 64, 34, hasTwRun);

      if (Math.abs(dims.w - item.width) >= 1 || Math.abs(dims.h - item.height) >= 1) {
        const nextItems = curDoc.items.map((it) => {
          if (it.id !== active.itemId) return it;
          const d: Record<string, unknown> = { ...it.data, text: newText };
          if (newRuns.length) d.text_runs = newRuns;
          else delete d.text_runs;
          return { ...it, width: dims.w, height: dims.h, data: d };
        });
        const nextDoc: BoardDocument = {
          ...curDoc,
          items: updateAttachedConnectors(nextItems, new Set([active.itemId])),
        };
        docRef.current = nextDoc;
        onLiveDocChange(nextDoc);
      }
    } else if (item.kind === 'sticky') {
      const fs = Number(item.data.font_size ?? 14);
      const nextH = computeStickyAutofitHeight(newText, fs, item.width, Math.max(180, item.height), hasBoldRun, hasTwRun);
      if (nextH > item.height + 1) {
        const nextItems = curDoc.items.map((it) =>
          it.id === active.itemId ? { ...it, height: nextH, data: { ...it.data, text: newText } } : it,
        );
        const nextDoc: BoardDocument = {
          ...curDoc,
          items: updateAttachedConnectors(nextItems, new Set([active.itemId])),
        };
        docRef.current = nextDoc;
        onLiveDocChange(nextDoc);
      }
    }
  }, [getItemBaseStyle, onLiveDocChange]);

  const applyInlineTextStyle = useCallback(
    (styleKey: InlineStyleKey): boolean => {
      const active = inlineEditRef.current;
      const el = inlineEditorRef.current;
      if (!active || !el) return false;
      const selRange = getSelectionCharRange(el);
      if (!selRange || selRange.end <= selRange.start) return false;

      const curDoc = docRef.current;
      const item = curDoc.items.find((i) => i.id === active.itemId);
      if (!item) return false;

      const base = getItemBaseStyle(item);
      const { text, runs } = extractTextAndRunsFromElement(el, base);
      const { runs: nextRuns } = toggleRangeInTextRuns(
        runs,
        text.length,
        selRange.start,
        selRange.end,
        styleKey,
        base.bold,
        base.underline,
        base.typewriter,
      );

      active.text = text;
      active.runs = nextRuns;

      // Re-render spans cleanly and restore the exact highlighted selection!
      renderTextRunsToElement(el, text, nextRuns, base);
      el.focus();
      setSelectionCharRange(el, selRange.start, selRange.end);

      // Update live item runs + auto-resize if needed
      const nextItems = curDoc.items.map((it) => {
        if (it.id !== active.itemId) return it;
        const d: Record<string, unknown> = { ...it.data, text };
        if (nextRuns.length) d.text_runs = nextRuns;
        else delete d.text_runs;
        return { ...it, data: d };
      });
      const nextDoc: BoardDocument = { ...curDoc, items: nextItems };
      docRef.current = nextDoc;
      onLiveDocChange(nextDoc);
      handleInlineDomSync();

      const st = resolveStyleAtRange(
        nextRuns,
        text.length,
        selRange.start,
        selRange.end,
        base.bold,
        base.underline,
        base.typewriter,
      );
      onInlineStyleStateChangeRef.current?.(st);
      return true;
    },
    [getItemBaseStyle, handleInlineDomSync, onLiveDocChange],
  );
  const applyInlineTextStyleRef = useRef(applyInlineTextStyle);
  applyInlineTextStyleRef.current = applyInlineTextStyle;

  // Commit inline text edit cleanly (guarded by inlineEditRef to prevent double-commit on pointerDown + blur)
  const commitInlineEdit = useCallback(
    (cancel = false) => {
      const active = inlineEditRef.current;
      if (!active) return;

      const curDocBefore = docRef.current;
      const curItem = curDocBefore.items.find((i) => i.id === active.itemId);
      const el = inlineEditorRef.current;
      let finalText = active.text;
      let finalRuns = active.runs;
      if (el && curItem) {
        const extracted = extractTextAndRunsFromElement(el, getItemBaseStyle(curItem));
        finalText = extracted.text;
        finalRuns = extracted.runs;
      }

      // Clear ref & notify parent synchronously BEFORE React re-renders so blur/pointerDown never double-fires
      inlineEditRef.current = null;
      setInlineEdit(null);
      onInlineEditingChangeRef.current?.(false);
      onInlineStyleStateChangeRef.current?.(null);

      if (cancel) {
        docRef.current = active.beforeDoc;
        onLiveDocChange(active.beforeDoc);
        return;
      }

      const curDoc = docRef.current;
      const item = curDoc.items.find((i) => i.id === active.itemId);
      if (!item) return;

      // Discard empty brand-new TextBox cleanly (no ghost items)
      if (active.isNew && item.kind === 'text' && !finalText.trim()) {
        docRef.current = active.beforeDoc;
        onLiveDocChange(active.beforeDoc);
        onSelectionChange(new Set());
        return;
      }

      // If user opened inline edit and closed without modifying text or styles, keep exact frame untouched
      const prevBase = getItemBaseStyle(item);
      const prevNormRuns = normalizeTextRuns(
        item.data.text_runs,
        String(item.data.text ?? '').length,
        prevBase.bold,
        prevBase.underline,
        prevBase.typewriter,
      );
      const nextNormRunsCheck = normalizeTextRuns(
        finalRuns,
        finalText.length,
        prevBase.bold,
        prevBase.underline,
        prevBase.typewriter,
      );
      if (
        !active.isNew &&
        finalText === String(item.data.text ?? '') &&
        JSON.stringify(nextNormRunsCheck) === JSON.stringify(prevNormRuns)
      ) {
        return;
      }

      const nextItems = curDoc.items.map((it) => {
        if (it.id !== active.itemId) return it;
        const base = getItemBaseStyle(it);
        const normRuns = normalizeTextRuns(finalRuns, finalText.length, base.bold, base.underline, base.typewriter);
        const nextData: Record<string, unknown> = { ...it.data, text: finalText };
        if (normRuns.length > 0) {
          nextData.text_runs = normRuns;
        } else {
          delete nextData.text_runs;
        }
        const updated: BoardItem = {
          ...it,
          updated_at: utcNowIso(),
          data: nextData,
        };
        const hasBold = base.bold || normRuns.some((r) => r.bold === true);
        const hasTw = base.typewriter || normRuns.some((r) => r.typewriter === true);
        if (it.kind === 'text') {
          const fs = Number(it.data.font_size ?? 18);
          const italic = Boolean(it.data.italic);
          const dims = it.data.fixed_width
            ? computeTextboxWrappedSize(finalText, fs, it.width, hasBold, italic, 48, 34, hasTw)
            : computeTextboxAutofitSize(finalText, fs, hasBold, italic, 64, 34, hasTw);
          updated.width = dims.w;
          updated.height = dims.h;
        } else if (it.kind === 'sticky') {
          const fs = Number(it.data.font_size ?? 14);
          updated.height = computeStickyAutofitHeight(
            finalText,
            fs,
            it.width,
            Math.max(180, it.height),
            hasBold,
            hasTw,
          );
        } else if (
          it.kind === 'shape' &&
          ['rect', 'ellipse'].includes(String(it.data.shape_type ?? 'rect')) &&
          finalText.trim()
        ) {
          const stype = String(it.data.shape_type ?? 'rect');
          const fs = Number(it.data.font_size ?? 14);
          const dims = computeShapeAutofitSize(finalText, fs, it.width, it.height, stype, hasBold, hasTw);
          const cx = it.x + it.width * 0.5;
          const cy = it.y + it.height * 0.5;
          updated.width = dims.w;
          updated.height = dims.h;
          updated.x = Math.round((cx - dims.w * 0.5) * 10) / 10;
          updated.y = Math.round((cy - dims.h * 0.5) * 10) / 10;
          updated.data = { ...updated.data, text_ref_w: dims.w, text_ref_h: dims.h };
        }
        return updated;
      });
      const finalItems = updateAttachedConnectors(nextItems, new Set([active.itemId]));
      const nextDoc: BoardDocument = { ...curDoc, updated_at: utcNowIso(), items: finalItems };
      // Keep docRef synchronously up-to-date so immediate pointerDown clicks never read a stale doc!
      docRef.current = nextDoc;
      onCommitDoc(nextDoc, 'Edit Text');
    },
    [getItemBaseStyle, onCommitDoc, onLiveDocChange, onSelectionChange],
  );

  const startInlineEdit = useCallback(
    (item: BoardItem, isNew = false, beforeDocOverride?: BoardDocument) => {
      if (item.locked) return;
      if (
        item.kind !== 'text' &&
        item.kind !== 'sticky' &&
        item.kind !== 'callout' &&
        !(item.kind === 'shape' && ['rect', 'ellipse'].includes(String(item.data.shape_type ?? 'rect')))
      ) {
        return;
      }
      // If another inline editor was still open, commit it first cleanly
      if (inlineEditRef.current) {
        commitInlineEdit(false);
      }
      const initialText = String(item.data.text ?? '');
      const base = getItemBaseStyle(item);
      const initialRuns = normalizeTextRuns(
        item.data.text_runs,
        initialText.length,
        base.bold,
        base.underline,
        base.typewriter,
      );
      const sessionId = ++inlineSessionCounterRef.current;
      const beforeDoc = beforeDocOverride ?? structuredClone(docRef.current);
      inlineEditRef.current = {
        sessionId,
        itemId: item.id,
        text: initialText,
        runs: initialRuns,
        isNew,
        beforeDoc,
      };
      onInlineEditingChangeRef.current?.(true);
      setInlineEdit({
        sessionId,
        itemId: item.id,
        initialText,
        initialRuns,
        isNew,
        beforeDoc,
      });
    },
    [commitInlineEdit, getItemBaseStyle],
  );

  // Synchronously populate & focus inline DOM editor BEFORE first paint (zero overlap/flash!)
  useLayoutEffect(() => {
    if (!inlineEdit) return;
    const el = inlineEditorRef.current;
    if (!el || inlineEditRef.current?.sessionId !== inlineEdit.sessionId) return;
    const item = docRef.current.items.find((i) => i.id === inlineEdit.itemId);
    if (!item) return;
    const base = getItemBaseStyle(item);
    renderTextRunsToElement(el, inlineEdit.initialText, inlineEdit.initialRuns, base);
    el.focus({ preventScroll: true });
    if (!inlineEdit.isNew && inlineEdit.initialText) {
      selectAllInElement(el);
    }
    const st = resolveStyleAtRange(
      inlineEdit.initialRuns,
      inlineEdit.initialText.length,
      0,
      inlineEdit.initialText.length,
      base.bold,
      base.underline,
      base.typewriter,
    );
    onInlineStyleStateChangeRef.current?.(st);
  }, [inlineEdit, getItemBaseStyle]);

  // Spacebar pan + Paste Screenshot (Ctrl+V) global handlers
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);
      if (e.code === 'Space' && !typing) {
        e.preventDefault();
        setSpacePressed(true);
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code === 'Space') setSpacePressed(false);
    };
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);
      if (typing) return;

      const items = e.clipboardData?.items;
      if (!items) return;
      const imageFiles: File[] = [];
      for (const ci of Array.from(items)) {
        if (ci.type.startsWith('image/')) {
          const f = ci.getAsFile();
          if (f) imageFiles.push(f);
        }
      }
      if (imageFiles.length > 0) {
        e.preventDefault();
        void insertImageFiles(imageFiles);
        return;
      }
      const pastedText = e.clipboardData?.getData('text/plain')?.trim();
      if (pastedText) {
        e.preventDefault();
        const curDoc = docRef.current;
        const preset = CANVAS_BACKGROUNDS[curDoc.background] ?? CANVAS_BACKGROUNDS.dot_grid;
        const dims = computeTextboxAutofitSize(pastedText, 16);
        const now = utcNowIso();
        const item: BoardItem = {
          id: newId(),
          kind: 'text',
          x: Math.round(vpRef.current.cx - dims.w * 0.5),
          y: Math.round(vpRef.current.cy - dims.h * 0.5),
          width: dims.w,
          height: dims.h,
          rotation: 0,
          z_index: nextZIndex(curDoc),
          opacity: 1,
          locked: false,
          data: {
            text: pastedText,
            color: preset.isDark ? '#F1F5F9' : '#0F172A',
            font_size: 16,
            bold: false,
            italic: false,
          },
          created_at: now,
          updated_at: now,
          deleted: false,
        };
        onCommitDoc({ ...curDoc, updated_at: now, items: [...curDoc.items, item] }, 'Paste Text');
        onSelectionChange(new Set([item.id]));
        onToolChange('select');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('paste', onPaste);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('paste', onPaste);
    };
  }, [insertImageFiles, onCommitDoc, onSelectionChange, onToolChange]);

  // Non-passive Wheel Zoom across entire canvas stage (canvas + inline editor):
  // - While editing text: ALWAYS zooms anchored on the active text box (never drifts to cursor!)
  // - Outside inline editing: Shift+Wheel pans horizontally, Wheel zooms anchored at cursor
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const onWheelNative = (e: WheelEvent) => {
      if (e.deltaY === 0) return;
      e.preventDefault();
      const rect = container.getBoundingClientRect();
      const screenPt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
      const curVp: RenderViewport = { ...vpRef.current, width: sizeRef.current.width, height: sizeRef.current.height };
      const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;

      const activeEdit = inlineEditRef.current;
      if (activeEdit) {
        const editingItem = docRef.current.items.find((i) => i.id === activeEdit.itemId && !i.deleted);
        if (editingItem) {
          updateViewport(computeInlineFocusedZoom(curVp, inlineEditWorldCenter(editingItem), factor));
          return;
        }
      }

      if (e.shiftKey && !e.ctrlKey && !e.metaKey) {
        updateViewport({
          ...vpRef.current,
          cx: vpRef.current.cx + e.deltaY / vpRef.current.zoom,
        });
        return;
      }

      const beforeWorld = screenToWorld(screenPt, curVp);
      const nextZoom = Math.max(0.08, Math.min(8.0, vpRef.current.zoom * factor));
      const nextCx = beforeWorld.x - (screenPt.x - curVp.width * 0.5) / nextZoom;
      const nextCy = beforeWorld.y - (screenPt.y - curVp.height * 0.5) / nextZoom;
      updateViewport({ cx: nextCx, cy: nextCy, zoom: nextZoom });
    };
    container.addEventListener('wheel', onWheelNative, { passive: false });
    return () => container.removeEventListener('wheel', onWheelNative);
  }, [updateViewport]);

  const getPointerCoords = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const screenPt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    const curVp: RenderViewport = { ...vpRef.current, width: sizeRef.current.width, height: sizeRef.current.height };
    const worldPt = screenToWorld(screenPt, curVp);
    return { screenPt, worldPt, curVp };
  };

  const findTopItemAt = (worldPt: Point, excludeId?: string): BoardItem | null => {
    const tol = 8 / Math.max(0.3, vpRef.current.zoom);
    const active = docRef.current.items
      .filter((i) => !i.deleted && i.id !== excludeId)
      .sort((a, b) => b.z_index - a.z_index);
    // Prioritize non-connectors over connectors so boxes/nodes are always cleanly selectable on top of arrows
    for (const it of active) {
      if (it.kind !== 'connector' && hitTestItem(it, worldPt, tol)) return it;
    }
    for (const it of active) {
      if (it.kind === 'connector' && hitTestItem(it, worldPt, tol)) return it;
    }
    return null;
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (inlineEditRef.current) {
      commitInlineEdit(false);
    }
    const { screenPt, worldPt, curVp } = getPointerCoords(e);
    e.currentTarget.setPointerCapture(e.pointerId);

    // Pan mode: middle button, right button, Space+Left, or Pan tool
    if (e.button === 1 || e.button === 2 || spacePressed || tool === 'pan') {
      interactionRef.current = {
        type: 'pan',
        startScreen: screenPt,
        startCx: vpRef.current.cx,
        startCy: vpRef.current.cy,
      };
      return;
    }
    if (e.button !== 0) return;

    const curDoc = docRef.current;
    const preset = CANVAS_BACKGROUNDS[curDoc.background] ?? CANVAS_BACKGROUNDS.dot_grid;

    // 1. SELECT TOOL
    if (tool === 'select') {
      const selItems = curDoc.items.filter((i) => !i.deleted && selectedIdsRef.current.has(i.id));

      // Check 4 outer Mindmap Quick-Connect dots FIRST (top priority, matching Desktop!)
      if (selItems.length === 1 && !selItems[0].locked) {
        const single = selItems[0];
        const dots = getItemConnectDotWorldPoints(single, curVp.zoom);
        for (const d of dots) {
          const ds = worldToScreen(d.worldPt, curVp);
          if (Math.hypot(ds.x - screenPt.x, ds.y - screenPt.y) <= 13) {
            const anchor = cardinalPortPoint(single, d.port);
            interactionRef.current = {
              type: 'quick_connect',
              sourceItemId: single.id,
              startPort: d.port,
              startWorld: anchor,
              curWorld: worldPt,
            };
            setDraftConnector({ start: anchor, end: worldPt, startPort: d.port });
            return;
          }
        }

        // Check Resize / Rotate Handles
        const handles = getItemHandleWorldPoints(single, curVp.zoom);
        for (const hh of handles) {
          const hs = worldToScreen(hh.worldPt, curVp);
          if (Math.hypot(hs.x - screenPt.x, hs.y - screenPt.y) <= 10) {
            const originClone = structuredClone(single);
            const isTextShape =
              originClone.kind === 'shape' &&
              ['rect', 'ellipse'].includes(String(originClone.data.shape_type ?? 'rect'));
            if (isTextShape) {
              if (!originClone.data.text_ref_w) originClone.data.text_ref_w = originClone.width;
              if (!originClone.data.text_ref_h) originClone.data.text_ref_h = originClone.height;
            }
            interactionRef.current = {
              type: 'resize',
              itemId: single.id,
              handle: hh.handle,
              startWorld: worldPt,
              originItem: originClone,
              startEffFontSize: isTextShape ? resolveShapeFontSize(single) : undefined,
              shiftGeometryOnly: e.shiftKey,
            };
            setHoverLink(null);
            return;
          }
        }
      }

      // Hit-test items
      const hit = findTopItemAt(worldPt);
      if (hit) {
        const linkHit = hitTestHyperlink(hit, worldPt);

        // Ctrl/Cmd+Click anywhere on an item with a URL opens the link directly
        if ((e.ctrlKey || e.metaKey) && !e.shiftKey) {
          const targetUrl = linkHit?.url ?? extractUrls(String(hit.data.text ?? ''))[0];
          if (targetUrl) {
            window.open(normalizeUrl(targetUrl), '_blank', 'noopener,noreferrer');
            onStatusToast?.('Opened link in browser');
            return;
          }
        }

        let nextSel = new Set(selectedIdsRef.current);
        if (e.shiftKey) {
          if (nextSel.has(hit.id)) nextSel.delete(hit.id);
          else nextSel.add(hit.id);
        } else if (!nextSel.has(hit.id)) {
          nextSel = new Set([hit.id]);
        }
        onSelectionChange(nextSel);

        const isTextEditable =
          hit.kind === 'text' ||
          hit.kind === 'sticky' ||
          hit.kind === 'callout' ||
          (hit.kind === 'shape' && ['rect', 'ellipse'].includes(String(hit.data.shape_type ?? 'rect')));

        // Second click of a double-click on text/sticky/shape/callout: do NOT start a move drag
        if (e.detail >= 2 && isTextEditable && !hit.locked && !e.shiftKey) {
          interactionRef.current = { type: 'idle' };
          return;
        }

        const movable = curDoc.items.filter((i) => !i.deleted && nextSel.has(i.id) && !i.locked);
        if (movable.length > 0) {
          const originMap = new Map<string, BoardItem>();
          for (const m of movable) originMap.set(m.id, structuredClone(m));
          interactionRef.current = {
            type: 'move',
            startWorld: worldPt,
            originItems: originMap,
            ctrlDuplicated: false,
            moved: false,
            pressedUrl: !e.shiftKey ? linkHit?.url : undefined,
            pressScreen: screenPt,
          };
        } else if (linkHit && !e.shiftKey) {
          interactionRef.current = {
            type: 'link_click',
            url: linkHit.url,
            pressScreen: screenPt,
          };
        }
        return;
      }

      // Clicked empty canvas -> Marquee Selection
      if (!e.shiftKey) onSelectionChange(new Set());
      interactionRef.current = { type: 'marquee', startWorld: worldPt, curWorld: worldPt };
      setMarqueeRect({ x: worldPt.x, y: worldPt.y, w: 0, h: 0 });
      return;
    }

    // 2. PEN / HIGHLIGHTER
    if (tool === 'pen' || tool === 'highlighter') {
      const now = utcNowIso();
      const item: BoardItem = {
        id: newId(),
        kind: 'stroke',
        x: worldPt.x,
        y: worldPt.y,
        width: 1,
        height: 1,
        rotation: 0,
        z_index: nextZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          tool,
          points: [[0, 0, Number((e.pressure || 0.5).toFixed(3))]],
          color: tool === 'highlighter' && strokeColor === '#1E293B' ? '#FACC15' : strokeColor,
          width: tool === 'highlighter' ? Math.max(18, strokeWidth * 5) : strokeWidth,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
      onLiveDocChange({ ...curDoc, items: [...curDoc.items, item] });
      interactionRef.current = { type: 'stroke', itemId: item.id };
      return;
    }

    // 3. ERASER
    if (tool === 'eraser') {
      interactionRef.current = { type: 'erase', changed: false };
      const r = 16 / Math.max(0.35, curVp.zoom);
      setEraserCursor({ worldPt, radius: r });
      eraseAt(worldPt, r);
      return;
    }

    // 4. STICKY NOTE (1-click create + open inline editor)
    if (tool === 'sticky') {
      const [bg, border] = STICKY_NOTE_COLORS[stickyIdxRef.current % STICKY_NOTE_COLORS.length];
      stickyIdxRef.current += 1;
      const beforeDoc = structuredClone(curDoc);
      const now = utcNowIso();
      const item: BoardItem = {
        id: newId(),
        kind: 'sticky',
        x: Math.round(worldPt.x - 105),
        y: Math.round(worldPt.y - 90),
        width: 210,
        height: 180,
        rotation: 0,
        z_index: nextZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          text: '',
          bg_color: bg,
          border_color: border,
          text_color: '#1E293B',
          font_size: 14,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
      const nextDoc: BoardDocument = { ...curDoc, updated_at: now, items: [...curDoc.items, item] };
      docRef.current = nextDoc;
      onLiveDocChange(nextDoc);
      onSelectionChange(new Set([item.id]));
      onToolChange('select');
      startInlineEdit(item, true, beforeDoc);
      return;
    }

    // 5. TEXTBOX (1-click create + open live auto-expanding inline editor)
    if (tool === 'text') {
      const beforeDoc = structuredClone(curDoc);
      const dims = computeTextboxAutofitSize('', 18);
      const now = utcNowIso();
      const item: BoardItem = {
        id: newId(),
        kind: 'text',
        x: Math.round(worldPt.x),
        y: Math.round(worldPt.y - dims.h * 0.5),
        width: dims.w,
        height: dims.h,
        rotation: 0,
        z_index: nextZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          text: '',
          color: preset.isDark ? '#F1F5F9' : '#0F172A',
          font_size: 18,
          bold: false,
          italic: false,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
      const nextDoc: BoardDocument = { ...curDoc, updated_at: now, items: [...curDoc.items, item] };
      docRef.current = nextDoc;
      onLiveDocChange(nextDoc);
      onSelectionChange(new Set([item.id]));
      onToolChange('select');
      startInlineEdit(item, true, beforeDoc);
      return;
    }

    // 6. DRAG-CREATED ITEMS (Shapes, Connector, Callout, RevCloud, Frame)
    const now = utcNowIso();
    let newItem: BoardItem;
    if (tool === 'connector' || tool === 'arrow') {
      const startSnap = findNearestConnectPort(curDoc, worldPt, curVp.zoom);
      const sp = startSnap ? startSnap.pt : worldPt;
      const isMindmap = tool === 'connector';
      newItem = {
        id: newId(),
        kind: 'connector',
        x: sp.x,
        y: sp.y,
        width: 10,
        height: 10,
        rotation: 0,
        z_index: connectorZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          start_item_id: startSnap?.item.id ?? '',
          start_port: startSnap?.port ?? '',
          end_item_id: '',
          end_port: '',
          start_pt: [sp.x, sp.y],
          end_pt: [sp.x + 2, sp.y + 2],
          stroke_color: isMindmap ? '#2563EB' : (preset.isDark && strokeColor === '#1E293B' ? '#E2E8F0' : strokeColor),
          stroke_width: isMindmap ? 2.5 : Math.max(2, strokeWidth),
          arrow_end: true,
          curved: isMindmap,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
    } else if (tool === 'callout') {
      newItem = {
        id: newId(),
        kind: 'callout',
        x: worldPt.x,
        y: worldPt.y,
        width: 200,
        height: 80,
        rotation: 0,
        z_index: nextZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          target_pt: [worldPt.x, worldPt.y],
          box_pt: [worldPt.x + 120, worldPt.y - 70],
          box_w: 190,
          box_h: 64,
          text: 'Comment...',
          stroke_color: '#DC2626',
          fill_color: '#FFFBEB',
          text_color: '#0F172A',
          font_size: 12,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
    } else if (tool === 'revcloud') {
      newItem = {
        id: newId(),
        kind: 'revcloud',
        x: worldPt.x,
        y: worldPt.y,
        width: 10,
        height: 10,
        rotation: 0,
        z_index: nextZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          stroke_color: '#DC2626',
          fill_color: 'transparent',
          stroke_width: 2.5,
          arc_radius: 16,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
    } else if (tool === 'frame') {
      const idx = curDoc.items.filter((i) => !i.deleted && i.kind === 'frame').length + 1;
      newItem = {
        id: newId(),
        kind: 'frame',
        x: worldPt.x,
        y: worldPt.y,
        width: 10,
        height: 10,
        rotation: 0,
        z_index: nextZIndex(curDoc, true),
        opacity: 1,
        locked: false,
        data: {
          title: `Frame ${idx}`,
          preset: 'custom',
          bg_color: preset.isDark ? '#2D3440' : '#FFFFFF',
          border_color: '#3B82F6',
          order: idx,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
    } else {
      newItem = {
        id: newId(),
        kind: 'shape',
        x: worldPt.x,
        y: worldPt.y,
        width: 10,
        height: 10,
        rotation: 0,
        z_index: nextZIndex(curDoc),
        opacity: 1,
        locked: false,
        data: {
          shape_type: tool,
          stroke_color: preset.isDark && strokeColor === '#1E293B' ? '#E2E8F0' : strokeColor,
          fill_color: tool === 'rect' || tool === 'ellipse' ? (preset.isDark ? '#323A49' : '#FFFFFF') : 'transparent',
          stroke_width: Math.max(2, strokeWidth),
          text: '',
          font_size: 14,
        },
        created_at: now,
        updated_at: now,
        deleted: false,
      };
    }
    onLiveDocChange({ ...curDoc, items: [...curDoc.items, newItem] });
    interactionRef.current = { type: 'create', itemId: newItem.id, startWorld: worldPt };
  };

  const eraseAt = (worldPt: Point, radius: number) => {
    const curDoc = docRef.current;
    let changed = false;
    const nextItems: BoardItem[] = [];
    for (const it of curDoc.items) {
      if (it.deleted || it.locked || it.kind !== 'stroke') {
        nextItems.push(it);
        continue;
      }
      const pts = (it.data.points as StrokePoint[] | undefined) ?? [];
      const split = splitStrokeByEraser(pts, worldPt.x - it.x, worldPt.y - it.y, radius);
      if (split === null) {
        nextItems.push(it);
        continue;
      }
      changed = true;
      nextItems.push({ ...it, deleted: true, updated_at: utcNowIso() });
      for (const seg of split) {
        const now = utcNowIso();
        nextItems.push({
          ...structuredClone(it),
          id: newId(),
          data: { ...it.data, points: seg },
          created_at: now,
          updated_at: now,
          deleted: false,
        });
      }
    }
    if (changed) {
      if (interactionRef.current.type === 'erase') interactionRef.current.changed = true;
      onLiveDocChange({ ...curDoc, updated_at: utcNowIso(), items: nextItems });
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { screenPt, worldPt, curVp } = getPointerCoords(e);
    const mode = interactionRef.current;

    if (mode.type === 'idle') {
      if (tool === 'eraser') {
        setEraserCursor({ worldPt, radius: 16 / Math.max(0.35, curVp.zoom) });
      } else if (eraserCursor) {
        setEraserCursor(null);
      }

      // Highlight Mindmap Quick-Connect dots on hover
      let foundDot: { itemId: string; port: CardinalPort } | null = null;
      if (tool === 'select' && selectedIdsRef.current.size === 1) {
        const single = docRef.current.items.find(
          (i) => !i.deleted && selectedIdsRef.current.has(i.id) && !i.locked,
        );
        if (single) {
          const dots = getItemConnectDotWorldPoints(single, curVp.zoom);
          for (const d of dots) {
            const ds = worldToScreen(d.worldPt, curVp);
            if (Math.hypot(ds.x - screenPt.x, ds.y - screenPt.y) <= 13) {
              foundDot = { itemId: single.id, port: d.port };
              break;
            }
          }
        }
      }
      if (
        foundDot?.itemId !== hoverConnectDot?.itemId ||
        foundDot?.port !== hoverConnectDot?.port
      ) {
        setHoverConnectDot(foundDot);
      }

      // Detect hovered hyperlink for pointer cursor & clickable preview pill
      if (tool === 'select' && !foundDot && !inlineEditRef.current) {
        const hit = findTopItemAt(worldPt);
        const link = hit ? hitTestHyperlink(hit, worldPt) : null;
        if (link) {
          if (
            !hoverLink ||
            hoverLink.url !== link.url ||
            Math.hypot(hoverLink.screenX - screenPt.x, hoverLink.screenY - screenPt.y) > 10
          ) {
            setHoverLink({ url: link.url, raw: link.raw, screenX: screenPt.x, screenY: screenPt.y });
          }
        } else if (hoverLink) {
          setHoverLink(null);
        }
      } else if (hoverLink) {
        setHoverLink(null);
      }
      return;
    }

    if (mode.type === 'pan') {
      const dx = (screenPt.x - mode.startScreen.x) / vpRef.current.zoom;
      const dy = (screenPt.y - mode.startScreen.y) / vpRef.current.zoom;
      updateViewport({ ...vpRef.current, cx: mode.startCx - dx, cy: mode.startCy - dy });
      return;
    }

    if (mode.type === 'marquee') {
      mode.curWorld = worldPt;
      const x = Math.min(mode.startWorld.x, worldPt.x);
      const y = Math.min(mode.startWorld.y, worldPt.y);
      const w = Math.abs(worldPt.x - mode.startWorld.x);
      const h = Math.abs(worldPt.y - mode.startWorld.y);
      setMarqueeRect({ x, y, w, h });
      return;
    }

    if (mode.type === 'move') {
      let dx = worldPt.x - mode.startWorld.x;
      let dy = worldPt.y - mode.startWorld.y;
      if (!mode.moved && Math.hypot(dx, dy) < 4 / curVp.zoom) return;

      let curDoc = docRef.current;
      const activeById = new Map(curDoc.items.filter((i) => !i.deleted).map((i) => [i.id, i]));

      // Check if selection has any movable non-connector or unattached connector endpoint
      // (Fully anchored Mindmap connectors stay pinned to their boxes and cannot be dragged loose!)
      const hasMovableTarget = Array.from(mode.originItems.values()).some((orig) => {
        if (orig.kind !== 'connector') return true;
        const sid = String(orig.data.start_item_id ?? '');
        const eid = String(orig.data.end_item_id ?? '');
        const startPinned = Boolean(sid && activeById.has(sid));
        const endPinned = Boolean(eid && activeById.has(eid));
        return !startPinned || !endPinned;
      });
      if (!hasMovableTarget && !(e.ctrlKey || e.metaKey)) {
        return;
      }

      mode.moved = true;

      // Ctrl+Drag Duplicate on first move (with Mindmap connector endpoint ID remapping matching Desktop!)
      if ((e.ctrlKey || e.metaKey) && !mode.ctrlDuplicated) {
        mode.ctrlDuplicated = true;
        const idMap = new Map<string, string>();
        const clones: BoardItem[] = [];
        const newOriginMap = new Map<string, BoardItem>();
        const origList = Array.from(mode.originItems.values());
        for (const orig of origList) {
          const dup = cloneItem(orig, { newUuid: true });
          idMap.set(orig.id, dup.id);
          dup.z_index = orig.kind === 'connector' ? connectorZIndex(curDoc) : nextZIndex(curDoc) + clones.length;
          clones.push(dup);
        }
        for (const dup of clones) {
          if (dup.kind === 'connector') {
            const origS = String(dup.data.start_item_id ?? '');
            const origE = String(dup.data.end_item_id ?? '');
            dup.data = {
              ...dup.data,
              start_item_id: idMap.get(origS) ?? '',
              end_item_id: idMap.get(origE) ?? '',
            };
          }
          newOriginMap.set(dup.id, structuredClone(dup));
        }
        mode.originItems = newOriginMap;
        curDoc = { ...curDoc, items: [...curDoc.items, ...clones] };
        docRef.current = curDoc;
        onSelectionChange(new Set(clones.map((c) => c.id)));
      }

      // Compute group bounding box using non-connector items (matches Desktop items.py:886)
      const movingIds = new Set(mode.originItems.keys());
      const nonConnOrigins = Array.from(mode.originItems.values()).filter((o) => o.kind !== 'connector');
      const snapOrigins = nonConnOrigins.length > 0 ? nonConnOrigins : Array.from(mode.originItems.values());
      let gMinX = Infinity, gMinY = Infinity, gMaxX = -Infinity, gMaxY = -Infinity;
      for (const orig of snapOrigins) {
        const r = itemBoundingRect(orig);
        gMinX = Math.min(gMinX, r.x + dx);
        gMinY = Math.min(gMinY, r.y + dy);
        gMaxX = Math.max(gMaxX, r.x + r.w + dx);
        gMaxY = Math.max(gMaxY, r.y + r.h + dy);
      }

      if (!e.altKey && nonConnOrigins.length > 0) {
        const snap = computeMoveSnap(
          curDoc,
          movingIds,
          { x: gMinX, y: gMinY, w: gMaxX - gMinX, h: gMaxY - gMinY },
          8 / Math.max(0.4, curVp.zoom),
        );
        dx += snap.dx;
        dy += snap.dy;
        setAlignGuides(snap.guides);
      } else {
        setAlignGuides([]);
      }

      // Pass 1: move non-connectors & free (unattached) connector endpoints only
      const latestById = new Map(curDoc.items.filter((i) => !i.deleted).map((i) => [i.id, i]));
      const nextItems = curDoc.items.map((it) => {
        const orig = mode.originItems.get(it.id);
        if (!orig) return it;
        if (orig.kind === 'connector') {
          const sid = String(orig.data.start_item_id ?? '');
          const eid = String(orig.data.end_item_id ?? '');
          const startAnchored = Boolean(sid && latestById.has(sid));
          const endAnchored = Boolean(eid && latestById.has(eid));
          const nextData = { ...orig.data };
          const sp = orig.data.start_pt as [number, number] | undefined;
          const ep = orig.data.end_pt as [number, number] | undefined;
          // Only translate FREE (unattached) endpoints; anchored endpoints stay pinned in Pass 2!
          if (!startAnchored && sp) nextData.start_pt = [sp[0] + dx, sp[1] + dy];
          if (!endAnchored && ep) nextData.end_pt = [ep[0] + dx, ep[1] + dy];
          return {
            ...orig,
            updated_at: utcNowIso(),
            data: nextData,
          };
        }
        const moved: BoardItem = {
          ...orig,
          x: orig.x + dx,
          y: orig.y + dy,
          updated_at: utcNowIso(),
          data: { ...orig.data },
        };
        if (orig.kind === 'callout') {
          const tp = orig.data.target_pt as [number, number] | undefined;
          const bp = orig.data.box_pt as [number, number] | undefined;
          if (tp) moved.data.target_pt = [tp[0] + dx, tp[1] + dy];
          if (bp) moved.data.box_pt = [bp[0] + dx, bp[1] + dy];
        }
        return moved;
      });

      // Pass 2: strictly pin all attached connectors to their anchored boxes' ports
      const syncedItems = updateAttachedConnectors(nextItems, movingIds);
      const nextDoc: BoardDocument = { ...curDoc, items: syncedItems };
      docRef.current = nextDoc;
      onLiveDocChange(nextDoc);
      return;
    }

    if (mode.type === 'resize') {
      const orig = mode.originItem;
      const curDoc = docRef.current;

      if (mode.handle === 'rot') {
        const cx = orig.x + orig.width * 0.5;
        const cy = orig.y + orig.height * 0.5;
        let ang = (Math.atan2(worldPt.y - cy, worldPt.x - cx) * 180) / Math.PI + 90;
        if (e.shiftKey) ang = Math.round(ang / 15) * 15;
        const rot = ((ang % 360) + 360) % 360;
        const nextItems = curDoc.items.map((it) =>
          it.id === orig.id ? { ...it, rotation: rot, updated_at: utcNowIso() } : it,
        );
        onLiveDocChange({ ...curDoc, items: updateAttachedConnectors(nextItems, new Set([orig.id])) });
        return;
      }

      const dWorldX = worldPt.x - mode.startWorld.x;
      const dWorldY = worldPt.y - mode.startWorld.y;
      const rad = (-orig.rotation * Math.PI) / 180;
      const dx = dWorldX * Math.cos(rad) - dWorldY * Math.sin(rad);
      const dy = dWorldX * Math.sin(rad) + dWorldY * Math.cos(rad);

      const minSize = 28;
      let newX = orig.x;
      let newY = orig.y;
      let newW = orig.width;
      let newH = orig.height;
      const h = mode.handle;

      if (h.includes('r')) newW = Math.max(minSize, orig.width + dx);
      if (h.includes('b')) newH = Math.max(minSize, orig.height + dy);
      if (h.includes('l')) {
        newW = Math.max(minSize, orig.width - dx);
        newX = orig.x + (orig.width - newW);
      }
      if (h.includes('t')) {
        newH = Math.max(minSize, orig.height - dy);
        newY = orig.y + (orig.height - newH);
      }

      // Preserve aspect ratio on images when dragging corner handles (hold Shift for free stretch)
      const keepAspect =
        (orig.kind === 'image' || orig.kind === 'pdf_page') &&
        ['tl', 'tr', 'bl', 'br'].includes(h) &&
        !e.shiftKey;
      const aspect = orig.width / Math.max(1, orig.height);
      if (keepAspect) {
        if (Math.abs(dx) >= Math.abs(dy)) {
          newH = Math.max(minSize, newW / aspect);
          if (h.includes('t')) newY = orig.y + (orig.height - newH);
        } else {
          newW = Math.max(minSize, newH * aspect);
          if (h.includes('l')) newX = orig.x + (orig.width - newW);
        }
      }

      // Smart Scale Adaptive Alignment against surrounding objects' outer edges & center lines (hold Alt to disable)
      if (!e.altKey && Math.abs(orig.rotation % 360) < 0.5) {
        const activeEdges = new Set<'l' | 'r' | 't' | 'b'>();
        if (h.includes('l')) activeEdges.add('l');
        if (h.includes('r')) activeEdges.add('r');
        if (h.includes('t')) activeEdges.add('t');
        if (h.includes('b')) activeEdges.add('b');

        const snap = computeResizeSnap(
          curDoc,
          orig.id,
          { x: newX, y: newY, w: newW, h: newH },
          activeEdges,
          8 / Math.max(0.4, curVp.zoom),
        );

        let guidesToShow = snap.guides;
        if (keepAspect && (snap.dx !== 0 || snap.dy !== 0)) {
          // Snap along the closer axis and recompute the orthogonal dimension to preserve aspect ratio
          const useX = snap.dx !== 0 && (snap.dy === 0 || Math.abs(snap.dx) <= Math.abs(snap.dy));
          if (useX) {
            if (activeEdges.has('r')) {
              newW = Math.max(minSize, newW + snap.dx);
            } else if (activeEdges.has('l')) {
              const nextW = Math.max(minSize, newW - snap.dx);
              newX = newX + (newW - nextW);
              newW = nextW;
            }
            newH = Math.max(minSize, newW / aspect);
            if (activeEdges.has('t')) newY = orig.y + (orig.height - newH);
            guidesToShow = snap.guides.filter((g) => g.orient === 'v');
          } else {
            if (activeEdges.has('b')) {
              newH = Math.max(minSize, newH + snap.dy);
            } else if (activeEdges.has('t')) {
              const nextH = Math.max(minSize, newH - snap.dy);
              newY = newY + (newH - nextH);
              newH = nextH;
            }
            newW = Math.max(minSize, newH * aspect);
            if (activeEdges.has('l')) newX = orig.x + (orig.width - newW);
            guidesToShow = snap.guides.filter((g) => g.orient === 'h');
          }
        } else {
          if (snap.dx !== 0) {
            if (activeEdges.has('r')) {
              newW = Math.max(minSize, newW + snap.dx);
            } else if (activeEdges.has('l')) {
              const nextW = Math.max(minSize, newW - snap.dx);
              newX = newX + (newW - nextW);
              newW = nextW;
            }
          }
          if (snap.dy !== 0) {
            if (activeEdges.has('b')) {
              newH = Math.max(minSize, newH + snap.dy);
            } else if (activeEdges.has('t')) {
              const nextH = Math.max(minSize, newH - snap.dy);
              newY = newY + (newH - nextH);
              newH = nextH;
            }
          }
        }
        setAlignGuides(guidesToShow);
      } else {
        setAlignGuides([]);
      }

      // Track Shift+Drag geometry-only custom frame resize (matches Desktop!)
      const shiftHeld = e.shiftKey;
      mode.shiftGeometryOnly = shiftHeld;

      // Live TextBox word-wrap & auto-height (hold Shift for custom height/frame without auto-snap)
      let nextData: Record<string, unknown> = { ...orig.data };
      if (orig.kind === 'text') {
        if (newW < 48) {
          if (h.includes('l')) newX = newX + newW - 48;
          newW = 48;
        }
        const txt = String(orig.data.text ?? '');
        const fs = Number(orig.data.font_size ?? 18);
        const { h: reqH } = computeTextboxWrappedSize(
          txt,
          fs,
          newW,
          Boolean(orig.data.bold),
          Boolean(orig.data.italic),
        );
        if (!shiftHeld) {
          if (h === 'ml' || h === 'mr') {
            newH = reqH;
            newY = orig.y;
          } else if (newH < reqH) {
            if (h.includes('t')) newY = newY + newH - reqH;
            newH = reqH;
          }
        } else if (newH < reqH) {
          if (h.includes('t')) newY = newY + newH - reqH;
          newH = reqH;
        }
        nextData.fixed_width = true;
      } else if (orig.kind === 'shape' && ['rect', 'ellipse'].includes(String(orig.data.shape_type ?? 'rect'))) {
        // Shift+Drag on text-bearing Shape = Geometry-only custom resize (keep font size fixed, reflow only)
        if (shiftHeld) {
          if (mode.startEffFontSize !== undefined) {
            nextData.font_size = mode.startEffFontSize;
          }
          nextData.text_ref_w = Math.round(newW * 10) / 10;
          nextData.text_ref_h = Math.round(newH * 10) / 10;
        } else {
          if (orig.data.font_size !== undefined) nextData.font_size = orig.data.font_size;
          else delete nextData.font_size;
          if (orig.data.text_ref_w !== undefined) nextData.text_ref_w = orig.data.text_ref_w;
          else delete nextData.text_ref_w;
          if (orig.data.text_ref_h !== undefined) nextData.text_ref_h = orig.data.text_ref_h;
          else delete nextData.text_ref_h;
        }
      }

      const nextItems = curDoc.items.map((it) =>
        it.id === orig.id
          ? {
              ...it,
              x: Math.round(newX * 10) / 10,
              y: Math.round(newY * 10) / 10,
              width: Math.round(newW * 10) / 10,
              height: Math.round(newH * 10) / 10,
              data: nextData,
              updated_at: utcNowIso(),
            }
          : it,
      );
      onLiveDocChange({ ...curDoc, items: updateAttachedConnectors(nextItems, new Set([orig.id])) });
      return;
    }

    if (mode.type === 'stroke') {
      const curDoc = docRef.current;
      const nextItems = curDoc.items.map((it) => {
        if (it.id !== mode.itemId) return it;
        const pts = [...((it.data.points as StrokePoint[]) ?? [])];
        const rx = worldPt.x - it.x;
        const ry = worldPt.y - it.y;
        const prev = pts[pts.length - 1];
        if (!prev || Math.hypot(rx - prev[0], ry - prev[1]) >= 1.5 / Math.max(0.5, curVp.zoom)) {
          pts.push([rx, ry, Number((e.pressure || 0.5).toFixed(3))]);
        }
        return { ...it, data: { ...it.data, points: pts } };
      });
      onLiveDocChange({ ...curDoc, items: nextItems });
      return;
    }

    if (mode.type === 'erase') {
      const r = 16 / Math.max(0.35, curVp.zoom);
      setEraserCursor({ worldPt, radius: r });
      eraseAt(worldPt, r);
      return;
    }

    if (mode.type === 'create') {
      const curDoc = docRef.current;
      let snapOverlay: {
        start: Point;
        end: Point;
        startPort?: CardinalPort;
        endPort?: CardinalPort;
        snappedTarget?: Point;
      } | null = null;

      const nextItems = curDoc.items.map((it) => {
        if (it.id !== mode.itemId) return it;
        if (it.kind === 'connector') {
          const exclude = new Set<string>([it.id]);
          const sid = String(it.data.start_item_id ?? '');
          if (sid) exclude.add(sid);
          const snapEnd = findNearestConnectPort(curDoc, worldPt, curVp.zoom, exclude);
          const ep = snapEnd ? snapEnd.pt : worldPt;
          const sp = (it.data.start_pt as [number, number] | undefined) ?? [it.x, it.y];
          if (snapEnd) {
            snapOverlay = {
              start: { x: sp[0], y: sp[1] },
              end: ep,
              startPort: (it.data.start_port as CardinalPort) || undefined,
              endPort: snapEnd.port,
              snappedTarget: snapEnd.pt,
            };
          }
          return {
            ...it,
            data: {
              ...it.data,
              end_item_id: snapEnd ? snapEnd.item.id : '',
              end_port: snapEnd ? snapEnd.port : '',
              end_pt: [ep.x, ep.y],
            },
          };
        }
        if (it.kind === 'callout') {
          const bw = Number(it.data.box_w ?? 190);
          const bh = Number(it.data.box_h ?? 64);
          return {
            ...it,
            data: {
              ...it.data,
              box_pt: [worldPt.x - bw * 0.5, worldPt.y - bh * 0.5],
            },
          };
        }
        if (it.kind === 'shape' && ['line', 'arrow'].includes(String(it.data.shape_type))) {
          return { ...it, width: worldPt.x - mode.startWorld.x, height: worldPt.y - mode.startWorld.y };
        }
        const x = Math.min(mode.startWorld.x, worldPt.x);
        const y = Math.min(mode.startWorld.y, worldPt.y);
        const w = Math.max(12, Math.abs(worldPt.x - mode.startWorld.x));
        const h = Math.max(12, Math.abs(worldPt.y - mode.startWorld.y));
        return { ...it, x, y, width: w, height: h };
      });
      setDraftConnector(snapOverlay);
      const nextDoc: BoardDocument = { ...curDoc, items: nextItems };
      docRef.current = nextDoc;
      onLiveDocChange(nextDoc);
      return;
    }

    if (mode.type === 'quick_connect') {
      mode.curWorld = worldPt;
      const snap = findNearestConnectPort(docRef.current, worldPt, curVp.zoom, new Set([mode.sourceItemId]));
      if (snap) {
        mode.targetItemId = snap.item.id;
        mode.targetPort = snap.port;
        setDraftConnector({
          start: mode.startWorld,
          end: snap.pt,
          startPort: mode.startPort,
          endPort: snap.port,
          snappedTarget: snap.pt,
        });
      } else {
        mode.targetItemId = undefined;
        mode.targetPort = undefined;
        setDraftConnector({
          start: mode.startWorld,
          end: worldPt,
          startPort: mode.startPort,
        });
      }
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { screenPt } = getPointerCoords(e);
    const mode = interactionRef.current;
    interactionRef.current = { type: 'idle' };
    setAlignGuides([]);
    setDraftConnector(null);
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore
    }

    const curDoc = docRef.current;

    if (mode.type === 'marquee') {
      const m = {
        x: Math.min(mode.startWorld.x, mode.curWorld.x),
        y: Math.min(mode.startWorld.y, mode.curWorld.y),
        w: Math.abs(mode.curWorld.x - mode.startWorld.x),
        h: Math.abs(mode.curWorld.y - mode.startWorld.y),
      };
      setMarqueeRect(null);
      if (m.w > 4 || m.h > 4) {
        const hitIds = new Set<string>();
        for (const it of curDoc.items) {
          if (!it.deleted && rectsIntersect(m, itemBoundingRect(it))) hitIds.add(it.id);
        }
        onSelectionChange(hitIds);
      }
      return;
    }

    if (mode.type === 'link_click') {
      const dist = Math.hypot(screenPt.x - mode.pressScreen.x, screenPt.y - mode.pressScreen.y);
      if (dist < 5 && e.button === 0) {
        window.open(normalizeUrl(mode.url), '_blank', 'noopener,noreferrer');
        onStatusToast?.('Opened link in browser');
      }
      return;
    }

    if (mode.type === 'move') {
      if (mode.moved) {
        onCommitDoc({ ...curDoc, updated_at: utcNowIso() }, mode.ctrlDuplicated ? 'Duplicate Items' : 'Move Items');
      } else if (mode.pressedUrl && mode.pressScreen && e.button === 0) {
        const dist = Math.hypot(screenPt.x - mode.pressScreen.x, screenPt.y - mode.pressScreen.y);
        if (dist < 5) {
          window.open(normalizeUrl(mode.pressedUrl), '_blank', 'noopener,noreferrer');
          onStatusToast?.('Opened link in browser');
        }
      }
      return;
    }

    if (mode.type === 'resize') {
      // Final fit-to-text on resize release (unless Shift held -> geometry-only custom frame!)
      let finalDoc = curDoc;
      const orig = mode.originItem;
      const geomOnly = mode.shiftGeometryOnly || e.shiftKey;

      if (orig.kind === 'text' && mode.handle !== 'rot' && !geomOnly) {
        const nextItems = curDoc.items.map((it) => {
          if (it.id !== orig.id) return it;
          const txt = String(it.data.text ?? '');
          const fs = Number(it.data.font_size ?? 18);
          const { w, h } = computeTextboxWrappedSize(
            txt,
            fs,
            it.width,
            Boolean(it.data.bold),
            Boolean(it.data.italic),
            48,
            34,
            Boolean(it.data.typewriter),
          );
          const newY = mode.handle.includes('t') && !mode.handle.includes('b') ? it.y + it.height - h : it.y;
          return { ...it, y: Math.round(newY * 10) / 10, width: w, height: h, data: { ...it.data, fixed_width: true } };
        });
        finalDoc = { ...curDoc, items: updateAttachedConnectors(nextItems, new Set([orig.id])) };
      } else if (
        orig.kind === 'shape' &&
        ['rect', 'ellipse'].includes(String(orig.data.shape_type ?? 'rect')) &&
        mode.handle !== 'rot' &&
        !geomOnly &&
        Boolean(orig.data.font_size_manual)
      ) {
        // Manual font size set on Shape -> refit bounding box snugly to wrapped text (exact Desktop parity!)
        const nextItems = curDoc.items.map((it) => {
          if (it.id !== orig.id) return it;
          const txt = String(it.data.text ?? '');
          if (!txt.trim()) return it;
          const stype = String(it.data.shape_type ?? 'rect');
          const fs = Number(it.data.font_size ?? 14);
          const { w: fitW, h: fitH } = computeShapeFitToTextAtWidth(
            txt,
            fs,
            it.width,
            stype,
            72,
            40,
            Boolean(it.data.bold),
            Boolean(it.data.typewriter),
          );
          const newX = mode.handle.includes('l')
            ? it.x + it.width - fitW
            : mode.handle.includes('r')
              ? it.x
              : it.x + (it.width - fitW) * 0.5;
          const newY = mode.handle.includes('t')
            ? it.y + it.height - fitH
            : mode.handle.includes('b')
              ? it.y
              : it.y + (it.height - fitH) * 0.5;
          return {
            ...it,
            x: Math.round(newX * 10) / 10,
            y: Math.round(newY * 10) / 10,
            width: fitW,
            height: fitH,
            data: { ...it.data, text_ref_w: fitW, text_ref_h: fitH },
          };
        });
        finalDoc = { ...curDoc, items: updateAttachedConnectors(nextItems, new Set([orig.id])) };
      }

      onCommitDoc({ ...finalDoc, updated_at: utcNowIso() }, 'Transform Item');
      return;
    }

    if (mode.type === 'stroke') {
      const nextItems = curDoc.items.map((it) => {
        if (it.id !== mode.itemId) return it;
        const pts = (it.data.points as StrokePoint[]) ?? [];
        const simplified = simplifyPoints(pts, 0.75);
        return { ...it, data: { ...it.data, points: simplified }, updated_at: utcNowIso() };
      });
      onCommitDoc({ ...curDoc, updated_at: utcNowIso(), items: nextItems }, 'Draw Stroke');
      return;
    }

    if (mode.type === 'erase') {
      if (mode.changed) {
        onCommitDoc({ ...curDoc, updated_at: utcNowIso() }, 'Erase Stroke');
      }
      return;
    }

    if (mode.type === 'create') {
      const created = curDoc.items.find((i) => i.id === mode.itemId);
      if (!created) return;
      // Give default comfortable size if user just clicked without dragging
      let adjusted = created;
      if (
        (created.kind === 'shape' || created.kind === 'revcloud' || created.kind === 'frame') &&
        Math.hypot(created.width, created.height) < 20
      ) {
        const defW = created.kind === 'frame' ? 640 : 180;
        const defH = created.kind === 'frame' ? 420 : 110;
        adjusted = { ...created, width: defW, height: defH };
      }
      const nextDoc: BoardDocument = {
        ...curDoc,
        updated_at: utcNowIso(),
        items: curDoc.items.map((i) => (i.id === created.id ? adjusted : i)),
      };
      docRef.current = nextDoc;
      onCommitDoc(nextDoc, `Add ${created.kind}`);
      onSelectionChange(new Set([created.id]));
      onToolChange('select');
      if (created.kind === 'callout') {
        startInlineEdit(adjusted, false, curDoc);
      }
      return;
    }

    if (mode.type === 'quick_connect') {
      const src = curDoc.items.find((i) => i.id === mode.sourceItemId);
      if (!src) return;
      const dist = Math.hypot(mode.curWorld.x - mode.startWorld.x, mode.curWorld.y - mode.startWorld.y);
      if (dist < 14) return;

      const beforeDoc = structuredClone(curDoc);
      const now = utcNowIso();
      const oppositePort: Record<CardinalPort, CardinalPort> = {
        top: 'bottom',
        bottom: 'top',
        left: 'right',
        right: 'left',
      };

      if (mode.targetItemId && mode.targetPort) {
        const dst = curDoc.items.find((i) => i.id === mode.targetItemId);
        if (!dst) return;
        const ep = cardinalPortPoint(dst, mode.targetPort);
        const conn: BoardItem = {
          id: newId(),
          kind: 'connector',
          x: mode.startWorld.x,
          y: mode.startWorld.y,
          width: 10,
          height: 10,
          rotation: 0,
          z_index: connectorZIndex(curDoc),
          opacity: 1,
          locked: false,
          data: {
            start_item_id: src.id,
            start_port: mode.startPort,
            end_item_id: dst.id,
            end_port: mode.targetPort,
            start_pt: [mode.startWorld.x, mode.startWorld.y],
            end_pt: [ep.x, ep.y],
            stroke_color: '#2563EB',
            stroke_width: 2.5,
            arrow_end: true,
            curved: true,
          },
          created_at: now,
          updated_at: now,
          deleted: false,
        };
        const nextDoc: BoardDocument = { ...curDoc, updated_at: now, items: [...curDoc.items, conn] };
        docRef.current = nextDoc;
        onCommitDoc(nextDoc, 'Mindmap Connect');
        onSelectionChange(new Set([conn.id]));
      } else {
        // Dropped on empty canvas -> auto-spawn a connected sibling Mindmap node + start inline editing!
        const preset = CANVAS_BACKGROUNDS[curDoc.background] ?? CANVAS_BACKGROUNDS.dot_grid;
        const nodeW = Math.max(150, Math.min(260, src.kind === 'shape' ? src.width : 190));
        const nodeH = Math.max(58, Math.min(110, src.kind === 'shape' ? src.height : 72));
        const endPort = oppositePort[mode.startPort];
        let nx = mode.curWorld.x - nodeW * 0.5;
        let ny = mode.curWorld.y - nodeH * 0.5;
        if (endPort === 'left') nx = mode.curWorld.x;
        else if (endPort === 'right') nx = mode.curWorld.x - nodeW;
        else if (endPort === 'top') ny = mode.curWorld.y;
        else if (endPort === 'bottom') ny = mode.curWorld.y - nodeH;

        const childNode: BoardItem = {
          id: newId(),
          kind: 'shape',
          x: Math.round(nx),
          y: Math.round(ny),
          width: Math.round(nodeW),
          height: Math.round(nodeH),
          rotation: 0,
          z_index: nextZIndex(curDoc),
          opacity: 1,
          locked: false,
          data: {
            shape_type: src.kind === 'shape' ? String(src.data.shape_type ?? 'rect') : 'rect',
            stroke_color: src.kind === 'shape' ? String(src.data.stroke_color ?? '#1A73E8') : '#1A73E8',
            fill_color: src.kind === 'shape' ? String(src.data.fill_color ?? (preset.isDark ? '#2F3645' : '#FFFFFF')) : preset.isDark ? '#2F3645' : '#FFFFFF',
            ...(src.data.text_color ? { text_color: String(src.data.text_color) } : {}),
            stroke_width: 2.2,
            text: '',
            font_size: Number(src.data.font_size ?? 14),
            text_align: 'center',
          },
          created_at: now,
          updated_at: now,
          deleted: false,
        };
        const ep = cardinalPortPoint(childNode, endPort);
        const conn: BoardItem = {
          id: newId(),
          kind: 'connector',
          x: mode.startWorld.x,
          y: mode.startWorld.y,
          width: 10,
          height: 10,
          rotation: 0,
          z_index: connectorZIndex(curDoc),
          opacity: 1,
          locked: false,
          data: {
            start_item_id: src.id,
            start_port: mode.startPort,
            end_item_id: childNode.id,
            end_port: endPort,
            start_pt: [mode.startWorld.x, mode.startWorld.y],
            end_pt: [ep.x, ep.y],
            stroke_color: '#2563EB',
            stroke_width: 2.5,
            arrow_end: true,
            curved: true,
          },
          created_at: now,
          updated_at: now,
          deleted: false,
        };
        const nextDoc: BoardDocument = {
          ...curDoc,
          updated_at: now,
          items: [...curDoc.items, conn, childNode],
        };
        docRef.current = nextDoc;
        onCommitDoc(nextDoc, 'Add Mindmap Branch');
        onSelectionChange(new Set([childNode.id]));
        startInlineEdit(childNode, false, beforeDoc);
      }
    }
  };

  const handleDoubleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const screenPt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    const curVp: RenderViewport = { ...vpRef.current, width: sizeRef.current.width, height: sizeRef.current.height };
    const worldPt = screenToWorld(screenPt, curVp);
    const hit = findTopItemAt(worldPt);
    if (hit) {
      startInlineEdit(hit, false);
    }
  };

  // Drag & Drop image files onto canvas
  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (!isDragOver) setIsDragOver(true);
  };
  const handleDragLeave = () => setIsDragOver(false);
  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    if (!e.dataTransfer.files?.length) return;
    const rect = containerRef.current?.getBoundingClientRect();
    const screenPt = rect
      ? { x: e.clientX - rect.left, y: e.clientY - rect.top }
      : { x: sizeRef.current.width * 0.5, y: sizeRef.current.height * 0.5 };
    const curVp: RenderViewport = { ...vpRef.current, width: sizeRef.current.width, height: sizeRef.current.height };
    const worldPt = screenToWorld(screenPt, curVp);
    void insertImageFiles(e.dataTransfer.files, worldPt);
  };

  // Compute inline textarea screen box
  const inlineOverlayStyle = (() => {
    if (!inlineEdit) return null;
    const item = doc.items.find((i) => i.id === inlineEdit.itemId);
    if (!item) return null;
    const curVp: RenderViewport = { ...vp, width: size.width, height: size.height };
    let localRect: Rect;
    let fontSize = 16;
    let color = '#0F172A';
    const bold = Boolean(item.data.bold);
    const italic = Boolean(item.data.italic);
    const underline = Boolean(item.data.underline);
    const typewriter = Boolean(item.data.typewriter);
    let weight: number | undefined;
    const preset = CANVAS_BACKGROUNDS[doc.background] ?? CANVAS_BACKGROUNDS.dot_grid;

    if (item.kind === 'text') {
      localRect = { x: item.x + 6, y: item.y + 4, w: Math.max(40, item.width - 12), h: Math.max(24, item.height - 8) };
      fontSize = Number(item.data.font_size ?? 18);
      color = String(item.data.color ?? (preset.isDark ? '#F1F5F9' : '#0F172A'));
    } else if (item.kind === 'sticky') {
      localRect = { x: item.x + 14, y: item.y + 18, w: Math.max(40, item.width - 28), h: Math.max(30, item.height - 30) };
      fontSize = Number(item.data.font_size ?? 14);
      color = String(item.data.text_color ?? '#1E293B');
    } else if (item.kind === 'callout') {
      const bp = (item.data.box_pt as [number, number] | undefined) ?? [item.x + 120, item.y - 60];
      const bw = Number(item.data.box_w ?? 190);
      const bh = Number(item.data.box_h ?? 64);
      localRect = { x: bp[0] + 10, y: bp[1] + 6, w: Math.max(40, bw - 20), h: Math.max(24, bh - 12) };
      fontSize = Number(item.data.font_size ?? 12);
      color = String(item.data.text_color ?? '#0F172A');
      weight = 500;
    } else {
      localRect = { x: item.x + 14, y: item.y + 10, w: Math.max(40, item.width - 28), h: Math.max(24, item.height - 20) };
      fontSize = resolveShapeFontSize(item);
      const fcol = String(item.data.fill_color ?? 'transparent');
      const isDarkBg = fcol && fcol !== 'transparent' ? parseInt(fcol.slice(1, 3), 16) < 120 : preset.isDark;
      color = String(item.data.text_color ?? (isDarkBg ? '#F8FAFC' : '#0F172A'));
      weight = 500;
    }

    const tl = worldToScreen({ x: localRect.x, y: localRect.y }, curVp);
    const br = worldToScreen({ x: localRect.x + localRect.w, y: localRect.y + localRect.h }, curVp);
    const worldFontPx = Math.round(fontSize * 1.25);
    const exactScreenFontPx = Math.max(4, worldFontPx * vp.zoom);
    const exactLineHeightPx = exactScreenFontPx * 1.35;
    const fontFamily = typewriter
      ? TYPEWRITER_FONT_FAMILY
      : '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif';
    const fontWeight = bold ? 700 : (weight ?? 400);
    const fontStyle = italic ? 'italic' : 'normal';
    const fixedWrap = item.kind !== 'text' || Boolean(item.data.fixed_width);

    return {
      left: tl.x,
      top: tl.y,
      width: Math.max(24, br.x - tl.x + (fixedWrap ? 1 : 20)),
      height: Math.max(18, br.y - tl.y + 8),
      font: `${fontStyle} ${fontWeight} ${exactScreenFontPx}px ${fontFamily}`,
      fontSize: `${exactScreenFontPx}px`,
      lineHeight: `${exactLineHeightPx}px`,
      textDecoration: underline ? 'underline' : 'none',
      color,
      textAlign: resolveTextAlign(item),
      whiteSpace: (fixedWrap ? 'pre-wrap' : 'pre') as 'pre-wrap' | 'pre',
    };
  })();

  const cursorClass =
    spacePressed || tool === 'pan'
      ? 'cursor-grab'
      : tool === 'pen' || tool === 'highlighter' || tool === 'rect' || tool === 'ellipse' || tool === 'line' || tool === 'arrow' || tool === 'connector' || tool === 'revcloud' || tool === 'callout' || tool === 'frame'
        ? 'cursor-crosshair'
        : tool === 'text'
          ? 'cursor-text'
          : tool === 'eraser'
            ? 'cursor-none'
            : hoverConnectDot
              ? 'cursor-crosshair'
              : hoverLink
                ? 'cursor-pointer'
                : 'cursor-default';

  return (
    <div
      ref={containerRef}
      className={`canvas-stage ${isDragOver ? 'drag-over' : ''}`}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <canvas
        ref={canvasRef}
        className={`board-canvas ${cursorClass}`}
        style={{ width: size.width, height: size.height }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={() => setHoverLink(null)}
        onDoubleClick={handleDoubleClick}
        onContextMenu={(e) => e.preventDefault()}
      />

      {hoverLink && !inlineEdit && (
        <div
          className="link-hover-pill"
          style={{
            left: Math.min(Math.max(12, hoverLink.screenX + 12), Math.max(12, size.width - 280)),
            top: Math.min(Math.max(12, hoverLink.screenY + 18), Math.max(12, size.height - 44)),
          }}
        >
          <span className="link-hover-url">{hoverLink.url}</span>
          <span className="link-hover-hint">↗ Click to open</span>
        </div>
      )}

      {inlineEdit && inlineOverlayStyle && (
        <div
          key={`${inlineEdit.itemId}-${inlineEdit.sessionId}`}
          ref={inlineEditorRef}
          className="inline-canvas-editor"
          contentEditable
          suppressContentEditableWarning
          role="textbox"
          aria-multiline="true"
          onInput={() => handleInlineDomSync()}
          onCompositionEnd={() => handleInlineDomSync()}
          onKeyUp={() => syncInlineStyleButtons()}
          onMouseUp={() => syncInlineStyleButtons()}
          onPaste={(e) => {
            // Paste clean plain text without external HTML font/color soup
            e.preventDefault();
            const plain = e.clipboardData.getData('text/plain');
            if (!plain) return;
            const sel = window.getSelection();
            if (sel && sel.rangeCount > 0) {
              const range = sel.getRangeAt(0);
              range.deleteContents();
              const tn = document.createTextNode(plain);
              range.insertNode(tn);
              range.setStartAfter(tn);
              range.collapse(true);
              sel.removeAllRanges();
              sel.addRange(range);
            }
            handleInlineDomSync();
          }}
          onBlur={() => commitInlineEdit(false)}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
              e.preventDefault();
              applyInlineTextStyle('bold');
              return;
            }
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'u') {
              e.preventDefault();
              applyInlineTextStyle('underline');
              return;
            }
            if (e.key === 'Escape') {
              e.preventDefault();
              commitInlineEdit(false);
            } else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
              e.preventDefault();
              commitInlineEdit(false);
            }
          }}
          style={{
            left: inlineOverlayStyle.left,
            top: inlineOverlayStyle.top,
            width: inlineOverlayStyle.width,
            height: inlineOverlayStyle.height,
            font: inlineOverlayStyle.font,
            fontSize: inlineOverlayStyle.fontSize,
            lineHeight: inlineOverlayStyle.lineHeight,
            textDecoration: inlineOverlayStyle.textDecoration,
            color: inlineOverlayStyle.color,
            textAlign: inlineOverlayStyle.textAlign,
            whiteSpace: inlineOverlayStyle.whiteSpace,
          }}
          spellCheck={false}
        />
      )}

      {isDragOver && (
        <div className="drop-overlay">
          <div className="drop-overlay-card">Drop images or screenshots anywhere on the board</div>
        </div>
      )}
    </div>
  );
});
