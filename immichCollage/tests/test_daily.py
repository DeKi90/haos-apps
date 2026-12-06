import asyncio
import random
from datetime import date, datetime, timedelta

import pytest

from immich_collage.cache import CacheStore
from immich_collage.config import Settings
from immich_collage.daily import (
    MIN_PER_PROFILE,
    DailyBatch,
    cache_day,
    fingerprint,
    next_fetch,
    plan_counts,
)
from immich_collage.profiles import Profile
from immich_collage.selection import CollageBuilder

from .fake_immich import FakeImmich, make_id

NOW = datetime(2026, 12, 6, 10, 0)
COLLAGES = 40


def settings(tmp_path, **overrides):
    return Settings(
        "http://immich.test",
        "key",
        cache_dir=tmp_path / "cache",
        max_years_ago=6,
        **{"daily_collages": COLLAGES, **overrides},
    )


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


def make_batch(tmp_path, fake, profiles=None, clock=None, **overrides):
    st = settings(tmp_path, **overrides)
    profiles = profiles or [Profile("a")]
    client = fake.client()
    clock = clock or Clock()
    builder = CollageBuilder(client, st, profiles, random.Random(1), lambda: clock().date())
    store = CacheStore(st.cache_dir)
    return DailyBatch(builder, client, st, profiles, store, now=clock, rng=random.Random(2))


def thumbnails(fake):
    return [c for c in fake.calls if c.endswith("/thumbnail")]


def test_plan_counts_split_by_weight_with_a_minimum():
    profiles = [Profile("big", weight=3), Profile("small", weight=1)]
    counts = plan_counts(profiles, 200)
    assert counts == {"big": 150, "small": 50}
    assert plan_counts(profiles, 100) == {"big": 75, "small": MIN_PER_PROFILE}
    assert plan_counts([Profile("only")], 10) == {"only": MIN_PER_PROFILE}


def test_the_day_starts_at_the_fetch_time(tmp_path):
    st = settings(tmp_path)  # 04:00
    assert cache_day(datetime(2026, 12, 6, 3, 59), st) == date(2026, 12, 5)
    assert cache_day(datetime(2026, 12, 6, 4, 0), st) == date(2026, 12, 6)
    assert next_fetch(datetime(2026, 12, 6, 3, 0), st) == datetime(2026, 12, 6, 4, 0)
    assert next_fetch(datetime(2026, 12, 6, 4, 0), st) == datetime(2026, 12, 7, 4, 0)
    custom = settings(tmp_path, daily_fetch_time="23:30")
    assert next_fetch(datetime(2026, 12, 6, 10, 0), custom) == datetime(2026, 12, 6, 23, 30)


def test_fingerprint_changes_with_profiles_and_options(tmp_path):
    st = settings(tmp_path)
    base = fingerprint(st, [Profile("a")])
    assert fingerprint(st, [Profile("a")]) == base
    assert fingerprint(st, [Profile("a", search=("x",))]) != base
    assert fingerprint(settings(tmp_path, window_days=9), [Profile("a")]) != base
    assert fingerprint(settings(tmp_path, interval_seconds=5), [Profile("a")]) == base


async def test_builds_the_day_once_and_then_makes_no_immich_calls(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    batch = make_batch(tmp_path, fake)
    await batch.ensure()

    manifest = batch.store.load_manifest(date(2026, 12, 6))
    assert len(manifest["collages"]) == COLLAGES
    assert batch.store.is_complete(manifest) and manifest["fingerprint"] == batch.fingerprint
    photo_ids = {p["id"] for c in manifest["collages"] for p in c["photos"]}
    assert len(thumbnails(fake)) == len(photo_ids)  # every photo fetched exactly once

    calls = len(fake.calls)
    await batch.ensure()
    snapshot = batch.snapshot()
    assert snapshot["complete"] and len(snapshot["collages"]) == COLLAGES
    assert len(fake.calls) == calls  # nothing for the rest of the day


async def test_a_changed_config_rebuilds_the_day(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    await make_batch(tmp_path, fake).ensure()
    calls = len(fake.calls)
    await make_batch(tmp_path, fake).ensure()  # same config, e.g. a restart
    assert len(fake.calls) == calls
    await make_batch(tmp_path, fake, window_days=5).ensure()  # changed option
    assert len(fake.calls) > calls


async def test_a_missing_image_makes_the_cache_incomplete_and_it_is_repaired(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    batch = make_batch(tmp_path, fake)
    await batch.ensure()
    victim = batch.store.load_manifest(date(2026, 12, 6))["collages"][0]["photos"][0]["id"]
    next(batch.store.images.glob(f"{victim}.*")).unlink()
    assert "collages" not in batch.snapshot()  # incomplete: not served
    await batch.ensure()
    assert batch.snapshot()["complete"]


async def test_nothing_is_fetched_between_midnight_and_the_fetch_time(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    clock = Clock(datetime(2026, 12, 6, 10, 0))
    batch = make_batch(tmp_path, fake, clock=clock)
    await batch.ensure()
    calls = len(fake.calls)
    clock.now = datetime(2026, 12, 7, 2, 0)  # after midnight, before 04:00
    await batch.ensure()
    assert len(fake.calls) == calls and batch.snapshot()["complete"]
    clock.now = datetime(2026, 12, 7, 4, 0)
    await batch.ensure()
    assert len(fake.calls) > calls
    assert batch.store.days() == [date(2026, 12, 6), date(2026, 12, 7)]


async def test_old_days_are_deleted_after_two_days(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    clock = Clock()
    batch = make_batch(tmp_path, fake, clock=clock)
    for _ in range(3):
        await batch.ensure()
        clock.now += timedelta(days=1)
    assert batch.store.days() == [date(2026, 12, 7), date(2026, 12, 8)]


async def test_a_failed_batch_falls_back_to_yesterday_then_recovers(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    clock = Clock()
    batch = make_batch(tmp_path, fake, clock=clock)
    await batch.ensure()
    clock.now += timedelta(days=1)
    fake.fail = True
    with pytest.raises(Exception, match="Immich"):
        await batch.ensure()
    snapshot = batch.snapshot()
    assert snapshot["stale"] and snapshot["complete"] and snapshot["day"] == "2026-12-06"
    fake.fail = False
    await batch.ensure()
    assert not batch.snapshot()["stale"] and batch.snapshot()["day"] == "2026-12-07"


async def test_a_failed_first_build_reports_the_error(tmp_path):
    fake = FakeImmich({})
    fake.fail = True
    batch = make_batch(tmp_path, fake)
    with pytest.raises(Exception, match="Immich"):
        await batch.ensure()
    snapshot = batch.snapshot()
    assert "collages" not in snapshot and "Immich" in snapshot["error"]


async def test_run_forever_builds_then_sleeps_until_the_next_fetch_time(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    slept = []

    async def sleep(seconds):
        slept.append(seconds)
        raise asyncio.CancelledError

    batch = make_batch(tmp_path, fake)
    batch.sleep = sleep
    with pytest.raises(asyncio.CancelledError):
        await batch.run_forever()
    assert batch.snapshot()["complete"]
    expected = (datetime(2026, 12, 7, 4, 0) - NOW).total_seconds() + 5
    assert slept == [expected]


async def test_run_forever_retries_after_a_failure(tmp_path):
    fake = FakeImmich({})
    fake.fail = True
    slept = []

    async def sleep(seconds):
        slept.append(seconds)
        raise asyncio.CancelledError

    batch = make_batch(tmp_path, fake)
    batch.sleep = sleep
    with pytest.raises(asyncio.CancelledError):
        await batch.run_forever()
    assert slept == [3600]


async def test_photos_that_cannot_be_downloaded_are_dropped(tmp_path):
    import uuid

    import httpx

    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    original = fake.handler
    unlucky = set()

    def handler(request):
        if request.url.path.endswith("/thumbnail"):
            asset_id = request.url.path.split("/")[-2]
            if uuid.UUID(asset_id).int % 5 == 0:
                unlucky.add(asset_id)
                return httpx.Response(500)
        return original(request)

    fake.handler = handler
    batch = make_batch(tmp_path, fake)
    await batch.ensure()
    manifest = batch.store.load_manifest(date(2026, 12, 6))
    shown = {p["id"] for c in manifest["collages"] for p in c["photos"]}
    assert unlucky and not shown & unlucky  # failed downloads never reach the manifest
    assert shown and batch.store.is_complete(manifest)


def photo_ids(manifest, profile=None):
    return {
        p["id"]
        for c in manifest["collages"]
        if profile is None or c["profile"] == profile
        for p in c["photos"]
    }


async def two_profile_batch(tmp_path, clock=None):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    batch = make_batch(tmp_path, fake, profiles=[Profile("a"), Profile("b")], clock=clock)
    await batch.ensure()
    return batch, fake


async def test_banning_a_photo_removes_it_from_every_collage_and_the_cache(tmp_path):
    batch, fake = await two_profile_batch(tmp_path)
    day = date(2026, 12, 6)
    before = batch.store.load_manifest(day)
    victim = sorted(photo_ids(before))[0]
    old_version = batch.snapshot()["version"]

    result = batch.flag("ban", victim, "a")

    after = batch.store.load_manifest(day)
    assert result["added"] and result["removed"] >= 1
    assert victim not in photo_ids(after)
    assert not batch.store.has_image(victim)  # no longer used, so removed from the disk
    assert batch.snapshot()["version"] != old_version  # displays notice the change
    assert batch.snapshot()["complete"]
    assert all(c["photos"] for c in after["collages"])  # a collage left empty is dropped
    assert batch.flags.blocked("anything", victim)


async def test_exclude_only_removes_the_photo_from_that_profile(tmp_path):
    batch, _ = await two_profile_batch(tmp_path)
    day = date(2026, 12, 6)
    manifest = batch.store.load_manifest(day)
    shared = sorted(photo_ids(manifest, "a") & photo_ids(manifest, "b"))
    assert shared, "the fake library is small enough that both profiles use some of the same photos"
    victim = shared[0]
    batch.flag("exclude", victim, "A")  # the profile's spelling does not matter
    after = batch.store.load_manifest(day)
    assert victim not in photo_ids(after, "a") and victim in photo_ids(after, "b")
    assert batch.store.has_image(victim)  # profile b still uses it
    assert batch.flags.entries[-1]["profile"] == "a"


async def test_flagging_also_cleans_yesterdays_set(tmp_path):
    clock = Clock()
    batch, _ = await two_profile_batch(tmp_path, clock)
    old = batch.store.load_manifest(date(2026, 12, 6))
    victim = sorted(photo_ids(old))[0]
    clock.now += timedelta(days=1)
    await batch.ensure()
    batch.flag("ban", victim, None)
    assert victim not in photo_ids(batch.store.load_manifest(date(2026, 12, 6)))
    assert victim not in photo_ids(batch.store.load_manifest(date(2026, 12, 7)))


async def test_flag_validation_and_repeats(tmp_path):
    from immich_collage.flags import FlagsError

    batch, _ = await two_profile_batch(tmp_path)
    victim = sorted(photo_ids(batch.store.load_manifest(date(2026, 12, 6))))[0]
    with pytest.raises(FlagsError, match="unknown profile"):
        batch.flag("exclude", victim, "nope")
    with pytest.raises(FlagsError):
        batch.flag("exclude", victim, None)
    assert batch.flag("ban", victim, None)["added"]
    again = batch.flag("ban", victim, None)
    assert not again["added"] and again["removed"] == 0


async def test_a_photo_flagged_during_the_batch_does_not_reach_the_manifest(tmp_path):
    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    batch = make_batch(tmp_path, fake)
    flagged = []
    original = batch._fetch_photos

    async def fetch(photos):
        if len(flagged) == 0 and batch.done == 3:  # somebody flags a photo mid-build
            flagged.append(photos[0]["id"])
            batch.flags.add("ban", photos[0]["id"], None, batch.now())
        return await original(photos)

    batch._fetch_photos = fetch
    await batch.ensure()
    assert flagged
    assert flagged[0] not in photo_ids(batch.store.load_manifest(date(2026, 12, 6)))


async def test_flags_removed_by_hand_are_used_at_the_next_fetch(tmp_path):
    import os

    fake = FakeImmich({None: [make_id(i) for i in range(12)]})
    st = settings(tmp_path)
    flags_path = tmp_path / "flags.json"
    from immich_collage.flags import Flags

    flags = Flags(flags_path)
    batch = make_batch(tmp_path, fake)
    batch.flags = flags
    batch.builder.flags = flags
    flags.add("ban", make_id(5), None, NOW)
    flags_path.write_text('{"flags": []}')
    os.utime(flags_path, (3, 3))
    await batch.ensure()  # the batch re-reads the file first
    assert not flags.blocked("a", make_id(5))
    assert st.flags_file.name == "flags.json"
