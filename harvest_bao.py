#!/usr/bin/env python3
"""
Harvest the Boletín Oficial de Bizkaia (1834-2009) from Lau Haizeetara
(DSpace 5.11 at liburutegibiltegi.bizkaia.eus).

Endpoints (reverse-engineered from visorPublicacionesPeriodicasItem.js):
  date index:   /json/visorpublicacionesperiodicas/{handle}/{control}
                returns: ["YYYY-MM-DD", ...] (duplicated for multi-file dates)
  year listing: /json/visorpublicacionesperiodicas/{handle}/{control}/{YYYY}
                returns: [[bitstream_id, filename], ...]
  pdf download: /bitstream/id/{bitstream_id}/{filename}

Modes:
  list      Fetch the date index for each periodical (writes metadata/dates_*.json).
  index     Fetch the per-year bitstream listing for every year (writes metadata/year_*.json).
            Cheap: ~200 requests for the full archive.
  download  Walk every (year → file) pair and download. Resumable.
  status    Print progress: years indexed, files known, files on disk.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ─── config ───────────────────────────────────────────────────────────────────

BASE = "https://liburutegibiltegi.bizkaia.eus"
NAMESPACE = "20.500.11938"

# Environment-overridable settings
DELAY = float(os.environ.get("BAO_DELAY", "0.6"))
TIMEOUT = (15, 180)
CHUNK = 1 << 15
USER_AGENT = os.environ.get(
    "BAO_USER_AGENT",
    "research-harvester (contact: a.gutierrezgarcia@gmail.com)",
)

ROOT = Path(__file__).resolve().parent
# Allow data directories to live outside the repo (e.g. on an external drive)
PDF_DIR = Path(os.environ.get("BAO_PDF_DIR", ROOT / "pdfs"))
META_DIR = Path(os.environ.get("BAO_META_DIR", ROOT / "metadata"))
MANIFEST = Path(os.environ.get("BAO_MANIFEST", ROOT / "manifest.jsonl"))
FAILED_LOG = Path(os.environ.get("BAO_FAILED_LOG", ROOT / "failed.log"))

for d in (PDF_DIR, META_DIR):
    d.mkdir(parents=True, exist_ok=True)

PERIODICALS = [
    {"handle": "82553", "control": "b11347120", "label": "1834-1977"},
    {"handle": "82554", "control": "b11347223", "label": "1977-1985"},
    {"handle": "82555", "control": "b11347284", "label": "1985-1987"},
    {"handle": "82556", "control": "b11347351", "label": "1987-1994"},
    {"handle": "82557", "control": "b11347478", "label": "1994-2009"},
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bao")

# ─── http ─────────────────────────────────────────────────────────────────────

def make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/html;q=0.9, */*;q=0.5",
        "Accept-Language": "es,eu;q=0.8,en;q=0.5",
    })
    retry = Retry(
        total=5, connect=5, read=5, status=5, backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "HEAD"),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=4)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s

SESSION = make_session()

def get(url, *, stream=False):
    r = SESSION.get(url, timeout=TIMEOUT, stream=stream)
    r.raise_for_status()
    if not stream:
        time.sleep(DELAY)
    return r

# ─── URLs ─────────────────────────────────────────────────────────────────────

def date_index_url(handle, control):
    return f"{BASE}/json/visorpublicacionesperiodicas/{NAMESPACE}/{handle}/{control}"

def year_listing_url(handle, control, year):
    return f"{BASE}/json/visorpublicacionesperiodicas/{NAMESPACE}/{handle}/{control}/{year}"

def bitstream_url(bid, fname):
    return f"{BASE}/bitstream/id/{bid}/{fname}"

# ─── list (date index → years) ────────────────────────────────────────────────

def cmd_list():
    for p in PERIODICALS:
        out = META_DIR / f"dates_{p['control']}.json"
        if out.exists():
            log.info("%s: cached (%s, %d bytes)", p["label"], out.name, out.stat().st_size)
            continue
        log.info("%s: fetching date index", p["label"])
        r = get(date_index_url(p["handle"], p["control"]))
        out.write_bytes(r.content)
        log.info("  wrote %s (%d bytes)", out.name, len(r.content))

    for p in PERIODICALS:
        f = META_DIR / f"dates_{p['control']}.json"
        if not f.exists():
            continue
        dates = json.loads(f.read_text())
        years = sorted({d[:4] for d in dates if isinstance(d, str) and len(d) >= 4})
        if years:
            log.info("%s: %d date entries, %d unique years (%s..%s)",
                     p["label"], len(dates), len(years), years[0], years[-1])

# ─── index (year → bitstream list) ────────────────────────────────────────────

def cmd_index():
    for p in PERIODICALS:
        dates_file = META_DIR / f"dates_{p['control']}.json"
        if not dates_file.exists():
            log.warning("%s: no date cache (run `list` first)", p["label"])
            continue
        dates = json.loads(dates_file.read_text())
        years = sorted({d[:4] for d in dates if isinstance(d, str) and len(d) >= 4})
        log.info("[%s] %d years to index", p["label"], len(years))

        for year in years:
            out = META_DIR / f"year_{p['control']}_{year}.json"
            if out.exists() and out.stat().st_size > 2:
                continue
            try:
                r = get(year_listing_url(p["handle"], p["control"], year))
                out.write_bytes(r.content)
                files = r.json()
                if not isinstance(files, list):
                    log.warning("  %s/%s: unexpected shape %s",
                                p["label"], year, type(files).__name__)
                    continue
                log.info("  %s/%s: %d bitstreams", p["label"], year, len(files))
            except Exception as e:
                log.error("  %s/%s FAILED: %s", p["label"], year, e)
                _fail(p["label"], year, str(e))

# ─── download ─────────────────────────────────────────────────────────────────

@dataclass
class Manifest:
    path: Path
    done: set = field(default_factory=set)

    def load(self):
        if not self.path.exists():
            return
        for line in self.path.read_text().splitlines():
            try:
                self.done.add(json.loads(line)["filename"])
            except Exception:
                pass
        log.info("manifest: %d files already recorded", len(self.done))

    def record(self, **row):
        with self.path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.done.add(row["filename"])


def cmd_download(only=None):
    manifest = Manifest(MANIFEST)
    manifest.load()

    on_disk = {p.name for p in PDF_DIR.iterdir()
               if p.is_file() and p.suffix.lower() == ".pdf"}
    new_done = on_disk - manifest.done
    if new_done:
        log.info("found %d PDFs on disk not in manifest; treating as done",
                 len(new_done))
        manifest.done |= on_disk

    for p in PERIODICALS:
        if only and p["label"] != only:
            continue
        _download_periodical(p, manifest)


def _download_periodical(p, manifest):
    label, control = p["label"], p["control"]
    year_files = sorted(META_DIR.glob(f"year_{control}_*.json"))
    if not year_files:
        log.warning("%s: no year index (run `index` first)", label)
        return

    pairs = []
    for yf in year_files:
        year = yf.stem.rsplit("_", 1)[-1]
        try:
            entries = json.loads(yf.read_text())
        except Exception as e:
            log.error("  bad year file %s: %s", yf.name, e)
            continue
        for entry in entries:
            if isinstance(entry, list) and len(entry) >= 2:
                pairs.append((year, str(entry[0]), str(entry[1])))

    log.info("[%s] %d total files across %d years",
             label, len(pairs), len(year_files))

    ok = skip = fail = 0
    for i, (year, bid, fname) in enumerate(pairs, 1):
        if i == 1 or i % 100 == 0:
            log.info("[%s] %d/%d  %s/%s", label, i, len(pairs), year, fname)
        if fname in manifest.done:
            skip += 1
            continue
        try:
            size = _download_pdf(bid, fname)
            manifest.record(filename=fname, bitstream=bid, year=year,
                            control=control, bytes=size)
            ok += 1
        except Exception as e:
            log.error("  pdf FAIL %s: %s", fname, e)
            _fail(label, fname, str(e))
            fail += 1

    log.info("[%s] done. ok=%d skip=%d fail=%d", label, ok, skip, fail)


def _download_pdf(bid, fname):
    out = PDF_DIR / fname
    if out.exists() and out.stat().st_size > 0:
        return out.stat().st_size
    tmp = out.with_suffix(out.suffix + ".part")
    total = 0
    with get(bitstream_url(bid, fname), stream=True) as r:
        with tmp.open("wb") as fh:
            for chunk in r.iter_content(CHUNK):
                if chunk:
                    fh.write(chunk)
                    total += len(chunk)
    tmp.rename(out)
    time.sleep(DELAY)
    return total

# ─── status ───────────────────────────────────────────────────────────────────

def cmd_status():
    on_disk = {p.name for p in PDF_DIR.iterdir()
               if p.is_file() and p.suffix.lower() == ".pdf"}
    disk_bytes = sum(p.stat().st_size for p in PDF_DIR.iterdir()
                     if p.is_file() and p.suffix.lower() == ".pdf")
    manifest_lines = sum(1 for _ in MANIFEST.open()) if MANIFEST.exists() else 0
    print(f"PDF dir:         {PDF_DIR}")
    print(f"Meta dir:        {META_DIR}")
    print(f"PDFs on disk:    {len(on_disk):>6}  ({disk_bytes/1e9:.2f} GB)")
    print(f"Manifest lines:  {manifest_lines:>6}")
    print()
    print(f"{'Periodical':<12} {'dates':>6} {'years':>5} {'indexed':>7} "
          f"{'files':>6} {'on_disk':>7}  {'%':>5}")
    for p in PERIODICALS:
        df = META_DIR / f"dates_{p['control']}.json"
        if not df.exists():
            print(f"{p['label']:<12} (no date index)")
            continue
        dates = json.loads(df.read_text())
        years = sorted({d[:4] for d in dates if isinstance(d, str)})
        indexed_years = list(META_DIR.glob(f"year_{p['control']}_*.json"))
        files_known = files_on_disk = 0
        for yf in indexed_years:
            try:
                for entry in json.loads(yf.read_text()):
                    if isinstance(entry, list) and len(entry) >= 2:
                        files_known += 1
                        if entry[1] in on_disk:
                            files_on_disk += 1
            except Exception:
                pass
        pct = (100.0 * files_on_disk / files_known) if files_known else 0.0
        print(f"{p['label']:<12} {len(dates):>6} {len(years):>5} "
              f"{len(indexed_years):>7} {files_known:>6} "
              f"{files_on_disk:>7}  {pct:>4.1f}%")

# ─── shared ───────────────────────────────────────────────────────────────────

def _fail(label, key, msg):
    with FAILED_LOG.open("a") as f:
        f.write(f"{time.strftime('%F %T')}\t{label}\t{key}\t{msg}\n")

# ─── cli ──────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="fetch and cache the date index for each periodical")
    sub.add_parser("index", help="fetch the per-year bitstream listing for every year")
    d = sub.add_parser("download", help="download all PDFs (resumable)")
    d.add_argument("--only", help="only one periodical, e.g. 1994-2009")
    sub.add_parser("status", help="print progress")
    args = ap.parse_args()
    {
        "list": cmd_list,
        "index": cmd_index,
        "status": cmd_status,
        "download": lambda: cmd_download(only=args.only),
    }[args.cmd]()


if __name__ == "__main__":
    main()
