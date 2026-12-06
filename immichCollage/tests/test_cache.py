from datetime import date

from immich_collage.cache import CacheStore

from .fake_immich import make_id


def manifest(*asset_ids):
    return {"collages": [{"photos": [{"id": a} for a in asset_ids]}]}


def test_image_roundtrip_and_media_types(tmp_path):
    store = CacheStore(tmp_path)
    a, b = make_id(1), make_id(2)
    assert store.read_image(a) is None and not store.has_image(a)
    store.write_image(a, b"jpeg", "image/jpeg")
    store.write_image(b, b"webp", "image/webp; charset=binary")
    assert store.read_image(a) == (b"jpeg", "image/jpeg")
    assert store.read_image(b) == (b"webp", "image/webp")
    assert store.has_image(a)


def test_rejects_anything_that_is_not_an_asset_id(tmp_path):
    store = CacheStore(tmp_path)
    assert store.read_image("../../etc/passwd") is None
    assert not store.has_image("nope")


def test_no_temporary_files_are_left_behind(tmp_path):
    store = CacheStore(tmp_path)
    store.write_image(make_id(1), b"x", "image/jpeg")
    store.save_manifest(date(2026, 12, 5), manifest(make_id(1)))
    assert not [p for p in tmp_path.rglob("*") if p.name.endswith(".tmp")]


def test_manifest_roundtrip_and_completeness(tmp_path):
    store = CacheStore(tmp_path)
    day = date(2026, 12, 5)
    assert store.load_manifest(day) is None
    store.save_manifest(day, manifest(make_id(1), make_id(2)))
    loaded = store.load_manifest(day)
    assert not store.is_complete(loaded)
    store.write_image(make_id(1), b"x", "image/jpeg")
    assert not store.is_complete(loaded)
    store.write_image(make_id(2), b"x", "image/jpeg")
    assert store.is_complete(loaded)


def test_unreadable_manifest_is_ignored(tmp_path):
    store = CacheStore(tmp_path)
    store.manifests.mkdir(parents=True)
    (store.manifests / "2026-12-05.json").write_text("{broken")
    assert store.load_manifest(date(2026, 12, 5)) is None


def test_garbage_collection_keeps_two_days_and_what_they_use(tmp_path):
    store = CacheStore(tmp_path)
    old, yesterday, today = date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 5)
    for day, ids in [(old, [1, 2]), (yesterday, [2, 3]), (today, [4])]:
        store.save_manifest(day, manifest(*[make_id(i) for i in ids]))
        for i in ids:
            store.write_image(make_id(i), b"x", "image/jpeg")
    store.write_image(make_id(9), b"x", "image/jpeg")  # used by no manifest
    store.collect_garbage({today, yesterday})
    assert store.days() == [yesterday, today]
    kept = {i for i in range(1, 10) if store.has_image(make_id(i))}
    assert kept == {2, 3, 4}
