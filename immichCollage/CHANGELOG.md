# Changelog

## 0.2.1

- Back and forward are now narrow tap strips at the left and right edge of the page
  (`nav_zone_percent`, default 15%, like wallpanel's own zones) instead of thirds. A tap in the
  middle leaves the wallpanel screensaver (it asks wallpanel to stop itself).
- A single tap on the date label opens the info screen (long-press and the `i` key still work).

## 0.2.0

- **Daily cache.** Once a day (`daily_fetch_time`, default 04:00) the app builds `daily_collages`
  collages and downloads their photos to `/data/cache`. The rest of the day everything is served
  from disk, so the machine that stores your photos can sleep. A changed configuration rebuilds
  the day's set at the next start.
- **Step back and forward.** Tap the left or right third of the page, swipe, or use the arrow keys.
  Auto-advance pauses for `manual_pause_seconds` after a step. Needs `iframe_interaction: true` in
  wallpanel.
- The address overlay now opens with a long-press (or the `i` key). It also shows the photos of
  the collage on screen, each with a red ✕ (never show again) and a ? (doesn't belong in this
  profile). Flagged photos are removed from the day's collages at once and masked from Immich's
  results at the next fetch. The flags are kept in `flags.json` in the config folder.
- Removed `/api/next`; the page uses `/api/day`.

## 0.1.4

- New profile key `search_top`: keep only the best N smart search results of each search and year.

## 0.1.3

- Tap the page (or press `i`) to see the ingress address and the ready-made wallpanel
  `image_url` lines, one per profile.

## 0.1.2

- The sidebar entry is now shown to non-admin users too (`panel_admin: false`).

## 0.1.1

- Marked as stable.
- Documentation: profiles guide and wallpanel setup.

## 0.1.0

- First version: "on this day" collages from Immich, profiles for people / smart search /
  place / tags / favorites, face-aware crops, self-running page for lovelace-wallpanel.
