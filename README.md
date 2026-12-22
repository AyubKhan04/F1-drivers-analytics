# F1 Drivers Analytics

Formula 1 from 1950 to the latest race, explored in two ways: an interactive Streamlit app and a Power BI report. Both read the same data, which a Python and SQL pipeline cleans and joins from public sources.

**[Open the live app](https://f1-drivers-analytics.streamlit.app/)**

[![A short tour of the app: key findings, driver careers, race stints, teammates, tyre strategy and podium predictions](docs/demo.gif)](https://f1-drivers-analytics.streamlit.app/)

## Key findings

Calculated from every Grand Prix from 1950 to the end of the 2026 season. The app's first page shows the same findings as charts and recalculates them from the data.

- **Pole position matters more than it used to.** The driver on pole won 44% of all races: 28% in the 1980s, but 56% in the 2020s.
- **Races are mostly won from the front.** 67% of winners started first or second, and only 2.5% started outside the top ten.
- **Cars rarely break down or crash out now.** 50% of starts ended in retirement in the 1980s, against 12% in the 2020s.
- **Hard tyres last longest.** Since 2019 the typical stint is 27 laps on Hard, 19 on Medium and 15 on Soft. Teams choose tyres to suit their strategy, so this shows how tyres are used, not only how they wear.

## Authors

- Ayub Khan ([@AyubKhan04](https://github.com/AyubKhan04))
- Aryan Prakash ([@Aryanprakash05](https://github.com/Aryanprakash05))
- Divya Bharathi

The project began as "F1 Apex Vision Analytics", two Streamlit dashboards on MongoDB for a data analytics course, first published at [Aryanprakash05/DAproj](https://github.com/Aryanprakash05/DAproj). In December 2026 the dashboards moved to freshly sourced data, and the Power BI report was built as a new version.

## Streamlit app

- **Key findings** (`findings.py`): the four findings above, with charts
- **Driver careers** (`proj.py`): titles, points per entry, years active and nationality for every driver, with filters and a single-driver lookup
- **Race stints and tyres** (`proj2.py`): grid against finish, stint length, tyre compounds, lap pace, temperature and tyre degradation for every race since 2019
- **Teammates** (`teammates.py`): who finished ahead in qualifying and races since 1981, for any two teammates, every pair in a season, or each driver's career. Teammates drive similar cars, so this is a fairer view of a driver than win rate
- **Tyre strategy** (`strategy.py`): one-stop against two-stop at each circuit since 2019, with the places each gained or lost after allowing for grid place. Rain, red-flag and forced-stop races are left out. The page shows a link, not proof that a strategy is faster
- **Podium predictions** (`predictions.py`, `podium_model.py`): each driver's podium chance from starting place and recent form, tested on every race since 2019 using only earlier seasons. To the end of 2026, the model's top three named 2.03 of the 3 podium finishers per race, about the same as picking the first three on the grid (2.05). Its gain is in the chances themselves, with a Brier error 5.5% lower than a model using grid place alone

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The app reads the CSV files in `data/`, so it needs no database. To use your own MongoDB instead, set `MONGODB_URI`. The app then reads `mycollection` (drivers) and `mycollection2` (stints) from the `mydatabase` database, with the columns that `f1_data.py` returns.

## Power BI report

| Page | What it shows |
|---|---|
| Season | Champion, title race by round, constructors' points, pole and winner of every race |
| Drivers | Win, podium, pole and retirement rates (one slicer switches between them), titles by nationality, career records |
| Poles and grid | Pole conversion by decade and year, win rate by starting place, average grid against finish |
| Tyres and stints | Tyre degradation, stint length and compound use since 2019, by driver, Grand Prix and year |
| Race detail | Drill-through page: classification and tyre strategy for one race |

These four are screenshots from Power BI Desktop, taken on 22 December 2026:

| Drivers | Poles and grid |
|---|---|
| ![Drivers page](screenshots/drivers.png) | ![Poles and grid page](screenshots/poles-and-grid.png) |
| **Tyres and stints** | **Race detail** |
| ![Tyres and stints page](screenshots/tyres-and-stints.png) | ![Race detail page](screenshots/race-detail.png) |

The [Season page image](preview/season.png) is drawn by a script from the project files, not a Power BI screenshot.

### Open the report

You need [Power BI Desktop](https://www.microsoft.com/power-platform/products/power-bi/desktop), which runs only on Windows.

1. Download the repository and open `powerbi/F1 Analytics.pbip`.
2. Choose **Refresh now** when Power BI says the tables have no data. The data is stored inside the project, so there is no path, login or database to set up.
3. To get a single file to share, use **File > Save as** and pick `.pbix`.

## How it works

```mermaid
flowchart LR
    f1db["F1DB<br/>results since 1950"] --> extract["Download<br/>Python"]
    laps["TracingInsights<br/>laps and tyres since 2019"] --> extract
    extract --> transform["Clean and join<br/>SQL in DuckDB"]
    transform --> check["Check totals<br/>and missing data"]
    check --> data[("Shared tables<br/>CSV files in data/")]
    data --> app["Streamlit app"]
    data --> bi["Power BI report"]
```

A daily job runs every step up to the shared tables, so the app stays current without manual work.

```
pipeline/extract.py        downloads the raw CSV and JSON files
pipeline/transform.py      runs sql/ in DuckDB and writes the star schema to data/
pipeline/build_powerbi.py  writes the Power BI project from data/
```

To rebuild the data and the Power BI project:

```
pip install -r pipeline/requirements.txt
python pipeline/extract.py
python pipeline/transform.py
python pipeline/build_powerbi.py
```

The last step replaces the report and model folders in `powerbi/`, including any changes made in Power BI Desktop.

The model has 12 tables, 16 relationships and 50 DAX measures. Starts, wins, podiums, poles and titles for every driver match the career totals published by F1DB.

### Automatic updates

[A daily GitHub Actions job](.github/workflows/refresh-data.yml) downloads the newest data, rebuilds the tables and commits them if anything changed. The Streamlit app follows. Results usually arrive before lap and tyre data, so a new race can appear without tyre data at first.

Before publishing, `pipeline/check.py` compares career totals with F1DB, looks for repeated or unmatched rows, and stops if races or tyre data have gone missing.

The job also updates the data inside the Power BI project, and leaves the report design and measures alone. Download the project again to see new races in Power BI.

## How to read the numbers

- Wins, podiums and poles count Grands Prix only. Championship points include sprints.
- Points systems changed often, so points per start is not comparable between eras.
- **Tyre degradation** is an estimate. For each race, a regression separates the effect of tyre age from the steady change in lap time as fuel burns off and the track gains grip. Pit laps, laps under yellow flags or safety cars, and outliers are left out. Teams' own figures use data that is not public.
- **Degradation does not rank the tyres.** In 2026 the report shows Hard losing 0.050 seconds per lap and Soft 0.037. Much of that gap is about where each tyre was used: half of the Soft laps measured came from races where Hard has no measured stints, such as Las Vegas and Mexico. In the 16 races with both, the figures are 0.051 and 0.053. Since 2019 Soft averages 0.051 and Hard 0.041, but race-by-race comparisons show no reliable difference. Teams also choose tyres and manage pace to suit each track.
- **Stints** end only when the car changes tyres. The source also starts a new stint at red flags and some restarts when the tyres stay on, so the pipeline joins those back together.
- Late laps of a stint come only from the drivers who stayed out, so the tyre-age lines often flatten or fall at the end.
- Tyre data starts in 2019, the first season with the Soft, Medium and Hard names used today.

## Data sources

- [F1DB](https://github.com/f1db/f1db) (release in `data/source.json`), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Used for races, results, standings, drivers and teams. The tables here are cleaned, joined and reshaped from it.
- [TracingInsights](https://github.com/TracingInsights) season archives, built with [FastF1](https://github.com/theOehrly/Fast-F1). Used for laps, tyres and weather. The archives are under the MIT or Apache 2.0 licence, depending on the season.

This is an unofficial project and is not associated with Formula 1. The base theme file in `pipeline/theme/` is Microsoft's.
