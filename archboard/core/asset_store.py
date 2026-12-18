"""SHA-256 content-addressed asset store inside a board package (`assets/`)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class AssetStore:
    """Manages content-addressed binary assets (images, PDFs) in `<board_dir>/assets/`."""

    def __init__(self, board_dir: Path) -> None:
        self.board_dir = Path(board_dir)
        self.assets_dir = self.board_dir / "assets"
        self.assets_dir.mkdir(parents=True, exist_ok=True)

    def ingest_file(self, src_path: Path) -> tuple[str, Path]:
        """Copy file into `assets/<sha256><ext>` if not already present. Returns (hash, dest_path)."""
        src = Path(src_path)
        ext = src.suffix.lower() or ".bin"
        digest = sha256_file(src)
        dest = self.assets_dir / f"{digest}{ext}"
        if not dest.is_file():
            tmp = dest.with_suffix(dest.suffix + ".tmp")
            shutil.copy2(src, tmp)
            tmp.replace(dest)
        return digest, dest

    def ingest_bytes(self, data: bytes, ext: str = ".png") -> tuple[str, Path]:
        """Store raw bytes (e.g. clipboard image) into `assets/<sha256><ext>`."""
        clean_ext = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
        digest = sha256_bytes(data)
        dest = self.assets_dir / f"{digest}{clean_ext}"
        if not dest.is_file():
            tmp = dest.with_suffix(dest.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(dest)
        return digest, dest

    def resolve(self, asset_hash: str) -> Path | None:
        """Locate the local file matching `asset_hash` regardless of extension."""
        if not asset_hash:
            return None
        for p in self.assets_dir.glob(f"{asset_hash}.*"):
            if p.is_file() and not p.name.endswith(".tmp"):
                return p
        exact = self.assets_dir / asset_hash
        return exact if exact.is_file() else None

    def list_assets(self) -> dict[str, Path]:
        """Return mapping of asset_hash -> local Path for all stored assets."""
        result: dict[str, Path] = {}
        if not self.assets_dir.is_dir():
            return result
        for p in self.assets_dir.iterdir():
            if p.is_file() and not p.name.endswith(".tmp"):
                result[p.stem] = p
        return result

    def copy_assets_from(self, other: "AssetStore", hashes: set[str] | None = None) -> list[str]:
        """Copy missing assets from another AssetStore (used for cross-tab paste / merge)."""
        copied: list[str] = []
        source_map = other.list_assets()
        for digest, src_path in source_map.items():
            if hashes is not None and digest not in hashes:
                continue
            dest = self.assets_dir / src_path.name
            if not dest.is_file():
                shutil.copy2(src_path, dest)
                copied.append(digest)
        return copied
