"""Tests for BoardDocument models, ink algorithms, SHA-256 AssetStore, and .archboard / .wboard IO."""

from __future__ import annotations

from pathlib import Path

from archboard.core.asset_store import AssetStore
from archboard.core.models import (
    BoardDocument,
    BoardItem,
    simplify_points,
    split_stroke_by_eraser,
)
from archboard.core.package_io import (
    create_board_package,
    load_board_package,
    pack_wboard,
    save_board_package,
    unpack_wboard,
)


def test_simplify_and_split_stroke():
    pts = [[float(i * 5), 0.0, 0.8] for i in range(21)]  # Straight horizontal line 0..100
    simplified = simplify_points(pts, epsilon=0.5)
    assert len(simplified) == 2
    assert simplified[0][:2] == [0.0, 0.0]
    assert simplified[-1][:2] == [100.0, 0.0]

    # Partial erase around midpoint x=50, radius=12
    parts = split_stroke_by_eraser(pts, eraser_x=50.0, eraser_y=0.0, radius=12.0)
    assert parts is not None
    assert len(parts) == 2
    assert parts[0][-1][0] < 40.0
    assert parts[1][0][0] > 60.0

    # Miss returns None
    assert split_stroke_by_eraser(pts, eraser_x=50.0, eraser_y=200.0, radius=10.0) is None


def test_asset_store_deduplication_and_cross_copy(tmp_path: Path):
    b1 = tmp_path / "b1.archboard"
    b2 = tmp_path / "b2.archboard"
    store1 = AssetStore(b1)
    store2 = AssetStore(b2)

    data = b"fake-image-payload-12345"
    h1, p1 = store1.ingest_bytes(data, ext=".png")
    h2, p2 = store1.ingest_bytes(data, ext=".png")
    assert h1 == h2
    assert p1 == p2
    assert store1.resolve(h1) == p1

    copied = store2.copy_assets_from(store1, hashes={h1})
    assert copied == [h1]
    assert store2.resolve(h1) is not None


def test_board_package_and_wboard_roundtrip(tmp_path: Path):
    folder, doc = create_board_package(tmp_path / "boards", "Villa Concept")
    store = AssetStore(folder)
    digest, _ = store.ingest_bytes(b"PNGDATA", ext=".png")

    sticky = BoardItem(kind="sticky", x=100, y=200, width=200, height=160, data={"text": "Sảnh chính"})
    img_item = BoardItem(kind="image", x=400, y=100, width=300, height=200, data={"asset_hash": digest, "filename": "ref.png"})
    doc.upsert_item(sticky)
    doc.upsert_item(img_item)
    save_board_package(folder, doc)

    loaded = load_board_package(folder)
    assert loaded.name == "Villa Concept"
    assert len(loaded.active_items()) == 2
    assert loaded.referenced_asset_hashes() == {digest}

    # Pack to single .wboard ZIP and unpack elsewhere
    wboard = pack_wboard(folder, tmp_path / "export" / "Villa.wboard", doc=loaded)
    assert wboard.is_file()

    unpacked_dir, unpacked_doc = unpack_wboard(wboard, tmp_path / "imported")
    assert len(unpacked_doc.active_items()) == 2
    assert AssetStore(unpacked_dir).resolve(digest) is not None
