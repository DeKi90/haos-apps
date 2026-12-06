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

Once a day the app fetches that day's collages from Immich and keeps the photos in a cache folder,
so the rest of the day your photo server is not touched and its disks can sleep. You can step
back and forward through the collages by tapping the sides of the page.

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
| `manual_pause_seconds` | 60 | How long the slideshow waits after you step back or forward (never less than `interval_seconds`) |
| `nav_zone_percent` | 15 | Width of the tap areas at the left and right edge of the page, in percent of its width |
| `daily_collages` | 100 | How many collages are prepared each day, split between the profiles by weight (at least 30 per profile). About 1 MB per collage on disk |
| `daily_fetch_time` | 04:00 | When the day's photos are fetched from Immich, in local time. Pick a time when the disks may wake up |
| `show_caption` | on | The small caption in the corner |

## The daily cache

Every day at `daily_fetch_time` the app builds `daily_collages` collages from your profiles and
downloads their photos (Immich's preview size) into `/data/cache`. From then on the slideshow reads
only from that folder, so your photo server sees no traffic until the next morning. On the machine
that stores the photos that means the disks can spin down.

- **The day starts at the fetch time**, not at midnight. Between midnight and 04:00 the previous
  day's collages keep playing, so nothing is fetched early.
- **Each display loops over the day's collages** in its own random order, so two displays differ.
  When it reaches the end it shuffles again. A page open overnight picks up the new set by itself.
- **After a restart** today's cache is reused as it is. If you changed the profiles or one of the
  options that decide which collages are built (`window_days`, the photo counts, the years,
  `daily_collages`), the day is rebuilt right away, which wakes the disks once.
- **If today's set is missing** (first start, deleted cache), the app builds it when the first
  page asks for it. The page shows the progress and starts as soon as a few collages are ready.
- **If the daily fetch fails** (Immich is down), yesterday's collages are shown until the next
  attempt. It retries every hour.
- **Two days are kept** (today's and yesterday's), older ones are deleted. The cache is not part
  of Home Assistant backups.
- The fetch time uses the time zone of Home Assistant. If the log's "Next fetch from Immich in
  … hours" doesn't match your clock, check your time zone setting.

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
  the app from the sidebar and **tap the date label** (or press and hold the page for about a
  second, or press `i`). It shows the exact `image_url` line to paste, and one line per profile for pinning. Tap to close it.

### 2. Add it to the dashboard

Open the dashboard that shows wallpanel, then the three dots menu → **Edit Dashboard** → three
dots → **Raw configuration editor**, and add the `wallpanel` entry (or change its `image_url`):

```yaml
wallpanel:
  enabled: true
  hide_toolbar: true
  hide_sidebar: true
  idle_time: 60                  # seconds without touch before the screensaver starts
  iframe_interaction: true       # lets taps and swipes reach the page (see below)
  image_url: "iframe+/app/<app-id>"       # or the /api/hassio_ingress/<token>/ line from the app
```

A relative address works because wallpanel runs inside Home Assistant, so it needs neither the
host name nor a login.
Wallpanel doesn't reload an iframe whose address stays the same (`iframe_load_unchanged` is off by
default), which is what you want: the collages change inside the page.

The time between collages is the app's `interval_seconds`. Wallpanel's `display_time` is not
used for this.

### Stepping back and forward

On the page, **tap the strip at the left edge to go back** and **the strip at the right edge to go
forward**. Each strip is `nav_zone_percent` wide (15% by default, the same width wallpanel uses for its own
zones). **A tap in the middle leaves the screensaver** (see below). On a touch screen you can also **swipe right for back and left for forward** anywhere on
the page. The arrow keys work too. After a step the slideshow stays on that collage for
`manual_pause_seconds` (at least `interval_seconds`) before it moves on by itself. Going back
reaches every collage of the day, and past the first one it wraps around to the last.

A **single tap on the date label** (bottom right) opens the info screen. Pressing and holding
anywhere, or the `i` key, opens it too, which helps if you turned the caption off.

Wallpanel has its own tap zones at the same edges (`touch_zone_size_next_image` and
`touch_zone_size_previous_image`, 15% by default) that step its own playlist. If a tap at the edge
of your tablet does something odd, or nothing, set those two wallpanel options to `0`, or move our
strips with `nav_zone_percent`.

Taps and swipes only reach the page if wallpanel lets the iframe receive them, which is
`iframe_interaction: true` in the example above. Without it wallpanel keeps the touches for
itself and the page can't step.

### Leaving the screensaver

With `iframe_interaction: true` the whole page receives the touches, so a tap on it never reaches
wallpanel, and wallpanel's own "stop on touch" (`stop_screensaver_on_mouse_click`) can't see it.
So **a tap in the middle of the page asks wallpanel to stop itself**, using the
`stopScreensaver()` function that wallpanel documents for JavaScript. A tap on the info screen only
closes the info screen (the next tap in the middle then leaves).

This works because the page is served from Home Assistant's own address, so it can reach the
wallpanel on the page around it. It depends on how Home Assistant and wallpanel name their
elements (`home-assistant`, `home-assistant-main`, `wallpanel-view`), so a future update could
break it; the page then just ignores the tap and writes a note to the browser console. When the
page is opened on its own there is no wallpanel to ask. Other ways of leaving the screensaver
still work, such as a key press, camera motion or wallpanel's `screensaver_entity` helper.

### Flagging photos you don't want

Tap the date label (or press and hold the page) to open the info screen. At the top it shows small versions of the photos
in the collage on screen, each with two buttons:

- **✕ (red): ban.** The photo is never shown again, in any profile.
- **? (orange): it doesn't belong here.** A strange match for this profile: that profile won't use
  the photo again, other profiles still can.

The photo leaves the frame at once and is removed from all of today's cached collages (a collage
left with no photo is dropped, and the photo's file is deleted from the cache). At the next daily
fetch the app also filters it out of Immich's results, before `search_top` picks the best ones,
so it isn't chosen again. Nothing changes in Immich itself.

The flags are kept in `flags.json`, next to `profiles.yaml` in the app's config folder (locally the
file set by `FLAGS_FILE`, default `flags.json`):

```json
{
  "flags": [
    {"kind": "ban", "id": "e7171f2a-cf84-4152-a3cf-45b2611f297a", "profile": "Nature", "at": "2026-12-06T09:27:57"},
    {"kind": "exclude", "id": "28892582-1dd0-4f59-904c-c7209d3dd48c", "profile": "Nature", "at": "2026-12-06T09:31:02"}
  ]
}
```

To undo a flag, delete its entry (the `id` is the photo's id in Immich, so you can look it up
there). The app re-reads the file before every daily fetch, so the photo can come back at the next
one. If the file is edited into something that isn't valid JSON, flagging stops with a message
instead of overwriting it, and the flags loaded earlier stay in force until you fix it. An
`exclude` flag belongs to the profile's name, so renaming a profile makes its flags stop applying.

The buttons, like stepping, need `iframe_interaction: true` in wallpanel.

### Showing one profile on a dashboard

The page takes `?profile=<name>` to show one profile only, for example one for the kitchen and one
for the hall. Spaces in the name become `%20`. Open the info screen to get the ready-made line
for each profile. Home Assistant's `/app/<app-id>` page may not pass the query on to the app; if the
profile isn't applied, use the `/api/hassio_ingress/<token>/` address for that dashboard.

### If it stays black

- Open the app from the sidebar. A collage there means the problem is in the wallpanel setup, an
  error message means a problem with the app. The message is also in the app's **Log**.
- Check that `image_url` starts with `iframe+` and that the address matches the one in the address
  bar when you open the app.
- "Preparing today's collages" means the day's set is being built; it goes away by itself. If it
  says "Could not prepare" the message gives the reason, usually that Immich can't be reached.
- "No collages today" or "too few matching photos" means the profiles found fewer than
  `min_photos` matching photos for today. Try a wider `window_days` or fewer filters.
- Stepping by tap doesn't work: see `iframe_interaction` above. Stepping with the arrow keys in
  the sidebar view shows whether the page itself is fine.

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
`MAX_YEARS_AGO`, `INTERVAL_SECONDS`, `MANUAL_PAUSE_SECONDS`, `NAV_ZONE_PERCENT`, `DAILY_COLLAGES`, `DAILY_FETCH_TIME`,
`CACHE_DIR`, `FLAGS_FILE`, `SHOW_CAPTION`, `HOST`, `PORT`.

Plain Docker: `docker build --target standalone -t immich-collage .`, then run it with the
variables above, a `profiles.yaml` mounted at `/config/profiles.yaml`, and a folder mounted at
`/cache` to keep the photo cache across restarts. There is no login in
that image, so keep it on a trusted network.

### How it works

- `daily.py`: the daily batch. It builds the day's collages with `selection.py`, downloads their
  previews, and writes a manifest. `cache.py` stores images and manifests on disk, with atomic
  writes and cleanup of old days. The page loads the manifest from `/api/day`.
- `flags.py`: the flagged photos and `flags.json`. `selection.py` masks them out of Immich's
  results, and `DailyBatch.flag()` removes them from the cached collages at once.
- `selection.py`: per past year, a ±N-day window; one Immich search per profile, year and
  person or search text; never repeats a photo until the pool is used up.
- `static/layout.js`: random layouts of nested splits, keeping the one that crops the photos
  least and has no thin strips.
- Faces for the crop come from Immich's `/faces` endpoint, preferring the profile's own people.
- All URLs are relative so the page works behind Home Assistant ingress.
