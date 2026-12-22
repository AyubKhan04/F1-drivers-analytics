"""Step 1: download the raw data.

* F1DB release (CSV): races, results, qualifying, standings, drivers, 1950 on.
* TracingInsights season archives (JSON, built with FastF1): every race lap from
  2019 on, with tyre compound, tyre age, track status and weather.

Usage: python pipeline/extract.py [--raw raw]
"""
import argparse
import csv
import io
import json
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

F1DB_VERSION = "v2026.23.0"
F1DB_URL = f"https://github.com/f1db/f1db/releases/download/{F1DB_VERSION}/f1db-csv.zip"
# 2018 used seven differently named dry compounds, so tyre data starts in 2019.
LAPS_URL = "https://raw.githubusercontent.com/TracingInsights/{year}/main/{event}/Race/session_laptimes.json"
FIRST_LAP_SEASON = 2019

# The lap archive names a few events differently from F1DB.
EVENT_NAMES = {
    "mexico": ["Mexico City Grand Prix", "Mexican Grand Prix"],
    "sao-paulo": ["São Paulo Grand Prix"],
    "brazil": ["Brazilian Grand Prix"],
    "barcelona-catalunya": ["Barcelona Grand Prix", "Barcelona-Catalunya Grand Prix"],
    "70th-anniversary": ["70th Anniversary Grand Prix"],
}


def get(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def fetch_laps(job):
    race_id, year, names, target = job
    if target.exists():
        return race_id, year, names[0], "cached"
    for name in names:
        try:
            body = get(LAPS_URL.format(year=year, event=urllib.parse.quote(name)))
        except urllib.error.HTTPError as error:
            if error.code == 404:
                continue
            raise
        json.loads(body)
        target.write_bytes(body)
        return race_id, year, name, "downloaded"
    return race_id, year, names[0], "missing"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default="raw", type=Path)
    raw = parser.parse_args().raw
    f1db, laps = raw / "f1db", raw / "laps"
    f1db.mkdir(parents=True, exist_ok=True)
    laps.mkdir(parents=True, exist_ok=True)

    if not (f1db / "f1db-races.csv").exists():
        zipfile.ZipFile(io.BytesIO(get(F1DB_URL))).extractall(f1db)

    with open(f1db / "f1db-grands-prix.csv", encoding="utf-8") as handle:
        full_names = {row["id"]: row["fullName"] for row in csv.DictReader(handle)}
    with open(f1db / "f1db-races.csv", encoding="utf-8") as handle:
        races = [r for r in csv.DictReader(handle) if int(r["year"]) >= FIRST_LAP_SEASON]

    jobs = []
    for race in races:
        gp = race["grandPrixId"]
        names = EVENT_NAMES.get(gp, []) + [full_names[gp]]
        jobs.append((race["id"], race["year"], names, laps / f"{race['id']}.json"))
    with ThreadPoolExecutor(8) as pool:
        outcomes = list(pool.map(fetch_laps, jobs))
    missing = [o for o in outcomes if o[3] == "missing"]
    print(f"F1DB {F1DB_VERSION}: {len(races)} races since {FIRST_LAP_SEASON}, "
          f"{len(outcomes) - len(missing)} with lap data")
    for race_id, year, name, _ in missing:
        print(f"  no lap file: {year} {name} (race {race_id})")


if __name__ == "__main__":
    main()
