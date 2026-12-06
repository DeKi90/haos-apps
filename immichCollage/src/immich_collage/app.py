"""The web app: the page, /api/next and a proxy for Immich previews."""

import asyncio
import contextlib
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .cache import CacheStore
from .config import Settings
from .daily import DailyBatch
from .flags import Flags, FlagsError
from .immich import ImmichClient, ImmichError
from .profiles import load_profiles
from .selection import CollageBuilder

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")


def create_app(
    settings: Settings, client: ImmichClient | None = None, run_scheduler: bool = True
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own = client or ImmichClient(settings.immich_url, settings.api_key)
        profiles = load_profiles(settings.profiles_file)
        store = CacheStore(settings.cache_dir)
        flags = Flags(settings.flags_file)
        builder = CollageBuilder(own, settings, profiles, flags=flags)
        batch = DailyBatch(builder, own, settings, profiles, store)
        app.state.client, app.state.store = own, store
        app.state.profiles, app.state.batch = profiles, batch
        task = asyncio.create_task(batch.run_forever()) if run_scheduler else None
        yield
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if client is None:
            await own.aclose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_allowed_clients(request: Request, call_next):
        peer = request.client.host if request.client else ""
        if settings.allowed_clients and peer not in settings.allowed_clients:
            return JSONResponse({"error": "forbidden"}, status_code=403)
        return await call_next(request)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/config")
    async def config(request: Request) -> dict:
        return {
            "interval": settings.interval_seconds,
            "pause": max(settings.manual_pause_seconds, settings.interval_seconds),
            "zone": settings.nav_zone_percent,
            "show_caption": settings.show_caption,
            "profiles": [p.name for p in request.app.state.profiles],
        }

    @app.get("/api/day")
    async def day(request: Request, have: str | None = None) -> JSONResponse:
        """The day's collages (from the cache), or the progress of the build that makes them."""
        batch: DailyBatch = request.app.state.batch
        snapshot = batch.snapshot()
        headers = {"Cache-Control": "no-store"}
        if "collages" not in snapshot:
            batch.start_if_needed()
            return JSONResponse(snapshot, status_code=202, headers=headers)
        if have and have == snapshot["version"]:
            return JSONResponse({"unchanged": True, "version": have}, headers=headers)
        return JSONResponse(snapshot, headers=headers)

    @app.post("/api/flag")
    async def flag(request: Request, body: dict) -> JSONResponse:
        """Flag a photo from the info screen: ``ban`` (never) or ``exclude`` (from one profile)."""
        asset_id, kind, profile = body.get("id"), body.get("kind"), body.get("profile")
        if not isinstance(asset_id, str) or not _UUID.match(asset_id):
            raise HTTPException(422, "id must be a photo id")
        if kind not in ("ban", "exclude"):
            raise HTTPException(422, "kind must be 'ban' or 'exclude'")
        try:
            result = request.app.state.batch.flag(kind, asset_id, profile)
        except FlagsError as error:
            raise HTTPException(422, str(error)) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.get("/api/asset/{asset_id}/preview")
    async def preview(request: Request, asset_id: str) -> Response:
        """A preview from the cache; one that is missing is fetched from Immich and kept."""
        if not _UUID.match(asset_id):
            raise HTTPException(404)
        headers = {"Cache-Control": "max-age=86400"}
        store: CacheStore = request.app.state.store
        cached = store.read_image(asset_id)
        if cached:
            return Response(cached[0], media_type=cached[1], headers=headers)
        try:
            data, media_type = await request.app.state.client.preview(asset_id)
        except ImmichError as error:
            raise HTTPException(502, str(error)) from error
        store.write_image(asset_id, data, media_type)
        return Response(data, media_type=media_type, headers=headers)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
