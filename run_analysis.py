"""
run_analysis.py
----------------
1. Loads data/rapido_synthetic_data.csv into a local SQLite database
   (data/rapido.db, table `rides`) — re-creating the table each run so the
   database always matches whatever CSV was most recently generated.
2. Parses analysis.sql (split on "-- @query: <name>" markers) and runs
   every query in it.
3. Saves each query's result as its own CSV in results/.
4. Builds 3 charts (a city x hour supply-gap heatmap, a weekly gap trend
   line chart, and a vehicle-type x weather grouped bar chart) as PNGs in
   results/charts/.

Run: python run_analysis.py
(Expects data_generator.py to have already been run at least once.)
"""

import os
import re
import sqlite3

import matplotlib

matplotlib.use("Agg")  # write PNGs directly, no GUI window needed
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

CSV_PATH = "data/rapido_synthetic_data.csv"
DB_PATH = "data/rapido.db"
SQL_FILE = "analysis.sql"
RESULTS_DIR = "results"
CHARTS_DIR = "results/charts"


def load_csv_into_sqlite(csv_path: str, db_path: str) -> None:
    """Loads the generated CSV into a `rides` table in SQLite, replacing
    any existing table so re-running this script always reflects the
    latest data_generator.py output.
    """
    df = pd.read_csv(csv_path)
    conn = sqlite3.connect(db_path)
    df.to_sql("rides", conn, if_exists="replace", index=False)
    conn.close()
    print(f"Loaded {len(df):,} rows from {csv_path} into {db_path} (table: rides)")


def parse_queries(sql_path: str) -> dict[str, str]:
    """Splits analysis.sql into {query_name: sql_text} using the
    "-- @query: <name>" marker comments as delimiters.
    """
    with open(sql_path) as f:
        content = f.read()

    # Split on the marker line itself, keeping the name each split captured.
    parts = re.split(r"^-- @query:\s*(\S+)\s*$", content, flags=re.MULTILINE)
    # parts[0] is the file header before the first marker (discarded);
    # after that it alternates: name, sql, name, sql, ...
    queries = {}
    for i in range(1, len(parts), 2):
        name = parts[i].strip()
        sql_text = parts[i + 1].strip().rstrip(";")
        queries[name] = sql_text
    return queries


def run_queries_and_save(queries: dict[str, str], db_path: str, results_dir: str) -> dict[str, pd.DataFrame]:
    """Runs every query against the SQLite db, saves each result as a CSV,
    and returns the results as DataFrames (so charting code below can
    reuse them without re-querying).
    """
    conn = sqlite3.connect(db_path)
    results = {}
    for name, sql_text in queries.items():
        df = pd.read_sql_query(sql_text, conn)
        out_path = os.path.join(results_dir, f"{name}.csv")
        df.to_csv(out_path, index=False)
        results[name] = df
        print(f"  [{name}] -> {out_path} ({len(df)} rows)")
    conn.close()
    return results


def make_charts(results: dict[str, pd.DataFrame], charts_dir: str) -> None:
    sns.set_theme(style="whitegrid")

    # --- Chart 1: heatmap of supply gap by city x hour ---
    city_hour = results["city_hour_gap"]
    pivot = city_hour.pivot(index="city", columns="hour", values="supply_gap")
    plt.figure(figsize=(14, 5))
    sns.heatmap(pivot, cmap="Reds", annot=False, cbar_kws={"label": "Supply gap (demand - drivers)"})
    plt.title("Driver Supply Gap by City and Hour of Day")
    plt.xlabel("Hour of day")
    plt.ylabel("City")
    plt.tight_layout()
    plt.savefig(os.path.join(charts_dir, "gap_heatmap_city_hour.png"), dpi=150)
    plt.close()

    # --- Chart 2: weekly supply gap trend line ---
    weekly = results["weekly_supply_gap_trend"]
    plt.figure(figsize=(12, 5))
    plt.plot(weekly["week"], weekly["supply_gap"], marker="o", color="crimson")
    plt.title("Overall Supply Gap Trend by Week")
    plt.xlabel("Week")
    plt.ylabel("Supply gap (demand - drivers)")
    plt.xticks(rotation=60, ha="right")
    plt.tight_layout()
    plt.savefig(os.path.join(charts_dir, "weekly_gap_trend.png"), dpi=150)
    plt.close()

    # --- Chart 3: grouped bar chart, vehicle type x weather ---
    vw = results["vehicle_weather_gap"]
    plt.figure(figsize=(9, 5))
    sns.barplot(data=vw, x="vehicle_type", y="supply_gap", hue="weather")
    plt.title("Supply Gap by Vehicle Type and Weather Condition")
    plt.xlabel("Vehicle type")
    plt.ylabel("Supply gap (demand - drivers)")
    plt.tight_layout()
    plt.savefig(os.path.join(charts_dir, "gap_by_vehicle_weather.png"), dpi=150)
    plt.close()

    print(f"\nSaved 3 charts to {charts_dir}/")


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(CHARTS_DIR, exist_ok=True)

    print("=" * 60)
    print("Step 1: Loading CSV into SQLite")
    print("=" * 60)
    load_csv_into_sqlite(CSV_PATH, DB_PATH)

    print("\n" + "=" * 60)
    print("Step 2: Running root cause analysis queries")
    print("=" * 60)
    queries = parse_queries(SQL_FILE)
    results = run_queries_and_save(queries, DB_PATH, RESULTS_DIR)

    print("\n" + "=" * 60)
    print("Step 3: Building charts")
    print("=" * 60)
    make_charts(results, CHARTS_DIR)

    # --- Print the headline finding straight to the console ---
    print("\n" + "=" * 60)
    print("KEY FINDING: worst single city/hour/weather/vehicle_type combination")
    print("=" * 60)
    worst = results["worst_single_combination"].iloc[0]
    print(
        f"{worst['city']}, hour {int(worst['hour'])}:00, {worst['weather']}, "
        f"{worst['vehicle_type']} -> avg supply gap of {worst['avg_supply_gap']} "
        f"(demand {worst['avg_demand']} vs supply {worst['avg_supply']}, "
        f"avg wait {worst['avg_wait_time_min']} min, n={int(worst['n_observations'])} observations)"
    )


if __name__ == "__main__":
    main()
