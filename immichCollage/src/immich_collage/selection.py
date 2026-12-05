"""Choosing photos for a collage: the 'on this day' window, profiles, no repeats."""

import asyncio
import logging
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from .config import Settings
from .immich import Asset, ImmichClient, ImmichError
from .profiles import Profile

log = logging.getLogger(__name__)

WIDEN_FACTORS = (1, 2, 4)  # window = window_days * factor, tried in this order
_CONCURRENCY = 5


class NoCollage(Exception):
    pass


def window_for_year(today: date, year: int, days: int) -> tuple[datetime, datetime]:
    """The ±``days`` window around today's month/day in ``year`` (29 Feb -> 28 Feb)."""
    try:
        center = date(year, today.month, today.day)
    except ValueError:
        center = date(year, 2, 28)
    start = datetime.combine(center - timedelta(days=days), time.min, UTC)
    end = datetime.combine(center + timedelta(days=days), time.max, UTC)
    return start, end


def focus_of(asset: Asset, person_ids: frozenset[str]) -> dict[str, float] | None:
    """Centre of the faces (of the profile's people if known) in percent of the photo."""
    faces = [f for f in asset.faces if f.person_id in person_ids] or list(asset.faces)
    if not faces:
        return None
    x1 = min(f.x1 / f.image_width for f in faces)
    x2 = max(f.x2 / f.image_width for f in faces)
    y1 = min(f.y1 / f.image_height for f in faces)
    y2 = max(f.y2 / f.image_height for f in faces)
    return {"x": round((x1 + x2) * 50, 1), "y": round((y1 + y2) * 50, 1)}


@dataclass
class _Resolved:
    person_ids: list[str]
    tag_ids: list[str]


@dataclass
class CollageBuilder:
    client: ImmichClient
    settings: Settings
    profiles: list[Profile]
    rng: random.Random = field(default_factory=random.Random)
    today: Callable[[], date] = date.today

    def __post_init__(self) -> None:
        self._schedule = [p for p in self.profiles for _ in range(p.weight)]
        self._turn = 0
        self._day = self.today()
        self._resolved: dict[str, _Resolved] = {}
        self._pools: dict[tuple[str, int, int], list[Asset]] = {}
        self._seen: dict[str, set[str]] = {}
        self._sem = asyncio.Semaphore(_CONCURRENCY)
        self._names: dict[str, str] | None = None
        self._tag_names: dict[str, str] | None = None

    # -- profiles ------------------------------------------------------------------------
    def profile_named(self, name: str) -> Profile | None:
        return next((p for p in self.profiles if p.name.lower() == name.lower()), None)

    async def next_collage(self, pinned: str | None = None) -> dict:
        """The next collage: ``pinned`` profile, or the next one in the weighted rotation."""
        self._roll_over()
        if pinned:
            profile = self.profile_named(pinned)
            if profile is None:
                raise NoCollage(f"Unknown profile '{pinned}'")
            return await self.build(profile)
        errors: list[str] = []
        for _ in range(len(self._schedule)):
            profile = self._schedule[self._turn % len(self._schedule)]
            self._turn += 1
            try:
                return await self.build(profile)
            except NoCollage as error:
                errors.append(str(error))
        raise NoCollage("; ".join(dict.fromkeys(errors)) or "No profiles")

    def _roll_over(self) -> None:
        if self.today() != self._day:
            self._day = self.today()
            self._pools.clear()
            self._seen.clear()

    async def _resolve(self, profile: Profile) -> _Resolved:
        cached = self._resolved.get(profile.name)
        if cached:
            return cached
        person_ids: list[str] = []
        if profile.people:
            if self._names is None:
                self._names = await self.client.people()
            for name in profile.people:
                found = self._names.get(name.lower())
                if found:
                    person_ids.append(found)
                else:
                    log.warning("Profile '%s': no person named '%s' in Immich", profile.name, name)
            if not person_ids:
                raise NoCollage(f"Profile '{profile.name}': none of its people exist in Immich")
        tag_ids: list[str] = []
        if profile.tags:
            if self._tag_names is None:
                self._tag_names = await self.client.tags()
            for name in profile.tags:
                found = self._tag_names.get(name.lower())
                if found:
                    tag_ids.append(found)
                else:
                    log.warning("Profile '%s': no tag named '%s' in Immich", profile.name, name)
            if not tag_ids:
                raise NoCollage(f"Profile '{profile.name}': none of its tags exist in Immich")
        resolved = _Resolved(person_ids, tag_ids)
        self._resolved[profile.name] = resolved
        return resolved

    # -- pools ---------------------------------------------------------------------------
    async def _pool(self, profile: Profile, resolved: _Resolved, year: int, days: int):
        key = (profile.name, year, days)
        if key in self._pools:
            return self._pools[key]
        after, before = window_for_year(self._day, year, days)
        common = dict(
            tag_ids=resolved.tag_ids, city=profile.city, state=profile.state,
            country=profile.country, favorites=profile.favorites,
        )  # fmt: skip
        if resolved.person_ids and profile.people_match == "any":
            # Immich matches all given people together, so "any" is one query per person.
            people_queries = [[pid] for pid in resolved.person_ids]
        else:
            people_queries = [resolved.person_ids]
        texts = profile.search or ("",)  # any of the search texts: one smart search each
        queries = [(ids, text) for ids in people_queries for text in texts]

        async def run(ids: list[str], text: str) -> list[Asset]:
            async with self._sem:
                found = await self.client.search(after, before, person_ids=ids, text=text, **common)
                # Smart search returns results best match first, whether or not anything fits.
                return found[: profile.search_top] if text and profile.search_top else found

        found = await asyncio.gather(*(run(ids, text) for ids, text in queries))
        unique = {a.id: a for assets in found for a in assets}
        self._pools[key] = list(unique.values())
        return self._pools[key]

    def limits(self, profile: Profile) -> tuple[int, int, int]:
        """(window days, fewest photos, most photos): the profile's values, else the global ones."""
        days = self.settings.window_days if profile.window_days is None else profile.window_days
        low, high = profile.min_photos, profile.max_photos
        if low is None and high is None:
            low, high = self.settings.min_photos, self.settings.max_photos
        elif low is None:
            low = min(self.settings.min_photos, high)
        elif high is None:
            high = max(self.settings.max_photos, low)
        return days, low, max(low, high)

    # -- building ------------------------------------------------------------------------
    async def build(self, profile: Profile) -> dict:
        resolved = await self._resolve(profile)
        seen = self._seen.setdefault(profile.name, set())
        window_days, min_photos, _ = self.limits(profile)
        years = range(
            self._day.year - self.settings.min_years_ago,
            self._day.year - self.settings.max_years_ago - 1,
            -1,
        )
        for attempt in range(2):
            used_up = False  # photos exist, but all were shown already
            for factor in WIDEN_FACTORS:
                days = window_days * factor
                pools = await asyncio.gather(
                    *(self._pool(profile, resolved, y, days) for y in years)
                )
                fresh = {
                    y: [a for a in pool if a.id not in seen]
                    for y, pool in zip(years, pools, strict=True)
                }
                eligible = {y: p for y, p in fresh.items() if len(p) >= min_photos}
                if eligible:
                    return await self._collage(profile, resolved, eligible, seen)
                used_up = used_up or any(len(pool) >= min_photos for pool in pools)
                if window_days == 0:
                    break
            if attempt == 0 and used_up:
                seen.clear()  # everything shown once: start over
            else:
                break
        raise NoCollage(f"Profile '{profile.name}': too few matching photos for today")

    async def _collage(
        self, profile: Profile, resolved: _Resolved, eligible: dict[int, list[Asset]], seen: set
    ) -> dict:
        years = list(eligible)
        year = self.rng.choices(years, weights=[len(eligible[y]) for y in years])[0]
        pool = eligible[year]
        _, low, high = self.limits(profile)
        count = self.rng.randint(low, min(high, len(pool)))
        chosen = self.rng.sample(pool, count)
        seen.update(a.id for a in chosen)
        detailed = await asyncio.gather(*(self._detail(a) for a in chosen))
        person_ids = frozenset(resolved.person_ids)
        photos = [
            {
                "id": a.id,
                "url": f"api/asset/{a.id}/preview",
                "ratio": round(a.ratio, 4),
                "focus": focus_of(a, person_ids),
            }
            for a in detailed
        ]
        dates = [a.taken for a in detailed if a.taken]
        return {
            "profile": profile.name,
            "year": year,
            "years_ago": self._day.year - year,
            "date_from": min(dates).date().isoformat() if dates else None,
            "date_to": max(dates).date().isoformat() if dates else None,
            "photos": photos,
        }

    async def _detail(self, asset: Asset) -> Asset:
        """Faces and the real orientation come from the single-asset endpoint."""
        async with self._sem:
            try:
                return await self.client.asset(asset.id)
            except ImmichError as error:
                log.warning("No details for %s: %s", asset.id, error)
                return asset
