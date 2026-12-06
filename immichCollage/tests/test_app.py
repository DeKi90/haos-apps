import httpx
from fastapi.testclient import TestClient

from immich_collage.app import create_app
from immich_collage.config import Settings

from .fake_immich import FakeImmich, make_id


def make_app(tmp_path, allowed=(), fake=None):
    fake = fake or FakeImmich({None: [make_id(i) for i in range(12)]})
    settings = Settings(
        "http://immich.test",
        "key",
        profiles_file=tmp_path / "p.yaml",
        cache_dir=tmp_path / "cache",
        flags_file=tmp_path / "flags.json",
        max_years_ago=6,
        daily_collages=30,
        manual_pause_seconds=90,
        nav_zone_percent=20,
        interval_seconds=20,
        allowed_clients=allowed,
    )
    return create_app(settings, fake.client(), run_scheduler=False), fake


def thumbnails(fake):
    return [c for c in fake.calls if c.endswith("/thumbnail")]


async def test_day_endpoint_serves_the_cached_day_without_calling_immich(tmp_path):
    app, fake = make_app(tmp_path)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://t") as http,
    ):
        await app.state.batch.ensure()
        calls = len(fake.calls)

        day = (await http.get("/api/day")).json()
        assert day["complete"] and len(day["collages"]) == 30
        photo = day["collages"][0]["photos"][0]
        assert not photo["url"].startswith("/")  # relative: must work behind ingress

        again = (await http.get("/api/day", params={"have": day["version"]})).json()
        assert again == {"unchanged": True, "version": day["version"]}

        image = await http.get("/" + photo["url"])
        assert image.content == b"JPEG" and image.headers["content-type"] == "image/jpeg"
        assert len(fake.calls) == calls  # all of that came from the cache folder


async def test_day_endpoint_reports_progress_and_starts_a_build_when_empty(tmp_path):
    app, fake = make_app(tmp_path)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://t") as http,
    ):
        first = await http.get("/api/day")
        assert first.status_code == 202 and set(first.json()) >= {"building", "done", "total"}
        await app.state.batch._task  # the build the request started
        assert (await http.get("/api/day")).json()["complete"]


async def test_a_missing_preview_is_fetched_once_and_then_kept(tmp_path):
    app, fake = make_app(tmp_path)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://t") as http,
    ):
        url = f"/api/asset/{make_id(999)}/preview"
        assert (await http.get(url)).content == b"JPEG"
        assert (await http.get(url)).content == b"JPEG"
        assert len(thumbnails(fake)) == 1


def test_config_page_and_validation(tmp_path):
    app, _ = make_app(tmp_path)
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        page = client.get("/")
        assert page.status_code == 200 and 'href="static/style.css"' in page.text
        assert client.get("/static/app.js").status_code == 200
        config = client.get("/api/config").json()
        assert config["profiles"] == ["all"]
        assert config["interval"] == 20 and config["pause"] == 90 and config["zone"] == 20
        assert client.get("/api/asset/not-a-uuid/preview").status_code == 404
        assert client.get("/api/next").status_code == 404  # replaced by /api/day


def test_the_pause_is_never_shorter_than_the_interval(tmp_path):
    settings = Settings("http://x", "k", interval_seconds=120, manual_pause_seconds=60)
    with TestClient(create_app(settings, FakeImmich({}).client(), run_scheduler=False)) as client:
        assert client.get("/api/config").json()["pause"] == 120


def test_only_allowed_clients(tmp_path):
    app, _ = make_app(tmp_path, allowed=("172.30.32.2",))  # the TestClient is "testclient"
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 403


async def test_flag_endpoint_removes_the_photo_from_the_day(tmp_path):
    app, fake = make_app(tmp_path)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://t") as http,
    ):
        await app.state.batch.ensure()
        day = (await http.get("/api/day")).json()
        collage = day["collages"][0]
        photo = collage["photos"][0]

        reply = await http.post(
            "/api/flag", json={"id": photo["id"], "kind": "ban", "profile": collage["profile"]}
        )
        assert reply.status_code == 200 and reply.json()["added"] is True

        after = (await http.get("/api/day")).json()
        assert after["version"] != day["version"]
        assert photo["id"] not in {p["id"] for c in after["collages"] for p in c["photos"]}
        assert (await http.get("/api/day", params={"have": day["version"]})).json()["collages"]


async def test_flag_endpoint_rejects_bad_requests(tmp_path):
    app, _ = make_app(tmp_path)
    good = make_id(1)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://t") as http,
    ):
        for body in [
            {"id": "nope", "kind": "ban"},
            {"id": good, "kind": "delete"},
            {"id": good, "kind": "exclude"},
            {"id": good, "kind": "exclude", "profile": "ghost"},
        ]:
            assert (await http.post("/api/flag", json=body)).status_code == 422, body
