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
  computeTextboxWrappedSize,
  findMatchesInDocument,
  simplifyPoints,
  splitStrokeByEraser,
  wrapTextLines,
} from '../geometry';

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
});
