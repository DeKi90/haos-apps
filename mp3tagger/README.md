# MP3 tagger

Python based (web) GUI to manipulate ID3 audio file tags.

## Main features

- [x] Open folders / add files and show them in a sortable file list with selectable columns (filename, title, artist, album, year, track, genre, path, ...) — folders only so far, single files cannot be added yet
- [x] Multi-selection of files for batch operations
- [x] Tag panel to view and edit the tags of the selected file(s)
- [x] Batch editing of common fields across multiple files (unchanged fields are kept, differing values are shown as `<keep>`)
- [x] Support for ID3v1, ID3v2.3 and ID3v2.4 tags, including conversion between versions
- [x] Standard fields: title, artist, album, album artist, year, track, disc number, genre, comment, composer
- [x] Cover art: view, add, replace, extract and remove embedded images
- [x] Filename → Tag: derive tags from filename patterns (e.g. `%artist% - %title%`); patterns with `/` also read the folders below the opened folder
- [x] Tag → Filename: rename files from tags using a format string; with `/` in the pattern (e.g. `%artist%/%album%/%track:2% - %title%`) files are sorted into folders below the opened folder
- [x] Tag → Tag: copy values between fields
- [x] Auto-numbering of tracks
- [x] Case conversion (upper, lower, title case, sentence case)
- [x] Find and replace in tag fields, with regular expression support
- [x] Import tags from online databases (e.g. MusicBrainz, Discogs) — MusicBrainz only so far, looked up from the CD identifier (MCDI) or by name; covers from the Cover Art Archive or an iTunes search

## Optional features

- [ ] Playlist creation
- [ ] Actions: reusable, chainable batch operations (replace, case conversion, remove field, format value, ...)
- [ ] Filter / search the file list
- [x] Undo and save changes (explicit save, with indication of modified files)
- [ ] Export the file list / tags (e.g. CSV, HTML)
- [x] Display of technical file information (bitrate, sample rate, duration, size)

## Configuration

Set through environment variables (in the Home Assistant app: the app's options).

| Variable | Default | Meaning |
| --- | --- | --- |
| `MP3TAGGER_ROOTS` | `~/Music` | Folders the app may open and change; separate several with `:` |
| `MP3TAGGER_HOST` / `MP3TAGGER_PORT` | `127.0.0.1` / `8080` | Where the web server listens |
| `MP3TAGGER_CONTACT` | – | E-mail or web address sent to MusicBrainz in the User-Agent (optional) |
| `MP3TAGGER_COVER_COUNTRY` | `de` | Two-letter iTunes store country used for the cover search |

## Running

### Home Assistant

1. In Home Assistant: **Settings → Apps → Install app → ⋮ → Repositories**, add
   `https://github.com/DeKi90/haos-apps`. Home Assistant has to be able to clone that address
   without logging in, so the repository must be public.
2. Install **MP3 Tagger**. The first install builds the image on your Home Assistant machine,
   which takes a few minutes.
3. Open the app's **Configuration**, set **Music folders** (e.g. `/media/music`), start it, and
   open **MP3 Tagger** from the sidebar.

The app is served through Home Assistant's ingress (so it sits behind your Home Assistant login).
See [DOCS.md](DOCS.md) for the options.

While the repository is private, use it as a **local app** instead: with the Samba or SSH app
installed, copy this folder into Home Assistant's `addons` share (`/addons` over SSH), choose
**Check for updates** in the app store, and install **MP3 Tagger** from the **Local apps**
section. Copy the folder again after each change to update it.

### Standalone Docker

One `Dockerfile` builds two images: `standalone` (below) and `homeassistant` (the default target,
built by Home Assistant itself).

```sh
git clone https://github.com/DeKi90/haos-apps.git && cd haos-apps
docker build --target standalone -t mp3tagger mp3tagger
docker run -d --name mp3tagger -p 8080:8080 \
  --user "$(id -u):$(id -g)" \
  -v /path/to/your/music:/music \
  mp3tagger
```

Then open <http://localhost:8080>. Run it as your own user (`--user`) so that changed files keep
their owner. The same as a `docker-compose.yml`:

```yaml
services:
  mp3tagger:
    build:
      context: ./mp3tagger
      target: standalone
    user: "1000:1000"          # your uid:gid
    ports: ["8080:8080"]
    volumes: ["/path/to/your/music:/music"]
    restart: unless-stopped
```

There is no login: do not expose the port to networks you do not trust. The image defaults
`MP3TAGGER_ROOTS` to `/music` and `MP3TAGGER_HOST` to `0.0.0.0`.

### Development

```sh
poetry install
poetry run mp3tagger          # http://127.0.0.1:8080, music in ~/Music (MP3TAGGER_ROOTS)
poetry run pytest
```
