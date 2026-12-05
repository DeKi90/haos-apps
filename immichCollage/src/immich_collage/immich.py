"""A small async client for the parts of the Immich API this app needs."""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

import httpx

DEFAULT_RATIO = 1.5
PAGE_SIZE = 250


class ImmichError(Exception):
    pass


@dataclass(frozen=True)
class Face:
    x1: float
    y1: float
    x2: float
    y2: float
    image_width: int
    image_height: int
    person_id: str | None


@dataclass(frozen=True)
class Asset:
    id: str
    ratio: float  # width / height as displayed (orientation applied)
    taken: datetime | None
    faces: tuple[Face, ...] = ()


def _ratio(exif: dict[str, Any] | None) -> float:
    if not exif:
        return DEFAULT_RATIO
    w, h = exif.get("exifImageWidth"), exif.get("exifImageHeight")
    if not w or not h:
        return DEFAULT_RATIO
    if str(exif.get("orientation") or "1") in {"5", "6", "7", "8"}:
        w, h = h, w
    return w / h


def _taken(raw: dict[str, Any]) -> datetime | None:
    value = raw.get("localDateTime") or raw.get("fileCreatedAt")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def parse_faces(raw: list[dict[str, Any]]) -> tuple[Face, ...]:
    """Faces from ``GET /faces?id=``; ones without a person keep ``person_id`` None."""
    return tuple(
        Face(
            f["boundingBoxX1"],
            f["boundingBoxY1"],
            f["boundingBoxX2"],
            f["boundingBoxY2"],
            f["imageWidth"],
            f["imageHeight"],
            (f.get("person") or {}).get("id"),
        )  # fmt: skip
        for f in raw
    )


def parse_asset(raw: dict[str, Any]) -> Asset:
    return Asset(raw["id"], _ratio(raw.get("exifInfo")), _taken(raw))


class ImmichClient:
    def __init__(
        self, base_url: str, api_key: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=f"{base_url.rstrip('/')}/api",
            headers={"x-api-key": api_key, "Accept": "application/json"},
            timeout=30,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = await self._http.request(method, path, **kwargs)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            code = error.response.status_code
            hint = " (check the API key)" if code in (401, 403) else ""
            raise ImmichError(f"Immich answered {code} for {method} {path}{hint}") from error
        except httpx.HTTPError as error:
            raise ImmichError(f"Cannot reach Immich: {error}") from error
        return response

    async def people(self) -> dict[str, str]:
        """Lower-cased person name -> id, for all named people."""
        found: dict[str, str] = {}
        page = 1
        while True:
            body = (
                await self._request("GET", "/people", params={"page": page, "size": 500})
            ).json()
            for person in body.get("people", []):
                if person.get("name"):
                    found.setdefault(person["name"].lower(), person["id"])
            if not body.get("hasNextPage"):
                return found
            page += 1

    async def tags(self) -> dict[str, str]:
        """Lower-cased tag name or full path -> id."""
        found: dict[str, str] = {}
        for tag in (await self._request("GET", "/tags")).json():
            found[tag["name"].lower()] = tag["id"]
            found.setdefault(tag.get("value", tag["name"]).lower(), tag["id"])
        return found

    async def search(
        self,
        taken_after: datetime,
        taken_before: datetime,
        *,
        person_ids: list[str] | None = None,
        tag_ids: list[str] | None = None,
        text: str = "",
        city: str = "",
        state: str = "",
        country: str = "",
        favorites: bool = False,
    ) -> list[Asset]:
        """Photos (not videos) taken in the window; smart search if ``text`` is given."""
        body: dict[str, Any] = {
            "type": "IMAGE",
            "takenAfter": taken_after.isoformat(),
            "takenBefore": taken_before.isoformat(),
            "size": PAGE_SIZE,
            "withExif": True,
        }
        if person_ids:
            body["personIds"] = person_ids
        if tag_ids:
            body["tagIds"] = tag_ids
        if city:
            body["city"] = city
        if state:
            body["state"] = state
        if country:
            body["country"] = country
        if favorites:
            body["isFavorite"] = True
        if text:
            body["query"] = text
        path = "/search/smart" if text else "/search/metadata"
        data = (await self._request("POST", path, json=body)).json()
        items = data.get("assets", {}).get("items", [])
        return [parse_asset(item) for item in items]

    async def asset(self, asset_id: str) -> Asset:
        """Details (real orientation) and faces; the faces are optional."""
        asset = parse_asset((await self._request("GET", f"/assets/{asset_id}")).json())
        try:
            faces = (await self._request("GET", "/faces", params={"id": asset_id})).json()
            return replace(asset, faces=parse_faces(faces))
        except (ImmichError, KeyError, TypeError):
            return asset

    async def preview(self, asset_id: str) -> tuple[bytes, str]:
        response = await self._request(
            "GET", f"/assets/{asset_id}/thumbnail", params={"size": "preview"}
        )
        return response.content, response.headers.get("content-type", "image/jpeg")
