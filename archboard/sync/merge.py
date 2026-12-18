"""Deterministic 3-way object-level merge engine for BoardDocument."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from archboard.core.models import BoardDocument, BoardItem, utc_now_iso


@dataclass
class MergeResult:
    merged_doc: BoardDocument
    added_from_remote: int = 0
    added_from_local: int = 0
    updated_from_remote: int = 0
    updated_from_local: int = 0
    conflicting_ids: list[str] = field(default_factory=list)


def _item_fingerprint(item: BoardItem) -> dict:
    """Compare item semantic content ignoring timestamps."""
    d = item.to_dict()
    d.pop("updated_at", None)
    d.pop("created_at", None)
    return d


def _items_equal(a: BoardItem | None, b: BoardItem | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return _item_fingerprint(a) == _item_fingerprint(b)


def three_way_merge(
    base: BoardDocument | None,
    local: BoardDocument,
    remote: BoardDocument,
) -> MergeResult:
    """Merge `local` and `remote` against common ancestor `base` at per-item UUID granularity.

    - Disjoint additions from both sides are preserved.
    - Single-sided edits or deletions win cleanly.
    - True same-item conflicts resolve deterministically via latest `updated_at`
      (falling back to local) and are recorded in `conflicting_ids`.
    """
    base_map = {it.id: it for it in base.items} if base else {}
    local_map = {it.id: it for it in local.items}
    remote_map = {it.id: it for it in remote.items}

    all_ids: list[str] = []
    seen: set[str] = set()
    for src in (remote.items, local.items, base.items if base else []):
        for it in src:
            if it.id not in seen:
                seen.add(it.id)
                all_ids.append(it.id)

    merged_items: list[BoardItem] = []
    res = MergeResult(
        merged_doc=BoardDocument(
            schema_version=max(local.schema_version, remote.schema_version),
            board_id=remote.board_id or local.board_id,
            name=local.name if local.updated_at >= remote.updated_at else remote.name,
            background=local.background if local.updated_at >= remote.updated_at else remote.background,
            revision=max(local.revision, remote.revision) + 1,
            created_at=min(local.created_at, remote.created_at),
            updated_at=utc_now_iso(),
            viewport=dict(local.viewport),
            items=[],
        )
    )

    for iid in all_ids:
        b = base_map.get(iid)
        l = local_map.get(iid)
        r = remote_map.get(iid)

        # Case 1: Only exists in local
        if l is not None and r is None:
            if b is None:
                merged_items.append(copy.deepcopy(l))
                res.added_from_local += 1
            else:
                # Remote removed it completely; keep local only if local modified it
                if not _items_equal(b, l):
                    merged_items.append(copy.deepcopy(l))
                    res.conflicting_ids.append(iid)
            continue

        # Case 2: Only exists in remote
        if r is not None and l is None:
            if b is None:
                merged_items.append(copy.deepcopy(r))
                res.added_from_remote += 1
            else:
                if not _items_equal(b, r):
                    merged_items.append(copy.deepcopy(r))
                    res.conflicting_ids.append(iid)
            continue

        # Case 3: Exists in both local and remote
        assert l is not None and r is not None
        if _items_equal(l, r):
            winner = l if l.updated_at >= r.updated_at else r
            merged_items.append(copy.deepcopy(winner))
            continue

        local_changed = not _items_equal(b, l)
        remote_changed = not _items_equal(b, r)

        if local_changed and not remote_changed:
            merged_items.append(copy.deepcopy(l))
            res.updated_from_local += 1
        elif remote_changed and not local_changed:
            merged_items.append(copy.deepcopy(r))
            res.updated_from_remote += 1
        else:
            # Both changed same item differently -> latest timestamp wins, record conflict
            winner = l if l.updated_at >= r.updated_at else r
            merged_items.append(copy.deepcopy(winner))
            res.conflicting_ids.append(iid)

    res.merged_doc.items = merged_items
    return res
