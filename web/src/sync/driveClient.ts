import {
  BOARD_FOLDER_SUFFIX,
  BOARD_JSON_NAME,
  BoardDocument,
  DriveEntry,
  GoogleUserInfo,
  LOCK_FILE_NAME,
  LOCK_TTL_MINUTES,
  THUMBNAIL_NAME,
  cloneDocument,
  createEmptyDocument,
  normalizeDocument,
  referencedAssetHashes,
  sanitizeFilename,
} from '../types/board';
import { threeWayMerge } from '../core/merge';
import { extFromMime, getAsset, putAsset } from '../core/storage';

const DRIVE_API = 'https://www.googleapis.com/drive/v3';
const DRIVE_UPLOAD_API = 'https://www.googleapis.com/upload/drive/v3';
const FOLDER_MIME = 'application/vnd.google-apps.folder';

export class DriveAuthExpiredError extends Error {
  constructor() {
    super('Google Drive session expired. Please reconnect.');
    this.name = 'DriveAuthExpiredError';
  }
}

export class WebDriveClient {
  private accessToken: string;

  constructor(accessToken: string) {
    this.accessToken = accessToken;
  }

  setAccessToken(token: string): void {
    this.accessToken = token;
  }

  private async apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    headers.set('Authorization', `Bearer ${this.accessToken}`);
    const resp = await fetch(url, { ...init, headers });
    if (resp.status === 401) {
      throw new DriveAuthExpiredError();
    }
    if (!resp.ok) {
      let msg = `Drive API error (${resp.status})`;
      try {
        const body = await resp.json();
        if (body?.error?.message) msg = body.error.message;
      } catch {
        // ignore
      }
      throw new Error(msg);
    }
    return resp;
  }

  async getUserInfo(): Promise<GoogleUserInfo> {
    const resp = await this.apiFetch(`${DRIVE_API}/about?fields=user(emailAddress,displayName,photoLink)`);
    const data = await resp.json();
    const u = data.user || {};
    return {
      email: u.emailAddress || '',
      displayName: u.displayName || u.emailAddress || 'Google User',
      photoLink: u.photoLink || undefined,
    };
  }

  async ensureDefaultRootFolder(folderName = 'ArchBoard'): Promise<DriveEntry> {
    const escaped = folderName.replace(/'/g, "\\'");
    const q = `name = '${escaped}' and mimeType = '${FOLDER_MIME}' and 'root' in parents and trashed = false`;
    const params = new URLSearchParams({
      q,
      spaces: 'drive',
      fields: 'files(id,name,mimeType,modifiedTime)',
      pageSize: '5',
    });
    const resp = await this.apiFetch(`${DRIVE_API}/files?${params.toString()}`);
    const data = await resp.json();
    const first = data.files?.[0];
    if (first) {
      return {
        fileId: first.id,
        name: first.name,
        displayName: first.name,
        mimeType: first.mimeType,
        modifiedTime: first.modifiedTime || '',
        isFolder: true,
        isBoard: false,
      };
    }
    return this.createFolder(folderName, 'root');
  }

  async createFolder(name: string, parentId = 'root'): Promise<DriveEntry> {
    const resp = await this.apiFetch(
      `${DRIVE_API}/files?fields=id,name,mimeType,modifiedTime&supportsAllDrives=true`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          mimeType: FOLDER_MIME,
          parents: parentId ? [parentId] : undefined,
        }),
      },
    );
    const f = await resp.json();
    const isBoard = String(f.name).endsWith(BOARD_FOLDER_SUFFIX);
    return {
      fileId: f.id,
      name: f.name,
      displayName: isBoard ? f.name.slice(0, -BOARD_FOLDER_SUFFIX.length) : f.name,
      mimeType: f.mimeType,
      modifiedTime: f.modifiedTime || '',
      isFolder: true,
      isBoard,
    };
  }

  async createBoardFolder(boardName: string, parentId = 'root'): Promise<DriveEntry> {
    const safe = sanitizeFilename(boardName);
    const folderName = safe.endsWith(BOARD_FOLDER_SUFFIX) ? safe : `${safe}${BOARD_FOLDER_SUFFIX}`;
    const folder = await this.createFolder(folderName, parentId);
    folder.isBoard = true;
    await this.ensureChildFolder(folder.fileId, 'assets');
    return folder;
  }

  async renameBoardFolder(boardFolderId: string, newBoardName: string): Promise<void> {
    const safe = sanitizeFilename(newBoardName);
    const folderName = safe.endsWith(BOARD_FOLDER_SUFFIX) ? safe : `${safe}${BOARD_FOLDER_SUFFIX}`;
    await this.apiFetch(`${DRIVE_API}/files/${encodeURIComponent(boardFolderId)}?supportsAllDrives=true`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: folderName }),
    });
  }

  async trashFile(fileId: string): Promise<void> {
    await this.apiFetch(`${DRIVE_API}/files/${encodeURIComponent(fileId)}?supportsAllDrives=true`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ trashed: true }),
    });
  }

  async ensureChildFolder(parentId: string, childName: string): Promise<string> {
    const escaped = childName.replace(/'/g, "\\'");
    const q = `name = '${escaped}' and mimeType = '${FOLDER_MIME}' and '${parentId}' in parents and trashed = false`;
    const params = new URLSearchParams({
      q,
      fields: 'files(id)',
      pageSize: '5',
      includeItemsFromAllDrives: 'true',
      supportsAllDrives: 'true',
    });
    const resp = await this.apiFetch(`${DRIVE_API}/files?${params.toString()}`);
    const data = await resp.json();
    if (data.files?.[0]?.id) return data.files[0].id;
    const created = await this.createFolder(childName, parentId);
    return created.fileId;
  }

  async listFolder(folderId: string, searchText = ''): Promise<DriveEntry[]> {
    const clauses = [`mimeType = '${FOLDER_MIME}'`, 'trashed = false'];
    if (searchText.trim()) {
      const esc = searchText.trim().replace(/'/g, "\\'");
      clauses.push(`name contains '${esc}'`);
    } else {
      clauses.push(`'${folderId}' in parents`);
    }
    const params = new URLSearchParams({
      q: clauses.join(' and '),
      orderBy: 'modifiedTime desc',
      fields: 'files(id,name,mimeType,modifiedTime)',
      pageSize: '100',
      includeItemsFromAllDrives: 'true',
      supportsAllDrives: 'true',
    });
    const resp = await this.apiFetch(`${DRIVE_API}/files?${params.toString()}`);
    const data = await resp.json();
    const entries: DriveEntry[] = (data.files || []).map((f: Record<string, string>) => {
      const name = f.name || '';
      const isBoard = name.endsWith(BOARD_FOLDER_SUFFIX);
      return {
        fileId: f.id,
        name,
        displayName: isBoard ? name.slice(0, -BOARD_FOLDER_SUFFIX.length) : name,
        mimeType: f.mimeType || FOLDER_MIME,
        modifiedTime: f.modifiedTime || '',
        isFolder: true,
        isBoard,
      };
    });
    entries.sort((a, b) => Number(b.isBoard) - Number(a.isBoard) || b.modifiedTime.localeCompare(a.modifiedTime));
    return entries;
  }

  private async findChildFile(
    parentId: string,
    filename: string,
  ): Promise<{ id: string; name: string; modifiedTime: string } | null> {
    const esc = filename.replace(/'/g, "\\'");
    const params = new URLSearchParams({
      q: `name = '${esc}' and '${parentId}' in parents and trashed = false`,
      fields: 'files(id,name,modifiedTime)',
      pageSize: '5',
      includeItemsFromAllDrives: 'true',
      supportsAllDrives: 'true',
    });
    const resp = await this.apiFetch(`${DRIVE_API}/files?${params.toString()}`);
    const data = await resp.json();
    return data.files?.[0] || null;
  }

  private async downloadBlob(fileId: string): Promise<Blob> {
    const resp = await this.apiFetch(
      `${DRIVE_API}/files/${encodeURIComponent(fileId)}?alt=media&supportsAllDrives=true`,
    );
    return resp.blob();
  }

  private async uploadMultipartFile(
    name: string,
    parentId: string,
    blob: Blob,
    mimeType: string,
    existingFileId?: string,
  ): Promise<{ id: string; modifiedTime: string }> {
    const boundary = 'archboard_boundary_' + Math.random().toString(36).slice(2);
    const meta = existingFileId ? { name } : { name, parents: [parentId] };
    const head =
      `--${boundary}\r\n` +
      `Content-Type: application/json; charset=UTF-8\r\n\r\n` +
      `${JSON.stringify(meta)}\r\n` +
      `--${boundary}\r\n` +
      `Content-Type: ${mimeType}\r\n\r\n`;
    const tail = `\r\n--${boundary}--`;
    const body = new Blob([head, blob, tail], { type: `multipart/related; boundary=${boundary}` });

    const url = existingFileId
      ? `${DRIVE_UPLOAD_API}/files/${encodeURIComponent(existingFileId)}?uploadType=multipart&fields=id,modifiedTime&supportsAllDrives=true`
      : `${DRIVE_UPLOAD_API}/files?uploadType=multipart&fields=id,modifiedTime&supportsAllDrives=true`;
    const resp = await this.apiFetch(url, {
      method: existingFileId ? 'PATCH' : 'POST',
      headers: { 'Content-Type': `multipart/related; boundary=${boundary}` },
      body,
    });
    const data = await resp.json();
    return { id: data.id, modifiedTime: data.modifiedTime || '' };
  }

  async getRemoteBoardJson(
    boardFolderId: string,
  ): Promise<{ doc: BoardDocument | null; fileId: string | null; modifiedTime: string | null }> {
    const info = await this.findChildFile(boardFolderId, BOARD_JSON_NAME);
    if (!info) return { doc: null, fileId: null, modifiedTime: null };
    const blob = await this.downloadBlob(info.id);
    const text = await blob.text();
    const doc = normalizeDocument(JSON.parse(text));
    return { doc, fileId: info.id, modifiedTime: info.modifiedTime || '' };
  }

  async uploadBoardJson(
    boardFolderId: string,
    doc: BoardDocument,
    existingFileId?: string | null,
  ): Promise<{ fileId: string; modifiedTime: string }> {
    let fid = existingFileId || undefined;
    if (!fid) {
      const existing = await this.findChildFile(boardFolderId, BOARD_JSON_NAME);
      if (existing) fid = existing.id;
    }
    const payload = new Blob([JSON.stringify(doc, null, 2)], { type: 'application/json' });
    const res = await this.uploadMultipartFile(BOARD_JSON_NAME, boardFolderId, payload, 'application/json', fid);
    return { fileId: res.id, modifiedTime: res.modifiedTime };
  }

  async downloadThumbnailDataUrl(boardFolderId: string): Promise<string | undefined> {
    try {
      const info = await this.findChildFile(boardFolderId, THUMBNAIL_NAME);
      if (!info) return undefined;
      const blob = await this.downloadBlob(info.id);
      return await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(blob);
      });
    } catch {
      return undefined;
    }
  }

  async uploadThumbnailDataUrl(boardFolderId: string, dataUrl?: string): Promise<void> {
    if (!dataUrl || !dataUrl.startsWith('data:image/png')) return;
    try {
      const resp = await fetch(dataUrl);
      const blob = await resp.blob();
      const existing = await this.findChildFile(boardFolderId, THUMBNAIL_NAME);
      await this.uploadMultipartFile(THUMBNAIL_NAME, boardFolderId, blob, 'image/png', existing?.id);
    } catch {
      // non-fatal
    }
  }

  async writeSoftLock(boardFolderId: string, userEmail: string): Promise<void> {
    try {
      const now = new Date();
      const exp = new Date(now.getTime() + LOCK_TTL_MINUTES * 60_000);
      const payload = new Blob(
        [
          JSON.stringify(
            {
              user_email: userEmail,
              machine_name: 'ArchBoard Web',
              updated_at: now.toISOString(),
              expires_at: exp.toISOString(),
            },
            null,
            2,
          ),
        ],
        { type: 'application/json' },
      );
      const existing = await this.findChildFile(boardFolderId, LOCK_FILE_NAME);
      await this.uploadMultipartFile(LOCK_FILE_NAME, boardFolderId, payload, 'application/json', existing?.id);
    } catch {
      // non-fatal
    }
  }

  private async listRemoteAssets(
    boardFolderId: string,
  ): Promise<{ assetsFolderId: string; byHash: Map<string, { id: string; name: string }> }> {
    const assetsFolderId = await this.ensureChildFolder(boardFolderId, 'assets');
    const params = new URLSearchParams({
      q: `'${assetsFolderId}' in parents and trashed = false`,
      fields: 'files(id,name)',
      pageSize: '500',
      includeItemsFromAllDrives: 'true',
      supportsAllDrives: 'true',
    });
    const resp = await this.apiFetch(`${DRIVE_API}/files?${params.toString()}`);
    const data = await resp.json();
    const byHash = new Map<string, { id: string; name: string }>();
    for (const f of data.files || []) {
      const name = String(f.name || '');
      const dot = name.lastIndexOf('.');
      const stem = dot > 0 ? name.slice(0, dot) : name;
      byHash.set(stem, { id: f.id, name });
    }
    return { assetsFolderId, byHash };
  }

  async syncImageAssetsDown(boardFolderId: string, neededHashes: Set<string>): Promise<number> {
    if (!neededHashes.size) return 0;
    const { byHash } = await this.listRemoteAssets(boardFolderId);
    let count = 0;
    for (const hash of neededHashes) {
      const existing = await getAsset(hash);
      if (existing) continue;
      const remote = byHash.get(hash);
      if (!remote) continue;
      const blob = await this.downloadBlob(remote.id);
      const ext = extFromMime(blob.type, remote.name);
      await putAsset({ hash, ext, mimeType: blob.type || 'image/png', blob });
      count++;
    }
    return count;
  }

  async syncImageAssetsUp(boardFolderId: string, neededHashes: Set<string>): Promise<number> {
    if (!neededHashes.size) return 0;
    const { assetsFolderId, byHash } = await this.listRemoteAssets(boardFolderId);
    let count = 0;
    for (const hash of neededHashes) {
      if (byHash.has(hash)) continue;
      const local = await getAsset(hash);
      if (!local) continue;
      const filename = `${hash}${local.ext}`;
      await this.uploadMultipartFile(filename, assetsFolderId, local.blob, local.mimeType || 'image/png');
      count++;
    }
    return count;
  }

  async downloadBoardPackage(
    boardFolderId: string,
    fallbackName = 'Drive Board',
  ): Promise<{ doc: BoardDocument; fileId: string | null; modifiedTime: string; thumbnailDataUrl?: string }> {
    const remote = await this.getRemoteBoardJson(boardFolderId);
    const doc = remote.doc ?? createEmptyDocument(fallbackName);
    // Download only image assets in Phase 1 (pdf_page metadata is preserved safely!)
    const imgHashes = referencedAssetHashes(doc, ['image']);
    if (imgHashes.size > 0) {
      await this.syncImageAssetsDown(boardFolderId, imgHashes);
    }
    const thumbnailDataUrl = await this.downloadThumbnailDataUrl(boardFolderId);
    return {
      doc,
      fileId: remote.fileId,
      modifiedTime: remote.modifiedTime || '',
      thumbnailDataUrl,
    };
  }

  async syncBoardTwoWay(params: {
    boardFolderId: string;
    localDoc: BoardDocument;
    baseDoc?: BoardDocument | null;
    existingFileId?: string | null;
    lastKnownModifiedTime?: string | null;
    userEmail?: string;
    thumbnailDataUrl?: string;
  }): Promise<{
    mergedDoc: BoardDocument;
    baseDoc: BoardDocument;
    fileId: string;
    modifiedTime: string;
    pulledChanges: boolean;
  }> {
    const remote = await this.getRemoteBoardJson(params.boardFolderId);
    let finalDoc = cloneDocument(params.localDoc);
    let pulledChanges = false;

    if (remote.doc) {
      const mergeRes = threeWayMerge(params.baseDoc ?? null, params.localDoc, remote.doc);
      finalDoc = mergeRes.mergedDoc;
      pulledChanges = mergeRes.addedFromRemote > 0 || mergeRes.updatedFromRemote > 0;
    }

    const imgHashes = referencedAssetHashes(finalDoc, ['image']);
    if (imgHashes.size > 0) {
      await this.syncImageAssetsDown(params.boardFolderId, imgHashes);
      await this.syncImageAssetsUp(params.boardFolderId, imgHashes);
    }

    const uploaded = await this.uploadBoardJson(
      params.boardFolderId,
      finalDoc,
      remote.fileId || params.existingFileId,
    );
    if (params.thumbnailDataUrl) {
      void this.uploadThumbnailDataUrl(params.boardFolderId, params.thumbnailDataUrl);
    }
    if (params.userEmail) {
      void this.writeSoftLock(params.boardFolderId, params.userEmail);
    }

    return {
      mergedDoc: finalDoc,
      baseDoc: cloneDocument(finalDoc),
      fileId: uploaded.fileId,
      modifiedTime: uploaded.modifiedTime,
      pulledChanges,
    };
  }
}
