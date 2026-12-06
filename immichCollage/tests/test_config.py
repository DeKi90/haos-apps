import pytest

from immich_collage.config import from_env, normalize_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hannas.home:8181", "http://hannas.home:8181"),
        ("https://photos.example.com/", "https://photos.example.com"),
        ("", ""),
    ],
)
def test_normalize_url(raw, expected):
    assert normalize_url(raw) == expected


def test_env_url_is_normalized():
    settings = from_env({"IMMICH_URL": "hannas.home:8181", "IMMICH_API_KEY": "k"})
    assert settings.immich_url == "http://hannas.home:8181"


def test_dotenv_is_read_and_environment_wins(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "# comment\nIMMICH_URL='hannas.home:8181'\nexport IMMICH_API_KEY=\"abc\"\nPORT=9000\n"
    )
    settings = from_env({"PORT": "9100"}, dotenv)
    assert (settings.immich_url, settings.api_key, settings.port) == (
        "http://hannas.home:8181",
        "abc",
        9100,
    )


def test_missing_dotenv_and_settings_exit(tmp_path):
    with pytest.raises(SystemExit):
        from_env({}, tmp_path / "nope")


@pytest.mark.parametrize("value", [0, 51, -3])
def test_nav_zone_percent_must_be_reasonable(value):
    from immich_collage.config import Settings

    with pytest.raises(ValueError, match="nav_zone_percent"):
        Settings("http://x", "k", nav_zone_percent=value)
    assert Settings("http://x", "k").nav_zone_percent == 15
