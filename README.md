# Daily reels

Makes and posts two short videos every morning for the Hindu Calendar app:

- **Panchang**: date, tithi, sunrise and sunset, the five limbs of the panchang, today's shloka (27.5 s)
- **Rashifal**: all 12 signs with lucky number and colour (30.5 s)

Everything in the videos is drawn in code (HTML/SVG + ffmpeg), with open-licence fonts.

## How it runs

`.github/workflows/daily.yml` runs at 05:15 IST every day on GitHub Actions:

1. `pipeline.py` reads `data/<date>.json`, runs `make_reel.py`, and uploads both videos to Firebase Storage
2. `post_today.py` posts them to Instagram, Facebook, YouTube Shorts, and X and LinkedIn (through Buffer), then removes them from Storage

The `data/` files are exported once a month from the app's own panchang and rashifal engines and pushed here.
The job warns when fewer than 20 days of data are left and fails if today's file is missing.

To test, open **Actions > Daily reels > Run workflow** and tick **make_only**. Download the videos from the run page.

## Run it on your computer

Needs Python 3.10+, Chrome or Edge, and `pip install imageio-ffmpeg`.

```
python make_reel.py --kind both --date 2026-12-08
```

Videos go to `output/`.

## Music

Tracks in `music/panchang/`, `music/rashifal/` or `music/` are used in turn, one per day.
Without any, a tanpura drone is synthesised by the script.
Only add music you have the rights to (for example the YouTube Audio Library or Pixabay Music).

## Secrets

Settings > Secrets and variables > Actions. A missing secret only switches off that platform.

| Secret | For |
|---|---|
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Storage (required) |
| `META_ACCESS_TOKEN`, `INSTAGRAM_BUSINESS_ACCOUNT_ID`, `FACEBOOK_PAGE_ID` | Instagram, Facebook |
| `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` | YouTube Shorts |
| `BUFFER_ACCESS_TOKEN`, `BUFFER_TWITTER_CHANNEL_ID`, `BUFFER_LINKEDIN_CHANNEL_ID` | X, LinkedIn |

This repository is public. Never commit keys or `meta_config.json`; `.gitignore` blocks the usual names.

## Licences

Fonts in `assets/fonts/` are under the SIL Open Font License (`OFL-fonts.txt`).
