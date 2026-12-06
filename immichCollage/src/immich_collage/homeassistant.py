"""Running as a Home Assistant app: options in /data/options.json, profiles in /config."""

import json
import logging
import shutil
import sys
from pathlib import Path

import uvicorn

from .app import create_app
from .config import from_options

OPTIONS_PATH = Path("/data/options.json")
PROFILES_PATH = Path("/config/profiles.yaml")
FLAGS_PATH = Path("/config/flags.json")  # next to profiles.yaml, so it can be edited
CACHE_PATH = Path("/data/cache")  # persistent, and excluded from backups in config.yaml
EXAMPLE_PATH = Path(__file__).parent / "profiles.example.yaml"
INGRESS_PORT = 8099  # must match ingress_port in config.yaml


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    options = json.loads(OPTIONS_PATH.read_text()) if OPTIONS_PATH.exists() else {}
    settings = from_options(options, PROFILES_PATH, INGRESS_PORT, CACHE_PATH, FLAGS_PATH)
    if not settings.immich_url or not settings.api_key:
        sys.exit("Set the Immich URL and API key in the app's configuration.")
    if not PROFILES_PATH.exists() and EXAMPLE_PATH.exists():
        PROFILES_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(EXAMPLE_PATH, PROFILES_PATH)
        print(f"Created {PROFILES_PATH} from the example; edit it to set your profiles.")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
