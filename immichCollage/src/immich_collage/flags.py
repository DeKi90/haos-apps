"""Photos the viewer flagged on the info screen, kept in a readable ``flags.json``.

Two kinds of flag:

- ``ban`` (red cross): never show this photo, in any profile.
- ``exclude`` (question mark): this photo is a strange match for one profile; that profile never
  uses it again, other profiles still may.

To undo a flag, delete its entry from the file; the change is picked up at the next daily fetch.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

KINDS = ("ban", "exclude")


class FlagsError(Exception):
    pass


class Flags:
    """The flagged photos. With ``path=None`` they are only kept in memory (tests)."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.entries: list[dict[str, Any]] = []
        self._banned: set[str] = set()
        self._excluded: set[tuple[str, str]] = set()
        self._mtime: float | None = None
        self._broken: str | None = None  # why the file can't be read, if it can't
        self.reload()

    # -- reading -------------------------------------------------------------------------
    def reload(self) -> None:
        """Read the file. A file that can't be read keeps what was loaded before."""
        if self.path is None:
            return
        try:
            self._mtime = self.path.stat().st_mtime
        except FileNotFoundError:
            self._set([])
            self._mtime = None
            self._broken = None
            return
        try:
            data = json.loads(self.path.read_text())
            entries = data["flags"] if isinstance(data, dict) else data
            self._set([self._clean(e) for e in entries])
        except (OSError, ValueError, KeyError, TypeError) as error:
            self._broken = str(error)
            log.error("Cannot read %s, keeping the flags loaded before: %s", self.path, error)
            return
        self._broken = None

    def reload_if_changed(self) -> None:
        """Pick up edits made by hand (e.g. removing an entry to undo it)."""
        if self.path is None:
            return
        try:
            mtime = self.path.stat().st_mtime
        except FileNotFoundError:
            mtime = None
        if mtime != self._mtime:
            self.reload()

    @staticmethod
    def _clean(entry: dict[str, Any]) -> dict[str, Any]:
        kind, asset_id = entry["kind"], entry["id"]
        if kind not in KINDS or not isinstance(asset_id, str):
            raise ValueError(f"bad flag: {entry}")
        if kind == "exclude" and not entry.get("profile"):
            raise ValueError(f"an exclude flag needs a profile: {entry}")
        return entry

    def _set(self, entries: list[dict[str, Any]]) -> None:
        self.entries = entries
        self._banned = {e["id"] for e in entries if e["kind"] == "ban"}
        self._excluded = {
            (str(e["profile"]).lower(), e["id"]) for e in entries if e["kind"] == "exclude"
        }

    def blocked(self, profile: str, asset_id: str) -> bool:
        """Is this photo not to be used for this profile?"""
        return asset_id in self._banned or (profile.lower(), asset_id) in self._excluded

    # -- writing -------------------------------------------------------------------------
    def add(self, kind: str, asset_id: str, profile: str | None, now: datetime) -> bool:
        """Flag a photo. Returns False if it was already flagged that way."""
        if kind not in KINDS:
            raise FlagsError(f"unknown kind '{kind}'")
        if kind == "exclude" and not profile:
            raise FlagsError("an exclude flag needs a profile")
        self.reload_if_changed()
        if self._broken:
            # Never overwrite a file somebody edited into something unreadable.
            raise FlagsError(f"{self.path} is not valid ({self._broken}); fix or delete it")
        if (kind == "ban" and asset_id in self._banned) or (
            kind == "exclude" and (str(profile).lower(), asset_id) in self._excluded
        ):
            return False
        entry: dict[str, Any] = {"kind": kind, "id": asset_id}
        if profile:
            entry["profile"] = profile
        entry["at"] = now.isoformat(timespec="seconds")
        self._set([*self.entries, entry])
        self._save()
        return True

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.tmp")
        tmp.write_text(json.dumps({"flags": self.entries}, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)
        self._mtime = self.path.stat().st_mtime
