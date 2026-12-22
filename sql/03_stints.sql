-- Tyre stints, and how much time each one lost per lap as the tyres aged.
-- lap_trend(race_id, fuel_slope) comes from transform.py: the change in lap time per race lap
-- (fuel burning off and the track gaining grip) after allowing for tyre age.
CREATE OR REPLACE TABLE clean_lap AS
SELECT l.*, lap_time - fuel_slope * lap AS corrected_time
FROM clean_lap_base l JOIN lap_trend USING (race_id);

CREATE OR REPLACE TABLE fact_stint AS
WITH stint AS (
    SELECT race_id, driver_id, constructor_id, stint, mode(compound) AS compound,
           MIN(lap) AS start_lap, COUNT(*) AS laps, MIN(tyre_life) AS start_tyre_age,
           CAST(BOOL_OR(is_fresh) AS INTEGER) AS is_new, ROUND(AVG(air_temp), 1) AS air_temp,
           ROUND(AVG(track_temp), 1) AS track_temp, ROUND(AVG(humidity), 0) AS humidity,
           CAST(BOOL_OR(is_rain) AS INTEGER) AS is_rain
    FROM lap GROUP BY ALL
), pace AS (
    SELECT race_id, driver_id, stint, COUNT(*) AS clean_laps,
           ROUND(AVG(lap_time), 3) AS avg_clean_lap,
           CASE WHEN COUNT(*) >= 6 THEN ROUND(regr_slope(corrected_time, stint_lap), 4) END AS deg_slope
    FROM clean_lap GROUP BY ALL
)
SELECT stint.*, COALESCE(clean_laps, 0) AS clean_laps, avg_clean_lap, deg_slope
FROM stint LEFT JOIN pace USING (race_id, driver_id, stint)
WHERE compound IS NOT NULL;

-- Average time lost against the first three clean laps of the same stint.
CREATE OR REPLACE TABLE fact_tyre_age AS
WITH ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY race_id, driver_id, stint ORDER BY lap) AS n
    FROM clean_lap
), base AS (
    SELECT race_id, driver_id, stint, AVG(corrected_time) AS base_time, MIN(stint_lap) AS first_clean
    FROM ranked WHERE n <= 3 GROUP BY ALL HAVING COUNT(*) = 3 AND MIN(stint_lap) <= 4
)
SELECT race_id, compound, stint_lap, COUNT(*) AS laps,
       ROUND(SUM(corrected_time - base_time), 3) AS time_lost
FROM ranked JOIN base USING (race_id, driver_id, stint)
WHERE stint_lap <= 40
GROUP BY ALL;
