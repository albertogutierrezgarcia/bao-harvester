# BAO harvester — Boletín Oficial de Bizkaia (1834-2009)

Downloads the complete digitized run of the **Boletín Oficial de Bizkaia / Bizkaiko
Aldizkari Ofiziala** from the Biblioteca Foral de Bizkaia's *Lau Haizeetara*
digital library (`liburutegibiltegi.bizkaia.eus`), running on DSpace 5.11.

The full archive spans **5 periodical runs and 41,240 PDF files** (~140 years
of daily issues plus supplements). All material is licensed CC Public Domain Mark.

## What gets fetched

| Period | Handle | Bib. record | Files |
|---|---|---|---|
| 1834-1977 (Boletín Oficial del Señorío de Vizcaya) | 82553 | b11347120 | 31,202 |
| 1977-1985 | 82554 | b11347223 | 2,409 |
| 1985-1987 | 82555 | b11347284 | 802 |
| 1987-1994 | 82556 | b11347351 | 2,477 |
| 1994-2009 | 82557 | b11347478 | 4,350 |

## Quick start

```bash
git clone <this-repo>
cd bao-harvester
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Fetch the date index for each periodical (5 requests, ~5s)
python harvest_bao.py list

# 2. Fetch the per-year bitstream listings (~180 requests, ~3 min)
python harvest_bao.py index

# 3. Sanity check
python harvest_bao.py status

# 4. Test the pipeline on the smallest periodical (~30-60 min, 802 files)
python harvest_bao.py download --only 1985-1987

# 5. Full harvest (run under nohup — see "Running long" below)
python harvest_bao.py download
```

## Running long

The full harvest takes 12-24h wall-clock and ~80-200 GB. Use `nohup` so it
survives your SSH session closing:

```bash
nohup python -u harvest_bao.py download > download.log 2>&1 &
echo $! > download.pid

# Watch progress
tail -f download.log

# Check status from another terminal
python harvest_bao.py status

# Stop (safe — fully resumable)
kill $(cat download.pid)

# Resume — same command as before
nohup python -u harvest_bao.py download > download.log 2>&1 &
```

## Configuration via environment

All paths and the rate-limit delay are env-overridable. Useful when running on
a server with the OS disk for the script and an external mount for the PDFs:

```bash
export BAO_PDF_DIR=/mnt/archive/bao_pdfs
export BAO_META_DIR=/mnt/archive/bao_metadata
export BAO_MANIFEST=/mnt/archive/manifest.jsonl
export BAO_FAILED_LOG=/mnt/archive/failed.log
export BAO_DELAY=0.4               # seconds between requests (default 0.6)
export BAO_USER_AGENT="..."        # set to identify your harvester
```

`BAO_DELAY` is the polite gap between every HTTP request. 0.6 is conservative;
drop to 0.3 if the first hour shows no errors. Bump up if you see 429s.

## How it works

There's no public REST API; the DSpace viewer has a custom "Visor de
Publicaciones Periódicas" with three undocumented JSON endpoints:

1. **Date index** — `/json/visorpublicacionesperiodicas/{handle}/{control}` →
   flat list of `YYYY-MM-DD` strings (duplicates indicate multi-file dates).
2. **Year listing** — same URL plus `/{YYYY}` → list of `[bitstream_id,
   filename]` pairs for every file in that year.
3. **PDF** — `/bitstream/id/{bitstream_id}/{filename}`.

The script issues one request per (periodical, year) for indexing — ~180 calls
total — then one per file for the actual harvest.

## Resumability

Three independent safeguards:

- **`.part` files**: streaming downloads write to `foo.pdf.part` and rename on
  success. Partial files from interrupted runs are overwritten on retry.
- **Manifest**: every completed download appends a line to `manifest.jsonl`.
- **On-disk fallback**: at startup the script scans `pdfs/` and treats every
  PDF found there as "done", even if the manifest is missing or corrupted.

Result: kill -9 any time, restart, no data loss, no duplicate downloads.

## Disk space

PDFs range from 100 KB (early 19th century single-page) to 50+ MB (modern
multi-section supplements). Plan for **~80-200 GB** for the complete archive.
`df -h $BAO_PDF_DIR` before launching.

## Sanity checks after the harvest

```bash
# How many files actually landed
ls "$BAO_PDF_DIR" | wc -l

# Any failures? Inspect failed.log
cat failed.log

# Spot-check that PDFs are real (not error pages)
file "$BAO_PDF_DIR"/*.pdf | grep -v "PDF document" | head

# Rerun download — it'll retry anything missing
python harvest_bao.py download
```

## Provenance and license

All harvested content is in the **public domain** per Diputación Foral de
Bizkaia's licensing (CC PDM, [creativecommons.org/public-domain/pdm](https://creativecommons.org/public-domain/pdm)).

This script is provided as-is; it interacts with a public-institution server
under reasonable rate limits. Don't be a jerk: keep the delay reasonable,
identify yourself in the User-Agent, and don't run multiple parallel
harvesters.

## Related

- Lau Haizeetara: https://liburutegibiltegi.bizkaia.eus/
- BOB landing pages (the 5 periodical runs):
  - https://liburutegibiltegi.bizkaia.eus/handle/20.500.11938/82553
  - https://liburutegibiltegi.bizkaia.eus/handle/20.500.11938/82554
  - https://liburutegibiltegi.bizkaia.eus/handle/20.500.11938/82555
  - https://liburutegibiltegi.bizkaia.eus/handle/20.500.11938/82556
  - https://liburutegibiltegi.bizkaia.eus/handle/20.500.11938/82557
- Current BAO (post-2009, electronic-only): https://www.bizkaia.eus/eu/bao
