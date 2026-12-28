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
  computeResizeSnap,
  computeShapeFitToTextAtWidth,
  computeTextboxWrappedSize,
  extractUrls,
  findMatchesInDocument,
  findNearestConnectPort,
  hitTestHyperlink,
  resolveConnectorEndpoints,
  resolveShapeFontSize,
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
});
