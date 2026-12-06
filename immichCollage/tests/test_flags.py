import json
from datetime import datetime

import pytest

from immich_collage.flags import Flags, FlagsError

from .fake_immich import make_id

NOW = datetime(2026, 12, 6, 10, 0, 5)
A, B = make_id(1), make_id(2)


def test_ban_blocks_everywhere_and_exclude_only_for_its_profile():
    flags = Flags()
    flags.add("ban", A, None, NOW)
    flags.add("exclude", B, "Nature", NOW)
    assert flags.blocked("Nature", A) and flags.blocked("Family", A)
    assert flags.blocked("nature", B) and not flags.blocked("Family", B)
    assert not flags.blocked("Nature", make_id(3))


def test_adding_twice_is_reported_and_not_duplicated():
    flags = Flags()
    assert flags.add("ban", A, None, NOW) is True
    assert flags.add("ban", A, None, NOW) is False
    assert flags.add("exclude", A, "Nature", NOW) is True  # a different kind is a new flag
    assert len(flags.entries) == 2


def test_validation():
    flags = Flags()
    with pytest.raises(FlagsError):
        flags.add("zzz", A, None, NOW)
    with pytest.raises(FlagsError):
        flags.add("exclude", A, None, NOW)


def test_the_file_is_readable_and_survives_a_restart(tmp_path):
    path = tmp_path / "flags.json"
    flags = Flags(path)
    flags.add("ban", A, "Nature", NOW)
    flags.add("exclude", B, "Family", NOW)
    text = path.read_text()
    assert '"kind": "ban"' in text and "2026-12-06T10:00:05" in text  # indented, with a date
    again = Flags(path)
    assert again.blocked("Anything", A) and again.blocked("Family", B)
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]


def test_an_entry_removed_by_hand_is_unflagged_at_the_next_reload(tmp_path):
    path = tmp_path / "flags.json"
    flags = Flags(path)
    flags.add("ban", A, None, NOW)
    assert flags.blocked("x", A)
    path.write_text(json.dumps({"flags": []}))
    import os

    os.utime(path, (1, 1))  # make the change visible even on a coarse file system clock
    flags.reload_if_changed()
    assert not flags.blocked("x", A)


def test_a_broken_file_keeps_the_loaded_flags_and_is_never_overwritten(tmp_path):
    path = tmp_path / "flags.json"
    flags = Flags(path)
    flags.add("ban", A, None, NOW)
    path.write_text("{ nope")
    import os

    os.utime(path, (2, 2))
    flags.reload_if_changed()
    assert flags.blocked("x", A)  # still known
    with pytest.raises(FlagsError, match="not valid"):
        flags.add("ban", B, None, NOW)
    assert path.read_text() == "{ nope"  # the hand-edited file is left alone


def test_a_file_that_is_just_a_list_is_accepted(tmp_path):
    path = tmp_path / "flags.json"
    path.write_text(json.dumps([{"kind": "ban", "id": A}]))
    assert Flags(path).blocked("x", A)
