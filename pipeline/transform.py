"""Step 2: clean and join the raw files with SQL, then write the reporting tables to data/.

Usage: python pipeline/transform.py [--raw raw] [--db f1.duckdb]
"""
import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

# Laps that show tyre pace: green flag, no pit entry or exit, dry tyres, not the opening lap,
# and within 5% of the driver's median lap.
CLEAN_LAPS = """
CREATE OR REPLACE TABLE clean_lap_base AS
WITH candidate AS (
    SELECT *, MEDIAN(lap_time) OVER (PARTITION BY race_id, driver_id) AS median_time
    FROM lap
    WHERE is_green AND NOT is_pit_lap AND lap > 1 AND lap_time IS NOT NULL
      AND compound IN ('Soft', 'Medium', 'Hard')
)
SELECT * FROM candidate WHERE lap_time BETWEEN median_time * 0.95 AND median_time * 1.05
"""

EXPORTS = {
    "Season": "SELECT year AS Year, decade AS Decade FROM dim_season ORDER BY 1",
    "Race": """SELECT race_id AS RaceID, year AS Year, round AS Round, race_date AS "Race Date",
        race AS Race, grand_prix AS "Grand Prix", circuit AS Circuit, country AS Country,
        race_laps AS "Race Laps", ROUND(fuel_slope, 4) AS "Fuel Trend"
        FROM dim_race LEFT JOIN lap_trend USING (race_id) ORDER BY 1""",
    "Driver": """SELECT driver_id AS DriverID, driver AS Driver, code AS Code,
        nationality AS Nationality, first_season AS "First Season", last_season AS "Last Season",
        seasons AS "Years Active", titles AS "Career Titles" FROM dim_driver ORDER BY 1""",
    "Constructor": """SELECT constructor_id AS ConstructorID, constructor AS Constructor,
        country AS "Constructor Country" FROM dim_constructor ORDER BY 1""",
    "Compound": """SELECT * FROM (VALUES ('Soft', 1, 'Dry'), ('Medium', 2, 'Dry'), ('Hard', 3, 'Dry'),
        ('Intermediate', 4, 'Rain'), ('Wet', 5, 'Rain')) t(Compound, "Compound Order", "Tyre Type")""",
    "Results": """SELECT race_id AS RaceID, driver_id AS DriverID, constructor_id AS ConstructorID,
        grid_position AS Grid, qualifying_position AS Qualifying, finish_position AS Finish,
        race_order AS "Race Order", result AS Result, laps AS Laps, points AS "Race Points", pit_stops AS "Pit Stop Count",
        retired_reason AS "Retired Reason", is_start AS IsStart, is_win AS IsWin,
        is_podium AS IsPodium, is_pole AS IsPole, is_fastest_lap AS IsFastestLap, is_dnf AS IsDNF
        FROM fact_result ORDER BY 1, race_order, 2""",
    "Driver Season": """SELECT year AS Year, driver_id AS DriverID, position AS Position,
        points AS Points, is_champion AS IsChampion FROM fact_driver_season ORDER BY 1, 3, 2""",
    "Constructor Season": """SELECT year AS Year, constructor_id AS ConstructorID, position AS Position,
        points AS Points, is_champion AS IsChampion FROM fact_constructor_season ORDER BY 1, 3, 2""",
    "Round Standings": """SELECT race_id AS RaceID, driver_id AS DriverID, position AS Position,
        points AS Points FROM fact_round_standing ORDER BY 1, 3, 2""",
    "Stints": """SELECT race_id AS RaceID, driver_id AS DriverID, constructor_id AS ConstructorID,
        compound AS Compound, stint AS Stint, start_lap AS "Start Lap", laps AS "Stint Laps",
        CAST(start_tyre_age AS INTEGER) AS "Start Tyre Age", is_new AS IsNewTyre,
        clean_laps AS "Clean Laps", avg_clean_lap AS "Average Clean Lap", deg_slope AS "Deg Slope",
        track_temp AS "Track Temp", air_temp AS "Air Temp", humidity AS Humidity, is_rain AS IsRain
        FROM fact_stint ORDER BY 1, 2, 5""",
    "Tyre Age": """SELECT race_id AS RaceID, compound AS Compound, stint_lap AS "Lap of Stint",
        laps AS "Lap Count", time_lost AS "Time Lost Total" FROM fact_tyre_age ORDER BY 1, 2, 3""",
    # Used by the Streamlit app only, so it is not in the Power BI model.
    "Strategy": """SELECT race_id AS RaceID, driver_id AS DriverID, tyre_stops AS "Tyre Stops",
        neutral_stops AS "Safety Car Stops", red_flag_changes AS "Red Flag Changes",
        had_safety_car AS "Race Had Safety Car", had_red_flag AS "Race Had Red Flag"
        FROM fact_strategy ORDER BY 1, 2""",
}


def race_lap_trend(laps):
    """Seconds per race lap from fuel and track grip, separated from tyre age.

    Within each driver and compound, lap time is regressed on race lap and tyre age together.
    Drivers pit at different times, so the two can be told apart.
    """
    keys = [laps.driver_id, laps.compound]
    y = laps.lap_time - laps.groupby(keys).lap_time.transform("mean")
    x = np.column_stack([laps[c] - laps.groupby(keys)[c].transform("mean") for c in ("lap", "stint_lap")])
    if len(laps) < 100:
        return np.nan
    return np.linalg.lstsq(x, y, rcond=None)[0][0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default="raw", type=Path)
    parser.add_argument("--db", default="f1.duckdb")
    args = parser.parse_args()
    con = duckdb.connect(args.db)
    con.execute("SET threads = 1")  # averages add up in a fixed order, so the same input gives the same files

    for name in ("01_staging.sql", "02_model.sql"):
        con.execute((ROOT / "sql" / name).read_text().replace("${RAW}", str(args.raw)))
    con.execute(CLEAN_LAPS)

    clean = con.sql("SELECT race_id, driver_id, compound, lap, stint_lap, lap_time FROM clean_lap_base").df()
    trend = pd.DataFrame([(race, race_lap_trend(laps)) for race, laps in clean.groupby("race_id")],
                         columns=["race_id", "fuel_slope"]).dropna()
    con.execute("CREATE OR REPLACE TABLE lap_trend AS SELECT * FROM trend")
    for name in ("03_stints.sql", "04_strategy.sql"):
        con.execute((ROOT / "sql" / name).read_text())

    out = ROOT / "data"
    out.mkdir(exist_ok=True)
    for table, query in EXPORTS.items():
        con.execute(f"COPY ({query}) TO '{out / (table + '.csv')}' (HEADER)")
        rows = con.execute(f"SELECT COUNT(*) FROM ({query})").fetchone()[0]
        print(f"{table:20}{rows:>8,} rows")


if __name__ == "__main__":
    main()
