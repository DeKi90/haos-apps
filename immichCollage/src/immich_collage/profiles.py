"""Profiles: named filters (people, context, place, ...) read from profiles.yaml."""

from dataclasses import dataclass
from pathlib import Path

import yaml

MAX_COLLAGE_PHOTOS = 12
MAX_SEARCH_TOP = 250  # what one Immich search returns


class ProfileError(Exception):
    pass


@dataclass(frozen=True)
class Profile:
    name: str
    people: tuple[str, ...] = ()
    people_match: str = "any"  # "any" (OR) or "all" (AND)
    search: tuple[str, ...] = ()  # Immich smart search texts (any of them), e.g. ("beach",)
    city: str = ""
    state: str = ""
    country: str = ""
    tags: tuple[str, ...] = ()
    favorites: bool = False
    weight: int = 1
    search_top: int | None = None  # keep only the best N smart search results per year
    window_days: int | None = None  # None = the global setting
    min_photos: int | None = None
    max_photos: int | None = None


DEFAULT_PROFILE = Profile(name="all")

_KEYS = {
    "name", "people", "people_match", "search", "city", "state", "country", "tags",
    "favorites", "weight", "search_top", "window_days", "min_photos", "max_photos",
}  # fmt: skip


def _strings(value: object, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return tuple(value)
    raise ProfileError(f"{where} must be a list of strings")


def _int(raw: dict, key: str, name: str, low: int, high: int) -> int | None:
    value = raw.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ProfileError(f"Profile '{name}': {key} must be a whole number from {low} to {high}")
    return value


def parse_profile(raw: object, index: int) -> Profile:
    if not isinstance(raw, dict):
        raise ProfileError(f"Profile #{index + 1} must be a mapping")
    name = str(raw.get("name") or "").strip()
    if not name:
        raise ProfileError(f"Profile #{index + 1} needs a name")
    unknown = set(raw) - _KEYS
    if unknown:
        raise ProfileError(f"Profile '{name}': unknown key(s) {', '.join(sorted(unknown))}")
    match = str(raw.get("people_match", "any")).lower()
    if match not in {"any", "all"}:
        raise ProfileError(f"Profile '{name}': people_match must be 'any' or 'all'")
    weight = raw.get("weight", 1)
    if not isinstance(weight, int) or weight < 1:
        raise ProfileError(f"Profile '{name}': weight must be a positive integer")
    min_photos = _int(raw, "min_photos", name, 1, MAX_COLLAGE_PHOTOS)
    max_photos = _int(raw, "max_photos", name, 1, MAX_COLLAGE_PHOTOS)
    if min_photos and max_photos and min_photos > max_photos:
        raise ProfileError(f"Profile '{name}': min_photos is larger than max_photos")
    search_top = _int(raw, "search_top", name, 1, MAX_SEARCH_TOP)
    has_search = bool(_strings(raw.get("search"), f"Profile '{name}': search"))
    if search_top and not has_search:
        raise ProfileError(f"Profile '{name}': search_top only makes sense together with search")
    return Profile(
        name=name,
        people=_strings(raw.get("people"), f"Profile '{name}': people"),
        people_match=match,
        search=tuple(
            t.strip() for t in _strings(raw.get("search"), f"Profile '{name}': search") if t.strip()
        ),
        city=str(raw.get("city") or "").strip(),
        state=str(raw.get("state") or "").strip(),
        country=str(raw.get("country") or "").strip(),
        tags=_strings(raw.get("tags"), f"Profile '{name}': tags"),
        favorites=bool(raw.get("favorites", False)),
        weight=weight,
        search_top=search_top,
        window_days=_int(raw, "window_days", name, 0, 60),
        min_photos=min_photos,
        max_photos=max_photos,
    )


def load_profiles(path: Path) -> list[Profile]:
    """The profiles in ``path``; one unfiltered profile if the file is missing or empty."""
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except FileNotFoundError:
        return [DEFAULT_PROFILE]
    except yaml.YAMLError as error:
        raise ProfileError(f"{path}: {error}") from error
    raw = data.get("profiles") if isinstance(data, dict) else None
    if not raw:
        return [DEFAULT_PROFILE]
    if not isinstance(raw, list):
        raise ProfileError(f"{path}: 'profiles' must be a list")
    profiles = [parse_profile(item, i) for i, item in enumerate(raw)]
    names = [p.name.lower() for p in profiles]
    if len(set(names)) != len(names):
        raise ProfileError(f"{path}: profile names must be unique")
    return profiles
