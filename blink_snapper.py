#!/usr/bin/env python3
"""
blink_snapper.py — снимает состояние друзей из Blink API раз в N секунд.
Сохраняет JSONL/CSV, лог изменений, HTML-отчёт и трек по одному человеку.
Умеет обновлять accessToken через refreshToken при 401.
"""

import argparse
import csv
import html
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

API_URL = "https://pin.apiblink.ru/api/map/markers"
ONLINE_URL = "https://pin.apiblink.ru/api/online"

# Кандидаты на refresh-эндпоинт. Если знаешь точный — передай --refresh-url.
REFRESH_URL_CANDIDATES = [
    "https://pin.apiblink.ru/api/auth/refresh",
    "https://pin.apiblink.ru/api/auth/token/refresh",
    "https://pin.apiblink.ru/api/account/refresh",
    "https://pin.apiblink.ru/api/session/refresh",
]

BASE_HEADERS = {
    "User-Agent": "Blink/1.36 227; com.blinkmap Android/32",
    "Accept": "*/*",
    "Accept-Encoding": "gzip",
}

WEB_HEADERS = {
    "X-User-Agent": "web_client (client 0.1.118)",
    "Referer": "https://web.blinkmap.com/",
    "Origin": "https://web.blinkmap.com",
}


class TokenState:
    def __init__(self, access, refresh=None, refresh_url=None):
        self.access = access
        self.refresh = refresh
        self.refresh_url = refresh_url
        self.last_refresh_ts = 0

    def headers(self, mode="web"):
        h = dict(BASE_HEADERS)
        h["Authorization"] = f"Bearer {self.access}"
        if mode == "web":
            h.update(WEB_HEADERS)
        return h

    def try_refresh(self, log_prefix="[refresh]"):
        if not self.refresh:
            print(f"{log_prefix} нет refreshToken, обновить нельзя")
            return False
        urls = [self.refresh_url] if self.refresh_url else REFRESH_URL_CANDIDATES
        body_variants = [
            {"refresh_token": self.refresh},
            {"refreshToken": self.refresh},
            {"token": self.refresh},
        ]
        for url in urls:
            for body in body_variants:
                try:
                    r = requests.post(
                        url,
                        json=body,
                        headers={**BASE_HEADERS, **WEB_HEADERS,
                                 "Content-Type": "application/json"},
                        timeout=15,
                    )
                except requests.RequestException as e:
                    print(f"{log_prefix} {url} — ошибка сети: {e}")
                    continue
                if r.status_code in (200, 201):
                    try:
                        data = r.json()
                    except ValueError:
                        print(f"{log_prefix} {url} — 200, но не JSON: {r.text[:200]}")
                        continue
                    new_access = (
                        data.get("accessToken")
                        or data.get("access_token")
                        or data.get("token")
                    )
                    if new_access:
                        self.access = new_access
                        new_refresh = (
                            data.get("refreshToken")
                            or data.get("refresh_token")
                        )
                        if new_refresh:
                            self.refresh = new_refresh
                        self.last_refresh_ts = time.time()
                        print(f"{log_prefix} OK: новый accessToken получен через {url}")
                        return True
                    print(f"{log_prefix} {url} — 200, но в ответе нет токена: {data}")
                elif r.status_code in (400, 401, 403, 404, 405):
                    # пробуем следующий вариант
                    continue
                else:
                    print(f"{log_prefix} {url} — HTTP {r.status_code}: {r.text[:200]}")
        print(f"{log_prefix} не удалось обновить. Проверь URL в DevTools → Network "
              f"(запрос при обновлении страницы) и передай --refresh-url.")
        return False


def ts_to_str(ts):
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return str(ts)


def api_get(url, tok, mode="web", timeout=25, retry_on_401=True):
    r = requests.get(url, headers=tok.headers(mode), timeout=timeout)
    if r.status_code == 401 and retry_on_401:
        if tok.try_refresh():
            r = requests.get(url, headers=tok.headers(mode), timeout=timeout)
    return r


def fetch_markers(tok, mode="web", timeout=25):
    return api_get(API_URL, tok, mode, timeout)


def fetch_online(tok, mode="web", timeout=10):
    return api_get(ONLINE_URL, tok, mode, timeout)


def flatten(data, online_map, captured, only=None):
    rows = []
    markers = []
    if data.get("my_marker"):
        markers.append(data["my_marker"])
    markers.extend(data.get("markers", []) or [])

    for m in markers:
        acc = m.get("account", {}) or {}
        geo = m.get("geo", {}) or {}
        uid = str(acc.get("id"))
        uname = (acc.get("username") or "").strip()

        if only:
            if not (uid in only or uname in only or uname.lower() in only):
                continue

        online = online_map.get(uid, {})
        rows.append({
            "captured": captured,
            "user_id": uid,
            "username": uname,
            "lat": geo.get("latitude"),
            "lon": geo.get("longitude"),
            "accuracy": geo.get("accuracy"),
            "charge": geo.get("charge"),
            "last_update_ts": geo.get("last_update_ts"),
            "last_update": ts_to_str(geo.get("last_update_ts")),
            "first_entry_ts": geo.get("first_entry_ts"),
            "last_online_ts": acc.get("last_online_ts"),
            "last_online": ts_to_str(acc.get("last_online_ts")),
            "online_now": online.get("online"),
            "online_ts": ts_to_str(online.get("timestamp")),
            "is_me": m is data.get("my_marker"),
        })
    return rows


def load_jsonl(path, limit=None):
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows[-limit:] if limit else rows


def fmt_local(ts):
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(ts)


def build_report(out_dir, limit=5000):
    rows = load_jsonl(os.path.join(out_dir, "snapshots.jsonl"), limit)
    if not rows:
        return None

    now = time.time()
    stale_after = 30 * 60  # 30 минут без обновления last_update → STALE

    table_rows = []
    for r in rows:
        lat, lon = r.get("lat"), r.get("lon")
        gmap = f"https://www.google.com/maps?q={lat},{lon}" if lat is not None and lon is not None else ""
        last_upd_ts = r.get("last_update_ts") or 0
        is_stale = last_upd_ts and (now - last_upd_ts > stale_after)
        row_class = ' class="stale"' if is_stale else ""
        table_rows.append(
            f"<tr{row_class}>"
            f"<td>{html.escape(fmt_local(r.get('captured')))}</td>"
            f"<td>{html.escape(str(r.get('username','')))}</td>"
            f"<td>{html.escape(str(r.get('user_id','')))}</td>"
            f"<td>{html.escape(str(lat))}</td>"
            f"<td>{html.escape(str(lon))}</td>"
            f"<td>{'<a href=\"'+gmap+'\" target=\"_blank\">карта</a>' if gmap else ''}</td>"
            f"<td>{html.escape(str(r.get('accuracy','')))}</td>"
            f"<td>{html.escape(str(r.get('charge','')))}</td>"
            f"<td>{html.escape(str(r.get('last_update','')))}</td>"
            f"<td>{html.escape(str(r.get('last_online','')))}</td>"
            f"<td>{html.escape(str(r.get('online_now','')))}</td>"
            f"<td>{'STALE' if is_stale else ''}</td>"
            "</tr>"
        )

    doc = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<title>Blink snapshots</title>
<style>
 body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        background:#111; color:#eee; margin:20px; }}
 h1 {{ font-size:18px; }}
 .bar {{ margin-bottom:12px; }}
 input[type=text] {{ padding:6px 8px; width:260px; background:#222; color:#eee;
                    border:1px solid #444; border-radius:4px; }}
 table {{ border-collapse: collapse; width:100%; font-size:13px; }}
 th, td {{ border:1px solid #333; padding:4px 6px; text-align:left; }}
 th {{ background:#1d1d1d; cursor:pointer; user-select:none; position:sticky; top:0; }}
 tr:nth-child(even) {{ background:#171717; }}
 tr.stale td {{ color:#c66; }}
 a {{ color:#6cf; }}
</style></head><body>
<h1>Blink snapshots — последние {len(table_rows)} записей</h1>
<div class="bar">
  <input type="text" id="filter" placeholder="фильтр по username / user_id">
  <span id="count"></span>
</div>
<table id="t"><thead><tr>
  <th>captured</th><th>username</th><th>user_id</th><th>lat</th><th>lon</th>
  <th>map</th><th>accuracy</th><th>charge</th><th>last_update</th>
  <th>last_online</th><th>online_now</th><th>stale</th>
</tr></thead><tbody>
{''.join(table_rows)}
</tbody></table>
<script>
const tbody = document.querySelector('#t tbody');
const filter = document.getElementById('filter');
const count = document.getElementById('count');
function updateCount() {{
  const vis = [...tbody.rows].filter(r => r.style.display !== 'none').length;
  count.textContent = 'видно: ' + vis + ' из ' + tbody.rows.length;
}}
filter.addEventListener('input', () => {{
  const q = filter.value.toLowerCase();
  for (const r of tbody.rows)
    r.style.display = r.textContent.toLowerCase().includes(q) ? '' : 'none';
  updateCount();
}});
document.querySelectorAll('#t th').forEach((th, idx) => {{
  let asc = true;
  th.addEventListener('click', () => {{
    const rows = [...tbody.rows];
    rows.sort((a,b) => {{
      const x = a.cells[idx].textContent.trim(), y = b.cells[idx].textContent.trim();
      const nx = parseFloat(x), ny = parseFloat(y);
      if (!isNaN(nx) && !isNaN(ny)) return asc ? nx - ny : ny - nx;
      return asc ? x.localeCompare(y) : y.localeCompare(x);
    }});
    rows.forEach(r => tbody.appendChild(r));
    asc = !asc;
  }});
}});
updateCount();
</script></body></html>"""

    report = os.path.join(out_dir, "report.html")
    with open(report, "w", encoding="utf-8") as f:
        f.write(doc)
    return report


def build_track(out_dir, key, limit=20000):
    """Страница трека для одного человека. key — user_id или username."""
    rows = load_jsonl(os.path.join(out_dir, "snapshots.jsonl"), limit)
    key_l = key.lower()
    mine = [r for r in rows
            if str(r.get("user_id")) == key or (r.get("username") or "").lower() == key_l]
    if not mine:
        return None

    # дедуп по координатам (сохраняем время первого появления в точке)
    pts = []
    seen = set()
    for r in mine:
        lat, lon = r.get("lat"), r.get("lon")
        if lat is None or lon is None:
            continue
        sig = (round(float(lat), 6), round(float(lon), 6))
        if sig in seen:
            continue
        seen.add(sig)
        pts.append({
            "lat": float(lat), "lon": float(lon),
            "t": r.get("captured"),
            "last_update": r.get("last_update"),
        })
    if not pts:
        return None

    name = mine[-1].get("username") or key
    pts_js = json.dumps(pts, ensure_ascii=False)

    doc = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<title>Track — {html.escape(name)}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
 html,body,#map {{ height:100%; margin:0; background:#111; }}
 .info {{ position:absolute; z-index:1000; left:10px; top:10px;
          background:rgba(17,17,17,.85); color:#eee; padding:8px 10px;
          font:13px system-ui, sans-serif; border:1px solid #333; border-radius:6px; }}
 .info a {{ color:#6cf; }}
</style></head><body>
<div id="map"></div>
<div class="info">
  <b>{html.escape(name)}</b> · точек: {len(pts)}<br>
  последняя: <span id="last"></span><br>
  <a href="report.html">← отчёт</a>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const pts = {pts_js};
const map = L.map('map');
L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',
  {{maxZoom:19, attribution:'© OpenStreetMap'}}).addTo(map);

const latlngs = pts.map(p => [p.lat, p.lon]);
if (latlngs.length > 1) {{
  L.polyline(latlngs, {{color:'#6cf', weight:3, opacity:.8}}).addTo(map);
}}
pts.forEach((p, i) => {{
  const isLast = i === pts.length - 1;
  const m = L.circleMarker([p.lat, p.lon], {{
    radius: isLast ? 8 : 4,
    color: isLast ? '#ff5' : '#6cf',
    fillColor: isLast ? '#ff5' : '#6cf',
    fillOpacity: isLast ? 1 : .7,
    weight: isLast ? 3 : 1,
  }}).addTo(map);
  const t = p.t ? new Date(p.t*1000).toLocaleString() : '';
  m.bindPopup(`<b>${{i+1}}</b><br>${{t}}<br>${{p.lat.toFixed(6)}}, ${{p.lon.toFixed(6)}}`);
}});
map.fitBounds(latlngs, {{padding:[30,30]}});
const lastP = pts[pts.length-1];
document.getElementById('last').innerHTML =
  `${{lastP.lat.toFixed(5)}}, ${{lastP.lon.toFixed(5)}} ` +
  `<a href="https://www.google.com/maps?q=${{lastP.lat}},${{lastP.lon}}" target="_blank">gmaps</a>`;
</script></body></html>"""

    track = os.path.join(out_dir, f"track_{key}.html")
    with open(track, "w", encoding="utf-8") as f:
        f.write(doc)
    return track


def snapshot(tok, out_dir, mode="web", only=None, report_limit=5000, track_key=None):
    captured = time.time()

    r = fetch_markers(tok, mode)
    if r.status_code != 200:
        return None, f"markers HTTP {r.status_code}: {r.text[:300]}"
    try:
        data = r.json()
    except ValueError:
        return None, f"markers not JSON: {r.text[:300]}"

    online_map = {}
    try:
        ro = fetch_online(tok, mode)
        if ro.status_code == 200:
            for o in ro.json():
                online_map[str(o.get("account_id"))] = {
                    "online": o.get("online"),
                    "timestamp": o.get("timestamp"),
                }
    except Exception:
        pass

    rows = flatten(data, online_map, captured, only)

    os.makedirs(out_dir, exist_ok=True)

    jsonl = os.path.join(out_dir, "snapshots.jsonl")
    with open(jsonl, "a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    csv_path = os.path.join(out_dir, "snapshots.csv")
    write_header = not os.path.exists(csv_path)
    if rows:
        with open(csv_path, "a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            if write_header:
                w.writeheader()
            for row in rows:
                w.writerow(row)

    changes_path = os.path.join(out_dir, "changes.log")
    state_path = os.path.join(out_dir, "state.json")
    state = {}
    if os.path.exists(state_path):
        try:
            state = json.load(open(state_path, encoding="utf-8"))
        except Exception:
            state = {}

    with open(changes_path, "a", encoding="utf-8") as ch:
        for row in rows:
            uid = row["user_id"]
            prev = state.get(uid)
            cur = {"lat": row["lat"], "lon": row["lon"], "ts": captured}
            if prev is None:
                ch.write(f"[{ts_to_str(captured)}] NEW {row['username']} ({uid}) "
                         f"at {row['lat']},{row['lon']}\n")
            elif (prev.get("lat"), prev.get("lon")) != (cur["lat"], cur["lon"]):
                gmap = f"https://www.google.com/maps?q={row['lat']},{row['lon']}"
                ch.write(f"[{ts_to_str(captured)}] MOVED {row['username']} ({uid}) "
                         f"{prev.get('lat')},{prev.get('lon')} -> {cur['lat']},{cur['lon']} | {gmap}\n")
            state[uid] = cur

    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    build_report(out_dir, report_limit)

    if track_key:
        build_track(out_dir, track_key)

    return rows, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default=os.environ.get("BLINK_TOKEN"),
                    help="accessToken (wat-...) или env BLINK_TOKEN")
    ap.add_argument("--refresh-token", default=os.environ.get("BLINK_REFRESH_TOKEN"),
                    help="refreshToken (watr-...) для автообновления при 401")
    ap.add_argument("--refresh-url", default=None,
                    help="точный URL refresh-эндпоинта (если знаешь из DevTools)")
    ap.add_argument("--mode", choices=["web", "android"], default="web")
    ap.add_argument("--interval", type=int, default=900)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--out", default="./blink_snaps")
    ap.add_argument("--only", default=None,
                    help="фильтр: user_id или username через запятую")
    ap.add_argument("--track-user", default=None,
                    help="user_id или username для track_<key>.html")
    ap.add_argument("--report-limit", type=int, default=5000)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    if not args.token:
        print("Нет --token и не задана переменная BLINK_TOKEN", file=sys.stderr)
        sys.exit(2)

    only = None
    track_key = args.track_user
    if args.only:
        parts = [p.strip() for p in args.only.split(",") if p.strip()]
        only = set()
        for p in parts:
            only.add(p)
            only.add(p.lower())
        if not track_key and len(parts) == 1:
            track_key = parts[0]

    tok = TokenState(args.token, args.refresh_token, args.refresh_url)

    while True:
        rows, err = snapshot(tok, args.out, args.mode, only, args.report_limit, track_key)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if err:
            print(f"[{now}] ERROR: {err}")
        else:
            print(f"[{now}] snapshot: {len(rows)} rows -> {args.out}"
                  + (f", track -> track_{track_key}.html" if track_key else ""))
            if args.debug:
                for row in rows:
                    print("   ", row["username"], row["lat"], row["lon"], row["last_update"])
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()