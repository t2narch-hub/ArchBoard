"""Tests for the deterministic 3-way object-level merge engine."""

from __future__ import annotations

from archboard.core.models import BoardDocument, BoardItem
from archboard.sync.merge import three_way_merge


def test_three_way_merge_disjoint_additions_and_updates():
    base = BoardDocument(name="Project A", revision=1)
    shared = BoardItem(id="item_shared", kind="sticky", x=0, y=0, data={"text": "Initial"})
    to_delete = BoardItem(id="item_del", kind="text", x=10, y=10, data={"text": "Old"})
    base.upsert_item(shared)
    base.upsert_item(to_delete)

    local = base.deep_copy()
    local.upsert_item(BoardItem(id="local_new", kind="stroke", x=50, y=50, data={"points": [[0, 0, 1], [20, 20, 1]]}))
    local.mark_deleted("item_del")

    remote = base.deep_copy()
    remote.upsert_item(BoardItem(id="remote_new", kind="revcloud", x=200, y=200, width=100, height=80))
    remote_shared = remote.get_item("item_shared")
    assert remote_shared is not None
    remote_shared.data["text"] = "Updated on Remote"
    remote_shared.updated_at = "2026-12-18T10:00:00.000+00:00"

    res = three_way_merge(base, local, remote)
    merged = res.merged_doc

    assert res.added_from_local == 1
    assert res.added_from_remote == 1
    assert res.conflicting_ids == []
    assert merged.get_item("local_new") is not None
    assert merged.get_item("remote_new") is not None
    assert merged.get_item("item_shared").data["text"] == "Updated on Remote"
    assert merged.get_item("item_del").deleted is True
    assert merged.revision == 2


def test_three_way_merge_same_item_conflict_resolves_by_timestamp():
    base = BoardDocument(name="Conflict Test", revision=3)
    base.upsert_item(BoardItem(id="note1", kind="sticky", data={"text": "v0"}, updated_at="2026-12-18T08:00:00+00:00"))

    local = base.deep_copy()
    local.get_item("note1").data["text"] = "Local newer"
    local.get_item("note1").updated_at = "2026-12-18T09:30:00+00:00"

    remote = base.deep_copy()
    remote.get_item("note1").data["text"] = "Remote older"
    remote.get_item("note1").updated_at = "2026-12-18T09:00:00+00:00"

    res = three_way_merge(base, local, remote)
    assert res.conflicting_ids == ["note1"]
    assert res.merged_doc.get_item("note1").data["text"] == "Local newer"
