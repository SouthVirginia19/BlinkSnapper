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
