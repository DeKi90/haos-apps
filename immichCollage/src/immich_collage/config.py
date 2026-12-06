"""Settings: from environment variables (local/standalone) or Home Assistant's options."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Settings:
    immich_url: str
    api_key: str
    profiles_file: Path = Path("profiles.yaml")
    window_days: int = 3
    min_photos: int = 3
    max_photos: int = 6
    min_years_ago: int = 1
    max_years_ago: int = 20
    interval_seconds: int = 30
    daily_collages: int = 100  # collages prepared per day, split by profile weight
    daily_fetch_time: str = "04:00"  # when the day's photos are fetched from Immich
    manual_pause_seconds: int = 60  # auto-advance pause after stepping back/forward
    nav_zone_percent: int = 15  # width of the tap areas at the left and right edge
    cache_dir: Path = Path("cache")
    flags_file: Path = Path("flags.json")  # photos flagged on the info screen
    show_caption: bool = True
    host: str = "127.0.0.1"
    port: int = 8099
    # Client addresses that may connect; empty = everyone. In Home Assistant only the ingress
    # proxy (and the supervisor's watchdog) should reach the app.
    allowed_clients: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        parse_fetch_time(self.daily_fetch_time)
        if not 1 <= self.nav_zone_percent <= 50:
            raise ValueError("nav_zone_percent must be between 1 and 50")

    @property
    def fetch_time(self) -> time:
        return parse_fetch_time(self.daily_fetch_time)


def normalize_url(url: str) -> str:
    """``host:port`` -> ``http://host:port``; no trailing slash."""
    url = url.strip().rstrip("/")
    if url and "://" not in url:
        url = f"http://{url}"
    return url


def parse_fetch_time(value: str) -> time:
    """``HH:MM`` -> time; raises ValueError with a readable message."""
    try:
        hour, minute = value.strip().split(":")
        return time(int(hour), int(minute))
    except ValueError:
        raise ValueError(f"daily_fetch_time must look like 04:00, not '{value}'") from None


def _flag(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def read_dotenv(path: Path) -> dict[str, str]:
    """KEY=value lines of a .env file; comments, blanks and optional quotes are handled."""
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return {}
    found: dict[str, str] = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        found[key] = value
    return found


def from_env(env: Mapping[str, str] | None = None, dotenv: Path = Path(".env")) -> Settings:
    """Settings from environment variables, falling back to a ``.env`` file in the working
    directory (real environment variables win)."""
    env = {**read_dotenv(dotenv), **(os.environ if env is None else env)}
    url = env.get("IMMICH_URL", "").strip()
    key = env.get("IMMICH_API_KEY", "").strip()
    if not url or not key:
        raise SystemExit("Set IMMICH_URL and IMMICH_API_KEY (environment or a .env file).")
    defaults = Settings(url, key)
    return Settings(
        immich_url=normalize_url(url),
        api_key=key,
        profiles_file=Path(env.get("PROFILES_FILE", str(defaults.profiles_file))),
        window_days=int(env.get("WINDOW_DAYS", defaults.window_days)),
        min_photos=int(env.get("MIN_PHOTOS", defaults.min_photos)),
        max_photos=int(env.get("MAX_PHOTOS", defaults.max_photos)),
        min_years_ago=int(env.get("MIN_YEARS_AGO", defaults.min_years_ago)),
        max_years_ago=int(env.get("MAX_YEARS_AGO", defaults.max_years_ago)),
        interval_seconds=int(env.get("INTERVAL_SECONDS", defaults.interval_seconds)),
        daily_collages=int(env.get("DAILY_COLLAGES", defaults.daily_collages)),
        daily_fetch_time=env.get("DAILY_FETCH_TIME", defaults.daily_fetch_time),
        manual_pause_seconds=int(env.get("MANUAL_PAUSE_SECONDS", defaults.manual_pause_seconds)),
        nav_zone_percent=int(env.get("NAV_ZONE_PERCENT", defaults.nav_zone_percent)),
        cache_dir=Path(env.get("CACHE_DIR", str(defaults.cache_dir))),
        flags_file=Path(env.get("FLAGS_FILE", str(defaults.flags_file))),
        show_caption=_flag(env.get("SHOW_CAPTION"), defaults.show_caption),
        host=env.get("HOST", defaults.host),
        port=int(env.get("PORT", defaults.port)),
    )


def from_options(
    options: Mapping[str, Any],
    profiles_file: Path,
    port: int,
    cache_dir: Path = Path("/data/cache"),
    flags_file: Path = Path("/config/flags.json"),
) -> Settings:
    defaults = Settings("", "")
    return Settings(
        immich_url=normalize_url(str(options.get("immich_url", ""))),
        api_key=str(options.get("immich_api_key", "")).strip(),
        profiles_file=profiles_file,
        window_days=int(options.get("window_days", defaults.window_days)),
        min_photos=int(options.get("min_photos", defaults.min_photos)),
        max_photos=int(options.get("max_photos", defaults.max_photos)),
        min_years_ago=int(options.get("min_years_ago", defaults.min_years_ago)),
        max_years_ago=int(options.get("max_years_ago", defaults.max_years_ago)),
        interval_seconds=int(options.get("interval_seconds", defaults.interval_seconds)),
        daily_collages=int(options.get("daily_collages", defaults.daily_collages)),
        daily_fetch_time=str(options.get("daily_fetch_time", defaults.daily_fetch_time)),
        manual_pause_seconds=int(
            options.get("manual_pause_seconds", defaults.manual_pause_seconds)
        ),
        cache_dir=cache_dir,
        flags_file=flags_file,
        show_caption=bool(options.get("show_caption", defaults.show_caption)),
        host="0.0.0.0",  # reachable by the ingress proxy
        port=port,
        allowed_clients=("172.30.32.2", "127.0.0.1"),
    )
