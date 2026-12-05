# Immich Collage

A small app that builds "on this day" collages from your [Immich](https://immich.app) photos and
shows them as a self-running slideshow. It is made for
[lovelace-wallpanel](https://github.com/j-a-n/lovelace-wallpanel) as a Home Assistant app, but the
page works in any browser.

Like Immich's memories, it looks at photos taken around today's date in earlier years (±3 days by
default). **Profiles** narrow that down to the people or context you want, for example "the family"
or "beach and nature".

Each collage shows 3 to 6 photos of one profile and one year, laid out to fit the screen. Crops
keep the faces in view. A small caption says how long ago it was, like "3 years ago · Dec 2023".
The photos are proxied by the app, so the browser never sees the Immich address or API key.

## Install (Home Assistant)

1. Add this repository under **Settings → Apps → Install app → ⋮ → Repositories** (see the
   [repository README](../README.md)), then install **Immich Collage**.
2. In Immich create an API key (**Account Settings → API Keys**). It needs read access:
   `asset.read`, `asset.view`, `person.read`, `tag.read` and `face.read`. Choosing "All" also works.
3. Open the app's **Configuration**, set `immich_url` (for example `http://192.168.1.10:2283`) and
   `immich_api_key`, and start the app.
4. Set up your [profiles](#profiles) and add the page to [wallpanel](#showing-it-in-wallpanel).

The app is only reachable through Home Assistant (ingress): it opens no port of its own.

## Options

These are on the app's **Configuration** tab and apply to all profiles, unless a profile overrides
them.

| Option | Default | Meaning |
| --- | --- | --- |
| `immich_url` | – | Address of Immich, including the port. `http://` is assumed if you leave it out |
| `immich_api_key` | – | The Immich API key |
| `window_days` | 3 | Days before and after today's date. 3 means 2 Dec to 8 Dec on 5 Dec |
| `min_photos` / `max_photos` | 3 / 6 | Photos per collage, chosen at random in between (1 to 12) |
| `min_years_ago` / `max_years_ago` | 1 / 20 | Which past years to use |
| `interval_seconds` | 30 | How long each collage stays on screen |
| `show_caption` | on | The small caption in the corner |

## Profiles

A profile is a named set of filters. The slideshow shows one collage per profile in turn, so two
profiles alternate. Profiles live in a file, `profiles.yaml`, because they are lists and don't fit
in the options form.

### Where the file is

On the first start the app creates `profiles.yaml` from an example in its own config folder:
`/addon_configs/<something>_immich_collage/` on the Home Assistant host. Edit it with the **File
editor**, **Studio Code Server** or the **Samba share** `addon_configs`. **Restart the app** after
every change; it reads the file only at startup. A mistake in the file stops the start, and the
app's **Log** tab says which profile and key it is.

Without a file, or with an empty one, there is a single profile with no filters, so every photo of
the day qualifies.

### Example

```yaml
profiles:
  - name: Family
    people: [Anna, Ben, Clara]   # names as shown in Immich's People
    people_match: any            # any = at least one of them, all = all of them together
    weight: 2                    # shown twice as often as a profile with weight 1
    window_days: 3
    min_photos: 4
    max_photos: 6

  - name: Beach and nature
    search: [beach, nature]      # Immich smart search; photos matching any of the texts
    search_top: 10               # only the 10 best matches of each text and year
    window_days: 14              # smart search needs a wider window, see below
    min_photos: 3
    max_photos: 4

  - name: Norway
    country: Norway
    tags: [Holiday]
    favorites: true
```

### Keys

Only `name` is required. Everything else is optional.

| Key | Meaning |
| --- | --- |
| `name` | Name of the profile. Must be unique (capitals don't matter). Used for `?profile=` |
| `people` | List of people as named in Immich's **People** page, capitals don't matter. Only named people can be used |
| `people_match` | `any` (default): photos with at least one of the people. `all`: photos with all of them |
| `search` | One text or a list of texts for Immich's smart search, such as `beach` or `birthday cake`. Photos matching **any** of the texts are used. Smart search must be enabled in Immich |
| `city`, `state`, `country` | Place, as spelled in Immich's **Explore → Places** (from its reverse geocoding) |
| `tags` | List of Immich tag names or paths such as `Holiday/Italy`. Photos with the tag are used |
| `search_top` | Only with `search`: keep just the best N results of each search and year (1 to 250). Immich has no relevance cutoff and returns up to 250 results even when nothing fits, so a small number such as 10 keeps the weak tail out. It doesn't skip a day with no good matches: the best 10 are still used, however good they are |
| `favorites` | `true` to use only favorites |
| `weight` | Whole number, default 1. A profile with weight 2 comes up twice as often |
| `window_days` | Overrides the global option for this profile (0 to 60) |
| `min_photos`, `max_photos` | Override the global options for this profile (1 to 12) |

How the filters combine:

- **Different keys are combined with AND**: `people` and `country` together mean photos of those
  people taken in that country.
- **Several people with `any`, and several `search` texts, are combined with OR.**
- Only photos are used, not videos, and only from the chosen years and the date window.
- A name that doesn't exist in Immich is skipped with a warning in the log. If none of a profile's
  people or tags exist, the profile is skipped until you fix it.

### Choosing the window and photo counts

- **A collage needs at least `min_photos` matching photos** from one year. If a profile doesn't
  have that, the app widens the window to 2 and then 4 times its size, and if it still has too few, it skips the
  profile for now and shows the next one.
- **Photos in a collage can come from different days** of the window, which is why the caption
  shows only month and year. A wide window can span a month.
- **Smart search has no relevance cutoff.** Immich returns the closest matches in the window even
  when nothing fits well, so a short window gives weak matches on thin days. Set `search_top` to
  keep only the best few results of each search, and give `search` profiles a wider window (14 days
  or more) so that enough good matches remain. The exact filters, `people`, `tags` and the places,
  don't have this problem.
- **Photos don't repeat** until all matching photos of a profile have been shown. Then it starts
  over.

## Showing it in wallpanel

The page runs itself: it fetches the next collage and fades to it, so wallpanel only needs to
display it. Wallpanel can show a website as its screensaver content by putting `iframe+` in front
of the address, see its
[documentation](https://j-a-n.github.io/lovelace-wallpanel/media-sources/#website-as-iframe).

### 1. Find the address of the app

There are two addresses; pick one.

- **`/app/<app-id>`**: open **Immich Collage** from the sidebar. The address in the browser's
  address bar ends in `/app/<app-id>`, for example `/app/1a2b3c4d_immich_collage`. It has no token,
  but it is Home Assistant's page with the app inside, so wallpanel shows Home Assistant's sidebar
  and header around the collages.
- **`/api/hassio_ingress/<token>/`**: the app on its own, with nothing around it. To find it, open
  the app from the sidebar and **tap the collage** (or press `i`). It shows the exact `image_url`
  line to paste, and one line per profile for pinning. Tap again to close it.

### 2. Add it to the dashboard

Open the dashboard that shows wallpanel, then the three dots menu → **Edit Dashboard** → three
dots → **Raw configuration editor**, and add the `wallpanel` entry (or change its `image_url`):

```yaml
wallpanel:
  enabled: true
  hide_toolbar: true
  hide_sidebar: true
  idle_time: 60                  # seconds without touch before the screensaver starts
  image_url: "iframe+/app/<app-id>"       # or the /api/hassio_ingress/<token>/ line from the app
```

A relative address works because wallpanel runs inside Home Assistant, so it needs neither the
host name nor a login.
Wallpanel doesn't reload an iframe whose address stays the same (`iframe_load_unchanged` is off by
default), which is what you want: the collages change inside the page.

The time between collages is the app's `interval_seconds`. Wallpanel's `display_time` is not
used for this.

### Showing one profile on a dashboard

The page takes `?profile=<name>` to show one profile only, for example one for the kitchen and one
for the hall. Spaces in the name become `%20`. Tap the page to get the ready-made line for each
profile. Home Assistant's `/app/<app-id>` page may not pass the query on to the app; if the
profile isn't applied, use the `/api/hassio_ingress/<token>/` address for that dashboard.

### If it stays black

- Open the app from the sidebar. A collage there means the problem is in the wallpanel setup, an
  error message means a problem with the app. The message is also in the app's **Log**.
- Check that `image_url` starts with `iframe+` and that the address matches the one in the address
  bar when you open the app.
- "No collage" or "too few matching photos" means the profiles found fewer than `min_photos`
  matching photos for today. Try a wider `window_days` or fewer filters.

## Develop

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp .env.example .env     # then fill in IMMICH_URL and IMMICH_API_KEY; .env is git-ignored
cp src/immich_collage/profiles.example.yaml profiles.yaml   # also git-ignored
.venv/bin/immich-collage
# open http://127.0.0.1:8099/  (add ?profile=Family to pin a profile)
.venv/bin/pytest && .venv/bin/ruff check .
```

Settings come from environment variables or the `.env` file (real variables win): `IMMICH_URL`,
`IMMICH_API_KEY`, `PROFILES_FILE`, `WINDOW_DAYS`, `MIN_PHOTOS`, `MAX_PHOTOS`, `MIN_YEARS_AGO`,
`MAX_YEARS_AGO`, `INTERVAL_SECONDS`, `SHOW_CAPTION`, `HOST`, `PORT`.

Plain Docker: `docker build --target standalone -t immich-collage .`, then run it with the
variables above and a `profiles.yaml` mounted at `/config/profiles.yaml`. There is no login in
that image, so keep it on a trusted network.

### How it works

- `selection.py`: per past year, a ±N-day window; one Immich search per profile, year and
  person or search text; never repeats a photo until the pool is used up.
- `static/layout.js`: random layouts of nested splits, keeping the one that crops the photos
  least and has no thin strips.
- Faces for the crop come from Immich's `/faces` endpoint, preferring the profile's own people.
- All URLs are relative so the page works behind Home Assistant ingress.
