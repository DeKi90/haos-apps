# Immich Collage

A small app that builds "on this day" collages from [Immich](https://immich.app) and serves them as
a self-running slideshow page, made for [lovelace-wallpanel](https://github.com/j-a-n/lovelace-wallpanel)
but fine in any browser. See [DOCS.md](DOCS.md) for configuration.

## Develop

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp .env.example .env     # then fill in IMMICH_URL and IMMICH_API_KEY; .env is git-ignored
.venv/bin/immich-collage
# open http://127.0.0.1:8099/
.venv/bin/pytest && .venv/bin/ruff check .
```

Settings come from environment variables or the `.env` file (real variables win): `IMMICH_URL`, `IMMICH_API_KEY`, `PROFILES_FILE`, `WINDOW_DAYS`, `MIN_PHOTOS`, `MAX_PHOTOS`,
`MIN_YEARS_AGO`, `MAX_YEARS_AGO`, `INTERVAL_SECONDS`, `SHOW_CAPTION`, `HOST`, `PORT`.

## How it works

- `selection.py`: per past year, a ±N-day window; one Immich search per profile/year (people
  `any` = one query per person); never repeats a photo until the pool is used up.
- `static/layout.js`: random guillotine layouts, keeping the one that crops the photos least.
- All URLs are relative so the page works behind Home Assistant ingress.
