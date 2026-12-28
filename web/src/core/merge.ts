import { BoardDocument, BoardItem, utcNowIso } from '../types/board';

export interface MergeResult {
  mergedDoc: BoardDocument;
  addedFromRemote: number;
  addedFromLocal: number;
  updatedFromRemote: number;
  updatedFromLocal: number;
  conflictingIds: string[];
}

function stableStringify(val: unknown): string {
  if (val === null || typeof val !== 'object') {
    return JSON.stringify(val);
  }
  if (Array.isArray(val)) {
    return '[' + val.map((v) => stableStringify(v)).join(',') + ']';
  }
  const entries = Object.entries(val as Record<string, unknown>).sort(([a], [b]) =>
    a < b ? -1 : a > b ? 1 : 0,
  );
  return '{' + entries.map(([k, v]) => JSON.stringify(k) + ':' + stableStringify(v)).join(',') + '}';
}

function itemFingerprint(item: BoardItem): string {
  const clone: Record<string, unknown> = { ...item };
  delete clone.updated_at;
  delete clone.created_at;
  return stableStringify(clone);
}

function itemsEqual(a: BoardItem | undefined, b: BoardItem | undefined): boolean {
  if (!a && !b) return true;
  if (!a || !b) return false;
  return itemFingerprint(a) === itemFingerprint(b);
}

/**
 * Deterministic 3-way object-level merge engine matching ArchBoard Desktop (`archboard/sync/merge.py`).
 *
 * - Disjoint additions from both sides are preserved (including Desktop `pdf_page` items).
 * - Single-sided edits or tombstones (`deleted: true`) win cleanly.
 * - True same-item conflicts resolve deterministically via latest `updated_at` (tie -> local).
 */
export function threeWayMerge(
  base: BoardDocument | null | undefined,
  local: BoardDocument,
  remote: BoardDocument,
): MergeResult {
  const baseMap = new Map<string, BoardItem>((base?.items ?? []).map((it) => [it.id, it]));
  const localMap = new Map<string, BoardItem>(local.items.map((it) => [it.id, it]));
  const remoteMap = new Map<string, BoardItem>(remote.items.map((it) => [it.id, it]));

  const allIds: string[] = [];
  const seen = new Set<string>();
  for (const src of [remote.items, local.items, base?.items ?? []]) {
    for (const it of src) {
      if (!seen.has(it.id)) {
        seen.add(it.id);
        allIds.push(it.id);
      }
    }
  }

  const mergedItems: BoardItem[] = [];
  const res: MergeResult = {
    mergedDoc: {
      schema_version: Math.max(local.schema_version, remote.schema_version),
      board_id: remote.board_id || local.board_id,
      name: local.updated_at >= remote.updated_at ? local.name : remote.name,
      background: local.updated_at >= remote.updated_at ? local.background : remote.background,
      revision: Math.max(local.revision, remote.revision) + 1,
      created_at: local.created_at <= remote.created_at ? local.created_at : remote.created_at,
      updated_at: utcNowIso(),
      viewport: { ...local.viewport },
      items: [],
    },
    addedFromRemote: 0,
    addedFromLocal: 0,
    updatedFromRemote: 0,
    updatedFromLocal: 0,
    conflictingIds: [],
  };

  for (const iid of allIds) {
    const b = baseMap.get(iid);
    const l = localMap.get(iid);
    const r = remoteMap.get(iid);

    // Case 1: Only exists in local
    if (l && !r) {
      if (!b) {
        mergedItems.push(structuredClone(l));
        res.addedFromLocal += 1;
      } else if (!itemsEqual(b, l)) {
        mergedItems.push(structuredClone(l));
        res.conflictingIds.push(iid);
      }
      continue;
    }

    // Case 2: Only exists in remote
    if (r && !l) {
      if (!b) {
        mergedItems.push(structuredClone(r));
        res.addedFromRemote += 1;
      } else if (!itemsEqual(b, r)) {
        mergedItems.push(structuredClone(r));
        res.conflictingIds.push(iid);
      }
      continue;
    }

    // Case 3: Exists in both local and remote
    if (l && r) {
      if (itemsEqual(l, r)) {
        const winner = l.updated_at >= r.updated_at ? l : r;
        mergedItems.push(structuredClone(winner));
        continue;
      }
      const localChanged = !itemsEqual(b, l);
      const remoteChanged = !itemsEqual(b, r);
      if (localChanged && !remoteChanged) {
        mergedItems.push(structuredClone(l));
        res.updatedFromLocal += 1;
      } else if (remoteChanged && !localChanged) {
        mergedItems.push(structuredClone(r));
        res.updatedFromRemote += 1;
      } else {
        const winner = l.updated_at >= r.updated_at ? l : r;
        mergedItems.push(structuredClone(winner));
        res.conflictingIds.push(iid);
      }
    }
  }

  res.mergedDoc.items = mergedItems;
  return res;
}
