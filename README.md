# F1 Drivers Analytics

Two interactive Streamlit dashboards for exploring Formula 1 data stored in MongoDB: one for driver careers, one for race stints and tyres. The project was built as "F1 Apex Vision Analytics" for a data analytics course.

## Authors

- Ayub Khan ([@AyubKhan04](https://github.com/AyubKhan04))
- Aryan Prakash ([@Aryanprakash05](https://github.com/Aryanprakash05))

Originally published at [Aryanprakash05/DAproj](https://github.com/Aryanprakash05/DAproj).

## Dashboards

### Driver careers (`proj.py`)

- Filter by nationality, season range, minimum points per entry and championship winners
- Key metrics: number of drivers, average championships, years active and points per entry
- Charts: championships by nationality, points distribution, championships against years active, championships over time, drivers by nationality
- Top drivers table and single-driver lookup

### Race stints and tyres (`proj2.py`)

- Filter by event, team and driver
- Charts: grid against race position, stint length, tyre compound against position, track and air temperature, fuel slope across stints, track temperature against stint length, designed laps by position
- Dataset summary and a feature correlation heatmap

## Setup

You need Python 3 and a MongoDB server on `localhost:27017`.

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

The datasets are not included in this repository. Load your own into the `mydatabase` database:

| Collection | Used by | Fields the dashboard needs |
| --- | --- | --- |
| `mycollection` | `proj.py` | `Driver`, `Nationality`, `Seasons` (array of years as numbers), `Championships`, `Years_Active`, `Points_Per_Entry` |
| `mycollection2` | `proj2.py` | `EventName`, `Driver`, `Team`, `Compound`, `GridPosition`, `Position`, `StintLen`, `TyreAge`, `lapNumberAtBeginingOfStint`, `designedLaps`, `fuel_slope`, `deg_slope`, `meanTrackTemp`, `meanAirTemp`, `meanHumid`, `Rainfall` |

For example, with JSON array files:

```bash
mongoimport --db mydatabase --collection mycollection --file drivers.json --jsonArray
mongoimport --db mydatabase --collection mycollection2 --file stints.json --jsonArray
```

## Run

```bash
streamlit run proj.py
streamlit run proj2.py
```

## Built with

Python, Streamlit, MongoDB (PyMongo), pandas, Matplotlib and Seaborn.
