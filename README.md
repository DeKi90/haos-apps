# Home Assistant apps

A collection of [Home Assistant](https://www.home-assistant.io) apps (add-ons) by Denis Kirchhübel.

## Apps

| App | What it does | Docs |
| --- | --- | --- |
| **[MP3 Tagger](mp3tagger/)** | Web GUI to edit the ID3 tags and cover art of audio files, with MusicBrainz lookup. Also runs as plain Docker. | [README](mp3tagger/README.md) · [Options](mp3tagger/DOCS.md) |
| **[Immich Collage](immichCollage/)** | Slideshow of "on this day" collages from [Immich](https://immich.app), made for lovelace-wallpanel. | [README](immichCollage/README.md) · [Options](immichCollage/DOCS.md) |

## Installation

In Home Assistant open **Settings → Apps → Install app → ⋮ → Repositories**, add

```
https://github.com/DeKi90/haos-apps
```

and install the app you want from the store. The repository has to be public for Home Assistant
to clone it; see the app readmes for the alternative of installing an app folder locally.
