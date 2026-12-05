"""The web app: the page, /api/next and a proxy for Immich previews."""

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .immich import ImmichClient, ImmichError
from .profiles import load_profiles
from .selection import CollageBuilder, NoCollage

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")


def create_app(settings: Settings, client: ImmichClient | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own = client or ImmichClient(settings.immich_url, settings.api_key)
        app.state.client = own
        app.state.builder = CollageBuilder(own, settings, load_profiles(settings.profiles_file))
        yield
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
        builder: CollageBuilder = request.app.state.builder
        return {
            "interval": settings.interval_seconds,
            "show_caption": settings.show_caption,
            "profiles": [p.name for p in builder.profiles],
        }

    @app.get("/api/next")
    async def next_collage(request: Request, profile: str | None = None) -> JSONResponse:
        builder: CollageBuilder = request.app.state.builder
        try:
            return JSONResponse(
                await builder.next_collage(profile), headers={"Cache-Control": "no-store"}
            )
        except NoCollage as error:
            return JSONResponse({"error": str(error)}, status_code=404)
        except ImmichError as error:
            log.error("%s", error)
            return JSONResponse({"error": str(error)}, status_code=503)

    @app.get("/api/asset/{asset_id}/preview")
    async def preview(request: Request, asset_id: str) -> Response:
        if not _UUID.match(asset_id):
            raise HTTPException(404)
        try:
            data, media_type = await request.app.state.client.preview(asset_id)
        except ImmichError as error:
            raise HTTPException(502, str(error)) from error
        return Response(data, media_type=media_type, headers={"Cache-Control": "max-age=86400"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
