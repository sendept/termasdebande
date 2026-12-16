#!/usr/bin/env python3
"""Fetch the OFFICIAL weekly level of Las Conchas from embalses.net and
save it to data/water-level.json. Run by GitHub Actions on a schedule,
because embalses.net blocks requests from the DreamHost server.

Uses only the og:description meta tag (official weekly figure).
Never the "Tiempo Real" table, which is unconfirmed.
"""
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://www.embalses.net/pantano-706-las-conchas.html"
OUT = Path(__file__).resolve().parent.parent / "data" / "water-level.json"

req = urllib.request.Request(URL, headers={
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.7",
})


def fail(msg):
    # "::error::" makes GitHub show the message as a public annotation on the run.
    print(f"::error::{msg}")
    sys.exit(1)


try:
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
except urllib.error.HTTPError as e:
    body = e.read().decode("utf-8", "replace")
    snippet = " ".join(re.sub(r"<[^>]+>", " ", body).split())[:200]
    fail(f"embalses.net answered HTTP {e.code}: {snippet}")
except Exception as e:  # network errors, timeouts
    fail(f"could not reach embalses.net: {type(e).__name__}: {e}")

m = re.search(r'<meta[^>]+og:description[^>]+content="([^"]*)"', html) or \
    re.search(r'<meta[^>]+content="([^"]*)"[^>]+og:description', html)
if not m:
    fail("og:description not found in the page")
desc = m.group(1)

p = re.search(r"(\d{1,3})(?:[.,](\d{1,2}))?\s*%", desc)
if not p:
    fail(f"percentage not found in: {desc}")
percentage = float(f"{p.group(1)}.{p.group(2) or '0'}")
if not 0 <= percentage <= 100:
    fail(f"implausible percentage {percentage}")

d = re.search(r"Datos del ([^.]+)\.", desc)
data_date = d.group(1).strip() if d else None

old = {}
if OUT.exists():
    old = json.loads(OUT.read_text())

if old.get("percentage") == percentage and old.get("data_date") == data_date:
    print(f"unchanged: {percentage}% ({data_date})")
    sys.exit(0)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({
    "percentage": percentage,
    "data_date": data_date,
    "source": URL,
    "source_text": desc,
    "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
}, ensure_ascii=False, indent=2) + "\n")
print(f"updated: {percentage}% ({data_date})")
