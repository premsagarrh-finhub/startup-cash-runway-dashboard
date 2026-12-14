# Power BI build guide

Builds the `.pbix` version of the Cash, Runway & Working Capital dashboard in about 90 minutes with Power BI Desktop (free, Windows).

## 1. Load (10 min)
1. **Transform data > Manage parameters > New parameter:** `DataFolder` (Text) = full path to this repo's `data\` folder, ending with `\`.
2. For each block in `power_query.m`, create **New Source > Blank query > Advanced editor**, paste it, and name the query as in its header.
3. **Close & Apply.** `fact_monthly` has a guard rail: the refresh stops if actual months differ between scenarios.

## 2. Model (10 min)

| From (many) | To (one) | Notes |
|---|---|---|
| `fact_monthly[date]` | `dim_date[date]` | |
| `fact_monthly[scenario]` | `dim_scenario[scenario]` | single-select slicer |
| `fact_cash_daily`, `fact_ar_open`, `fact_ap_open` | none | snapshot tables at 30 Nov 2026 (base case) |

- **Mark `dim_date` as the date table.**
- **Sort by column:** `month_label` by `date`, `scenario` by `sort_order`, `ageing_bucket` by `bucket_order`.
- Set the `dim_scenario[scenario]` slicer to **single select**, default **Base**.

## 3. Measures (5 min)
**DAX query view >** paste `measures.dax` **> Run > Update model with changes.** This adds 47 measures to `_Measures`.

### Reconciliation check
Run the `EVALUATE` at the bottom of `measures.dax`. Every figure must match before you build any visuals:

| Scenario | Cash Today | Runway (months) | Buffer breach | Cash Dec 2027 |
|---|---:|---:|---|---:|
| Base | £1,387,127 | 18.1 | none | £327,908 |
| Downside | £1,387,127 | 11.5 | Aug 2027 | (£210,970) |
| Upside | £1,387,127 | 36+ | none | £679,237 |

| Other checks (Base, Nov 2026) | Expected |
|---|---:|
| ARR Today | £2,508,527 |
| ARR Growth YoY | 129.9% |
| NRR 12M | 97.0% |
| Burn Multiple | 0.68x |
| Burn 3M Avg | £91,742 |
| DSO | 33 days |
| Open AR / AR Overdue 30+ | £261,852 / £33,832 |
| 13-week net cash flow | (£311,629) |
| Weekly Closing Cash, w/e 26 Feb 2027 | £1,075,498 (= Feb 2027 month-end) |

The web dashboard (`docs/index.html`) and the Python model show the same numbers.

## 4. Theme
**View > Themes > Browse for themes >** `theme.json`.

## 5. Pages (60 min)

**Page 1 · Cash & runway (CFO / board)**
- Cards: `Cash Today`, `Burn 3M Avg`, `Runway Label`, `Buffer Breach Date`, `Raise By Date`, `Cash Dec 2027`. Conditional background on runway: red < 12, amber < 18.
- Line chart: X `month_label` · Y `Closing Cash` · Legend `period_type`, with a constant line at 300,000 for the buffer. For all scenarios at once, add `scenario` as the legend and switch the slicer off for this visual.
- Column chart: `Underlying Burn` by month.
- Card (wide): `Runway Headline`.

**Page 2 · 13-week cash flow**
- Matrix: Rows `fact_cash_daily[line]` (grouped by `direction`) · Columns `week_ending` · Values `Cash Flow`, with row and column totals.
- Combo chart: X `week_ending` · columns `Weekly Closing Cash` · line `Min Cash Buffer`.
- Table: top 10 rows of `fact_cash_daily` by amount ascending: date, line, amount.

**Page 3 · Working capital**
- Cards: `Open AR`, `AR Overdue 30+`, `DSO`, `Deferred Revenue`, `Open AP`.
- Column chart: `Open AR` by `ageing_bucket`.
- Table: `customer`, `Open AR`, max `days_overdue`, `status`, filtered to `days_overdue > 0`, sorted by amount.
- Line chart: `Receivables`, `Payables`, `Deferred Revenue` by month.

**Page 4 · SaaS metrics (investors)**
- Cards: `ARR Today`, `ARR Growth YoY`, `NRR 12M`, `CAC Payback Months`, `Burn Multiple`, `Rule of 40`.
- Waterfall: MRR bridge from `New MRR`, `Expansion MRR`, `Contraction MRR` and `Churned MRR` over the last 12 months. Unpivot them in a small calculated table, or use four columns in a stacked bar.
- Line chart: `Logo Churn %` by month (actuals only).
- Line chart: `ARR` by month and scenario.

**Page 5 · Scenario levers (optional):** add What-if parameters (Modeling > New parameter) for hire delay, collections improvement and price change, and adjust `Closing Cash` with them. The web version's levers tab shows the logic and assumptions to copy.

## 6. Publish
Save as `powerbi/Startup_Cash_Runway.pbix`, screenshot each page into `images/powerbi_*.png`, and add both to the repo. Use **Publish to web** only with fictional data like this repo's, never with real company data.

## Design decisions to talk through in an interview
- **Actuals repeated in every scenario.** One slicer switches the whole story, and a Power Query guard rail proves the actuals are identical.
- **Underlying burn excludes R&D tax credits.** The lumpy credits would otherwise flatter the 3-month burn and runway.
- **Runway is forecast-based, not "cash ÷ last month's burn".** It uses each scenario's month-by-month plan, so planned hiring and seasonality count.
- **Raise-by date works back from the buffer,** not from zero cash. Investors and boards care about the date you can no longer negotiate from strength.
- **13 weeks tie to the monthly model.** Daily cash events are the single source for Dec to Feb, so week 13 closing equals the February month-end.
