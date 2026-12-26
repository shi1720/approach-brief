"""Source-linked close-approach briefing for Fly.io Sprites."""
import datetime as dt
import html
import json
import math
import os
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

DAYS = 3
LUNAR_KM = 384_400
SAMPLE = dt.date(2025, 5, 14)
SOURCE = "https://api.nasa.gov/"
cache = {}
cache_lock = threading.Lock()


def get_gateway():
    override = os.getenv("NASA_GATEWAY")
    if override:
        return override.rstrip("/")
    data = json.loads(subprocess.check_output(
        ["sprite-env", "connectors", "find", "nasa-neows"], timeout=5
    ))
    if data.get("match") != "connected":
        raise RuntimeError("The nasa-neows connector is unavailable.")
    return data["connector"]["gateway_base_url"].rstrip("/")


def approaches(payload, start, end):
    rows = {}
    for group in payload["near_earth_objects"].values():
        for obj in group:
            for approach in obj["close_approach_data"]:
                day = dt.date.fromisoformat(approach["close_approach_date"])
                if approach["orbiting_body"] != "Earth" or not start <= day <= end:
                    continue
                km = float(approach["miss_distance"]["kilometers"])
                speed = float(approach["relative_velocity"]["kilometers_per_second"])
                if not (math.isfinite(km) and km > 0 and math.isfinite(speed) and speed >= 0):
                    continue
                tag = str(obj["neo_reference_id"])
                if not re.fullmatch(r"[0-9]+", tag):
                    continue
                epoch = int(approach["epoch_date_close_approach"])
                when = dt.datetime.fromtimestamp(epoch / 1000, dt.timezone.utc)
                rows[tag, epoch] = {
                    "name": str(obj["name"]), "km": km, "speed": speed,
                    "when": when,
                    "source": "https://ssd.jpl.nasa.gov/tools/sbdb_lookup.html#/?sstr=" + tag,
                }
    return sorted(rows.values(), key=lambda row: (row["km"], row["when"], row["name"]))


def brief(start):
    with cache_lock:
        entry = cache.get(start)
        if entry and time.monotonic() < entry[0]:
            return entry[1]
        end = start + dt.timedelta(days=DAYS - 1)
        params = urlencode({"start_date": start, "end_date": end})
        url = get_gateway() + "/neo/rest/v1/feed?" + params
        with urlopen(url, timeout=10) as response:
            payload = json.loads(response.read(4_000_000))
        result = approaches(payload, start, end)
        cache[start] = time.monotonic() + 1800, result
        for day in list(cache):
            if cache[day][0] < time.monotonic():
                del cache[day]
        return result


def page(start, rows, sample=False, failed=False):
    end = start + dt.timedelta(days=DAYS - 1)
    label = "Historical example" if sample else "Current NASA feed"
    if failed:
        content = "<p>NASA data is temporarily unavailable. Try the historical example or return later.</p>"
    elif not rows:
        content = "<p>NASA returned no Earth approaches in this window.</p>"
    else:
        closest = rows[0]
        fastest = max(rows, key=lambda row: row["speed"])
        detail = "".join(
            f'<tr><th scope="row"><a href="{row["source"]}">{html.escape(row["name"])}</a></th>'
            f'<td>{row["when"]:%b %d, %H:%M}</td><td>{row["km"] / LUNAR_KM:,.2f}</td>'
            f'<td>{row["speed"]:,.2f}</td></tr>' for row in rows
        )
        content = (
            f'<div class="summary"><p><b>{len(rows)}</b> recorded approaches</p>'
            f'<p><b>{closest["km"] / LUNAR_KM:,.2f} LD</b> closest pass<br>'
            f'{html.escape(closest["name"])}</p><p><b>{fastest["speed"]:,.2f} km/s</b> fastest pass<br>'
            f'{html.escape(fastest["name"])}</p></div>'
            '<div class="scroll"><table><caption>Approaches by distance from Earth</caption>'
            '<thead><tr><th scope="col">Object and source</th><th scope="col">Time (UTC)</th>'
            '<th scope="col">Distance (LD)</th><th scope="col">Speed (km/s)</th></tr></thead>'
            f'<tbody>{detail}</tbody></table></div>'
        )
    return f"""<!doctype html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Approach Brief</title>
<style>
:root{{color-scheme:dark;background:#11181e;color:#f3eee1;font:16px system-ui,sans-serif}}
body{{margin:0}}main{{max-width:930px;margin:auto;padding:clamp(20px,6vw,74px) 20px}}
header{{border-bottom:1px solid #647177; padding-bottom:22px}}
a{{color:#a8dcc4;text-underline-offset:4px}}a:focus-visible{{outline:2px solid #ffa97f;outline-offset:4px}}
h1{{font:clamp(3rem,10vw,6rem)/.94 Georgia,serif;letter-spacing:-.06em;margin:16px 0}}
h2{{font-size:1.1rem}}.label{{color:#ffa97f;font-size:.85rem;letter-spacing:.12em;text-transform:uppercase}}
p{{line-height:1.6}}nav{{display:flex;gap:22px;flex-wrap:wrap}}.summary{{display:flex;gap:22px;flex-wrap:wrap;margin:24px 0}}
.summary p{{margin:0;flex:1 1 175px;border-top:1px solid #647177;padding:12px 0}}
.summary b{{display:block;font-size:1.5rem;color:#ffa97f}}.scroll{{overflow:auto}}
table{{width:100%;border-collapse:collapse;text-align:left;min-width:520px}}caption{{text-align:left;font-weight:bold;margin:0 0 12px}}
td,th{{padding:12px 8px;border-bottom:1px solid #4c585d}}footer{{margin-top:30px;color:#c9cfcc}}
</style></head><body><main><header><div class="label">NASA near-Earth object briefing</div>
<h1>Approach Brief</h1><p>Compare recorded asteroid passes near Earth, with a source for every object.</p>
<nav aria-label="Briefing windows"><a href="/">Current window</a><a href="/sample">Historical example</a></nav></header>
<section aria-labelledby="window"><h2 id="window">{label} · {start:%b %d, %Y} to {end:%b %d, %Y}</h2>{content}</section>
<footer><p>LD is the mean Earth–Moon distance (about 384,400 km). Pass speed and distance describe an encounter, rather than an impact prediction.</p>
<a href="{SOURCE}">NASA NeoWs data documentation</a></footer></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            return self.send(200, "text/plain", "ok\n")
        if path not in ("/", "/sample"):
            return self.send(404, "text/plain", "Not found\n")
        start = SAMPLE if path == "/sample" else dt.datetime.now(dt.timezone.utc).date()
        try:
            rows = brief(start)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            # Transport errors may include an internal gateway URL.
            self.log_error("Cannot load NASA briefing (%s)", type(exc).__name__)
            return self.send(503, "text/html", page(start, [], path == "/sample", failed=True))
        return self.send(200, "text/html", page(start, rows, path == "/sample"))

    def send(self, status, content_type, body):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
