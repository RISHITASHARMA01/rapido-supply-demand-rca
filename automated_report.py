"""
automated_report.py
--------------------
Simulates "automating a recurring report" for a business/ops team: this
script re-runs the full analysis pipeline (reusing run_analysis.py's
functions, so the query logic lives in exactly one place) and packages the
results into a single formatted Excel workbook that a non-technical
stakeholder could open and understand without touching SQL or Python.

Workbook layout:
  - "Summary"          : headline metrics + the single worst combination
                          + the weekly trend chart, in plain language.
  - "City x Hour Gap"   : a pivot-style table (cities as rows, hours as
                          columns) of the supply gap, plus the heatmap chart.
  - "Vehicle x Weather" : supply gap broken down by vehicle type and
                          weather, plus the grouped bar chart.

Run: python automated_report.py
(This regenerates everything itself — you don't have to run run_analysis.py
first, though doing so first is still recommended so the CSVs in results/
and this Excel report stay in sync.)
"""

import os

import pandas as pd

import run_analysis as ra

OUTPUT_PATH = "results/rapido_supply_demand_report.xlsx"


def compute_headline_metrics(results: dict) -> dict:
    """Pulls a handful of top-line numbers out of the query results for the
    Summary tab, so the reader doesn't have to interpret raw tables to get
    the big picture.
    """
    vw = results["vehicle_weather_gap"]
    total_demand = vw["total_demand"].sum()
    total_supply = vw["total_supply"].sum()
    total_gap = total_demand - total_supply
    gap_pct = round(100 * total_gap / total_demand, 2)

    worst = results["worst_single_combination"].iloc[0]

    return {
        "total_demand": int(total_demand),
        "total_supply": int(total_supply),
        "total_gap": int(total_gap),
        "gap_pct": gap_pct,
        "worst_city": worst["city"],
        "worst_hour": int(worst["hour"]),
        "worst_weather": worst["weather"],
        "worst_vehicle": worst["vehicle_type"],
        "worst_avg_gap": worst["avg_supply_gap"],
        "worst_avg_wait": worst["avg_wait_time_min"],
    }


def build_excel_report(results: dict, charts_dir: str, output_path: str) -> None:
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        workbook = writer.book
        title_fmt = workbook.add_format({"bold": True, "font_size": 14})
        label_fmt = workbook.add_format({"bold": True})
        pct_fmt = workbook.add_format({"num_format": "0.0%"})

        # ------------------------------------------------------------------
        # Summary tab
        # ------------------------------------------------------------------
        summary_ws = workbook.add_worksheet("Summary")
        writer.sheets["Summary"] = summary_ws
        summary_ws.set_column("A:A", 32)
        summary_ws.set_column("B:B", 24)

        m = compute_headline_metrics(results)

        summary_ws.write("A1", "Rapido Driver Supply vs Rider Demand — RCA Report", title_fmt)
        summary_ws.write("A3", "Total ride requests (90 days, 5 cities)", label_fmt)
        summary_ws.write("B3", m["total_demand"])
        summary_ws.write("A4", "Total available driver-hours", label_fmt)
        summary_ws.write("B4", m["total_supply"])
        summary_ws.write("A5", "Total supply gap (demand - supply)", label_fmt)
        summary_ws.write("B5", m["total_gap"])
        summary_ws.write("A6", "Gap as % of total demand", label_fmt)
        summary_ws.write_number("B6", m["gap_pct"] / 100, pct_fmt)

        summary_ws.write("A8", "Worst recurring combination", label_fmt)
        summary_ws.write(
            "A9",
            f"{m['worst_city']}, {m['worst_hour']}:00, {m['worst_weather']} weather, "
            f"{m['worst_vehicle']} — avg supply gap of {m['worst_avg_gap']} "
            f"and avg wait time of {m['worst_avg_wait']} min",
        )

        summary_ws.write("A11", "Weekly supply gap trend", label_fmt)
        summary_ws.insert_image(
            "A12", os.path.join(charts_dir, "weekly_gap_trend.png"), {"x_scale": 0.75, "y_scale": 0.75}
        )

        # ------------------------------------------------------------------
        # City x Hour Gap tab — pivot-style table + heatmap
        # ------------------------------------------------------------------
        city_hour_pivot = results["city_hour_gap"].pivot(index="city", columns="hour", values="supply_gap")
        city_hour_pivot.to_excel(writer, sheet_name="City x Hour Gap")
        ch_ws = writer.sheets["City x Hour Gap"]
        ch_ws.set_column("A:A", 14)
        ch_ws.write("A9", "Darker red = bigger supply gap at that city/hour", label_fmt)
        ch_ws.insert_image(
            "A11", os.path.join(charts_dir, "gap_heatmap_city_hour.png"), {"x_scale": 0.8, "y_scale": 0.8}
        )

        # ------------------------------------------------------------------
        # Vehicle x Weather tab — table + grouped bar chart
        # ------------------------------------------------------------------
        vw_df = results["vehicle_weather_gap"].sort_values("supply_gap", ascending=False)
        vw_df.to_excel(writer, sheet_name="Vehicle x Weather", index=False)
        vw_ws = writer.sheets["Vehicle x Weather"]
        vw_ws.set_column("A:G", 16)
        vw_ws.insert_image(
            "A13", os.path.join(charts_dir, "gap_by_vehicle_weather.png"), {"x_scale": 0.8, "y_scale": 0.8}
        )

    print(f"Excel report written to {output_path}")


def main():
    os.makedirs(ra.RESULTS_DIR, exist_ok=True)
    os.makedirs(ra.CHARTS_DIR, exist_ok=True)

    print("Regenerating analysis for the report...")
    ra.load_csv_into_sqlite(ra.CSV_PATH, ra.DB_PATH)
    queries = ra.parse_queries(ra.SQL_FILE)
    results = ra.run_queries_and_save(queries, ra.DB_PATH, ra.RESULTS_DIR)
    ra.make_charts(results, ra.CHARTS_DIR)

    print("\nBuilding Excel report...")
    build_excel_report(results, ra.CHARTS_DIR, OUTPUT_PATH)


if __name__ == "__main__":
    main()
