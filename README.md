# Blink Friends Tracker

**Unofficial Blink API toolkit: a Flask web map of friends plus a periodic
location snapper with HTML reports, Leaflet tracks and change logs.**

![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![Flask](https://img.shields.io/badge/flask-3.x-black)
![License](https://img.shields.io/badge/license-MIT-green)

An unofficial set of tools for working with the Blink API (`pin.apiblink.ru`):
a web interface with a friends map, and a script for periodic location
snapshots, route tracking and change detection.

## ⚠️ Disclaimer

- This project is not affiliated with the Blink developers and uses an unofficial API.
- The API may change at any time — the tools will stop working if it does.
- Use it only for your own accounts and with the consent of the people whose data you track.
- Access tokens are sensitive data. Do not publish them or commit them to the repository.

## Features

### `main.py` — web interface

- Friends map with last known coordinates
- Online status, battery level, last update time
- Sending stickers, steps, buzz, geolocation
- Chats, voice messages and video orbs (via ffmpeg)
- Local Timeline snapshot

### `blink_snapper.py` — snapshots and tracks

- Periodic snapshots of friends' state (JSONL + CSV)
- HTML report with filter and sorting (`report.html`)
- Per-user track on Leaflet (`track_<key>.html`)
- Change log `NEW` / `MOVED` (`changes.log`)
- `STALE` detection — phone has not updated geo for > 30 minutes
- Automatic token refresh via `refreshToken`
- Filter by specific users (`--only`)

## Requirements

- **Python 3.12** (recommended) or 3.13+ with the `audioop-lts` package
- **ffmpeg** (`ffmpeg.exe` in the project root) — for voice/video in `main.py`;
  not needed for `blink_snapper.py`

## Installation

```powershell
git clone https://github.com/<USERNAME>/blink-friends-tracker.git
cd blink-friends-tracker
py -m pip install -r requirements.txt
```
Optional: place ffmpeg.exe next to main.py if you need voice messages and video orbs.
Getting tokens

Tokens can be extracted from the Blink web app:

    Open https://web.blinkmap.com and sign in.

    DevTools (F12) → Storage tab → Local Storage → https://web.blinkmap.com.

    Find accessToken (wat-...) and refreshToken (watr-...).

    accessToken lives for a few hours; refreshToken lets you renew it.

Never commit tokens. Pass them via arguments or the environment variables
BLINK_TOKEN, BLINK_REFRESH_TOKEN.
Usage
Web interface
powershell

py main.py

Open http://127.0.0.1:5000/.
Snapper

One-shot snapshot:
powershell

py blink_snapper.py --token "wat-..." --once

Track every 15 minutes with a filter for one person:
powershell

py blink_snapper.py --token "wat-..." --refresh-token "watr-..." --interval 900 --only "USER_ID_OR_USERNAME" --debug

If --only has a single value, track_<key>.html is generated automatically.
You can also specify the tracked user separately: --track-user "USER_ID_OR_USERNAME".

Output goes to blink_snaps/:
file	contents
report.html	snapshot table: filter, sorting, STALE marker
track_<key>.html	Leaflet map: route, points by time, last position
snapshots.jsonl	full snapshot log (JSON Lines)
snapshots.csv	same, for Excel
changes.log	only NEW / MOVED + Google Maps links
state.json	last known position per user
Environment variables

blink_snapper.py reads BLINK_TOKEN and BLINK_REFRESH_TOKEN if arguments are not passed:
powershell

$env:BLINK_TOKEN="wat-..."
$env:BLINK_REFRESH_TOKEN="watr-..."
py blink_snapper.py --interval 900

Project structure
text

## Project structure

```text
.
├── main.py              # Flask web server + API client
├── blink_snapper.py     # snapshots, report, track
├── accounts.py          # accounts and sessions
├── timeline.py          # local snapshot database
├── chat.py              # chats and websockets
├── templates/
│   └── index.html       # map frontend
├── requirements.txt
├── .gitignore
├── .env.example
├── LICENSE
└── README.md
```

Security

    logs/, blink_snaps/, *.db, *.jsonl, *.csv are gitignored.

    Never commit tokens, sessionId, or personal data.

    Before publishing, check accounts.py and other files for hardcoded credentials.
