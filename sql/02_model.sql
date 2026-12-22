-- Star schema for Power BI: whole-number keys, one row per business event.
CREATE OR REPLACE TABLE dim_driver AS
WITH career AS (
    SELECT driver_ref, MIN(year) AS first_season, MAX(year) AS last_season,
           COUNT(DISTINCT year) AS seasons
    FROM stg_results JOIN stg_races USING (race_id) GROUP BY ALL
), titles AS (
    SELECT driver_ref, COUNT(*) FILTER (is_champion) AS titles FROM stg_season_drivers GROUP BY ALL
)
SELECT CAST(ROW_NUMBER() OVER (ORDER BY d.driver_ref) AS INTEGER) AS driver_id, d.*,
       first_season, last_season, seasons, COALESCE(titles, 0) AS titles
FROM stg_drivers d JOIN career USING (driver_ref) LEFT JOIN titles USING (driver_ref);

CREATE OR REPLACE TABLE dim_constructor AS
SELECT CAST(ROW_NUMBER() OVER (ORDER BY constructor_ref) AS INTEGER) AS constructor_id, *
FROM stg_constructors
WHERE constructor_ref IN (SELECT constructor_ref FROM stg_results
                          UNION SELECT constructor_ref FROM stg_season_constructors);

CREATE OR REPLACE TABLE dim_race AS
SELECT *, year || ' ' || lpad(round::VARCHAR, 2, '0') || ' ' || grand_prix AS race
FROM stg_races WHERE race_id IN (SELECT race_id FROM stg_results);

CREATE OR REPLACE TABLE dim_season AS
SELECT DISTINCT year, (year // 10 * 10) || 's' AS decade FROM dim_race;

-- Shared drives in the 1950s give a driver several rows in one race. Keep one row per
-- driver and race: best finish, all points scored, and a win or pole if any row had one.
CREATE OR REPLACE TABLE fact_result AS
SELECT race_id, driver_id, arg_min(constructor_id, display_order) AS constructor_id,
       MIN(grid_position) AS grid_position, MIN(qualifying_position) AS qualifying_position,
       MIN(finish_position) AS finish_position, MIN(display_order) AS race_order,
       arg_min(position_text, display_order) AS result, MAX(laps) AS laps, SUM(points) AS points,
       MAX(pit_stops) AS pit_stops, arg_min(retired_reason, display_order) AS retired_reason,
       CAST(BOOL_OR(position_text NOT IN ('DNS', 'DNQ', 'DNPQ', 'DNP', 'EX')) AS INTEGER) AS is_start,
       CAST(BOOL_OR(finish_position IS NOT DISTINCT FROM 1) AS INTEGER) AS is_win,
       CAST(BOOL_OR(COALESCE(finish_position <= 3, false)) AS INTEGER) AS is_podium,
       CAST(BOOL_OR(is_pole) AS INTEGER) AS is_pole,
       CAST(BOOL_OR(is_fastest_lap) AS INTEGER) AS is_fastest_lap,
       CAST(BOOL_AND(position_text = 'DNF') AS INTEGER) AS is_dnf
FROM stg_results JOIN dim_driver USING (driver_ref) JOIN dim_constructor USING (constructor_ref)
GROUP BY race_id, driver_id;

CREATE OR REPLACE TABLE fact_driver_season AS
SELECT s.year, driver_id, s.position, s.points, CAST(is_champion AS INTEGER) AS is_champion
FROM stg_season_drivers s JOIN dim_driver USING (driver_ref);

CREATE OR REPLACE TABLE fact_constructor_season AS
SELECT s.year, constructor_id, s.position, s.points, CAST(is_champion AS INTEGER) AS is_champion
FROM stg_season_constructors s JOIN dim_constructor USING (constructor_ref);

CREATE OR REPLACE TABLE fact_round_standing AS
SELECT race_id, driver_id, position, points
FROM stg_round_standings JOIN dim_driver USING (driver_ref) JOIN dim_race USING (race_id);

-- Laps joined to the driver who was in that car, using race and car number.
-- Stints are renumbered here. The source starts a new one at every red flag and at some restarts, even
-- when the car keeps its tyres. A new stint counts only if the compound changes or the tyre age does not
-- simply carry on.
CREATE OR REPLACE TABLE lap AS
WITH joined AS (
    SELECT l.*, d.driver_id, d.constructor_id
    FROM stg_laps l
    JOIN (SELECT race_id, car_number, driver_id, constructor_id FROM stg_results
          JOIN dim_driver USING (driver_ref) JOIN dim_constructor USING (constructor_ref)) d
      USING (race_id, car_number)
    WHERE l.stint IS NOT NULL
), marked AS (
    SELECT *, COALESCE(stint <> LAG(stint) OVER driver_laps, FALSE) AND NOT COALESCE(
                  compound = LAG(compound) OVER driver_laps
                  AND tyre_life - LAG(tyre_life) OVER driver_laps = lap - LAG(lap) OVER driver_laps, FALSE)
              AS is_tyre_change
    FROM joined
    WINDOW driver_laps AS (PARTITION BY race_id, driver_id ORDER BY lap)
), numbered AS (
    SELECT * REPLACE (1 + COUNT(*) FILTER (is_tyre_change) OVER (
        PARTITION BY race_id, driver_id ORDER BY lap) AS stint)
    FROM marked
)
SELECT *, ROW_NUMBER() OVER (PARTITION BY race_id, driver_id, stint ORDER BY lap) AS stint_lap
FROM numbered;
