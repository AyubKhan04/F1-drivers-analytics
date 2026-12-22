"""Check the new tables before they are published. Exits with an error if anything looks wrong.

Usage: python pipeline/check.py --previous FOLDER [--db f1.duckdb]

FOLDER holds the data/ files published last time.
"""
import argparse
import sys
from pathlib import Path

import duckdb
import pandas as pd

from model import INLINE, RELATIONSHIPS, TABLES

DATA = Path(__file__).resolve().parent.parent / "data"
KEYS = {
    "Season": ["Year"], "Race": ["RaceID"], "Driver": ["DriverID"], "Constructor": ["ConstructorID"],
    "Compound": ["Compound"], "Results": ["RaceID", "DriverID"], "Driver Season": ["Year", "DriverID"],
    "Constructor Season": ["Year", "ConstructorID"], "Round Standings": ["RaceID", "DriverID"],
    "Stints": ["RaceID", "DriverID", "Stint"], "Tyre Age": ["RaceID", "Compound", "Lap of Stint"],
}
# F1DB's published career totals must equal ours: F1DB column -> our column in fact_result.
TOTALS = {"f1db_starts": "is_start", "f1db_wins": "is_win", "f1db_podiums": "is_podium", "f1db_poles": "is_pole"}


def problems(new, old, con):
    for name in new:
        if list(new[name].columns) != list(TABLES[name]):
            yield f"{name}: columns changed to {list(new[name].columns)}"
            return
        if new[name].duplicated(KEYS[name]).any() or new[name][KEYS[name]].isna().any().any():
            yield f"{name}: repeated or empty {KEYS[name]}"
        # Sources correct single rows now and then, but tables only ever grow.
        if len(new[name]) < 0.995 * len(old[name]):
            yield f"{name}: shrank from {len(old[name]):,} to {len(new[name]):,} rows"

    for many, column, one in RELATIONSHIPS:
        unknown = set(new[many][column]) - set(new[one][column])
        if unknown:
            yield f"{many}: {column} not in {one}: {sorted(unknown)[:5]}"

    if not new["Race"].sort_values("RaceID")["Race Date"].is_monotonic_increasing:
        yield "Race: RaceID no longer follows the race date, which the podium predictions rely on"

    for name in ("Results", "Stints", "Tyre Age"):
        lost = set(old[name]["RaceID"]) - set(new[name]["RaceID"])
        if lost:
            yield f"{name}: races missing that were there before: {sorted(lost)[:5]}"

    strategy = pd.read_csv(DATA / "Strategy.csv")
    lost = set(new["Stints"]["RaceID"]) - set(strategy["RaceID"])
    if lost or strategy.duplicated(["RaceID", "DriverID"]).any():
        yield f"Strategy: repeated rows, or races with tyre data but no stop counts: {sorted(lost)[:5]}"

    results = new["Results"].groupby("RaceID").agg(entries=("DriverID", "size"), wins=("IsWin", "sum"))
    odd = results[(results.entries < 10) | (results.wins < 1)]
    if len(odd):
        yield f"Results: races with under 10 entries or no winner: {list(odd.index[:5])}"

    for theirs, ours in TOTALS.items():
        wrong = con.execute(f"""SELECT driver FROM dim_driver JOIN fact_result USING (driver_id)
            GROUP BY driver, driver_id, {theirs} HAVING SUM({ours}) <> {theirs}""").fetchall()
        if wrong:
            yield f"{ours}: career totals differ from F1DB for {[row[0] for row in wrong[:5]]}"
    wrong = con.execute("SELECT driver FROM dim_driver WHERE titles <> f1db_titles").fetchall()
    if wrong:
        yield f"titles: career totals differ from F1DB for {[row[0] for row in wrong[:5]]}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--db", default="f1.duckdb")
    args = parser.parse_args()
    names = [name for name in TABLES if name not in INLINE]
    new, old = ({name: pd.read_csv(folder / f"{name}.csv") for name in names} for folder in (DATA, args.previous))
    found = list(problems(new, old, duckdb.connect(args.db, read_only=True)))
    for problem in found:
        print(f"::error::{problem}")
    if found:
        sys.exit("Checks failed. Nothing should be published.")
    print(f"Checks passed. Races: {len(old['Race']):,} before, {len(new['Race']):,} now. "
          f"Races with tyre data: {old['Stints'].RaceID.nunique()} before, {new['Stints'].RaceID.nunique()} now.")


if __name__ == "__main__":
    main()
