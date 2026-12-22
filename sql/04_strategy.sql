-- Tyre stops per driver and race.
-- A stop is a change to another set of tyres (is_tyre_change in 02_model.sql). Changes during a red
-- flag are free, so they are counted apart. Track status holds one digit per flag seen during the lap:
-- 4 safety car, 5 red flag, 6 virtual safety car.
CREATE OR REPLACE TABLE fact_strategy AS
WITH change AS (
    SELECT race_id, driver_id, compound, is_tyre_change AS is_change,
           LAG(status) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS in_lap_status
    FROM lap
), race AS (
    SELECT race_id, CAST(BOOL_OR(regexp_matches(status, '[46]')) AS INTEGER) AS had_safety_car,
           CAST(BOOL_OR(contains(status, '5')) AS INTEGER) AS had_red_flag
    FROM lap GROUP BY ALL
), driver AS (
    SELECT race_id, driver_id, COUNT(*) AS laps_seen, BOOL_AND(compound IS NOT NULL) AS tyres_known,
           COUNT(*) FILTER (is_change AND NOT contains(in_lap_status, '5')) AS tyre_stops,
           COUNT(*) FILTER (is_change AND NOT contains(in_lap_status, '5')
                            AND regexp_matches(in_lap_status, '[46]')) AS neutral_stops,
           COUNT(*) FILTER (is_change AND contains(in_lap_status, '5')) AS red_flag_changes
    FROM change GROUP BY ALL
)
-- Leave out drivers with gaps in their laps, because a stop could be hiding in the gap.
SELECT driver.race_id, driver.driver_id, tyre_stops, neutral_stops, red_flag_changes, had_safety_car, had_red_flag
FROM driver JOIN race USING (race_id) JOIN fact_result r USING (race_id, driver_id)
WHERE tyres_known AND laps_seen >= r.laps - 1;
