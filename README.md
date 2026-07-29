# Rapido Driver Supply vs Rider Demand — Root Cause Analysis

A data analytics portfolio project built for a **Rapido Data Analytics
Internship** application. It simulates and diagnoses the "driver supply
falls short of rider demand" problem that any ride-hailing platform
(bike taxis, autos, cabs) faces during rush hours, bad weather, and
holidays — and packages the findings the way an ops team would actually
want to consume them: SQL analysis, charts, and a shareable Excel report.

---

## Business problem

Rapido runs three vehicle types — **bike, auto, cab** — across many
Indian cities. When ride requests (**demand**) outpace the drivers who
are actually online and available (**supply**), riders wait longer,
cancel more, and the platform loses trust and revenue. This project asks:

> **When and where does the supply gap get worst, and why?**
> Specifically: which city, which hour of day, which weather condition,
> and which vehicle type combine to create the biggest gaps — so ops can
> target driver incentives precisely instead of city-wide blanket bonuses.

---

## Dataset (synthetic — and why)

Rapido's real ride-level data is private, so this project generates a
**synthetic but realistic** dataset with `data_generator.py`: 5 Indian
cities × 90 days × 24 hours × 3 vehicle types = **32,400 rows**.

Using synthetic data here is a deliberate choice, not a workaround —
it lets the patterns be **known and explainable** (I built them in on
purpose), so the SQL/analysis can be checked against ground truth rather
than just "trust the output." The patterns baked in:

- **Weekday rush-hour double-peak**: demand spikes 8–10am and 6–9pm on
  weekdays; weekends have a flatter, later, single midday/evening curve
  instead (people don't commute on Saturdays).
- **Weather hits bike supply hardest**: rain and extreme heat push bike
  drivers off the road (safety/comfort) far more than autos (partially
  covered) or cabs (fully enclosed) — while rain also *increases* rider
  demand for covered transport. That's the core supply-gap story this
  analysis surfaces.
- **Random holiday spikes**: 4 randomly chosen dates get a demand surge
  (festival/long-weekend travel), independent of the weekday pattern.
- **Realistic noise**: every number is drawn from a Poisson distribution
  around the "true" pattern-driven value, not a smooth deterministic
  curve — so the analysis has to actually separate signal from noise,
  the way it would with real data.

Re-running `python data_generator.py` regenerates the same dataset every
time (fixed random seed), so results are reproducible.

---

## Methodology

1. **`data_generator.py`** — builds the synthetic dataset described above,
   writes `data/rapido_synthetic_data.csv`.
2. **`run_analysis.py`** — loads the CSV into a local SQLite database
   (`data/rapido.db`, table `rides`), runs every query in `analysis.sql`,
   saves each result to `results/*.csv`, and builds 3 charts in
   `results/charts/`.
3. **`analysis.sql`** — the actual root-cause SQL, with every query
   commented with the business question it answers: weekly trend,
   city×hour breakdown, vehicle×weather breakdown, week-over-week %
   change (via `LAG()`), and the single worst recurring combination.
4. **`automated_report.py`** — re-runs the whole analysis and packages it
   into one formatted Excel workbook (`results/rapido_supply_demand_report.xlsx`)
   with a Summary tab, a city×hour pivot table, and embedded charts —
   simulating a recurring report an ops team could receive automatically.

---

## Key findings

*(These are the actual numbers produced by the current dataset — verified
by running every script end-to-end, not estimated.)*

**1. Overall gap: 225,065 unmet ride-requests over 90 days — 14.5% of all demand.**
Total demand across the 90-day window was 1,552,279 requests against
1,327,214 available driver-hours.

**2. The single worst recurring pattern: Mumbai, 9pm, rain, bike.**
Averaged across 17 separate rainy 9pm hours in the dataset, Mumbai saw
153.8 bike-ride requests against only 68.1 available bike drivers — an
average gap of **85.7 rides short**, with average wait times climbing to
**12.6 minutes** (vs ~5 minutes in clear weather). The next-worst
combinations follow the identical pattern: Delhi 8pm rain-bike (84.6),
Hyderabad 9pm rain-bike (84.5) — **rain + bike + evening rush is the
dominant failure mode**, not a one-off.

**3. Weather hits bike supply far harder than demand, proportionally.**
Looking at gap as a % of demand (the fairer comparison, since clear days
vastly outnumber rain/heat days in raw hour-count):
| Vehicle | Weather | Gap % of demand | Avg wait |
|---|---|---|---|
| bike | rain | **55.8%** | 12.7 min |
| bike | extreme_heat | 32.7% | 8.8 min |
| auto | rain | 32.4% | 8.6 min |
| cab | rain | 23.7% | 7.3 min |
| bike | clear | 7.3% | 5.1 min |

More than half of all bike-ride demand goes unmet during rain. Autos and
cabs are affected too, but nowhere near as severely.

**4. City×hour: the evening commute (6–9pm) is worse than the morning one.**
The heatmap below shows both rush-hour bands clearly, but the evening
band is consistently darker (bigger gap) than the morning band across
every city — Mumbai and Delhi 9pm are the two single worst hour slots
citywide (~4,200–4,300 total unmet requests over the 90 days).

**5. Week-over-week is volatile, not a clean trend.**
The worst single week was **2025-W10** (gap of 29,355, 22.6% of demand);
the WoW swings are large (+201% in week 1, -55% in week 11) — there's no
steady worsening/improving trend, it's driven by which weeks happened to
have more rainy days. *(Note: the first (W00) and last (W13) week
buckets in the trend chart are partial calendar weeks, since the 90-day
window doesn't align exactly to week boundaries — their lower totals are
a data-boundary artifact, not real improvement, and should be excluded
when eyeballing the trend.)*

### Sample chart: supply gap by city and hour

![Supply gap heatmap by city and hour](results/charts/gap_heatmap_city_hour.png)

### Sample chart: supply gap by vehicle type and weather

![Supply gap by vehicle type and weather](results/charts/gap_by_vehicle_weather.png)

---

## Recommendations (framed for Rapido's ops team)

1. **Launch a rain-specific bike-driver incentive**, not a blanket
   weather bonus. The data shows rain uniquely devastates *bike* supply
   (55.8% of demand unmet) while barely denting cabs (23.7%) — a bonus
   sized for bikes specifically, triggered automatically when rain is
   forecast, would target the actual failure mode instead of overpaying
   auto/cab drivers who weren't the problem.
2. **Prioritize the evening commute (6–9pm) over the morning one** for
   any city-wide driver positioning campaign — it's consistently the
   larger gap across every city in the dataset, not just an assumption.
3. **Pilot the fix in Mumbai and Delhi first.** They contain the
   single worst hour-slots citywide; a rain+evening+bike incentive
   pilot there would address the highest-impact segment before a
   broader rollout.
4. **Track gap % of demand, not just raw gap counts**, in recurring
   reporting — raw totals are skewed by how many hours of each weather
   condition occurred, and can make "clear weather" look like a bigger
   problem than it is purely because clear days are so much more common.

---

## Project structure

```
rapido-supply-demand-rca/
├── data_generator.py          # generates the synthetic dataset
├── analysis.sql                # all RCA queries, one per business question
├── run_analysis.py             # loads DB, runs queries, builds charts
├── automated_report.py         # builds the formatted Excel report
├── requirements.txt
├── data/
│   ├── rapido_synthetic_data.csv
│   └── rapido.db               # SQLite database (table: rides)
└── results/
    ├── *.csv                   # one CSV per SQL query
    ├── rapido_supply_demand_report.xlsx
    └── charts/
        ├── gap_heatmap_city_hour.png
        ├── weekly_gap_trend.png
        └── gap_by_vehicle_weather.png
```

---

## How to run it

```bash
pip install -r requirements.txt

python data_generator.py     # step 1: generate data/rapido_synthetic_data.csv
python run_analysis.py       # step 2: SQLite + SQL analysis + charts
python automated_report.py   # step 3: formatted Excel report
```

Each script prints a summary of what it did; `run_analysis.py` also
prints the single worst supply-gap combination straight to the console
as its final output.

**Note on Python version:** `pandas`/`numpy` here were installed and
tested against **Python 3.11** — a virtual environment pinned to 3.11 is
recommended if your system's default Python is newer (some scientific
packages don't yet ship prebuilt wheels for the very latest Python
releases).
