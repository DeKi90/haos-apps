from datetime import date

import pytest

from immich_collage.profiles import DEFAULT_PROFILE, ProfileError, load_profiles
from immich_collage.selection import window_for_year


def write(tmp_path, text):
    path = tmp_path / "profiles.yaml"
    path.write_text(text)
    return path


def test_missing_file_gives_default_profile(tmp_path):
    assert load_profiles(tmp_path / "nope.yaml") == [DEFAULT_PROFILE]


def test_parses_profile(tmp_path):
    path = write(tmp_path, "profiles:\n  - name: Kids\n    people: [Anna]\n    weight: 2\n")
    (profile,) = load_profiles(path)
    assert profile.people == ("Anna",) and profile.weight == 2 and profile.people_match == "any"


@pytest.mark.parametrize(
    "text",
    [
        "profiles:\n  - people: [A]\n",
        "profiles:\n  - name: X\n    peple: [A]\n",
        "profiles:\n  - name: X\n    people_match: some\n",
        "profiles:\n  - name: X\n  - name: x\n",
        "profiles:\n  - name: X\n    min_photos: 5\n    max_photos: 3\n",
        "profiles:\n  - name: X\n    window_days: -1\n",
        "profiles:\n  - name: X\n    max_photos: 99\n",
        "profiles:\n  - name: X\n    search_top: 10\n",
        "profiles:\n  - name: X\n    search: beach\n    search_top: 0\n",
        "profiles:\n  - name: X\n    search: beach\n    search_top: 251\n",
        "profiles:\n  - name: X\n    min_photos: three\n",
    ],
)
def test_rejects_bad_profiles(tmp_path, text):
    with pytest.raises(ProfileError):
        load_profiles(write(tmp_path, text))


def test_window_handles_leap_day():
    after, before = window_for_year(date(2028, 2, 29), 2021, 3)
    assert after.date() == date(2021, 2, 25) and before.date() == date(2021, 3, 3)


def test_search_accepts_text_or_list(tmp_path):
    path = write(
        tmp_path,
        "profiles:\n  - name: A\n    search: beach\n  - name: B\n    search: [nature, sea]\n",
    )
    a, b = load_profiles(path)
    assert a.search == ("beach",) and b.search == ("nature", "sea")


def test_window_and_photo_counts_per_profile(tmp_path):
    path = write(
        tmp_path,
        "profiles:\n  - name: A\n    window_days: 14\n    min_photos: 3\n    max_photos: 4\n",
    )
    (profile,) = load_profiles(path)
    assert (profile.window_days, profile.min_photos, profile.max_photos) == (14, 3, 4)


def test_search_top(tmp_path):
    path = write(tmp_path, "profiles:\n  - name: A\n    search: [beach]\n    search_top: 10\n")
    (profile,) = load_profiles(path)
    assert profile.search_top == 10
