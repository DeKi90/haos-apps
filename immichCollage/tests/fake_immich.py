"""A fake Immich server (httpx MockTransport) for tests."""

import json
import uuid

import httpx

from immich_collage.immich import ImmichClient

PEOPLE = {"Anna": "p-anna", "Ben": "p-ben"}


def make_id(n: int) -> str:
    return str(uuid.UUID(int=n))


class FakeImmich:
    def __init__(self, assets_by_person: dict[str | None, list[str]]) -> None:
        self.assets_by_person = assets_by_person
        self.searches: list[dict] = []
        self.calls: list[str] = []  # every request path, in order
        self.fail = False  # answer 500 to everything

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api")
        self.calls.append(path)
        if self.fail:
            return httpx.Response(500)
        if path == "/people":
            people = [{"id": i, "name": n} for n, i in PEOPLE.items()]
            return httpx.Response(200, json={"people": people, "hasNextPage": False})
        if path == "/tags":
            return httpx.Response(200, json=[{"id": "t1", "name": "Holiday", "value": "Holiday"}])
        if path.startswith("/search/"):
            body = json.loads(request.content)
            self.searches.append({"path": path, **body})
            ids = body.get("personIds") or [None]
            found = [a for pid in ids for a in self.assets_by_person.get(pid, [])]
            # Every year has its own photos, as in a real library.
            year = int(body["takenAfter"][:4])
            found = [str(uuid.UUID(int=uuid.UUID(a).int + year * 10_000)) for a in found]
            items = [
                {"id": a, "localDateTime": "2020-12-05T10:00:00.000Z"} for a in dict.fromkeys(found)
            ]
            return httpx.Response(200, json={"assets": {"items": items}})
        if path.endswith("/thumbnail"):
            return httpx.Response(200, content=b"JPEG", headers={"content-type": "image/jpeg"})
        if path == "/faces":
            face = {
                "boundingBoxX1": 100, "boundingBoxY1": 200,
                "boundingBoxX2": 300, "boundingBoxY2": 400,
                "imageWidth": 1000, "imageHeight": 1000,
            }  # fmt: skip
            return httpx.Response(
                200,
                json=[
                    {**face, "person": {"id": "p-anna", "name": "Anna"}},
                    {**face, "boundingBoxX1": 700, "boundingBoxX2": 900, "person": None},
                ],
            )
        if path.startswith("/assets/"):
            asset_id = path.rsplit("/", 1)[1]
            return httpx.Response(
                200,
                json={
                    "id": asset_id,
                    "localDateTime": "2020-12-04T10:00:00.000Z",
                    "exifInfo": {
                        "exifImageWidth": 4000,
                        "exifImageHeight": 3000,
                        "orientation": "6",
                    },
                },
            )
        return httpx.Response(404)

    def client(self) -> ImmichClient:
        transport = httpx.MockTransport(self.handler)
        return ImmichClient("http://immich.test", "key", transport=transport)
