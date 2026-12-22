"""Data for the dashboards: MongoDB when MONGODB_URI is set, otherwise the CSV files in data/."""
import os
from pathlib import Path

import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parent / "data"
_loaded = None
SOURCES = (
    "Data: [F1DB](https://github.com/f1db/f1db) (CC BY 4.0) and "
    "[TracingInsights](https://github.com/TracingInsights) (MIT and Apache 2.0), cleaned and joined for this project. "
    "Unofficial, and not associated with Formula 1."
)


def refresh_if_updated():
    """Forget cached tables when a data update has replaced the CSV files under a running app."""
    global _loaded
    stamp = max(path.stat().st_mtime_ns for path in DATA.iterdir())
    if stamp != _loaded:
        st.cache_data.clear()
        st.cache_resource.clear()
        _loaded = stamp


def _mongo(collection):
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGODB_URI"])
    return pd.DataFrame(list(client["mydatabase"][collection].find({}, {"_id": 0})))


def _csv(table):
    return pd.read_csv(DATA / f"{table}.csv")


@st.cache_data
def load_drivers():
    """One row per driver who has entered a Grand Prix."""
    if os.environ.get("MONGODB_URI"):
        return _mongo("mycollection")
    results = _csv("Results").merge(_csv("Race")[["RaceID", "Year"]], on="RaceID")
    careers = results.groupby("DriverID").agg(
        Seasons=("Year", lambda years: sorted(int(year) for year in years.unique())),
        Race_Entries=("RaceID", "nunique"),
        Race_Wins=("IsWin", "sum"),
        Pole_Positions=("IsPole", "sum"),
        Podiums=("IsPodium", "sum"),
        Points=("Race Points", "sum"),
    )
    careers["Points_Per_Entry"] = (careers["Points"] / careers["Race_Entries"]).round(2)
    careers["Years_Active"] = careers["Seasons"].str.len()
    drivers = _csv("Driver")[["DriverID", "Driver", "Nationality", "Career Titles"]]
    drivers = drivers.rename(columns={"Career Titles": "Championships"})
    return drivers.merge(careers, on="DriverID").drop(columns="DriverID").sort_values("Driver", ignore_index=True)


@st.cache_data
def load_stints():
    """One row per tyre stint, newest race first."""
    if os.environ.get("MONGODB_URI"):
        return _mongo("mycollection2")
    races = _csv("Race")
    races["EventName"] = races["Year"].astype(str) + " " + races["Grand Prix"]
    results = _csv("Results")[["RaceID", "DriverID", "Grid", "Finish"]].drop_duplicates(["RaceID", "DriverID"])
    stints = (
        _csv("Stints")
        .merge(races[["RaceID", "EventName", "Race Laps"]], on="RaceID")
        .merge(results, on=["RaceID", "DriverID"], how="left")
        .merge(_csv("Driver")[["DriverID", "Driver"]], on="DriverID")
        .merge(_csv("Constructor")[["ConstructorID", "Constructor"]], on="ConstructorID")
        .sort_values(["RaceID", "Finish", "Stint"], ascending=[False, True, True])
    )
    stints["TyreAge"] = stints["Start Tyre Age"] + stints["Stint Laps"] - 1
    stints["Rainfall"] = stints["IsRain"].map({0: "Dry", 1: "Rain"})
    stints = stints.rename(columns={
        "Constructor": "Team", "Grid": "GridPosition", "Finish": "Position", "Stint Laps": "StintLen",
        "Start Lap": "lapNumberAtBeginingOfStint", "Race Laps": "designedLaps", "Deg Slope": "deg_slope",
        "Average Clean Lap": "meanLapTime", "Track Temp": "meanTrackTemp", "Air Temp": "meanAirTemp",
        "Humidity": "meanHumid",
    })
    return stints[[
        "EventName", "Driver", "Team", "Stint", "Compound", "GridPosition", "Position", "StintLen", "TyreAge",
        "lapNumberAtBeginingOfStint", "designedLaps", "meanLapTime", "deg_slope", "meanTrackTemp", "meanAirTemp",
        "meanHumid", "Rainfall",
    ]].reset_index(drop=True)


@st.cache_data
def load_results():
    """One row per driver and Grand Prix since 1950, always from data/."""
    return _csv("Results").merge(_csv("Race")[["RaceID", "Year"]], on="RaceID")


@st.cache_data
def load_teammates():
    """Teammates in each Grand Prix since 1981, always from data/.

    Every pair gives two rows, one from each driver's side. Earlier seasons are left out because teams often ran
    three or more cars, and other teams entered the same make of car.
    QualiAhead is empty unless both have a qualifying position, and RaceAhead unless both were classified.
    """
    entries = (
        _csv("Results")[["RaceID", "DriverID", "ConstructorID", "Qualifying", "Finish"]]
        .merge(_csv("Race")[["RaceID", "Year", "Grand Prix"]], on="RaceID")
        .merge(_csv("Driver")[["DriverID", "Driver"]], on="DriverID")
        .merge(_csv("Constructor")[["ConstructorID", "Constructor"]], on="ConstructorID")
        .rename(columns={"Constructor": "Team"})
    )
    entries = entries[entries["Year"] >= 1981]
    other = entries[["RaceID", "ConstructorID", "Driver", "Qualifying", "Finish"]].rename(columns={
        "Driver": "Teammate", "Qualifying": "TeammateQualifying", "Finish": "TeammateFinish",
    })
    pairs = entries.merge(other, on=["RaceID", "ConstructorID"])
    pairs = pairs[pairs["Driver"] != pairs["Teammate"]]
    for ahead, column in (("QualiAhead", "Qualifying"), ("RaceAhead", "Finish")):
        mine, theirs = pairs[column], pairs[f"Teammate{column}"]
        pairs[ahead] = (mine < theirs).astype(float).where(mine.notna() & theirs.notna())
    return pairs.drop(columns="ConstructorID").sort_values(["RaceID", "Team"], ignore_index=True)


@st.cache_data
def load_starters():
    """One row per driver who started each Grand Prix, with names and in race order, always from data/."""
    results = _csv("Results")
    races = _csv("Race")[["RaceID", "Year", "Grand Prix"]]
    teams = _csv("Constructor")[["ConstructorID", "Constructor"]].rename(columns={"Constructor": "Team"})
    starters = (
        results[results["IsStart"] == 1]
        .merge(races, on="RaceID")
        .merge(_csv("Driver")[["DriverID", "Driver"]], on="DriverID")
        .merge(teams, on="ConstructorID")
        .sort_values(["RaceID", "Race Order"], ignore_index=True)
    )
    return starters[[
        "RaceID", "Year", "Grand Prix", "DriverID", "Driver", "ConstructorID", "Team", "Grid", "Race Order", "Result",
        "IsPodium",
    ]]


@st.cache_data
def load_tyre_stints():
    """Every stint since 2019 on Soft, Medium or Hard tyres, always from data/."""
    stints = _csv("Stints")
    return stints[stints["Compound"].isin(["Soft", "Medium", "Hard"])]


@st.cache_data
def load_strategies():
    """One row per classified finisher since 2019, with tyre stops and race conditions, always from data/."""
    races = _csv("Race")[["RaceID", "Year", "Grand Prix", "Circuit", "Country"]]
    teams = _csv("Constructor")[["ConstructorID", "Constructor"]].rename(columns={"Constructor": "Team"})
    stints = _csv("Stints")
    strategies = _csv("Strategy")
    conditions = strategies[["RaceID", "Race Had Safety Car", "Race Had Red Flag"]].drop_duplicates()
    results = _csv("Results")[["RaceID", "DriverID", "ConstructorID", "Grid", "Finish", "IsStart"]]
    finishers = (
        results[(results["IsStart"] == 1) & results["Finish"].notna()]
        .merge(conditions, on="RaceID")
        .merge(strategies[["RaceID", "DriverID", "Tyre Stops", "Safety Car Stops"]], on=["RaceID", "DriverID"], how="left")
        .merge(races, on="RaceID")
        .merge(_csv("Driver")[["DriverID", "Driver"]], on="DriverID")
        .merge(teams, on="ConstructorID")
    )
    rain = stints.loc[stints["Compound"].isin(["Intermediate", "Wet"]), "RaceID"]
    finishers["Race Was Wet"] = finishers["RaceID"].isin(rain).astype(int)
    return finishers.sort_values(["RaceID", "Finish"], ignore_index=True)
