from fastapi.testclient import TestClient

from immich_collage.app import create_app
from immich_collage.config import Settings

from .fake_immich import FakeImmich, make_id


def make_client(tmp_path, allowed=()):
    fake = FakeImmich({None: [make_id(i) for i in range(8)]})
    settings = Settings("http://immich.test", "key", profiles_file=tmp_path / "p.yaml",
                        allowed_clients=allowed)  # fmt: skip
    return TestClient(create_app(settings, fake.client()))


def test_page_next_config_and_preview(tmp_path):
    with make_client(tmp_path) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        page = client.get("/")
        assert page.status_code == 200 and 'href="static/style.css"' in page.text
        assert client.get("/static/app.js").status_code == 200
        assert client.get("/api/config").json()["profiles"] == ["all"]
        collage = client.get("/api/next").json()
        url = collage["photos"][0]["url"]
        assert not url.startswith("/")  # relative: must work behind ingress
        image = client.get("/" + url)
        assert image.content == b"JPEG" and image.headers["content-type"] == "image/jpeg"
        assert client.get("/api/asset/not-a-uuid/preview").status_code == 404
        assert client.get("/api/next?profile=zzz").status_code == 404


def test_only_allowed_clients(tmp_path):
    with make_client(tmp_path, allowed=("172.30.32.2",)) as client:  # TestClient is "testclient"
        assert client.get("/healthz").status_code == 403
