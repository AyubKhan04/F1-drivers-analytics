"""Would qualifying times or the circuit improve the podium model?

Compares versions of the model on 2010 to 2018, then tests the best one once on the seasons from 2019.
Needs the raw F1DB files, which pipeline/extract.py downloads.

Usage: python experiments/podium_features.py [--raw raw]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import podium_model as model  # noqa: E402

CHOOSE, TEST = (2010, 2018), (model.FIRST_TEST_SEASON, 2026)
USUAL_HOLD = 0.63  # share of the first three on the grid who usually reach the podium
PRIOR_RACES = 4    # how many average races each circuit's record starts with


def load(raw):
    """The model's own rows plus the qualifying gap and the circuit's record."""
    results = pd.read_csv(ROOT / "data" / "Results.csv")
    races = pd.read_csv(ROOT / "data" / "Race.csv")[["RaceID", "Year", "Circuit"]]
    rows = model.add_features(results[results["IsStart"] == 1].merge(races, on="RaceID"))

    # Smallest gap to the fastest car, in percent, over the qualifying sessions the driver took part in.
    qualifying = pd.read_csv(raw / "f1db" / "f1db-races-qualifying-results.csv", low_memory=False)
    times = qualifying[["timeMillis", "q1Millis", "q2Millis", "q3Millis"]]
    gaps = 100 * (times / times.groupby(qualifying["raceId"]).transform("min") - 1)
    gaps = pd.DataFrame({"RaceID": qualifying["raceId"], "Qualifying": qualifying["positionNumber"],
                         "Gap": gaps.min(axis=1)}).dropna(subset=["Qualifying"])
    rows = rows.merge(gaps.drop_duplicates(["RaceID", "Qualifying"]), on=["RaceID", "Qualifying"], how="left")
    rows["Gap"] = rows["Gap"].clip(upper=5)
    rows["Gap"] = rows["Gap"].fillna(rows.groupby("RaceID")["Gap"].transform("max")).fillna(3)
    rows["Log Gap"] = np.log1p(2 * rows["Gap"])

    # How often the front three on the grid held on at this circuit in earlier races.
    held = rows[rows["Start"] <= 3].groupby(["Circuit", "RaceID"])["IsPodium"].mean()
    earlier = held.groupby(level="Circuit")
    record = (earlier.cumsum() - held + USUAL_HOLD * PRIOR_RACES) / (earlier.cumcount() + PRIOR_RACES)
    rows = rows.merge(record.rename("Hold").reset_index(), on=["Circuit", "RaceID"], how="left")
    rows["Circuit Start"] = (rows["Hold"].fillna(USUAL_HOLD) - USUAL_HOLD) * rows["Log Start"]
    return rows.sort_values(["RaceID", "Start"], ignore_index=True)


def score(rows, features, seasons):
    """Podium finishers named per race, and the Brier error, predicting each season from earlier ones."""
    chances = pd.concat([
        model.predict(rows[rows["Year"].between(model.FIRST_TRAINING_SEASON, year - 1)], rows[rows["Year"] == year],
                      features)
        for year in range(seasons[0], seasons[1] + 1)
    ])
    tested = rows.loc[chances.index].assign(Chance=chances)
    picks = tested.sort_values(["Chance", "Start"], ascending=[False, True]).groupby("RaceID").head(3)
    return picks["IsPodium"].sum() / tested["RaceID"].nunique(), ((chances - tested["IsPodium"]) ** 2).mean()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default="raw", type=Path)
    rows = load(parser.parse_args().raw)
    gap = ["Gap", "Log Gap"]
    versions = {
        "Grid place alone": model.GRID_FEATURES,
        "Current model": model.FEATURES,
        "+ qualifying gap": model.FEATURES + gap,
        "+ circuit": model.FEATURES + ["Circuit Start"],
        "+ both": model.FEATURES + gap + ["Circuit Start"],
    }
    print(f"{'':20}{'named of 3':>12}{'Brier':>9}")
    for title, seasons, names in (
        ("Choosing", CHOOSE, versions),
        ("Final test", TEST, ["Grid place alone", "Current model", "+ qualifying gap"]),
    ):
        print(f"{title}, {seasons[0]} to {seasons[1]}")
        for name in names:
            named, brier = score(rows, versions[name], seasons)
            print(f"  {name:18}{named:>12.3f}{brier:>9.4f}")


if __name__ == "__main__":
    main()
