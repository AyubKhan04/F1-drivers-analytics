-- Typed views over the raw F1DB CSV files. ${RAW} is replaced by transform.py.
CREATE OR REPLACE VIEW stg_races AS
SELECT CAST(r.id AS INTEGER) AS race_id, CAST(r.year AS INTEGER) AS year,
       CAST(r.round AS INTEGER) AS round, CAST(r.date AS DATE) AS race_date,
       g.name AS grand_prix, c.name AS circuit, k.name AS country,
       TRY_CAST(r.laps AS INTEGER) AS race_laps
FROM read_csv('${RAW}/f1db/f1db-races.csv', all_varchar = true) r
JOIN read_csv('${RAW}/f1db/f1db-grands-prix.csv', all_varchar = true) g ON g.id = r.grandPrixId
JOIN read_csv('${RAW}/f1db/f1db-circuits.csv', all_varchar = true) c ON c.id = r.circuitId
JOIN read_csv('${RAW}/f1db/f1db-countries.csv', all_varchar = true) k ON k.id = c.countryId;

CREATE OR REPLACE VIEW stg_results AS
SELECT CAST(raceId AS INTEGER) AS race_id, driverId AS driver_ref, constructorId AS constructor_ref,
       driverNumber AS car_number, CAST(positionDisplayOrder AS INTEGER) AS display_order,
       TRY_CAST(positionNumber AS INTEGER) AS finish_position, positionText AS position_text,
       TRY_CAST(gridPositionNumber AS INTEGER) AS grid_position,
       TRY_CAST(qualificationPositionNumber AS INTEGER) AS qualifying_position,
       TRY_CAST(laps AS INTEGER) AS laps, COALESCE(TRY_CAST(points AS DOUBLE), 0) AS points,
       TRY_CAST(pitStops AS INTEGER) AS pit_stops, reasonRetired AS retired_reason,
       polePosition = 'true' AS is_pole, fastestLap = 'true' AS is_fastest_lap
FROM read_csv('${RAW}/f1db/f1db-races-race-results.csv', all_varchar = true);

CREATE OR REPLACE VIEW stg_drivers AS
SELECT d.id AS driver_ref, d.name AS driver, d.abbreviation AS code, k.name AS nationality,
       CAST(d.dateOfBirth AS DATE) AS date_of_birth,
       CAST(d.totalRaceStarts AS INTEGER) AS f1db_starts, CAST(d.totalRaceWins AS INTEGER) AS f1db_wins,
       CAST(d.totalPodiums AS INTEGER) AS f1db_podiums, CAST(d.totalPolePositions AS INTEGER) AS f1db_poles,
       CAST(d.totalChampionshipWins AS INTEGER) AS f1db_titles
FROM read_csv('${RAW}/f1db/f1db-drivers.csv', all_varchar = true) d
JOIN read_csv('${RAW}/f1db/f1db-countries.csv', all_varchar = true) k ON k.id = d.nationalityCountryId;

CREATE OR REPLACE VIEW stg_constructors AS
SELECT c.id AS constructor_ref, c.name AS constructor, k.name AS country
FROM read_csv('${RAW}/f1db/f1db-constructors.csv', all_varchar = true) c
JOIN read_csv('${RAW}/f1db/f1db-countries.csv', all_varchar = true) k ON k.id = c.countryId;

CREATE OR REPLACE VIEW stg_season_drivers AS
SELECT CAST(year AS INTEGER) AS year, driverId AS driver_ref,
       TRY_CAST(positionNumber AS INTEGER) AS position,
       CAST(positionDisplayOrder AS INTEGER) AS display_order,
       CAST(points AS DOUBLE) AS points, championshipWon = 'true' AS is_champion
FROM read_csv('${RAW}/f1db/f1db-seasons-driver-standings.csv', all_varchar = true);

CREATE OR REPLACE VIEW stg_season_constructors AS
SELECT CAST(year AS INTEGER) AS year, constructorId AS constructor_ref,
       MIN(CAST(positionDisplayOrder AS INTEGER)) AS position,
       SUM(CAST(points AS DOUBLE)) AS points, BOOL_OR(championshipWon = 'true') AS is_champion
FROM read_csv('${RAW}/f1db/f1db-seasons-constructor-standings.csv', all_varchar = true)
GROUP BY ALL;

CREATE OR REPLACE VIEW stg_round_standings AS
SELECT CAST(raceId AS INTEGER) AS race_id, driverId AS driver_ref,
       CAST(positionDisplayOrder AS INTEGER) AS position, CAST(points AS DOUBLE) AS points
FROM read_csv('${RAW}/f1db/f1db-races-driver-standings.csv', all_varchar = true);

-- One lap per row. The JSON files hold one array per field, and write missing values as 'None'.
CREATE OR REPLACE TABLE stg_laps AS
WITH arrays AS (
    SELECT CAST(regexp_extract(filename, '(\d+)\.json$', 1) AS INTEGER) AS race_id, *
    FROM read_json('${RAW}/laps/*.json', filename = true, format = 'unstructured',
         columns = {dNum: 'VARCHAR[]', lap: 'VARCHAR[]', time: 'VARCHAR[]', stint: 'VARCHAR[]',
                    compound: 'VARCHAR[]', life: 'VARCHAR[]', fresh: 'VARCHAR[]', status: 'VARCHAR[]',
                    pin: 'VARCHAR[]', pout: 'VARCHAR[]', wAT: 'VARCHAR[]', wTT: 'VARCHAR[]',
                    wH: 'VARCHAR[]', wR: 'VARCHAR[]'})
), laps AS (
    SELECT race_id, unnest(dNum) AS car_number, unnest(lap) AS lap, unnest(time) AS lap_time,
           unnest(stint) AS stint, unnest(compound) AS compound, unnest(life) AS life,
           unnest(fresh) AS fresh, unnest(status) AS status, unnest(pin) AS pin, unnest(pout) AS pout,
           unnest(wAT) AS air, unnest(wTT) AS track, unnest(wH) AS humidity, unnest(wR) AS rain
    FROM arrays
)
SELECT race_id, car_number, CAST(CAST(lap AS DOUBLE) AS INTEGER) AS lap,
       TRY_CAST(lap_time AS DOUBLE) AS lap_time,
       CAST(TRY_CAST(stint AS DOUBLE) AS INTEGER) AS stint,
       CASE WHEN compound IN ('SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET')
            THEN upper(compound[1]) || lower(compound[2:]) END AS compound,
       TRY_CAST(life AS DOUBLE) AS tyre_life, lower(fresh) = 'true' AS is_fresh,
       status = '1' AS is_green, status,
       TRY_CAST(pin AS DOUBLE) IS NOT NULL OR TRY_CAST(pout AS DOUBLE) IS NOT NULL AS is_pit_lap,
       TRY_CAST(air AS DOUBLE) AS air_temp, TRY_CAST(track AS DOUBLE) AS track_temp,
       TRY_CAST(humidity AS DOUBLE) AS humidity, lower(rain) = 'true' AS is_rain
FROM laps;
