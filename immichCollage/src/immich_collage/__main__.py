"""Run locally or in plain Docker: configured by environment variables."""

import logging

import uvicorn

from .app import create_app
from .config import from_env


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = from_env()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
