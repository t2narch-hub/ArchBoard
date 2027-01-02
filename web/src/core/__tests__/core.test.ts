import { describe, expect, it } from 'vitest';
import {
  BoardDocument,
  BoardItem,
  createEmptyDocument,
  normalizeDocument,
  referencedAssetHashes,
} from '../../types/board';
import { threeWayMerge } from '../merge';
import {
  arrangeMindmapLayout,
  computeResizeSnap,
  computeShapeFitToTextAtWidth,
  computeTextboxWrappedSize,
  extractUrls,
  findMatchesInDocument,
  findNearestConnectPort,
  hitTestHyperlink,
  resolveConnectorEndpoints,
  resolveShapeFontSize,
  selectionHasMindmapConnections,
  simplifyPoints,
  splitLineIntoLinkSegments,
  splitStrokeByEraser,
  wrapTextLines,
} from '../geometry';
import { updateAttachedConnectors } from '../../canvas/renderer';

function makeItem(overrides: Partial<BoardItem> & { id: string }): BoardItem {
  return {
    kind: 'shape',
    x: 0,
    y: 0,
    width: 180,
    height: 80,
    rotation: 0,
    z_index: 1,
    opacity: 1,
    locked: false,
    data: { shape_type: 'rect', text: 'Node' },
    created_at: '2026-12-27T00:00:00.000Z',
    updated_at: '2026-12-27T00:00:00.000Z',
    deleted: false,
    ...overrides,
  };
}

describe('ArchBoard Web 3-way merge (Desktop compatibility)', () => {
  it('merges disjoint Web and Desktop additions and preserves Desktop pdf_page items untouched', () => {
    const base: BoardDocument = {
      ...createEmptyDocument('Project Board'),
      board_id: 'b1',
      items: [
        makeItem({
          id: 'pdf1',
          kind: 'pdf_page',
          x: 0,
          y: 0,
          width: 800,
          height: 600,
          data: { asset_hash: 'deadbeef', filename: 'Plan_L1.pdf', page_index: 0, page_count: 3 },
        }),
      ],
    };

    const webLocal: BoardDocument = {
      ...structuredClone(base),
      items: [
        ...structuredClone(base.items),
        makeItem({
          id: 'web_img',
          kind: 'image',
          data: { asset_hash: 'aaa111', filename: 'screenshot.png', crop: [0, 0, 1, 1] },
        }),
      ],
    };

    const desktopRemote: BoardDocument = {
      ...structuredClone(base),
      items: [
        ...structuredClone(base.items),
        makeItem({
          id: 'desk_note',
          kind: 'sticky',
          data: { text: 'Added on Windows Desktop', bg_color: '#FEF08A' },
        }),
      ],
    };

    const res = threeWayMerge(base, webLocal, desktopRemote);
    const ids = new Set(res.mergedDoc.items.map((i) => i.id));
    expect(ids.has('pdf1')).toBe(true);
    expect(ids.has('web_img')).toBe(true);
    expect(ids.has('desk_note')).toBe(true);
    expect(res.addedFromLocal).toBe(1);
    expect(res.addedFromRemote).toBe(1);
    expect(res.conflictingIds).toEqual([]);

    // Image-only asset query skips pdf_page binary while keeping full asset hash reference
    expect(Array.from(referencedAssetHashes(res.mergedDoc, ['image']))).toEqual(['aaa111']);
    expect(referencedAssetHashes(res.mergedDoc).has('deadbeef')).toBe(true);
  });

  it('resolves same-item conflicts deterministically by latest updated_at', () => {
    const base = createEmptyDocument('Conflict');
    base.items = [makeItem({ id: 'n1', data: { text: 'Base' } })];

    const local = structuredClone(base);
    local.items[0].data = { text: 'Web Edit' };
    local.items[0].updated_at = '2026-12-27T10:00:05.000Z';

    const remote = structuredClone(base);
    remote.items[0].data = { text: 'Desktop Edit' };
    remote.items[0].updated_at = '2026-12-27T10:00:10.000Z';

    const res = threeWayMerge(base, local, remote);
    expect(res.mergedDoc.items[0].data.text).toBe('Desktop Edit');
    expect(res.conflictingIds).toEqual(['n1']);
  });
});

describe('ArchBoard Web geometry, TextBox wrap & search', () => {
  it('wraps Vietnamese text onto multiple lines and increases height when narrowed', () => {
    const sample = '- Ứng dụng cập nhật tự động thông qua lệnh push từ server, không cần phải tải lại';
    const wide = computeTextboxWrappedSize(sample, 18, 950);
    const narrow = computeTextboxWrappedSize(sample, 18, 240);
    expect(narrow.w).toBe(240);
    expect(narrow.h).toBeGreaterThan(wide.h * 2);

    const lines = wrapTextLines('SuperLongUnbrokenTokenWithoutSpaces1234567890', 100, '18px sans-serif', 18);
    expect(lines.length).toBeGreaterThan(2);
  });

  it('finds case-insensitive matches across text, sticky, shape, and frames', () => {
    const doc = normalizeDocument({
      name: 'Search Test',
      items: [
        makeItem({ id: 't1', kind: 'text', y: 100, data: { text: 'Living Room Concept' } }),
        makeItem({ id: 's1', kind: 'sticky', y: 20, data: { text: 'Check LIVING room lighting' } }),
        makeItem({ id: 'f1', kind: 'frame', y: 300, data: { title: 'Kitchen Frame' } }),
      ],
    });
    const hits = findMatchesInDocument(doc, 'living');
    expect(hits.map((h) => h.itemId)).toEqual(['s1', 't1']);
  });

  it('simplifies strokes and splits strokes cleanly with eraser', () => {
    const line: [number, number, number][] = [
      [0, 0, 0.5],
      [25, 0, 0.5],
      [50, 0, 0.5],
      [75, 0, 0.5],
      [100, 0, 0.5],
      [125, 0, 0.5],
    ];
    expect(simplifyPoints(line, 0.8).length).toBe(2);
    const split = splitStrokeByEraser(line, 50, 0, 12);
    expect(split).not.toBeNull();
    expect(split!.length).toBe(2);
  });

  it('snaps resized outer edges against neighbor outer edges and center lines', () => {
    const doc = normalizeDocument({
      name: 'Resize Snap',
      items: [
        makeItem({ id: 'ref', x: 100, y: 100, width: 200, height: 100 }), // left=100, cx=200, right=300; top=100, cy=150, bottom=200
        makeItem({ id: 'drag', x: 100, y: 240, width: 196, height: 80 }),
      ],
    });

    // Right edge at 296 is within 8px of neighbor right edge (300)
    const snapEdge = computeResizeSnap(doc, 'drag', { x: 100, y: 240, w: 196, h: 80 }, new Set(['r']), 8);
    expect(snapEdge.dx).toBe(4);
    expect(snapEdge.guides).toHaveLength(1);
    expect(snapEdge.guides[0].orient).toBe('v');
    expect(snapEdge.guides[0].coord).toBe(300);
    expect(snapEdge.guides[0].kind).toBe('edge');

    // Right edge at 197 is within 8px of neighbor horizontal center (200)
    const snapCenter = computeResizeSnap(doc, 'drag', { x: 100, y: 240, w: 97, h: 80 }, new Set(['r']), 8);
    expect(snapCenter.dx).toBe(3);
    expect(snapCenter.guides[0].coord).toBe(200);
    expect(snapCenter.guides[0].kind).toBe('center');

    // Bottom edge at 197 snaps to neighbor bottom edge (200)
    const snapBottom = computeResizeSnap(doc, 'drag', { x: 350, y: 100, w: 120, h: 97 }, new Set(['b']), 8);
    expect(snapBottom.dy).toBe(3);
    expect(snapBottom.guides[0].orient).toBe('h');
    expect(snapBottom.guides[0].coord).toBe(200);
  });

  it('fits shape bounding box snugly to wrapped text and respects manual vs adaptive font scaling', () => {
    const snug = computeShapeFitToTextAtWidth('Short Label', 14, 420, 'rect');
    expect(snug.w).toBeLessThan(260);
    expect(snug.h).toBeLessThan(80);

    const wrapped = computeShapeFitToTextAtWidth(
      'ArchBoard architectural diagram node with longer wrapped content',
      16,
      190,
      'rect',
    );
    expect(wrapped.w).toBeLessThanOrEqual(200);
    expect(wrapped.h).toBeGreaterThan(snug.h * 2);

    const autoShape = makeItem({
      id: 's_auto',
      kind: 'shape',
      width: 360,
      height: 160,
      data: { shape_type: 'rect', text: 'Node', font_size: 14, text_ref_w: 180, text_ref_h: 80 },
    });
    expect(resolveShapeFontSize(autoShape)).toBeGreaterThan(14);

    const manualShape = makeItem({
      id: 's_manual',
      kind: 'shape',
      width: 360,
      height: 160,
      data: {
        shape_type: 'rect',
        text: 'Node',
        font_size: 18,
        font_size_manual: true,
        text_ref_w: 180,
        text_ref_h: 80,
      },
    });
    expect(resolveShapeFontSize(manualShape)).toBe(18);
  });

  it('detects hyperlinks accurately and hit-tests only the URL span inside text items', () => {
    const sample = 'Spec: https://github.com/t2narch-hub/ArchBoard, docs at www.google.com and arch.io/plan (not Plan_L1.pdf).';
    expect(extractUrls(sample)).toEqual([
      'https://github.com/t2narch-hub/ArchBoard',
      'https://www.google.com',
      'https://arch.io/plan',
    ]);

    const segs = splitLineIntoLinkSegments('Visit https://example.com now');
    expect(segs).toEqual([
      { text: 'Visit ', url: null },
      { text: 'https://example.com', url: 'https://example.com' },
      { text: ' now', url: null },
    ]);

    const tb = makeItem({
      id: 'link_tb',
      kind: 'text',
      x: 100,
      y: 100,
      width: 420,
      height: 44,
      data: { text: 'Docs: https://example.com', font_size: 18 },
    });
    // Clicking over "Docs:" prefix -> null
    expect(hitTestHyperlink(tb, { x: 112, y: 116 })).toBeNull();
    // Clicking over "https://example.com" -> returns normalized URL
    const hit = hitTestHyperlink(tb, { x: 220, y: 116 });
    expect(hit?.url).toBe('https://example.com');
  });

  it('magnetically snaps connectors to box cardinal ports and keeps arrows pinned when boxes move', () => {
    const boxA = makeItem({ id: 'a', x: 100, y: 100, width: 200, height: 80 }); // right port = (300, 140)
    const boxB = makeItem({ id: 'b', x: 450, y: 100, width: 200, height: 80 }); // left port = (450, 140)
    const frameBg = makeItem({ id: 'f', kind: 'frame', x: 0, y: 0, width: 900, height: 500, z_index: -10 });
    const conn = makeItem({
      id: 'c1',
      kind: 'connector',
      x: 300,
      y: 140,
      width: 10,
      height: 10,
      data: {
        start_item_id: 'a',
        start_port: 'right',
        end_item_id: 'b',
        end_port: 'left',
        start_pt: [300, 140],
        end_pt: [450, 140],
        curved: true,
      },
    });
    const doc = normalizeDocument({ name: 'Mindmap', items: [frameBg, boxA, boxB, conn] });

    // 20px outside boxB's left port snaps magnetically to boxB:left (ignoring background frame)
    const snap = findNearestConnectPort(doc, { x: 430, y: 145 }, 1.0, new Set(['a']));
    expect(snap?.item.id).toBe('b');
    expect(snap?.port).toBe('left');
    expect(snap?.pt).toEqual({ x: 450, y: 140 });

    // Move boxB by (+80, +60) -> connector end_pt follows strictly to (530, 200)
    const movedItems = doc.items.map((it) => (it.id === 'b' ? { ...it, x: it.x + 80, y: it.y + 60 } : it));
    const synced = updateAttachedConnectors(movedItems, new Set(['b']));
    const syncedConn = synced.find((i) => i.id === 'c1')!;
    expect(syncedConn.data.start_pt).toEqual([300, 140]);
    expect(syncedConn.data.end_pt).toEqual([530, 200]);

    // Live endpoint resolution stays glued even if stale start_pt/end_pt exist
    const staleConn = { ...syncedConn, data: { ...syncedConn.data, start_pt: [0, 0], end_pt: [0, 0] } };
    const resolved = resolveConnectorEndpoints(staleConn, new Map(synced.map((i) => [i.id, i])));
    expect(resolved.startAnchored).toBe(true);
    expect(resolved.endAnchored).toBe(true);
    expect(resolved.p1).toEqual({ x: 300, y: 140 });
    expect(resolved.p2).toEqual({ x: 530, y: 200 });
  });

  it('quick-arranges a messy mindmap hierarchy cleanly in both Left->Right and Top->Bottom layouts', () => {
    const root = makeItem({ id: 'root', x: 100, y: 100, width: 180, height: 80 });
    const c1 = makeItem({ id: 'c1', x: 520, y: 40, width: 160, height: 60 });
    const c2 = makeItem({ id: 'c2', x: 310, y: 340, width: 200, height: 100 });
    const e1 = makeItem({
      id: 'e1',
      kind: 'connector',
      data: {
        start_item_id: 'root',
        start_port: 'right',
        end_item_id: 'c1',
        end_port: 'left',
        start_pt: [280, 140],
        end_pt: [520, 70],
        curved: false,
      },
    });
    const e2 = makeItem({
      id: 'e2',
      kind: 'connector',
      data: {
        start_item_id: 'root',
        start_port: 'bottom',
        end_item_id: 'c2',
        end_port: 'top',
        start_pt: [190, 180],
        end_pt: [410, 340],
        curved: false,
      },
    });
    const doc = normalizeDocument({ name: 'Mindmap Arrange', items: [root, c1, c2, e1, e2] });

    // Selecting all 3 nodes OR even just a single connector enables Quick Arrange Mindmap
    expect(selectionHasMindmapConnections(doc, new Set(['root', 'c1', 'c2']))).toBe(true);
    expect(selectionHasMindmapConnections(doc, new Set(['e1']))).toBe(true);
    expect(selectionHasMindmapConnections(doc, new Set(['root']))).toBe(false);

    // Horizontal (Left -> Right)
    const lr = arrangeMindmapLayout(doc, new Set(['root', 'c1', 'c2', 'e1', 'e2']), 'lr');
    expect(lr.changed).toBe(true);
    const byIdLR = new Map(lr.items.map((i) => [i.id, i]));
    const rLR = byIdLR.get('root')!;
    const c1LR = byIdLR.get('c1')!;
    const c2LR = byIdLR.get('c2')!;
    const e1LR = byIdLR.get('e1')!;
    const e2LR = byIdLR.get('e2')!;

    // Children left-aligned in column 1 to the right of root
    expect(c1LR.x).toBe(c2LR.x);
    expect(c1LR.x).toBeGreaterThan(rLR.x + rLR.width);
    // Vertical gap between c1 and c2 matches vGap=34
    expect(Math.round(c2LR.y - (c1LR.y + c1LR.height))).toBe(34);
    // Root vertically centered across children span
    const childrenCenterY = (c1LR.y + (c2LR.y + c2LR.height)) * 0.5;
    expect(Math.abs(rLR.y + rLR.height * 0.5 - childrenCenterY)).toBeLessThan(1.5);
    // Connectors forced to curved right -> left
    expect(e1LR.data.curved).toBe(true);
    expect(e1LR.data.start_port).toBe('right');
    expect(e1LR.data.end_port).toBe('left');
    expect(e2LR.data.start_port).toBe('right');
    expect(e2LR.data.end_port).toBe('left');

    // Vertical (Top -> Bottom)
    const tb = arrangeMindmapLayout(doc, new Set(['root', 'c1', 'c2', 'e1', 'e2']), 'tb');
    expect(tb.changed).toBe(true);
    const byIdTB = new Map(tb.items.map((i) => [i.id, i]));
    const rTB = byIdTB.get('root')!;
    const c1TB = byIdTB.get('c1')!;
    const c2TB = byIdTB.get('c2')!;
    const e1TB = byIdTB.get('e1')!;

    // Children top-aligned in row 1 below root
    expect(c1TB.y).toBe(c2TB.y);
    expect(c1TB.y).toBeGreaterThan(rTB.y + rTB.height);
    // Root horizontally centered across children span
    const minX = Math.min(c1TB.x, c2TB.x);
    const maxX = Math.max(c1TB.x + c1TB.width, c2TB.x + c2TB.width);
    expect(Math.abs(rTB.x + rTB.width * 0.5 - (minX + maxX) * 0.5)).toBeLessThan(1.5);
    // Connectors forced to curved bottom -> top
    expect(e1TB.data.curved).toBe(true);
    expect(e1TB.data.start_port).toBe('bottom');
    expect(e1TB.data.end_port).toBe('top');
  });
});

describe('ArchBoard Web Google Drive session persistence', () => {
  it('persists access token in localStorage across tabs, migrates legacy sessionStorage, and tracks login_hint', async () => {
    const lsMap = new Map<string, string>();
    const ssMap = new Map<string, string>();
    const makeStore = (m: Map<string, string>) => ({
      getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
      setItem: (k: string, v: string) => void m.set(k, v),
      removeItem: (k: string) => void m.delete(k),
      clear: () => void m.clear(),
    });
    Object.defineProperty(globalThis, 'localStorage', { value: makeStore(lsMap), configurable: true });
    Object.defineProperty(globalThis, 'sessionStorage', { value: makeStore(ssMap), configurable: true });

    const auth = await import('../../sync/googleAuth');
    const t0 = 1_700_000_000_000;

    // 1) Legacy sessionStorage token migrates seamlessly to localStorage
    ssMap.set(auth.LS_TOKEN_KEY, 'legacy_tok');
    ssMap.set(auth.LS_TOKEN_EXP_KEY, String(t0 + 1800_000));
    const migrated = auth.getCachedAccessTokenInfo(t0);
    expect(migrated?.token).toBe('legacy_tok');
    expect(lsMap.get(auth.LS_TOKEN_KEY)).toBe('legacy_tok');
    expect(ssMap.has(auth.LS_TOKEN_KEY)).toBe(false);

    // 2) Saving fresh token persists in localStorage and respects 60s expiry buffer
    const exp = auth.saveCachedAccessToken('fresh_tok', 3600, t0);
    expect(exp).toBe(t0 + 3600_000);
    expect(auth.getCachedAccessToken(t0 + 3500_000)).toBe('fresh_tok');
    expect(auth.getCachedAccessToken(t0 + 3550_000)).toBeNull(); // within 60s buffer -> treated as expired

    // 3) login_hint email persists independently of token expiry until explicit Sign Out
    auth.saveDriveEmail('arch@example.com');
    auth.clearCachedAccessToken();
    expect(auth.getCachedAccessToken(t0)).toBeNull();
    expect(auth.getSavedDriveEmail()).toBe('arch@example.com');

    auth.clearSavedDriveEmail();
    expect(auth.getSavedDriveEmail()).toBeNull();
  });

  it('builds Bold (weight 700) and Typewriter (American Typewriter / Aleo) fonts and expands autofit width', async () => {
    const geom = await import('../geometry');
    const normalFont = geom.buildCssFont(16, false, false, 500, false);
    const boldFont = geom.buildCssFont(16, true, false, 500, false);
    const twFont = geom.buildCssFont(16, false, false, 400, true);
    const boldTwFont = geom.buildCssFont(16, true, false, 500, true);

    expect(normalFont).toContain(' 500 ');
    expect(normalFont).toContain('"Inter"');
    expect(boldFont).toContain(' 700 ');
    expect(twFont).toContain('"American Typewriter"');
    expect(twFont).toContain('"Aleo"');
    expect(boldTwFont).toContain(' 700 ');
    expect(boldTwFont).toContain('"American Typewriter"');

    const normalBox = geom.computeTextboxAutofitSize('Architectural Specification Note', 18, false, false, 64, 34, false);
    const twBox = geom.computeTextboxAutofitSize('Architectural Specification Note', 18, false, false, 64, 34, true);
    expect(twBox.w).toBeGreaterThan(normalBox.w);
  });

  it('toggles partial-selection bold/underline/typewriter runs cleanly and wraps styled segments alongside URLs', async () => {
    const geom = await import('../geometry');
    const text = 'Hello ArchBoard https://arch.io';

    // Apply Bold + Underline to "Hello" [0..5]
    let runs = geom.toggleRangeInTextRuns([], text.length, 0, 5, 'bold', false, false, false).runs;
    runs = geom.toggleRangeInTextRuns(runs, text.length, 0, 5, 'underline', false, false, false).runs;
    // Apply Typewriter to "ArchBoard" [6..15]
    runs = geom.toggleRangeInTextRuns(runs, text.length, 6, 15, 'typewriter', false, false, false).runs;

    expect(runs).toEqual([
      { start: 0, end: 5, bold: true, underline: true },
      { start: 6, end: 15, typewriter: true },
    ]);

    expect(geom.resolveStyleAtRange(runs, text.length, 0, 5, false, false, false)).toEqual({
      bold: true,
      underline: true,
      typewriter: false,
    });
    expect(geom.resolveStyleAtRange(runs, text.length, 6, 15, false, false, false)).toEqual({
      bold: false,
      underline: false,
      typewriter: true,
    });

    // Toggling Bold off on "Hel" [0..3] splits [0..5] cleanly into [0..3 underline] + [3..5 bold+underline]
    const split = geom.toggleRangeInTextRuns(runs, text.length, 0, 3, 'bold', false, false, false).runs;
    expect(split).toEqual([
      { start: 0, end: 3, underline: true },
      { start: 3, end: 5, bold: true, underline: true },
      { start: 6, end: 15, typewriter: true },
    ]);

    // Whole-item bold override strips bold from runs while keeping underline & typewriter
    expect(geom.stripRunAttribute(runs, 'bold')).toEqual([
      { start: 0, end: 5, underline: true },
      { start: 6, end: 15, typewriter: true },
    ]);

    // Styled wrapper preserves mixed runs + hyperlink URL on the same line
    const lines = geom.wrapStyledTextLines(text, 800, 16, {
      baseBold: false,
      baseItalic: false,
      baseUnderline: false,
      baseTypewriter: false,
      textRuns: runs,
      highlightLinks: true,
    });
    expect(lines.length).toBe(1);
    const segs = lines[0].segments;
    const helloSeg = segs.find((s) => s.text.includes('Hello'));
    const archSeg = segs.find((s) => s.text.includes('ArchBoard'));
    const urlSeg = segs.find((s) => s.url === 'https://arch.io');
    expect(helloSeg?.bold).toBe(true);
    expect(helloSeg?.underline).toBe(true);
    expect(archSeg?.typewriter).toBe(true);
    expect(archSeg?.bold).toBe(false);
    expect(urlSeg?.url).toBe('https://arch.io');
  });

  it('anchors inline-edit zoom on the active text item center and gently brings edge items into view', async () => {
    const geom = await import('../geometry');
    const sticky = makeItem({ id: 'st_z', kind: 'sticky', x: 100, y: 50, width: 200, height: 180 });
    const center = geom.inlineEditWorldCenter(sticky);
    expect(center).toEqual({ x: 200, y: 140 });

    // Item comfortably inside viewport (1000x700): screen pos is (700, 490)
    const curVp = { cx: 0, cy: 0, zoom: 1.0, width: 1000, height: 700 };
    const beforeScreenX = (center.x - curVp.cx) * curVp.zoom + curVp.width * 0.5;
    const beforeScreenY = (center.y - curVp.cy) * curVp.zoom + curVp.height * 0.5;

    const zoomedIn = geom.computeInlineFocusedZoom(curVp, center, 1.5);
    expect(zoomedIn.zoom).toBeCloseTo(1.5, 5);
    const afterScreenX = (center.x - zoomedIn.cx) * zoomedIn.zoom + curVp.width * 0.5;
    const afterScreenY = (center.y - zoomedIn.cy) * zoomedIn.zoom + curVp.height * 0.5;
    // Item center stays pinned at its exact screen coordinates (zero drift toward cursor!)
    expect(afterScreenX).toBeCloseTo(beforeScreenX, 3);
    expect(afterScreenY).toBeCloseTo(beforeScreenY, 3);

    // Item near far right edge (screenX = 950 > 820) gently pulls closer to viewport center on zoom-in
    const edgeCenter = { x: 450, y: 0 };
    const edgeZoomed = geom.computeInlineFocusedZoom(curVp, edgeCenter, 1.5);
    const edgeAfterX = (edgeCenter.x - edgeZoomed.cx) * edgeZoomed.zoom + curVp.width * 0.5;
    expect(edgeAfterX).toBeLessThan(950);
    expect(edgeAfterX).toBeGreaterThan(500);
  });
});


