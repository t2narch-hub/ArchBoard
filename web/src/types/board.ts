export const SCHEMA_VERSION = 1;
export const BOARD_FOLDER_SUFFIX = '.archboard';
export const BOARD_JSON_NAME = 'board.json';
export const THUMBNAIL_NAME = 'thumbnail.png';
export const LOCK_FILE_NAME = 'lock.json';
export const LOCK_TTL_MINUTES = 15;

export type ItemKind =
  | 'stroke'
  | 'sticky'
  | 'text'
  | 'shape'
  | 'connector'
  | 'revcloud'
  | 'callout'
  | 'image'
  | 'pdf_page'
  | 'frame';

export type CardinalPort = 'top' | 'left' | 'bottom' | 'right';
export type TextAlignMode = 'left' | 'center' | 'right';

export type ToolId =
  | 'select'
  | 'pan'
  | 'pen'
  | 'highlighter'
  | 'eraser'
  | 'sticky'
  | 'text'
  | 'rect'
  | 'ellipse'
  | 'line'
  | 'arrow'
  | 'connector'
  | 'callout'
  | 'revcloud'
  | 'frame';

export interface BoardItem {
  id: string;
  kind: ItemKind;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation: number;
  z_index: number;
  opacity: number;
  locked: boolean;
  data: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  deleted: boolean;
}

export interface BoardViewport {
  cx: number;
  cy: number;
  zoom: number;
}

export interface BoardDocument {
  schema_version: number;
  board_id: string;
  name: string;
  background: string;
  revision: number;
  created_at: string;
  updated_at: string;
  viewport: BoardViewport;
  items: BoardItem[];
}

export interface CanvasBackgroundPreset {
  key: string;
  label: string;
  bgHex: string;
  gridHex: string;
  majorGridHex: string;
  pattern: 'plain' | 'dots' | 'grid';
  isDark: boolean;
}

export const CANVAS_BACKGROUNDS: Record<string, CanvasBackgroundPreset> = {
  dot_grid: {
    key: 'dot_grid',
    label: 'Dot Grid',
    bgHex: '#EEF1F6',
    gridHex: '#B6C2D2',
    majorGridHex: '#94A3B8',
    pattern: 'dots',
    isDark: false,
  },
  plain: {
    key: 'plain',
    label: 'Plain Grey',
    bgHex: '#F2F4F7',
    gridHex: '#DCE3EC',
    majorGridHex: '#CBD5E1',
    pattern: 'plain',
    isDark: false,
  },
  square_grid: {
    key: 'square_grid',
    label: 'Square Grid',
    bgHex: '#F0F3F7',
    gridHex: '#DCE3EC',
    majorGridHex: '#C1CCDC',
    pattern: 'grid',
    isDark: false,
  },
  warm_paper: {
    key: 'warm_paper',
    label: 'Warm Paper',
    bgHex: '#F2EDE4',
    gridHex: '#CBC0AE',
    majorGridHex: '#B5A690',
    pattern: 'dots',
    isDark: false,
  },
  dark_blueprint: {
    key: 'dark_blueprint',
    label: 'Dark Blueprint',
    bgHex: '#252C38',
    gridHex: '#323C4D',
    majorGridHex: '#43526B',
    pattern: 'grid',
    isDark: true,
  },
};

export const STICKY_NOTE_COLORS: Array<[string, string]> = [
  ['#FEF08A', '#CA8A04'],
  ['#FED7AA', '#EA580C'],
  ['#FECDD3', '#E11D48'],
  ['#BBF7D0', '#16A34A'],
  ['#BFDBFE', '#1A73E8'],
  ['#DDD6FE', '#7C3AED'],
  ['#E2E8F0', '#475569'],
];

export const INK_PALETTE: string[] = [
  '#1E293B',
  '#DC2626',
  '#1A73E8',
  '#16A34A',
  '#EA580C',
  '#FACC15',
  '#9333EA',
  '#0891B2',
  '#FFFFFF',
];

export type SyncStatus = 'local' | 'synced' | 'syncing' | 'dirty' | 'error';

export interface StoredBoardRecord {
  id: string; // local key (board_id or drive:<folderId>)
  source: 'local' | 'drive';
  driveFolderId?: string;
  driveBoardFileId?: string;
  remoteModifiedTime?: string;
  doc: BoardDocument;
  baseDoc?: BoardDocument;
  thumbnailDataUrl?: string;
  lastSyncedAt?: string;
  dirty?: boolean;
}

export interface DriveEntry {
  fileId: string;
  name: string;
  displayName: string;
  mimeType: string;
  modifiedTime: string;
  isFolder: boolean;
  isBoard: boolean;
  thumbnailDataUrl?: string;
}

export interface GoogleUserInfo {
  email: string;
  displayName: string;
  photoLink?: string;
}

export function utcNowIso(): string {
  return new Date().toISOString();
}

export function newId(): string {
  const bytes = new Uint8Array(8);
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < 8; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export function createEmptyDocument(name = 'Untitled Board', background = 'dot_grid'): BoardDocument {
  const now = utcNowIso();
  return {
    schema_version: SCHEMA_VERSION,
    board_id: newId(),
    name,
    background,
    revision: 1,
    created_at: now,
    updated_at: now,
    viewport: { cx: 0, cy: 0, zoom: 1.0 },
    items: [],
  };
}

export function normalizeDocument(raw: Partial<BoardDocument>): BoardDocument {
  const now = utcNowIso();
  const rawItems: unknown[] = Array.isArray(raw.items) ? raw.items : [];
  const items: BoardItem[] = rawItems
    .filter((it): it is Record<string, unknown> => Boolean(it && typeof it === 'object'))
    .map((it) => ({
      id: typeof it.id === 'string' && it.id ? it.id : newId(),
      kind: (typeof it.kind === 'string' ? it.kind : 'shape') as ItemKind,
      x: Number(it.x ?? 0),
      y: Number(it.y ?? 0),
      width: Number(it.width ?? 200),
      height: Number(it.height ?? 150),
      rotation: Number(it.rotation ?? 0),
      z_index: Number(it.z_index ?? 0),
      opacity: Number(it.opacity ?? 1),
      locked: Boolean(it.locked ?? false),
      data: it.data && typeof it.data === 'object' ? { ...(it.data as Record<string, unknown>) } : {},
      created_at: typeof it.created_at === 'string' ? it.created_at : now,
      updated_at: typeof it.updated_at === 'string' ? it.updated_at : now,
      deleted: Boolean(it.deleted ?? false),
    }));

  const vp = raw.viewport && typeof raw.viewport === 'object' ? raw.viewport : { cx: 0, cy: 0, zoom: 1 };
  return {
    schema_version: Number(raw.schema_version ?? SCHEMA_VERSION),
    board_id: typeof raw.board_id === 'string' && raw.board_id ? raw.board_id : newId(),
    name: typeof raw.name === 'string' && raw.name ? raw.name : 'Untitled Board',
    background: typeof raw.background === 'string' && raw.background ? raw.background : 'dot_grid',
    revision: Number(raw.revision ?? 1),
    created_at: typeof raw.created_at === 'string' ? raw.created_at : now,
    updated_at: typeof raw.updated_at === 'string' ? raw.updated_at : now,
    viewport: {
      cx: Number(vp.cx ?? 0),
      cy: Number(vp.cy ?? 0),
      zoom: Number(vp.zoom ?? 1),
    },
    items,
  };
}

export function cloneDocument(doc: BoardDocument): BoardDocument {
  return structuredClone(doc);
}

export function cloneItem(item: BoardItem, opts?: { newUuid?: boolean; dx?: number; dy?: number }): BoardItem {
  const cloned: BoardItem = structuredClone(item);
  const dx = opts?.dx ?? 0;
  const dy = opts?.dy ?? 0;
  if (opts?.newUuid) {
    cloned.id = newId();
    cloned.created_at = utcNowIso();
    cloned.updated_at = cloned.created_at;
    cloned.deleted = false;
  }
  cloned.x += dx;
  cloned.y += dy;
  if (cloned.kind === 'connector' && (dx || dy)) {
    const sp = cloned.data.start_pt as [number, number] | undefined;
    const ep = cloned.data.end_pt as [number, number] | undefined;
    if (Array.isArray(sp) && sp.length >= 2) cloned.data.start_pt = [sp[0] + dx, sp[1] + dy];
    if (Array.isArray(ep) && ep.length >= 2) cloned.data.end_pt = [ep[0] + dx, ep[1] + dy];
    if (opts?.newUuid) {
      cloned.data.start_item_id = '';
      cloned.data.end_item_id = '';
    }
  } else if (cloned.kind === 'callout' && (dx || dy)) {
    const tp = cloned.data.target_pt as [number, number] | undefined;
    const bp = cloned.data.box_pt as [number, number] | undefined;
    if (Array.isArray(tp) && tp.length >= 2) cloned.data.target_pt = [tp[0] + dx, tp[1] + dy];
    if (Array.isArray(bp) && bp.length >= 2) cloned.data.box_pt = [bp[0] + dx, bp[1] + dy];
  }
  return cloned;
}

export function nextZIndex(doc: BoardDocument, isFrame = false): number {
  const active = doc.items.filter((i) => !i.deleted);
  if (isFrame) {
    const frames = active.filter((i) => i.kind === 'frame').map((i) => i.z_index);
    return frames.length ? Math.min(...frames) - 1 : -1000;
  }
  const nonFrames = active.filter((i) => i.kind !== 'frame').map((i) => i.z_index);
  return nonFrames.length ? Math.max(...nonFrames) + 1 : 1;
}

export function minZIndex(doc: BoardDocument, includeFrames = false): number {
  const active = doc.items.filter((i) => !i.deleted && (includeFrames || i.kind !== 'frame'));
  return active.length ? Math.min(...active.map((i) => i.z_index)) - 1 : -10;
}

export function referencedAssetHashes(doc: BoardDocument, kinds: ItemKind[] = ['image', 'pdf_page']): Set<string> {
  const out = new Set<string>();
  for (const it of doc.items) {
    if (it.deleted) continue;
    if (kinds.includes(it.kind)) {
      const h = it.data.asset_hash;
      if (typeof h === 'string' && h) out.add(h);
    }
  }
  return out;
}

export function sanitizeFilename(name: string, fallback = 'Untitled_Board'): string {
  const cleaned = name
    .trim()
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, '_')
    .replace(/^[.\s]+|[.\s]+$/g, '');
  return cleaned || fallback;
}
