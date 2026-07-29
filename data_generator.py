"""
data_generator.py
------------------
Generates a synthetic "driver supply vs rider demand" dataset that mimics
what Rapido's ops/analytics team might see: for every (city, date, hour,
vehicle_type) combination, how many ride requests came in vs how many
drivers were actually available, plus weather, holidays, and outcomes.

Why synthetic data: Rapido's real ride-level data is private and not
publicly available. This script *bakes in* realistic, explainable patterns
(rush-hour demand spikes, rain hurting bike driver supply, weekday vs
weekend curves, holiday spikes) on top of random noise, so the downstream
SQL/analysis finds real, defensible signal instead of fitting noise.

Run: python data_generator.py
Output: data/rapido_synthetic_data.csv
"""

import numpy as np
import pandas as pd

# A fixed seed makes the "random" data reproducible — anyone re-running this
# script gets the exact same dataset and the exact same findings.
RNG = np.random.default_rng(seed=42)

CITIES = ["Bangalore", "Delhi", "Mumbai", "Hyderabad", "Chennai"]
VEHICLE_TYPES = ["bike", "auto", "cab"]
WEATHER_OPTIONS = ["clear", "rain", "extreme_heat"]

N_DAYS = 90
START_DATE = pd.Timestamp("2025-01-01")

# --- Base demand levels, so bigger/busier cities generate more ride requests ---
# (roughly reflects relative city size / Rapido market maturity, not real figures)
CITY_DEMAND_WEIGHT = {
    "Bangalore": 1.30,  # Rapido's largest bike-taxi market
    "Delhi": 1.15,
    "Mumbai": 1.10,
    "Hyderabad": 0.95,
    "Chennai": 0.85,
}

# Bike taxis are Rapido's highest-volume product; cabs are lowest-volume but
# each individual cab ride matters more (longer trips) — this only affects
# request volume here, not fare/revenue (out of scope for this dataset).
VEHICLE_DEMAND_WEIGHT = {"bike": 1.4, "auto": 1.0, "cab": 0.6}

# Base driver supply is set relative to a city/vehicle's average demand
# further down, then adjusted for weather/hour — see build_hour_of_day() etc.


def hourly_demand_multiplier(hour: int, is_weekend: bool) -> float:
    """Returns a multiplier shaping demand across the 24-hour day.

    Weekdays: sharp double-peak (8-10am commute-in, 6-9pm commute-out).
    Weekends: a single broader, later midday/evening leisure peak instead
    of a sharp commute spike — people head out later and demand is more
    spread across the afternoon/evening.
    """
    if is_weekend:
        # Gentle late-morning ramp, plateau through afternoon/evening.
        if 11 <= hour <= 21:
            return 1.3
        elif 6 <= hour <= 10 or 22 <= hour <= 23:
            return 0.8
        else:
            return 0.3
    else:
        if 8 <= hour <= 10:  # morning commute spike
            return 2.2
        elif 18 <= hour <= 21:  # evening commute spike (slightly wider/heavier)
            return 2.4
        elif 11 <= hour <= 17:  # daytime baseline
            return 1.0
        elif 6 <= hour <= 7 or 22 <= hour <= 23:  # shoulder hours
            return 0.6
        else:  # late night / early morning
            return 0.25


def weather_demand_multiplier(weather: str) -> float:
    """Rain nudges demand UP (people avoid walking / two-wheelers of their
    own), extreme heat also nudges demand up a bit for the same reason.
    """
    return {"clear": 1.0, "rain": 1.15, "extreme_heat": 1.05}[weather]


def weather_supply_multiplier(weather: str, vehicle_type: str) -> float:
    """The core supply-side story of this whole analysis: rain and extreme
    heat push bike-taxi drivers off the road (safety/comfort), shrinking
    available bike supply right when demand for covered transport rises.
    Autos (partially covered) and cabs (fully covered) are affected far
    less. This mismatch — demand up, bike supply down — is what should
    surface as the worst supply gaps in the SQL analysis.
    """
    if vehicle_type == "bike":
        return {"clear": 1.0, "rain": 0.55, "extreme_heat": 0.75}[weather]
    elif vehicle_type == "auto":
        return {"clear": 1.0, "rain": 0.85, "extreme_heat": 0.90}[weather]
    else:  # cab — enclosed, least affected
        return {"clear": 1.0, "rain": 0.95, "extreme_heat": 0.97}[weather]


def generate_weather_for_day(city: str) -> str:
    """Assigns one weather condition per city per day (weather doesn't
    change hour-to-hour in this simulation, which is a reasonable
    simplification). Rain is somewhat more common in Mumbai/Chennai;
    extreme heat somewhat more common in Delhi/Hyderabad, reflecting
    rough real-world climate tendencies.
    """
    if city in ("Mumbai", "Chennai"):
        probs = [0.70, 0.22, 0.08]  # clear, rain, extreme_heat
    elif city in ("Delhi", "Hyderabad"):
        probs = [0.72, 0.10, 0.18]
    else:  # Bangalore — famously mild climate
        probs = [0.85, 0.10, 0.05]
    return RNG.choice(WEATHER_OPTIONS, p=probs)


def main():
    dates = pd.date_range(START_DATE, periods=N_DAYS, freq="D")

    # Bake in a handful of random holidays with a demand spike (festival /
    # long-weekend travel bump), rather than every weekend behaving the
    # same way. ~4 holidays across 90 days is roughly realistic.
    holiday_dates = {pd.Timestamp(d) for d in RNG.choice(dates, size=4, replace=False)}

    # Pre-assign one weather condition per (city, date) — see docstring above.
    weather_by_city_date = {
        (city, date): generate_weather_for_day(city) for city in CITIES for date in dates
    }

    rows = []
    for city in CITIES:
        city_weight = CITY_DEMAND_WEIGHT[city]
        for date in dates:
            is_weekend = date.dayofweek >= 5  # Saturday=5, Sunday=6
            is_holiday = date in holiday_dates
            weather = weather_by_city_date[(city, date)]

            for vehicle_type in VEHICLE_TYPES:
                vehicle_weight = VEHICLE_DEMAND_WEIGHT[vehicle_type]
                for hour in range(24):
                    # --- Demand side ---
                    base_demand = 40 * city_weight * vehicle_weight
                    demand = (
                        base_demand
                        * hourly_demand_multiplier(hour, is_weekend)
                        * weather_demand_multiplier(weather)
                    )
                    if is_holiday:
                        demand *= 1.6  # holiday leisure-travel spike
                    # Add proportional random noise (Poisson keeps it a
                    # realistic non-negative integer "count" distribution
                    # rather than perfectly smooth curves).
                    demand_requests = RNG.poisson(lam=max(demand, 0.1))

                    # --- Supply side ---
                    # Driver supply roughly tracks typical demand for that
                    # slot (drivers position themselves for expected demand)
                    # but does NOT dynamically spike during a sudden holiday
                    # the way demand does, and gets hit by weather.
                    base_supply = 38 * city_weight * vehicle_weight
                    supply = (
                        base_supply
                        * hourly_demand_multiplier(hour, is_weekend)
                        * weather_supply_multiplier(weather, vehicle_type)
                    )
                    available_drivers = RNG.poisson(lam=max(supply, 0.1))

                    # --- Outcomes derived from the demand/supply mismatch ---
                    # Completed rides are capped by whichever is scarcer.
                    completed_rides = min(demand_requests, available_drivers)
                    unmet_demand = max(demand_requests - available_drivers, 0)
                    # Not all unmet demand becomes a formal "cancellation" in
                    # the data — some riders never got matched at all — but
                    # we model a realistic fraction of the unmet gap as
                    # cancellations (riders who requested then gave up).
                    cancelled_rides = RNG.binomial(unmet_demand, 0.7) if unmet_demand > 0 else 0

                    # Wait time rises when the gap (demand - supply) is
                    # large relative to demand, plus a small baseline +
                    # noise so it's never a perfectly deterministic formula.
                    gap_ratio = unmet_demand / max(demand_requests, 1)
                    avg_wait_time_min = 3 + gap_ratio * 18 + RNG.normal(0, 1.2)
                    avg_wait_time_min = max(round(avg_wait_time_min, 1), 1.0)

                    rows.append(
                        {
                            "city": city,
                            "date": date.strftime("%Y-%m-%d"),
                            "hour": hour,
                            "vehicle_type": vehicle_type,
                            "demand_requests": demand_requests,
                            "available_drivers": available_drivers,
                            "weather": weather,
                            "is_holiday": is_holiday,
                            "avg_wait_time_min": avg_wait_time_min,
                            "completed_rides": completed_rides,
                            "cancelled_rides": cancelled_rides,
                        }
                    )

    df = pd.DataFrame(rows)

    out_path = "data/rapido_synthetic_data.csv"
    df.to_csv(out_path, index=False)

    # --- Summary printout so it's obvious the generator worked as intended ---
    print("=" * 60)
    print("Rapido synthetic supply/demand dataset generated")
    print("=" * 60)
    print(f"Rows:              {len(df):,}")
    print(f"Date range:        {df['date'].min()} to {df['date'].max()} ({N_DAYS} days)")
    print(f"Cities:            {', '.join(CITIES)}")
    print(f"Vehicle types:     {', '.join(VEHICLE_TYPES)}")
    print(f"Holidays baked in: {sorted(d.strftime('%Y-%m-%d') for d in holiday_dates)}")
    print(f"Output file:       {out_path}")
    print()
    print("Quick sanity check — average supply gap (demand - drivers) by weather/vehicle:")
    df["gap"] = df["demand_requests"] - df["available_drivers"]
    print(df.groupby(["vehicle_type", "weather"])["gap"].mean().round(1).unstack())


if __name__ == "__main__":
    main()
