-- analysis.sql
-- ---------------------------------------------------------------------------
-- Root cause analysis queries for the Rapido driver supply vs rider demand
-- gap problem. Each query is labeled with an "@query:" marker so
-- run_analysis.py can automatically split this file, run every query, and
-- save each result as its own CSV in results/ — you don't have to keep this
-- file and run_analysis.py in sync by hand.
--
-- Table: rides
--   city, date, hour, vehicle_type, demand_requests, available_drivers,
--   weather, is_holiday, avg_wait_time_min, completed_rides, cancelled_rides
--
-- "Supply gap" throughout = demand_requests - available_drivers.
-- A positive gap means more ride requests came in than drivers were
-- available to serve them (the problem we're diagnosing).
-- ---------------------------------------------------------------------------


-- @query: weekly_supply_gap_trend
-- Business question: Is the overall supply-demand gap getting better or
-- worse over time, and are there specific weeks ops should dig into?
-- (Week is derived from date using SQLite's strftime %W, which gives the
-- week-of-year as 00-53, starting Monday.)
SELECT
    strftime('%Y-W%W', date)                                              AS week,
    SUM(demand_requests)                                                  AS total_demand,
    SUM(available_drivers)                                                AS total_supply,
    SUM(demand_requests) - SUM(available_drivers)                         AS supply_gap,
    ROUND(100.0 * (SUM(demand_requests) - SUM(available_drivers))
          / SUM(demand_requests), 2)                                      AS gap_pct_of_demand
FROM rides
GROUP BY week
ORDER BY week;


-- @query: city_hour_gap
-- Business question: Which city + hour-of-day combinations have the
-- biggest supply gaps, so ops can target driver incentives (surge pay,
-- bonuses) at exactly the right city/time slots instead of city-wide?
-- No LIMIT here (only 5 cities x 24 hours = 120 rows) so this doubles as
-- the full data source for the city-by-hour heatmap chart.
SELECT
    city,
    hour,
    SUM(demand_requests)                                                  AS total_demand,
    SUM(available_drivers)                                                AS total_supply,
    SUM(demand_requests) - SUM(available_drivers)                         AS supply_gap,
    ROUND(AVG(avg_wait_time_min), 1)                                      AS avg_wait_time_min
FROM rides
GROUP BY city, hour
ORDER BY supply_gap DESC;


-- @query: vehicle_weather_gap
-- Business question: Which vehicle type is most vulnerable to which
-- weather condition? This tells ops whether to design weather-specific
-- incentive programs (e.g. "rain bonus" for bike drivers specifically,
-- rather than a blanket bonus across all vehicle types).
SELECT
    vehicle_type,
    weather,
    SUM(demand_requests)                                                  AS total_demand,
    SUM(available_drivers)                                                AS total_supply,
    SUM(demand_requests) - SUM(available_drivers)                         AS supply_gap,
    ROUND(100.0 * (SUM(demand_requests) - SUM(available_drivers))
          / SUM(demand_requests), 2)                                      AS gap_pct_of_demand,
    ROUND(AVG(avg_wait_time_min), 1)                                      AS avg_wait_time_min
FROM rides
GROUP BY vehicle_type, weather
ORDER BY supply_gap DESC;


-- @query: week_over_week_change
-- Business question: Which weeks saw the sharpest week-over-week swing
-- (better or worse) in the supply gap, so ops can correlate spikes with
-- known events (a storm, a festival, a new driver incentive campaign)?
-- Uses the LAG() window function to pull each week's gap next to the
-- previous week's gap for a direct comparison.
WITH weekly_gap AS (
    SELECT
        strftime('%Y-W%W', date)                                          AS week,
        SUM(demand_requests) - SUM(available_drivers)                     AS supply_gap
    FROM rides
    GROUP BY week
)
SELECT
    week,
    supply_gap,
    LAG(supply_gap) OVER (ORDER BY week)                                  AS prev_week_gap,
    ROUND(
        100.0 * (supply_gap - LAG(supply_gap) OVER (ORDER BY week))
        / NULLIF(LAG(supply_gap) OVER (ORDER BY week), 0)
    , 1)                                                                  AS wow_pct_change
FROM weekly_gap
ORDER BY week;


-- @query: worst_single_combination
-- Business question: If ops could fix exactly ONE recurring root cause
-- first, which single city + hour + weather + vehicle_type combination
-- would have the biggest impact? HAVING COUNT(*) >= 5 filters out
-- combinations that only occurred once or twice (not a real recurring
-- pattern, just noise) so the answer is a genuine, repeatable problem.
SELECT
    city,
    hour,
    weather,
    vehicle_type,
    COUNT(*)                                                              AS n_observations,
    ROUND(AVG(demand_requests), 1)                                        AS avg_demand,
    ROUND(AVG(available_drivers), 1)                                      AS avg_supply,
    ROUND(AVG(demand_requests - available_drivers), 1)                    AS avg_supply_gap,
    ROUND(AVG(avg_wait_time_min), 1)                                      AS avg_wait_time_min
FROM rides
GROUP BY city, hour, weather, vehicle_type
HAVING COUNT(*) >= 5
ORDER BY avg_supply_gap DESC
LIMIT 10;
