#!/usr/bin/env python3
"""Fetch the OFFICIAL weekly volume of Las Conchas from MITECO's reservoir
database (Boletín Hidrológico, BD-Embalses.zip, updated weekly) and save it
to data/water-level.json. Run by GitHub Actions.

Same official weekly figure that embalses.net shows, from the original
source. embalses.net itself blocks data-centre servers.
"""
import csv
import io
import json
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

URL = ("https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/"
       "evaluacion-de-los-recursos-hidricos/boletin-hidrologico/"
       "Historico-de-embalses/BD-Embalses.zip")
RESERVOIR = "CONCHAS"
OUT = Path(__file__).resolve().parent.parent / "data" / "water-level.json"


def fail(msg):
    print(f"::error::{msg}")  # shown publicly on the GitHub run page
    sys.exit(1)


def note(msg):
    print(f"::notice::{msg}")


def plain(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).upper()


def num(s):
    return float(str(s).strip().replace(",", "."))


def parse_date(s):
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%y %H:%M:%S", "%m/%d/%Y %H:%M:%S",
                "%Y-%m-%d %H:%M:%S", "%d/%m/%y"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            pass
    return None


# 1. Download (MITECO's server sometimes drops the connection mid-file, so retry)
data, last_error = None, None
for attempt in range(1, 6):
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 termasdebande.com"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            expected = int(resp.headers.get("Content-Length") or 0)
            body = resp.read()
        if expected and len(body) != expected:
            raise IOError(f"got {len(body)} of {expected} bytes")
        zipfile.ZipFile(io.BytesIO(body)).testzip()
        data = body
        break
    except Exception as e:
        last_error = f"{type(e).__name__}: {e}"
        print(f"attempt {attempt} failed: {last_error}")
        time.sleep(30 * attempt)
if data is None:
    fail(f"could not download MITECO database after 5 attempts: {last_error}")

zf = zipfile.ZipFile(io.BytesIO(data))
names = zf.namelist()
note(f"zip contains: {names}")

# 2. Read rows (Access .mdb or Excel)
rows = []
tmp = Path(tempfile.mkdtemp())
mdb = next((n for n in names if n.lower().endswith((".mdb", ".accdb"))), None)
xls = next((n for n in names if n.lower().endswith((".xlsx", ".xlsm"))), None)
if mdb:
    path = tmp / "db.mdb"
    path.write_bytes(zf.read(mdb))
    tables = subprocess.run(["mdb-tables", "-1", str(path)], capture_output=True, text=True).stdout.split("\n")
    tables = [t for t in tables if t.strip()]
    table = next((t for t in tables if "DATOS" in plain(t)), tables[0] if tables else None)
    if not table:
        fail("no tables in the MITECO database")
    out = subprocess.run(["mdb-export", "-D", "%Y-%m-%d", str(path), table],
                         capture_output=True, text=True)
    if out.returncode != 0:
        fail(f"mdb-export failed: {out.stderr[:300]}")
    rows = list(csv.DictReader(io.StringIO(out.stdout)))
elif xls:
    import openpyxl
    path = tmp / "db.xlsx"
    path.write_bytes(zf.read(xls))
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [str(h) for h in next(it)]
    rows = [dict(zip(header, r)) for r in it]
else:
    fail(f"no .mdb or .xlsx in the zip: {names}")

if not rows:
    fail("MITECO database has no rows")
cols = list(rows[0].keys())
note(f"columns: {cols}")

name_col = next((c for c in cols if "EMBALSE" in plain(c) and "NOMBRE" in plain(c)), None) \
    or next((c for c in cols if "NOMBRE" in plain(c) and "AMBITO" not in plain(c)), None)
date_col = next((c for c in cols if "FECHA" in plain(c)), None)
total_col = next((c for c in cols if "AGUA_TOTAL" in plain(c)), None)
now_col = next((c for c in cols if "AGUA_ACTUAL" in plain(c)), None)
if not all([name_col, date_col, total_col, now_col]):
    fail(f"unexpected columns: {cols}")

# 3. Latest Las Conchas row
mine = [r for r in rows if RESERVOIR in plain(r[name_col])]
if not mine:
    fail(f"no reservoir named like {RESERVOIR}")
note(f"matching reservoirs: {sorted(set(r[name_col] for r in mine))}")
if len(set(plain(r[name_col]) for r in mine)) > 1:
    mine = [r for r in mine if plain(r[name_col]).strip() in ("LAS CONCHAS", "AS CONCHAS", "CONCHAS")] or mine

dated = [(parse_date(r[date_col]), r) for r in mine]
dated = [(d, r) for d, r in dated if d]
if not dated:
    fail(f"could not read dates, example: {mine[0][date_col]}")
date, row = max(dated, key=lambda x: x[0])
total, actual = num(row[total_col]), num(row[now_col])
if not 0 < total:
    fail(f"bad capacity {total}")
percentage = round(actual / total * 100, 2)
if not 0 <= percentage <= 100:
    fail(f"implausible percentage {percentage}")
note(f"Las Conchas {date:%Y-%m-%d}: {actual} of {total} hm3 = {percentage}%")

# 4. Save if changed
data_date = date.strftime("%Y-%m-%d")
old = json.loads(OUT.read_text()) if OUT.exists() else {}
if old.get("percentage") == percentage and old.get("data_date") == data_date:
    print("unchanged")
    sys.exit(0)
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({
    "percentage": percentage,
    "volume_hm3": actual,
    "capacity_hm3": total,
    "data_date": data_date,
    "source": "MITECO Boletín Hidrológico (BD-Embalses)",
    "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
}, ensure_ascii=False, indent=2) + "\n")
print(f"updated: {percentage}% ({data_date})")
