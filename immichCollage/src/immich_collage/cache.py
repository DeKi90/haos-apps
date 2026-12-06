"""The on-disk cache: preview images and one manifest (the day's collages) per day.

Layout under the cache folder::

    images/<asset id>.jpg      previews, shared by all days
    manifests/<YYYY-MM-DD>.json  the collages of that day

Files are written to a temporary name first and renamed, so a crash never leaves a half-written
file that looks valid.
"""

import json
import logging
import os
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_EXTENSIONS = {"image/jpeg": ".jpg", "image/webp": ".webp", "image/png": ".png"}
_TYPES = {ext: media for media, ext in _EXTENSIONS.items()}
_ID = re.compile(r"^[0-9a-fA-F-]{36}$")


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class CacheStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.images = root / "images"
        self.manifests = root / "manifests"

    # -- images --------------------------------------------------------------------------
    def read_image(self, asset_id: str) -> tuple[bytes, str] | None:
        """The cached preview and its media type, or None."""
        if not _ID.match(asset_id):
            return None
        for ext, media in _TYPES.items():
            path = self.images / f"{asset_id}{ext}"
            try:
                return path.read_bytes(), media
            except FileNotFoundError:
                continue
        return None

    def has_image(self, asset_id: str) -> bool:
        return _ID.match(asset_id) is not None and any(
            (self.images / f"{asset_id}{ext}").exists() for ext in _TYPES
        )

    def write_image(self, asset_id: str, data: bytes, media_type: str) -> None:
        if not _ID.match(asset_id):
            raise ValueError(f"not an asset id: {asset_id!r}")
        ext = _EXTENSIONS.get(media_type.split(";")[0].strip().lower(), ".jpg")
        _atomic_write(self.images / f"{asset_id}{ext}", data)

    # -- manifests -----------------------------------------------------------------------
    def _manifest_path(self, day: date) -> Path:
        return self.manifests / f"{day.isoformat()}.json"

    def load_manifest(self, day: date) -> dict[str, Any] | None:
        try:
            return json.loads(self._manifest_path(day).read_text())
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, OSError) as error:
            log.warning("Ignoring unreadable manifest for %s: %s", day, error)
            return None

    def save_manifest(self, day: date, manifest: dict[str, Any]) -> None:
        _atomic_write(self._manifest_path(day), json.dumps(manifest).encode())

    def days(self) -> list[date]:
        found = []
        for path in self.manifests.glob("*.json"):
            try:
                found.append(date.fromisoformat(path.stem))
            except ValueError:
                continue
        return sorted(found)

    def is_complete(self, manifest: dict[str, Any]) -> bool:
        """Every photo of every collage is on disk."""
        return all(
            self.has_image(photo["id"])
            for collage in manifest.get("collages", [])
            for photo in collage["photos"]
        )

    # -- housekeeping --------------------------------------------------------------------
    def collect_garbage(self, keep: set[date]) -> None:
        """Delete manifests of other days and images that no kept manifest uses."""
        for day in self.days():
            if day not in keep:
                self._manifest_path(day).unlink(missing_ok=True)
        wanted: set[str] = set()
        for day in keep:
            manifest = self.load_manifest(day)
            if manifest:
                wanted.update(p["id"] for c in manifest["collages"] for p in c["photos"])
        if not self.images.is_dir():
            return
        removed = 0
        stale = time.time() - 3600
        for path in self.images.iterdir():
            if path.name.startswith("."):  # a download in progress, unless it is old
                if path.stat().st_mtime < stale:
                    path.unlink(missing_ok=True)
                continue
            if path.stem not in wanted:
                path.unlink(missing_ok=True)
                removed += 1
        if removed:
            log.info("Removed %d old cached files", removed)
