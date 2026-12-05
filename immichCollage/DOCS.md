# Immich Collage

Shows a slideshow of collages made from your Immich photos taken around today's date in past
years (±3 days by default), like Immich's memories, filtered by profiles.

## Configuration

| Option | Meaning |
| --- | --- |
| `immich_url` | Address of Immich, e.g. `http://192.168.1.10:2283` |
| `immich_api_key` | An Immich API key (needs `asset.read`, `asset.view`, `person.read`, `tag.read`) |
| `window_days` | Days before and after today's date (default 3) |
| `min_photos` / `max_photos` | Photos per collage, picked at random in between (default 3 to 6) |
| `min_years_ago` / `max_years_ago` | Which past years to use (default 1 to 20) |
| `interval_seconds` | Seconds each collage stays on screen (default 30) |
| `show_caption` | Small "3 years ago · Dec 2023" caption (month and year; a range if the photos span months) |

## Profiles

On first start the app creates `profiles.yaml` in its config folder
(`/addon_configs/<slug>/` on the host; the File editor or Samba app can edit it). It holds
named profiles with filters: `people`, `people_match`, `search`, `city`, `state`, `country`,
`tags`, `favorites`, `weight`, and `window_days`, `min_photos`, `max_photos`, which override the
global options for that profile (`search` may be a list: any of the texts). Restart the app after changing it. Without profiles every photo
of the day qualifies.

The slideshow alternates between profiles; open the page with `?profile=<name>` to show one only.

## Lovelace wallpanel

The page runs itself, so wallpanel only needs to display it. Open the app from the sidebar to find
its ingress URL (`/api/hassio_ingress/<token>/`, with the trailing slash) and use it as:

```yaml
wallpanel:
  enabled: true
  image_url: "iframe+/api/hassio_ingress/<token>/?profile=Family"
```

## Notes

- Photos are proxied by the app; the browser never sees the Immich address or API key.
- Collages need at least 3 photos. If a day has fewer, the window is widened up to 4×.
- Videos are skipped.
