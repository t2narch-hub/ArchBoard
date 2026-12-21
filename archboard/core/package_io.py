"""Read/write `.archboard/` folder packages and `.wboard` single-file ZIP bundles."""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from archboard.core.asset_store import AssetStore
from archboard.core.models import BoardDocument


BOARD_FOLDER_SUFFIX = ".archboard"
WBOARD_FILE_SUFFIX = ".wboard"
BOARD_JSON_NAME = "board.json"
BASE_BOARD_JSON_NAME = ".base_board.json"
META_JSON_NAME = ".sync_meta.json"
THUMBNAIL_NAME = "thumbnail.png"

_IO_LOCK = threading.RLock()


def _atomic_write_text(dest: Path, text: str) -> None:
    """Thread-safe atomic text write resilient to transient Windows file-replace locks."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _IO_LOCK:
        tmp = dest.parent / f".{dest.name}.{uuid.uuid4().hex[:8]}.tmp"
        try:
            tmp.write_text(text, encoding="utf-8")
            for attempt in range(4):
                try:
                    tmp.replace(dest)
                    return
                except PermissionError:
                    if attempt == 3:
                        raise
                    time.sleep(0.03 * (attempt + 1))
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass


def sanitize_filename(name: str, fallback: str = "Untitled_Board") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name.strip())
    cleaned = cleaned.strip(". ")
    return cleaned or fallback


def is_board_folder(path: Path) -> bool:
    return path.is_dir() and (
        path.name.endswith(BOARD_FOLDER_SUFFIX) or (path / BOARD_JSON_NAME).is_file()
    )


def create_board_package(
    parent_dir: Path, name: str, background: str = "dot_grid"
) -> tuple[Path, BoardDocument]:
    parent_dir = Path(parent_dir)
    parent_dir.mkdir(parents=True, exist_ok=True)
    safe = sanitize_filename(name)
    folder = parent_dir / f"{safe}{BOARD_FOLDER_SUFFIX}"
    idx = 1
    while folder.exists():
        folder = parent_dir / f"{safe}_{idx}{BOARD_FOLDER_SUFFIX}"
        idx += 1
    folder.mkdir(parents=True, exist_ok=True)
    AssetStore(folder)
    doc = BoardDocument(name=name.strip() or safe, background=background)
    save_board_package(folder, doc)
    return folder, doc


def save_board_package(board_dir: Path, doc: BoardDocument) -> Path:
    board_dir = Path(board_dir)
    board_dir.mkdir(parents=True, exist_ok=True)
    (board_dir / "assets").mkdir(parents=True, exist_ok=True)
    json_path = board_dir / BOARD_JSON_NAME
    payload = json.dumps(doc.to_dict(), indent=2, ensure_ascii=False)
    _atomic_write_text(json_path, payload)
    return json_path


def load_board_package(board_dir: Path) -> BoardDocument:
    board_dir = Path(board_dir)
    json_path = board_dir / BOARD_JSON_NAME
    if not json_path.is_file():
        raise FileNotFoundError(f"Missing {BOARD_JSON_NAME} in {board_dir}")
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    doc = BoardDocument.from_dict(raw)
    if not doc.name or doc.name == "Untitled Board":
        folder_title = board_dir.name
        if folder_title.endswith(BOARD_FOLDER_SUFFIX):
            folder_title = folder_title[: -len(BOARD_FOLDER_SUFFIX)]
        if folder_title:
            doc.name = folder_title
    return doc


def save_base_snapshot(board_dir: Path, doc: BoardDocument) -> None:
    p = Path(board_dir) / BASE_BOARD_JSON_NAME
    _atomic_write_text(p, json.dumps(doc.to_dict(), ensure_ascii=False))


def load_base_snapshot(board_dir: Path) -> BoardDocument | None:
    p = Path(board_dir) / BASE_BOARD_JSON_NAME
    if not p.is_file():
        return None
    try:
        return BoardDocument.from_dict(json.loads(p.read_text(encoding="utf-8")))
    except Exception:
        return None


def save_sync_meta(board_dir: Path, meta: dict) -> None:
    p = Path(board_dir) / META_JSON_NAME
    _atomic_write_text(p, json.dumps(meta, indent=2, ensure_ascii=False))


def load_sync_meta(board_dir: Path) -> dict:
    p = Path(board_dir) / META_JSON_NAME
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_conflict_copy(board_dir: Path, doc: BoardDocument, label: str = "conflict") -> Path:
    """Save a timestamped backup JSON inside `conflicts/` so data is never lost."""
    cdir = Path(board_dir) / "conflicts"
    cdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = cdir / f"board_{label}_{stamp}.json"
    dest.write_text(json.dumps(doc.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return dest


def pack_wboard(board_dir: Path, output_wboard_path: Path, doc: BoardDocument | None = None) -> Path:
    """Pack a `.archboard/` folder into a single portable `.wboard` ZIP file."""
    board_dir = Path(board_dir)
    output_path = Path(output_wboard_path)
    if output_path.suffix.lower() != WBOARD_FILE_SUFFIX:
        output_path = output_path.with_suffix(WBOARD_FILE_SUFFIX)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if doc is not None:
        save_board_package(board_dir, doc)
    else:
        doc = load_board_package(board_dir)

    referenced = doc.referenced_asset_hashes()
    store = AssetStore(board_dir)

    tmp_zip = output_path.with_suffix(".wboard.tmp")
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(board_dir / BOARD_JSON_NAME, arcname=BOARD_JSON_NAME)
        thumb = board_dir / THUMBNAIL_NAME
        if thumb.is_file():
            zf.write(thumb, arcname=THUMBNAIL_NAME)
        for digest, asset_path in store.list_assets().items():
            if not referenced or digest in referenced:
                zf.write(asset_path, arcname=f"assets/{asset_path.name}")
    tmp_zip.replace(output_path)
    return output_path


def unpack_wboard(wboard_path: Path, target_parent_dir: Path) -> tuple[Path, BoardDocument]:
    """Extract a `.wboard` ZIP file into a clean `.archboard/` folder."""
    wboard_path = Path(wboard_path)
    target_parent_dir = Path(target_parent_dir)
    target_parent_dir.mkdir(parents=True, exist_ok=True)

    base_name = sanitize_filename(wboard_path.stem)
    dest_dir = target_parent_dir / f"{base_name}{BOARD_FOLDER_SUFFIX}"
    idx = 1
    while dest_dir.exists():
        dest_dir = target_parent_dir / f"{base_name}_{idx}{BOARD_FOLDER_SUFFIX}"
        idx += 1
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(wboard_path, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                rel = Path(member.filename)
                # Guard against zip slip
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                if rel.parts[0] not in (BOARD_JSON_NAME, THUMBNAIL_NAME, "assets"):
                    continue
                out_file = dest_dir / rel
                out_file.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, out_file.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
        doc = load_board_package(dest_dir)
        return dest_dir, doc
    except Exception:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise
