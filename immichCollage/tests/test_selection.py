import random
from datetime import date

import pytest

from immich_collage.config import Settings
from immich_collage.profiles import Profile
from immich_collage.selection import CollageBuilder, NoCollage, focus_of

from .fake_immich import FakeImmich, make_id

TODAY = date(2026, 12, 5)


def builder(fake, profiles, **overrides):
    settings = Settings("http://immich.test", "key", max_years_ago=6, **overrides)
    return CollageBuilder(fake.client(), settings, profiles, random.Random(1), lambda: TODAY)


async def first(b):
    """One collage of the builder's first profile."""
    return await b.build(b.profiles[0])


def ids(n, start=0):
    return [make_id(start + i) for i in range(n)]


async def test_collage_has_3_to_6_photos_with_focus_and_orientation():
    fake = FakeImmich({None: ids(10)})
    collage = await first(builder(fake, [Profile("all")]))
    assert 3 <= len(collage["photos"]) <= 6
    photo = collage["photos"][0]
    assert photo["ratio"] == pytest.approx(0.75)  # orientation 6 swaps width and height
    assert photo["focus"] == {"x": 50.0, "y": 30.0}  # both faces, no person named
    assert (collage["date_from"], collage["date_to"]) == ("2020-12-04", "2020-12-04") and collage[
        "years_ago"
    ] == TODAY.year - collage["year"]


async def test_no_repeats_until_pool_is_used_up_then_restarts():
    fake = FakeImmich({None: ids(10)})
    b = builder(fake, [Profile("all")], min_years_ago=1)
    b.settings = Settings(b.settings.immich_url, "key", min_years_ago=1, max_years_ago=1)
    one = await first(b)
    two = await first(b)  # 4+ photos are left, so this one is all new
    assert not {p["id"] for p in one["photos"]} & {p["id"] for p in two["photos"]}
    for _ in range(5):  # the pool runs dry, then starts over instead of failing
        await first(b)


async def test_people_any_queries_each_person_separately():
    fake = FakeImmich({"p-anna": ids(4), "p-ben": ids(4, 100)})
    b = builder(fake, [Profile("kids", people=("Anna", "Ben"))])
    await first(b)
    assert {tuple(s["personIds"]) for s in fake.searches} == {("p-anna",), ("p-ben",)}


async def test_people_all_is_one_query():
    fake = FakeImmich({})
    b = builder(fake, [Profile("kids", people=("Anna", "Ben"), people_match="all")])
    with pytest.raises(NoCollage):
        await first(b)
    assert {tuple(s["personIds"]) for s in fake.searches} == {("p-anna", "p-ben")}


async def test_smart_search_endpoint_for_text():
    fake = FakeImmich({None: ids(5)})
    await first(builder(fake, [Profile("beach", search=("beach",))]))
    assert {s["path"] for s in fake.searches} == {"/search/smart"}
    assert all(s["query"] == "beach" and s["type"] == "IMAGE" for s in fake.searches)


async def test_unknown_people_make_the_profile_fail_clearly():
    fake = FakeImmich({None: ids(5)})
    b = builder(fake, [Profile("ghost", people=("Nobody",))])
    with pytest.raises(NoCollage, match="none of its people exist"):
        await first(b)


async def test_widens_window_when_too_few_photos():
    fake = FakeImmich({None: ids(2)})
    with pytest.raises(NoCollage):
        await first(builder(fake, [Profile("all")]))
    days = {s["takenBefore"][:10] for s in fake.searches}
    assert len(days) > 1  # windows of 3, 6 and 12 days were tried


def test_focus_none_without_faces():
    from immich_collage.immich import Asset

    assert focus_of(Asset("x", 1.0, None), frozenset()) is None


async def test_focus_prefers_the_profiles_people():
    fake = FakeImmich({"p-anna": ids(5)})
    collage = await first(builder(fake, [Profile("anna", people=("Anna",))]))
    assert all(p["focus"] == {"x": 20.0, "y": 30.0} for p in collage["photos"])


async def test_several_search_texts_are_separate_smart_searches():
    fake = FakeImmich({None: ids(5)})
    await first(builder(fake, [Profile("n", search=("nature", "beach"))]))
    assert {s["query"] for s in fake.searches} == {"nature", "beach"}


async def test_profile_photo_counts_and_window_override_the_globals():
    fake = FakeImmich({None: ids(20)})
    b = builder(fake, [Profile("big", min_photos=5, max_photos=5, window_days=9)])
    for _ in range(3):
        assert len((await first(b))["photos"]) == 5
    after = {s["takenAfter"] for s in fake.searches}
    assert any(a[5:10] == "11-26" for a in after)  # 5 Dec - 9 days


def test_limits_combine_profile_and_global_values():
    b = builder(FakeImmich({}), [Profile("x")], min_photos=2, max_photos=4)
    assert b.limits(Profile("x")) == (3, 2, 4)
    assert b.limits(Profile("x", min_photos=6)) == (3, 6, 6)
    assert b.limits(Profile("x", max_photos=1)) == (3, 1, 1)
    assert b.limits(Profile("x", window_days=0)) == (0, 2, 4)


async def test_search_top_keeps_only_the_best_results_of_each_search():
    fake = FakeImmich({None: ids(50)})
    b = builder(fake, [Profile("n", search=("beach",), search_top=4)])
    for _ in range(3):
        await first(b)
    pool = [a for pool in b._pools.values() for a in pool]
    assert pool and all(len(p) <= 4 for p in b._pools.values())
    assert len({a.id for a in pool}) <= 4 * len(b._pools)


async def test_search_top_does_not_cut_searches_without_text():
    fake = FakeImmich({None: ids(20)})
    b = builder(fake, [Profile("all", search_top=None)])
    await first(b)
    assert any(len(p) == 20 for p in b._pools.values())


async def test_flagged_photos_are_masked_from_immich_results():
    from datetime import datetime

    from immich_collage.flags import Flags

    fake = FakeImmich({None: ids(8)})
    flags = Flags()
    b = builder(fake, [Profile("a"), Profile("b")])
    b.flags = flags
    profiles = {p.name: p for p in b.profiles}
    shown = set()
    for _ in range(6):
        for name in ("a", "b"):
            shown |= {p["id"] for p in (await b.build(profiles[name]))["photos"]}
    victim = sorted(shown)[0]
    flags.add("ban", victim, None, datetime(2026, 12, 6))
    other = sorted(shown)[1]
    flags.add("exclude", other, "a", datetime(2026, 12, 6))
    b.reset()
    got = {"a": set(), "b": set()}
    for _ in range(8):
        for name in got:
            got[name] |= {p["id"] for p in (await b.build(profiles[name]))["photos"]}
    assert victim not in got["a"] | got["b"]
    assert other not in got["a"]  # excluded from profile a only


async def test_flagged_photos_are_masked_before_search_top_cuts_the_list():
    from datetime import datetime

    from immich_collage.flags import Flags

    fake = FakeImmich({None: ids(20)})
    flags = Flags()
    top = Profile("n", search=("beach",), search_top=5)
    b = builder(fake, [top])
    b.flags = flags
    best = [make_id(i) for i in range(5)]  # the fake returns photos in this order
    for asset_id in best[:2]:
        flags.add("ban", asset_id, None, datetime(2026, 12, 6))
    await b.build(top)
    pool = next(iter(b._pools.values()))
    assert len(pool) == 5  # masked first, so the best 5 usable photos are still there
