import { StoredBoardRecord } from '../types/board';

const DB_NAME = 'archboard_web_db';
const DB_VERSION = 1;
const STORE_BOARDS = 'boards';
const STORE_ASSETS = 'assets';

export interface StoredAsset {
  hash: string;
  ext: string;
  mimeType: string;
  blob: Blob;
}

let _dbPromise: Promise<IDBDatabase> | null = null;

function openDb(): Promise<IDBDatabase> {
  if (_dbPromise) return _dbPromise;
  _dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_BOARDS)) {
        db.createObjectStore(STORE_BOARDS, { keyPath: 'id' });
      }
      if (!db.objectStoreNames.contains(STORE_ASSETS)) {
        db.createObjectStore(STORE_ASSETS, { keyPath: 'hash' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return _dbPromise;
}

export async function sha256Hex(buffer: ArrayBuffer): Promise<string> {
  const hashBuf = await crypto.subtle.digest('SHA-256', buffer);
  return Array.from(new Uint8Array(hashBuf), (b) => b.toString(16).padStart(2, '0')).join('');
}

export function extFromMime(mime: string, filename?: string): string {
  if (filename) {
    const m = filename.toLowerCase().match(/(\.[a-z0-9]{2,5})$/);
    if (m) return m[1];
  }
  const map: Record<string, string> = {
    'image/png': '.png',
    'image/jpeg': '.jpg',
    'image/webp': '.webp',
    'image/gif': '.gif',
    'image/bmp': '.bmp',
    'image/svg+xml': '.svg',
  };
  return map[mime.toLowerCase()] ?? '.png';
}

export async function listStoredBoards(): Promise<StoredBoardRecord[]> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_BOARDS, 'readonly');
    const req = tx.objectStore(STORE_BOARDS).getAll();
    req.onsuccess = () => {
      const rows = (req.result as StoredBoardRecord[]) || [];
      rows.sort((a, b) => (b.doc.updated_at || '').localeCompare(a.doc.updated_at || ''));
      resolve(rows);
    };
    req.onerror = () => reject(req.error);
  });
}

export async function getStoredBoard(id: string): Promise<StoredBoardRecord | null> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_BOARDS, 'readonly');
    const req = tx.objectStore(STORE_BOARDS).get(id);
    req.onsuccess = () => resolve((req.result as StoredBoardRecord) ?? null);
    req.onerror = () => reject(req.error);
  });
}

export async function saveStoredBoard(record: StoredBoardRecord): Promise<void> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_BOARDS, 'readwrite');
    tx.objectStore(STORE_BOARDS).put(record);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function deleteStoredBoard(id: string): Promise<void> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_BOARDS, 'readwrite');
    tx.objectStore(STORE_BOARDS).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function ingestAssetBlob(blob: Blob, filename?: string): Promise<StoredAsset> {
  const buf = await blob.arrayBuffer();
  const hash = await sha256Hex(buf);
  const ext = extFromMime(blob.type || 'image/png', filename);
  const asset: StoredAsset = {
    hash,
    ext,
    mimeType: blob.type || 'image/png',
    blob,
  };
  await putAsset(asset);
  return asset;
}

export async function putAsset(asset: StoredAsset): Promise<void> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_ASSETS, 'readwrite');
    tx.objectStore(STORE_ASSETS).put(asset);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function getAsset(hash: string): Promise<StoredAsset | null> {
  if (!hash) return null;
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_ASSETS, 'readonly');
    const req = tx.objectStore(STORE_ASSETS).get(hash);
    req.onsuccess = () => resolve((req.result as StoredAsset) ?? null);
    req.onerror = () => reject(req.error);
  });
}
