"""Step 1: download the raw data.

* Newest F1DB release (CSV): races, results, qualifying, standings, drivers, 1950 on.
* TracingInsights season archives (JSON, built with FastF1): every race lap from
  2019 on, with tyre compound, tyre age, track status and weather.

Also writes data/source.json: the F1DB release and the newest race in it.

Usage: python pipeline/extract.py [--raw raw]
"""
import argparse
import csv
import datetime
import io
import json
import shutil
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LATEST_URL = "https://github.com/f1db/f1db/releases/latest/download/f1db-csv.zip"
F1DB_URL = "https://github.com/f1db/f1db/releases/download/{version}/f1db-csv.zip"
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


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def latest_version():
    """GitHub redirects the "latest" address to the newest full release, for example .../v2026.23.0/f1db-csv.zip."""
    try:
        urllib.request.build_opener(NoRedirect).open(LATEST_URL, timeout=120)
    except urllib.error.HTTPError as reply:
        if reply.code == 302:
            return reply.headers["Location"].split("/")[-2]
        raise
    raise SystemExit(f"{LATEST_URL} did not redirect to a release")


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
    parser.add_argument("--version", help="F1DB release to use, for example v2026.23.0 (default: the newest)")
    args = parser.parse_args()
    raw, version = args.raw, args.version or latest_version()
    f1db, laps = raw / "f1db", raw / "laps"
    f1db.mkdir(parents=True, exist_ok=True)
    laps.mkdir(parents=True, exist_ok=True)

    marker = f1db / "VERSION"
    if not marker.exists() or marker.read_text() != version:
        archive = zipfile.ZipFile(io.BytesIO(get(F1DB_URL.format(version=version))))
        shutil.rmtree(f1db)
        archive.extractall(f1db)
        marker.write_text(version)

    with open(f1db / "f1db-grands-prix.csv", encoding="utf-8") as handle:
        full_names = {row["id"]: row["fullName"] for row in csv.DictReader(handle)}
    with open(f1db / "f1db-races.csv", encoding="utf-8") as handle:
        all_races = {row["id"]: row for row in csv.DictReader(handle)}
    # F1DB lists the whole calendar, so keep only races that have results.
    with open(f1db / "f1db-races-race-results.csv", encoding="utf-8") as handle:
        run = {row["raceId"] for row in csv.DictReader(handle)}
    races = [r for r in all_races.values() if r["id"] in run and int(r["year"]) >= FIRST_LAP_SEASON]

    jobs = []
    for race in races:
        gp = race["grandPrixId"]
        names = EVENT_NAMES.get(gp, []) + [full_names[gp]]
        jobs.append((race["id"], race["year"], names, laps / f"{race['id']}.json"))
    with ThreadPoolExecutor(8) as pool:
        outcomes = list(pool.map(fetch_laps, jobs))
    missing = [o for o in outcomes if o[3] == "missing"]
    print(f"F1DB {version}: {len(races)} races since {FIRST_LAP_SEASON}, "
          f"{len(outcomes) - len(missing)} with lap data")
    for race_id, year, name, _ in missing:
        print(f"  no lap file: {year} {name} (race {race_id})")
        # Lap files normally follow within days. A late one may mean the archive uses a new event name.
        age = datetime.date.today() - datetime.date.fromisoformat(all_races[race_id]["date"])
        if age.days > 7:
            print(f"::warning::No lap data for the {year} {name} after {age.days} days. Check EVENT_NAMES.")

    newest = max((all_races[race_id] for race_id in run), key=lambda r: r["date"])
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "source.json").write_text(json.dumps({
        "f1db_version": version, "latest_race_date": newest["date"],
        "latest_race": f"{newest['year']} {full_names[newest['grandPrixId']]}"}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")


if __name__ == "__main__":
    main()
