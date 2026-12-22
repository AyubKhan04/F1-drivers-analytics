"""Podium model: logistic regression on starting place and form over the last ten races.

Every prediction uses only what was known before the race. Each season is predicted by a model
trained on the seasons before it. The features, form window, first training season and type of model
were chosen on 2010 to 2018, so the seasons from 2019 are a fair test.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FIRST_TRAINING_SEASON = 2003
FIRST_TEST_SEASON = 2019
FORM_RACES = 10
PODIUM_PLACES = 3
GRID_FEATURES = ["Start", "Log Start"]
FEATURES = GRID_FEATURES + ["Driver Podiums", "Driver Finish", "Team Podiums", "Team Finish"]
# Form for a driver or team with no earlier race: no podiums and a finish towards the back.
NO_HISTORY = {"Podiums": 0.0, "Finish": 15.0}


def _recent_form(rows, entity):
    """Podium rate and average finishing order over the entity's previous races, not counting the current one."""
    by_race = rows.groupby([entity, "RaceID"])[["IsPodium", "Race Order"]].mean()
    form = by_race.groupby(level=entity).transform(
        lambda column: column.shift().rolling(FORM_RACES, min_periods=1).mean()
    )
    return form.fillna({"IsPodium": NO_HISTORY["Podiums"], "Race Order": NO_HISTORY["Finish"]})


def add_features(starters):
    """Add the model's inputs to one row per driver and race. RaceID must increase with time."""
    rows = starters.copy()
    last_place = rows.groupby("RaceID")["Grid"].transform("max")
    rows["Start"] = rows["Grid"].fillna(last_place + 1)  # pit lane starts have no grid place
    rows["Log Start"] = np.log(rows["Start"])
    for entity, name in (("DriverID", "Driver"), ("ConstructorID", "Team")):
        form = _recent_form(rows, entity).rename(columns={"IsPodium": f"{name} Podiums", "Race Order": f"{name} Finish"})
        rows = rows.merge(form, left_on=[entity, "RaceID"], right_index=True)
    return rows.sort_values(["RaceID", "Start"], ignore_index=True)


def _fill_podium(chances):
    """Shift one race's chances by the same log odds so that they add up to three podium places."""
    chances = np.clip(chances, 1e-6, 1 - 1e-6)
    odds = np.log(chances / (1 - chances))
    low, high = -20.0, 20.0
    for _ in range(60):
        shift = (low + high) / 2
        if (1 / (1 + np.exp(-odds - shift))).sum() > PODIUM_PLACES:
            high = shift
        else:
            low = shift
    return 1 / (1 + np.exp(-odds - low))


def predict(history, races, features=FEATURES):
    """Podium chance for every row of races, from a model trained on history."""
    model = make_pipeline(StandardScaler(), LogisticRegression())
    model.fit(history[features], history["IsPodium"].astype(int))
    chances = pd.Series(model.predict_proba(races[features])[:, 1], index=races.index)
    return chances.groupby(races["RaceID"]).transform(lambda race: _fill_podium(race.to_numpy()))


def backtest(rows):
    """Predict each test season from the seasons before it."""
    seasons = []
    for year in range(FIRST_TEST_SEASON, rows["Year"].max() + 1):
        history = rows[rows["Year"].between(FIRST_TRAINING_SEASON, year - 1)]
        races = rows[rows["Year"] == year]
        if not races.empty:
            seasons.append(races.assign(
                Chance=predict(history, races), GridChance=predict(history, races, GRID_FEATURES)
            ))
    tested = pd.concat(seasons)
    # Equal chances go to the driver starting further forward.
    order = tested.sort_values(["Chance", "Start"], ascending=[False, True]).groupby("RaceID").cumcount()
    tested["ModelPick"] = order < PODIUM_PLACES
    tested["GridPick"] = tested.groupby("RaceID")["Start"].rank(method="first") <= PODIUM_PLACES
    return tested


def predict_next(starters, line_up):
    """Podium chances for a race that has not happened. line_up needs DriverID, ConstructorID and Grid."""
    race = line_up.assign(RaceID=starters["RaceID"].max() + 1, Year=starters["Year"].max() + 1)
    rows = add_features(pd.concat([starters, race], ignore_index=True))
    upcoming = rows["RaceID"] == race["RaceID"].iloc[0]
    history = rows[~upcoming & (rows["Year"] >= FIRST_TRAINING_SEASON)]
    return rows[upcoming].assign(Chance=predict(history, rows[upcoming]))
