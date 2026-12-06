"""The daily batch: build the day's collages and fetch their photos from Immich in one go.

During the rest of the day everything is served from the cache folder, so the machine that holds
the photos (and its disks) is only needed once a day.

The "day" of the cache starts at ``daily_fetch_time``, not at midnight: at 02:00 the previous
day's set is still the current one, so nothing is fetched before the scheduled time.
"""

import asyncio
import dataclasses
import hashlib
import json
import logging
import random
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Any

from .cache import CacheStore
from .config import Settings
from .flags import Flags, FlagsError
from .immich import ImmichClient, ImmichError
from .profiles import Profile
from .selection import CollageBuilder, NoCollage

log = logging.getLogger(__name__)

MIN_PER_PROFILE = 30  # a pinned profile should not run dry quickly
DOWNLOADS = 3  # at a time: gentle on the machine that wakes up for it
RETRY_SECONDS = 3600
PARTIAL_MIN = 5  # collages ready before a build in progress is shown


def plan_counts(profiles: list[Profile], total: int) -> dict[str, int]:
    """Collages per profile: ``total`` split by weight, at least MIN_PER_PROFILE each."""
    weights = sum(p.weight for p in profiles)
    return {p.name: max(MIN_PER_PROFILE, round(total * p.weight / weights)) for p in profiles}


def cache_day(now: datetime, settings: Settings) -> date:
    """The day a moment belongs to; days start at the fetch time."""
    fetch = settings.fetch_time
    return (now - timedelta(hours=fetch.hour, minutes=fetch.minute)).date()


def next_fetch(now: datetime, settings: Settings) -> datetime:
    """The next moment the daily batch is due."""
    due = datetime.combine(now.date(), settings.fetch_time)
    return due if due > now else due + timedelta(days=1)


def fingerprint(settings: Settings, profiles: list[Profile]) -> str:
    """Identifies everything that decides which collages are built; changes invalidate a cache."""
    relevant = {
        "immich": settings.immich_url,
        "window_days": settings.window_days,
        "min_photos": settings.min_photos,
        "max_photos": settings.max_photos,
        "min_years_ago": settings.min_years_ago,
        "max_years_ago": settings.max_years_ago,
        "daily_collages": settings.daily_collages,
        "profiles": [dataclasses.asdict(p) for p in profiles],
    }
    return hashlib.sha256(json.dumps(relevant, sort_keys=True).encode()).hexdigest()[:16]


class DailyBatch:
    def __init__(
        self,
        builder: CollageBuilder,
        client: ImmichClient,
        settings: Settings,
        profiles: list[Profile],
        store: CacheStore,
        now: Callable[[], datetime] = datetime.now,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: random.Random | None = None,
        flags: Flags | None = None,
    ) -> None:
        self.flags = flags if flags is not None else builder.flags
        self.builder, self.client, self.settings = builder, client, settings
        self.profiles, self.store = profiles, store
        self.now, self.sleep = now, sleep
        self.rng = rng or random.Random()
        self.fingerprint = fingerprint(settings, profiles)
        self.building = False
        self.done = 0
        self.total = 0
        self.error: str | None = None
        self.failed_at: datetime | None = None
        self._partial: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None

    # -- what is cached ------------------------------------------------------------------
    def current_day(self) -> date:
        return cache_day(self.now(), self.settings)

    def _valid(self, day: date) -> dict[str, Any] | None:
        manifest = self.store.load_manifest(day)
        if (
            manifest
            and manifest.get("fingerprint") == self.fingerprint
            and self.store.is_complete(manifest)
        ):
            return manifest
        return None

    def snapshot(self) -> dict[str, Any]:
        """What the page should show now: the day's set, a partial one, or a status."""
        day = self.current_day()
        manifest = self._valid(day)
        if manifest:
            return {**manifest, "complete": True, "stale": False}
        if self.building and len(self._partial) >= PARTIAL_MIN:
            version = f"partial-{self.fingerprint}-{len(self._partial)}"
            return {
                "version": version, "day": day.isoformat(), "complete": False, "stale": False,
                "collages": list(self._partial),
            }  # fmt: skip
        if self.error and not self.building:
            older = self._valid(day - timedelta(days=1))
            if older:  # today's batch failed: yesterday's set beats a blank screen
                return {**older, "complete": True, "stale": True}
        return {"building": self.building, "done": self.done, "total": self.total,
                "error": self.error}  # fmt: skip

    # -- building ------------------------------------------------------------------------
    def start_if_needed(self) -> None:
        """Start a build in the background if today's set is missing (and none is running)."""
        if self.building or self._valid(self.current_day()):
            return
        if self.failed_at and self.now() - self.failed_at < timedelta(minutes=10):
            return  # a failed attempt is retried by the scheduler, not on every request
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._safe_ensure())

    async def _safe_ensure(self) -> None:
        try:
            await self.ensure()
        except Exception as error:  # noqa: BLE001 - report it, retry later
            self.error = str(error) or error.__class__.__name__
            self.failed_at = self.now()
            log.error("Daily batch failed: %s", self.error)

    async def ensure(self) -> None:
        """Make sure the current day's set is cached; build it if it is not."""
        async with self._lock:
            day = self.current_day()
            if self._valid(day):
                return
            await self._build(day)

    async def _build(self, day: date) -> None:
        self.building, self.error, self.done = True, None, 0
        self._partial = []
        self.total = sum(plan_counts(self.profiles, self.settings.daily_collages).values())
        log.info("Building %d collages for %s", self.total, day)
        try:
            self.flags.reload_if_changed()  # flags removed by hand are unmasked now
            self.builder.reset()
            collages: list[dict[str, Any]] = []
            for profile in self.profiles:
                count = plan_counts(self.profiles, self.settings.daily_collages)[profile.name]
                collages += await self._collages_for(profile, count)
            self.flags.reload_if_changed()
            collages = self._strip(collages)  # photos flagged while the batch was running
            if not collages:
                raise NoCollage("No profile found enough matching photos")
            self.rng.shuffle(collages)
            built = self.now().isoformat(timespec="seconds")
            version = hashlib.sha256(f"{self.fingerprint}{built}".encode()).hexdigest()[:12]
            self.store.save_manifest(
                day,
                {"version": version, "day": day.isoformat(), "fingerprint": self.fingerprint,
                 "built_at": built, "collages": collages},
            )  # fmt: skip
            self.store.collect_garbage({day, day - timedelta(days=1)})
            self.failed_at = None
            log.info("Cached %d collages for %s", len(collages), day)
        except Exception as error:
            self.error = str(error) or error.__class__.__name__
            self.failed_at = self.now()
            raise
        finally:
            self.building = False
            self._partial = []

    async def _collages_for(self, profile: Profile, count: int) -> list[dict[str, Any]]:
        made: list[dict[str, Any]] = []
        _, low, _ = self.builder.limits(profile)
        for _ in range(count):
            try:
                collage = await self.builder.build(profile)
            except NoCollage as error:
                log.warning("%s", error)
                break
            collage["photos"] = await self._fetch_photos(collage["photos"])
            self.done += 1
            if len(collage["photos"]) >= low:
                made.append(collage)
                self._partial.append(collage)
        return made

    async def _fetch_photos(self, photos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Download the missing previews; photos that can't be fetched are dropped."""
        sem = asyncio.Semaphore(DOWNLOADS)

        async def fetch(photo: dict[str, Any]) -> dict[str, Any] | None:
            if self.store.has_image(photo["id"]):
                return photo
            async with sem:
                try:
                    data, media_type = await self.client.preview(photo["id"])
                except ImmichError as error:
                    log.warning("Skipping photo %s: %s", photo["id"], error)
                    return None
            self.store.write_image(photo["id"], data, media_type)
            return photo

        return [p for p in await asyncio.gather(*(fetch(p) for p in photos)) if p]

    # -- flags ---------------------------------------------------------------------------
    def _strip(self, collages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The collages without flagged photos; one left with no photo at all is dropped."""
        kept = []
        for collage in collages:
            photos = [
                p for p in collage["photos"] if not self.flags.blocked(collage["profile"], p["id"])
            ]
            if photos:
                kept.append({**collage, "photos": photos})
        return kept

    def flag(self, kind: str, asset_id: str, profile: str | None) -> dict[str, Any]:
        """Flag a photo: remember it, and remove it from the cached collages right away.

        The next fetch from Immich masks it too (see ``CollageBuilder``).
        """
        match = next(
            (p.name for p in self.profiles if p.name.lower() == (profile or "").lower()), None
        )
        if kind == "exclude" and match is None:
            raise FlagsError(f"unknown profile '{profile}'")
        profile = match or profile  # the profile's own spelling
        added = self.flags.add(kind, asset_id, profile, self.now())
        changed = 0
        day = self.current_day()
        for d in (day, day - timedelta(days=1)):
            manifest = self.store.load_manifest(d)
            if not manifest:
                continue
            before = sum(len(c["photos"]) for c in manifest["collages"])
            manifest["collages"] = self._strip(manifest["collages"])
            after = sum(len(c["photos"]) for c in manifest["collages"])
            if after != before:
                changed += before - after
                manifest["version"] = hashlib.sha256(
                    f"{manifest['version']}{kind}{asset_id}".encode()
                ).hexdigest()[:12]
                self.store.save_manifest(d, manifest)
        if changed:
            self.store.collect_garbage({day, day - timedelta(days=1)})
        return {"added": added, "removed": changed, "version": self.snapshot().get("version")}

    # -- scheduling ----------------------------------------------------------------------
    async def run_forever(self) -> None:
        """At startup make sure today's set exists, then rebuild every day at the fetch time."""
        while True:
            try:
                await self.ensure()
            except Exception as error:  # noqa: BLE001
                self.error = str(error) or error.__class__.__name__
                self.failed_at = self.now()
                log.error("Daily batch failed, retrying in an hour: %s", self.error)
                await self.sleep(RETRY_SECONDS)
                continue
            wait = (next_fetch(self.now(), self.settings) - self.now()).total_seconds()
            log.info("Next fetch from Immich in %.1f hours", wait / 3600)
            await self.sleep(wait + 5)
