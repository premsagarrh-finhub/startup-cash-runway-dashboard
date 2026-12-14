# Startup Cash, Runway & Working Capital Dashboard

**The cash pack a start-up CFO takes to the board and to investors: how much cash we have, when it runs out under each scenario, when we must start raising, whether we can make payroll every week this quarter, where cash is stuck, and which levers buy the most runway.**

### ▶ [Open the live dashboard](https://premsagarrh-finhub.github.io/startup-cash-runway-dashboard/) · [📄 Investor one-pager (PDF)](https://premsagarrh-finhub.github.io/startup-cash-runway-dashboard/investor_onepager.pdf)

![Cash and runway](images/cash_runway.png)

> Routewise Ltd is a fictional UK B2B SaaS start-up (route-optimisation software for delivery fleets). All numbers come from the driver-based model in `scripts/cash_model.py`. No employer or client data is used.

---

## The decisions it supports

| Founder / CFO question | Where it's answered | Answer for Routewise (Nov 2026) |
|---|---|---|
| How long does our cash last? | **Cash & runway**, 3 scenarios | Base 18 months; Downside **11.5 months** |
| When do we hit the minimum cash buffer? | Buffer-breach date (£300k board limit) | Downside breaches in **Aug 2027** |
| When must the Series A start? | Raise-by date, working back 6 months from the breach | **Feb 2027** |
| Can we make payroll every week this quarter? | **13-week cash flow**, direct method | Yes; lowest week is £1.08m (26 Feb) |
| Where is cash stuck? | **Working capital**: ageing, collections list | **£106k** tied up by slower collections |
| Is growth efficient enough to raise on? | **SaaS metrics** vs Series A benchmarks | Burn multiple 0.68x, CAC payback 7 months, NRR 97% |
| What if we delay hires, cut marketing, raise prices? | **CFO levers**: runway recalculates live | Combined levers take the downside from 11.5 to 14 months |
| What do we tell investors? | **Investor summary**, prints to one page | [PDF](docs/investor_onepager.pdf) |

## What's inside

### 1. Cash & runway
Actuals for Jan 2025 to Nov 2026 plus a forecast to Dec 2027 under **Base, Downside and Upside**. Runway is calculated from each scenario's month-by-month plan, not as cash ÷ last month's burn. Underlying burn excludes lumpy R&D tax credits, so it isn't flattered.

### 2. 13-week cash flow (weekly)
![13-week cash flow](images/13_week_cash_flow.png)
A direct-method forecast built from **208 dated cash events** with real UK timing: net pay on the 25th (24 Dec over Christmas), HMRC PAYE/NIC on the 22nd, pension on the 19th, Friday supplier runs (none on bank holidays), VAT on 5 Feb, and rent on the December quarter day. Receipts come from the open AR ledger's expected payment dates plus new invoices. **Week 13 closes at exactly the February month-end cash**, so the weekly and monthly views reconcile.

### 3. Working capital
![Working capital](images/working_capital.png)
Receivables ageing, a collections action list by customer with an escalation rule, DSO and DPO, and deferred revenue from annual prepay. The key finding: only **70% of invoices are now collected within 60 days, against 87% in 2025**. Restoring that discipline releases **£106k**, about 1.2 months of burn.

### 4. SaaS metrics for investors
![SaaS metrics](images/saas_metrics.png)
ARR, the 12-month MRR bridge (new, expansion, contraction, churn), logo churn trend, NRR and GRR, CAC, CAC payback, LTV:CAC, burn multiple and Rule of 40, scored against Series A benchmarks. The watch-out: churn has crept from 1.5% to 2.2% a month since June.

### 5. CFO levers
![CFO levers](images/cfo_levers.png)
Six sliders: delay hires, cut marketing, restore collections, raise prices, move customers to annual prepay, and add venture debt. Runway, lowest cash, buffer breach and raise-by date recalculate instantly. Every lever states its assumption and trade-off, and second-order effects are modelled too: delaying sales hires and cutting marketing both cost future MRR.

### 6. Investor summary
A one-page update with KPIs, ARR growth, the runway chart, highlights, watch-outs and the funding plan, including an indicative raise with its burn assumption stated. **Print / save as PDF** produces the [one-pager](docs/investor_onepager.pdf).

## The model (`scripts/cash_model.py`)

A driver-based monthly model run once per scenario:

- **SaaS engine:** customers and MRR roll forward (new, expansion 1.9%, contraction 0.4%, churn by scenario) to give ARR.
- **Billing:** 70% of MRR is billed monthly and 30% billed annually in advance, with renewals after 12 months, which drives deferred revenue.
- **Collections:** a lagged collection profile on VAT-inclusive invoices, which deteriorated from July 2026, plus bad debt.
- **People:** a headcount plan by team, with employer on-costs, net pay, HMRC and pension each on their own payment date. A 10-hire 2027 scale-up plan applies in every scenario; that is the risk the downside exposes.
- **Other cash:** suppliers on 30-day terms, card-paid hosting and data, quarterly rent in advance, quarterly VAT returns, R&D tax credits and the seed round.

All outputs (monthly, daily, AR, AP) come from this one script, so every view reconciles.

## Power BI kit (`powerbi/`)

| File | What it is |
|---|---|
| `BUILD_GUIDE.md` | Step-by-step `.pbix` build: model, pages, and **reconciliation tables for every scenario** |
| `measures.dax` | 47 measures: runway, cash-out date, raise-by date, burn multiple, NRR/GRR (compounded), CAC payback, Rule of 40, DSO, weekly closing cash, board headline |
| `power_query.m` | Typed loads for 7 tables, with a guard rail that stops the refresh if actuals differ between scenarios |
| `theme.json` | Colour-blind-safe report theme |

```dax
Runway Months   = forecast-based: interpolate inside the month cash turns negative,
                  else extend at the last quarter's underlying burn
Raise By Date   = IF ( buffer breached, breach date - 6 months, cash-out date - 9 months )
Burn Multiple   = underlying burn (last quarter) / net new ARR (last quarter)
NRR 12M         = PRODUCTX over 12 months of ( 1 + (expansion - contraction - churn) / opening MRR )
```

## Data (`data/`)

| Table | Grain |
|---|---|
| `fact_monthly.csv` | month × scenario: 60 fields covering SaaS, P&L, cash lines, balances and metrics |
| `fact_cash_daily.csv` | dated cash events, Dec 2026 to Feb 2027 (base) |
| `fact_ar_open.csv` / `fact_ap_open.csv` | open invoices and bills at 30 Nov 2026 |
| `dim_date.csv`, `dim_scenario.csv` | dimensions |

## Skills demonstrated

`Cash flow forecasting` · `13-week cash flow` · `Runway & burn analysis` · `Scenario planning` · `Working capital (DSO, DPO, AR ageing)` · `SaaS metrics (ARR, NRR, CAC payback, burn multiple)` · `Fundraising readiness` · `Investor reporting` · `Board reporting` · `Driver-based modelling (Python)` · `Power BI · DAX · Power Query` · `Data visualisation`

---

*Author: Premsagar Heroor, FP&A & Financial Analyst (ACCA part-qualified, CA Finalist). Also see: [FP&A Performance Dashboard](https://github.com/premsagarrh-finhub/fpa-performance-dashboard) · [Month-End Close Toolkit](https://github.com/premsagarrh-finhub/month-end-close-toolkit) · [Cohort Unit Economics Model](https://github.com/premsagarrh-finhub/cohort-unit-economics-model) · [LinkedIn](https://www.linkedin.com/in/premsagarheroor)*
