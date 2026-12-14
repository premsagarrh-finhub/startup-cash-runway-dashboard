"""
Driver-based cash model for Routewise Ltd (fictional UK B2B SaaS start-up).

Builds, for three scenarios (Base, Downside, Upside), a monthly model from Jan 2025 to Dec 2027:
  SaaS engine   customers and MRR roll-forward (new, expansion, contraction, churn), ARR
  Billing       70% of MRR billed monthly, 30% billed annually in advance (deferred revenue)
  Collections   lagged collection profile on VAT-inclusive invoices, plus bad debt
  Costs         headcount plan by team, hosting and data costs, marketing, rent, software, fees
  Cash timing   net pay on the 25th, HMRC PAYE/NIC on the 22nd of the following month, pension,
                suppliers on ~30-day terms, rent quarterly in advance, VAT quarterly, R&D tax credits
  Funding       seed round March 2025; no new money in the forecast, so runway is visible
Actuals run to Nov 2026 (identical in every scenario); Dec 2026 to Dec 2027 is the forecast.

It also produces the base-case daily cash events for Dec 2026 to Feb 2027 (the 13-week cash flow),
the open AR and AP ledgers at 30 Nov 2026, and the monthly working-capital balances.

Run:  python scripts/cash_model.py        (writes data/*.csv and docs/data.json)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import os
import calendar
import random

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)
random.seed(11)

MONTHS = [(y, m) for y in (2025, 2026, 2027) for m in range(1, 13)]
LAST_ACTUAL = (2026, 11)
IDX_LAST = MONTHS.index(LAST_ACTUAL)            # 22 -> Nov 2026
VAT = 0.20
MIN_CASH = 300_000                              # board-agreed minimum cash buffer

def is_actual(i): return i <= IDX_LAST
def ym(i): return f"{MONTHS[i][0]}-{MONTHS[i][1]:02d}-01"

# ---------------------------------------------------------------- drivers
ACT_NEW = [5, 5, 6, 7, 7, 8, 8, 9, 9, 10, 10, 9,          # 2025
           9, 10, 11, 11, 12, 12, 13, 12, 13, 14, 15]     # Jan-Nov 2026
ACT_CHURN = [0.019, 0.017, 0.020, 0.018, 0.016, 0.019, 0.018, 0.017, 0.019, 0.018, 0.016, 0.017] + [0.015, 0.015, 0.016, 0.015, 0.016, 0.016, 0.018, 0.019, 0.020, 0.021, 0.022]

SCEN = {
    #            new customers Dec26..Dec27                      logo churn  ARPA (new)  marketing  conversion note
    "Base":     dict(new=[13, 15, 15, 16, 16, 17, 17, 18, 18, 19, 19, 20, 18], churn=0.019, arpa=930, mkt=48_000),
    "Downside": dict(new=[10, 10, 10, 11, 11, 11, 11, 12, 12, 12, 12, 12, 11], churn=0.028, arpa=880, mkt=48_000),
    "Upside":   dict(new=[15, 18, 19, 20, 21, 22, 23, 24, 25, 26, 26, 27, 24], churn=0.013, arpa=960, mkt=55_000),
}
EXPANSION, CONTRACTION = 0.019, 0.004
ANNUAL_SHARE = 0.30

# collection profile on invoices: share collected in month 0,1,2,3 after invoice; rest = bad debt
PROFILE_2025 = [0.45, 0.42, 0.10, 0.02]
PROFILE_NOW = [0.28, 0.42, 0.17, 0.09]         # deteriorated from Jul 2026: the collections problem

# headcount plan: (team, monthly gross salary, start month index)
TEAM_SALARY = {"Engineering": 6_400, "Product": 6_000, "Sales": 5_200, "Customer success": 3_800,
               "Marketing": 4_600, "G&A": 5_000, "Founders": 5_500}
START = {"Founders": 3, "Engineering": 5, "Sales": 1, "Customer success": 1, "G&A": 1}
HIRES_ACTUAL = [  # (month index, team)
    (3, "Engineering"), (3, "Sales"), (4, "Engineering"), (4, "Product"), (5, "Customer success"),
    (6, "Engineering"), (7, "Sales"), (8, "Marketing"), (9, "Engineering"), (10, "Customer success"),
    (13, "Sales"), (14, "Engineering"), (16, "G&A"), (17, "Engineering"), (19, "Customer success"), (21, "Sales"),
]
HIRES_PLAN = [  # 2027 scale-up plan ahead of Series A, same in every scenario (that is the risk the downside shows)
    (24, "Sales"), (24, "Engineering"), (25, "Sales"), (25, "Engineering"), (26, "Engineering"), (26, "Marketing"),
    (27, "Customer success"), (28, "Sales"), (29, "Product"), (30, "Engineering"),
]
EMPLOYER_ONCOST = 0.155     # employer NIC + pension
NET_PAY = 0.72              # employee take-home share of gross
HMRC_SHARE = 0.28 + 0.13    # employee tax/NIC + employer NIC, paid on the 22nd of the next month
PENSION_SHARE = 0.025 + 0.03 # employee + employer pension, paid next month


def headcount(i, plan=True):
    hc = {t: 0 for t in TEAM_SALARY}
    for t, n in START.items():
        hc[t] += n
    for (k, t) in HIRES_ACTUAL + (HIRES_PLAN if plan else []):
        if i >= k:
            hc[t] += 1
    return hc


def run(scenario: str, hire_delay=0):
    s = SCEN[scenario]
    rows = []
    customers, mrr = 38.0, 27_000.0
    cash = 520_000.0
    annual_book = {}            # month index -> annual MRR booked that month (for renewals)
    billings_hist = []          # VAT-inclusive invoices by month
    deferred = 60_000.0
    ar = 55_000.0
    ap = 0.0
    prev = dict(net_pay=0, hmrc=0, pension=0, suppliers=0)
    for i, (y, m) in enumerate(MONTHS):
        act = is_actual(i)
        f = i - (IDX_LAST + 1)  # forecast index
        new_c = ACT_NEW[i] if act else s["new"][min(f, len(s["new"]) - 1)]
        churn_rate = ACT_CHURN[i] if act else s["churn"]
        arpa_new = (780 if y == 2025 else 880) if act else s["arpa"]
        if act:
            new_c = new_c
        # --- MRR roll-forward
        open_c, open_mrr = customers, mrr
        churned_c = open_c * churn_rate
        new_mrr = new_c * arpa_new
        exp_mrr = open_mrr * EXPANSION
        con_mrr = open_mrr * CONTRACTION
        churn_mrr = open_mrr * churn_rate
        customers = open_c + new_c - churned_c
        mrr = open_mrr + new_mrr + exp_mrr - con_mrr - churn_mrr
        revenue = (open_mrr + mrr) / 2
        # --- billings
        annual_book[i] = new_mrr * ANNUAL_SHARE
        renew = annual_book.get(i - 12, 0) * (1 - churn_rate) ** 12 * 12
        annual_bill = annual_book[i] * 12 + renew
        monthly_bill = revenue * (1 - ANNUAL_SHARE)
        billings = (annual_bill + monthly_bill)
        billings_vat = billings * (1 + VAT)
        billings_hist.append(billings_vat)
        deferred += annual_bill - revenue * ANNUAL_SHARE
        deferred = max(deferred, 0)
        prof = PROFILE_2025 if (y, m) < (2026, 7) else PROFILE_NOW
        receipts = sum(billings_hist[i - k] * prof[k] for k in range(4) if i - k >= 0)
        bad_debt = billings_hist[i - 4] * (1 - sum(prof)) if i >= 4 else 0
        ar = ar + billings_vat - receipts - bad_debt
        # --- people
        delay_ok = (not act) and hire_delay
        hc = headcount(i if not delay_ok else i - hire_delay, plan=True)
        if delay_ok:  # delayed hires: actual hires still in place
            base_hc = headcount(IDX_LAST, plan=False)
            hc = {t: max(hc[t], base_hc[t]) for t in hc}
        gross = sum(hc[t] * TEAM_SALARY[t] for t in hc) * (1.03 if y >= 2026 else 1.0) * (1.04 if y >= 2027 else 1.0)
        commission = new_mrr * 1.0           # one month of new MRR as commission, paid with payroll
        people_cost = gross * (1 + EMPLOYER_ONCOST) + commission
        net_pay = (gross + commission) * NET_PAY
        hmrc = (gross + commission) * HMRC_SHARE
        pension = gross * PENSION_SHARE
        # --- non-people costs (P&L)
        hosting = revenue * 0.075 + 3_000
        data_apis = revenue * 0.035
        marketing = (18_000 if y == 2025 else 30_000) if act else s["mkt"]
        if y == 2025 and m < 4:
            marketing = 8_000
        software = 5_000 if y == 2025 else (7_500 if y == 2026 else 9_000)
        prof_fees = 4_000 + (15_000 if (y, m) in ((2025, 3), (2026, 4), (2027, 4)) else 0)
        rent_pl = 9_000
        insurance_pl = 750
        travel_other = 2_500 + sum(hc.values()) * 120
        non_people = hosting + data_apis + marketing + software + prof_fees + rent_pl + insurance_pl + travel_other
        cogs = hosting + data_apis + hc["Customer success"] * TEAM_SALARY["Customer success"] * (1 + EMPLOYER_ONCOST)
        ebitda = revenue - people_cost - non_people
        # --- cash payments
        suppliers_now = (marketing + prof_fees + travel_other) * 1.2   # paid next month incl. VAT
        cash_hosting = (hosting + data_apis) * 1.2                     # card, same month
        cash_software = software * 1.2
        cash_rent = 27_000 * 1.2 if m in (3, 6, 9, 12) else 0           # quarter days, in advance
        cash_insurance = 9_000 if m == 1 else 0
        pay_suppliers = prev["suppliers"]
        pay_hmrc = prev["hmrc"]
        pay_pension = prev["pension"]
        ap = ap + suppliers_now - pay_suppliers
        # --- VAT: quarters Mar/Jun/Sep/Dec, paid ~5 weeks after quarter end (Feb, May, Aug, Nov)
        vat_pay = 0.0
        if m in (2, 5, 8, 11):
            q = [i - 4, i - 3, i - 2] if i >= 4 else []
            out_vat = sum(bill_net[k] for k in q if k >= 0) * VAT if q else 0
            in_vat = sum(input_vat[k] for k in q if k >= 0) if q else 0
            vat_pay = max(out_vat - in_vat, 0)
        # --- tax credits and funding
        rd_credit = {(2025, 8): 95_000, (2026, 9): 160_000, (2027, 9): 190_000}.get((y, m), 0)
        if scenario == "Downside" and (y, m) == (2027, 9):
            rd_credit = 150_000
        funding = 3_000_000 - 70_000 if (y, m) == (2025, 3) else 0
        op_receipts = receipts
        op_payments = (net_pay + pay_hmrc + pay_pension + pay_suppliers + cash_hosting + cash_software
                       + cash_rent + cash_insurance + vat_pay)
        net_operating = op_receipts + rd_credit - op_payments
        cash = cash + net_operating + funding
        rows.append(dict(
            date=ym(i), scenario=scenario, is_actual=int(act),
            customers_open=open_c, new_customers=new_c, churned_customers=churned_c, customers_close=customers,
            mrr_open=open_mrr, new_mrr=new_mrr, expansion_mrr=exp_mrr, contraction_mrr=con_mrr, churned_mrr=churn_mrr,
            mrr_close=mrr, arr=mrr * 12, revenue=revenue, cogs=cogs, gross_margin=(revenue - cogs) / revenue,
            people_cost=people_cost, marketing=marketing, other_opex=non_people - marketing - hosting - data_apis,
            ebitda=ebitda, headcount=sum(hc.values()), sales_marketing_cost=marketing + hc["Sales"] * TEAM_SALARY["Sales"] * (1 + EMPLOYER_ONCOST) + hc["Marketing"] * TEAM_SALARY["Marketing"] * (1 + EMPLOYER_ONCOST) + commission,
            billings=billings, billings_incl_vat=billings_vat,
            cash_customer_receipts=receipts, cash_rd_tax_credit=rd_credit, cash_funding=funding,
            cash_net_pay=-net_pay, cash_hmrc=-pay_hmrc, cash_pension=-pay_pension, cash_suppliers=-pay_suppliers,
            cash_hosting_data=-cash_hosting, cash_software=-cash_software, cash_rent=-cash_rent,
            cash_insurance=-cash_insurance, cash_vat=-vat_pay,
            gross_burn=op_payments, net_burn=-(net_operating), closing_cash=cash,
            ar=ar, ap=ap, deferred_revenue=deferred, bad_debt=bad_debt,
        ))
        bill_net.append(billings)
        input_vat.append((hosting + data_apis + software + marketing + prof_fees + travel_other) * VAT + (27_000 * VAT if m in (3, 6, 9, 12) else 0))
        prev = dict(hmrc=hmrc, pension=pension, suppliers=suppliers_now)
    return rows


bill_net, input_vat = [], []
results = {}
for sc in SCEN:
    bill_net.clear(); input_vat.clear()
    results[sc] = run(sc)

# ---------------------------------------------------------------- derived metrics
def add_metrics(rows):
    for i, r in enumerate(rows):
        last3 = rows[max(0, i - 2): i + 1]
        r["underlying_burn"] = r["net_burn"] + r["cash_rd_tax_credit"]      # excludes lumpy R&D tax credits
        r["net_burn_3m_avg"] = sum(x["net_burn"] + x["cash_rd_tax_credit"] for x in last3) / len(last3)
        r["runway_months_trailing"] = r["closing_cash"] / r["net_burn_3m_avg"] if r["net_burn_3m_avg"] > 0 else 99
        # trailing-12-month metrics
        if i >= 12:
            r["arr_growth_yoy"] = r["arr"] / rows[i - 12]["arr"] - 1
            nrr = 1.0
            grr = 1.0
            for x in rows[i - 11: i + 1]:
                nrr *= 1 + (x["expansion_mrr"] - x["contraction_mrr"] - x["churned_mrr"]) / x["mrr_open"]
                grr *= 1 - (x["contraction_mrr"] + x["churned_mrr"]) / x["mrr_open"]
            r["nrr_12m"], r["grr_12m"] = nrr, grr
            rev12 = sum(x["revenue"] for x in rows[i - 11: i + 1])
            fcf12 = -sum(x["net_burn"] + x["cash_rd_tax_credit"] for x in rows[i - 11: i + 1])
            r["fcf_margin_12m"] = fcf12 / rev12
            r["rule_of_40"] = r["arr_growth_yoy"] + r["fcf_margin_12m"]
        if i >= 2:
            q = rows[i - 2: i + 1]
            new_arr = (r["arr"] - rows[i - 3]["arr"]) if i >= 3 else None
            burn = sum(x["net_burn"] + x["cash_rd_tax_credit"] for x in q)
            r["burn_multiple_q"] = burn / new_arr if new_arr and new_arr > 0 else None
            sm = sum(x["sales_marketing_cost"] for x in q)
            newc = sum(x["new_customers"] for x in q)
            r["cac"] = sm / newc if newc else None
            arpa = r["mrr_close"] / r["customers_close"]
            r["arpa"] = arpa
            r["cac_payback_months"] = r["cac"] / (arpa * r["gross_margin"]) if r["cac"] else None
            churn = r["churned_customers"] / r["customers_open"]
            r["logo_churn"] = churn
            r["ltv_cac"] = (arpa * r["gross_margin"] / churn) / r["cac"] if r["cac"] and churn else None
        r["dso"] = r["ar"] / sum(x["billings_incl_vat"] for x in rows[max(0, i - 2): i + 1]) * 91
        r["dpo"] = r["ap"] / max(1, sum(-x["cash_suppliers"] for x in rows[max(0, i - 2): i + 1])) * 91
    return rows

for sc in results:
    add_metrics(results[sc])


def zero_cash(rows):
    """First month the forecast closing cash goes below zero; beyond the horizon, extrapolate the Dec 2027 burn."""
    for r in rows[IDX_LAST + 1:]:
        if r["closing_cash"] < 0:
            return r["date"], None
    last = rows[-1]
    avg_burn = sum(r["net_burn"] + r["cash_rd_tax_credit"] for r in rows[-3:]) / 3   # underlying, last quarter
    if avg_burn <= 0:
        return None, None
    months_more = last["closing_cash"] / avg_burn
    y, m = 2027, 12 + math.ceil(months_more)
    y += (m - 1) // 12; m = (m - 1) % 12 + 1
    return f"{y}-{m:02d}-01", months_more


def first_below(rows, level):
    for r in rows[IDX_LAST + 1:]:
        if r["closing_cash"] < level:
            return r["date"]
    return None

summary = {}
for sc, rows in results.items():
    zc, _ = zero_cash(rows)
    nov = rows[IDX_LAST]
    if zc:
        zy, zm = int(zc[:4]), int(zc[5:7])
        runway = (zy - 2026) * 12 + (zm - 11) - 1
        # interpolate inside the month the cash goes negative
        prev_cash = None
        for k, r in enumerate(rows[IDX_LAST + 1:], start=IDX_LAST + 1):
            if r["date"] == zc:
                prev_cash = rows[k - 1]["closing_cash"]
                runway = (k - IDX_LAST - 1) + prev_cash / max(1, r["net_burn"])
                break
        else:
            _, more = zero_cash(rows)
            runway = (len(rows) - 1 - IDX_LAST) + (more or 0)
    else:
        runway = 99
    buf = first_below(rows, MIN_CASH)
    summary[sc] = dict(zero_cash_month=zc, runway_months=runway, buffer_breach_month=buf,
                       cash_dec_2027=rows[-1]["closing_cash"])

# ---------------------------------------------------------------- daily cash events, base case, Dec 2026 - Feb 2027
HOLIDAYS = {dt.date(2026, 12, 25), dt.date(2026, 12, 28), dt.date(2027, 1, 1)}

def bday(d):
    return d.weekday() < 5 and d not in HOLIDAYS

def prev_bday(d):
    while not bday(d):
        d -= dt.timedelta(days=1)
    return d

def next_bday(d):
    while not bday(d):
        d += dt.timedelta(days=1)
    return d

def week_ending(d):
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)

base = results["Base"]
events = []

def add(d, line, category, amount, counterparty=""):
    events.append(dict(date=d.isoformat(), week_ending=week_ending(d).isoformat(), line=line, category=category,
                       amount=round(amount, 2), counterparty=counterparty))

# --- open AR ledger at 30 Nov 2026 (ties to model AR), with expected payment dates
first = ["North", "Swift", "Metro", "Coastal", "Peak", "Harbour", "Vale", "Summit", "Bridge", "Lantern", "Orbit", "Granite",
         "Kestrel", "Meridian", "Thames", "Pennine", "Atlas", "Beacon", "Clyde", "Severn", "Fenland", "Highland", "Arrow", "Union"]
second = ["Couriers", "Logistics", "Freight", "Deliveries", "Haulage", "Express", "Distribution", "Transport", "Parcels", "Fleet"]
customers = sorted({f"{a} {b}" for a in first for b in second})
random.shuffle(customers)
customers = customers[:70]
target_ar = base[IDX_LAST]["ar"]
ar_rows = []
inv_no = 5000
profile = PROFILE_NOW
# remaining share of each of the last 4 months' invoices still open at 30 Nov
open_share = {0: 1 - profile[0], 1: 1 - profile[0] - profile[1], 2: 1 - sum(profile[:3]), 3: 1 - sum(profile)}
for back, share in open_share.items():
    k = IDX_LAST - back
    amount_open = base[k]["billings_incl_vat"] * share
    y, mth = MONTHS[k]
    n = max(4, int(26 - back * 5))
    weights = [random.paretovariate(1.6) for _ in range(n)]
    tot = sum(weights)
    for wgt in weights:
        inv_no += 1
        cust = random.choice(customers[:45] if back < 2 else customers[:12])
        idate = dt.date(y, mth, random.randint(1, 26))
        amt = amount_open * wgt / tot
        due = idate + dt.timedelta(days=30)
        ar_rows.append(dict(invoice_id=f"INV-{inv_no}", customer=cust, invoice_date=idate.isoformat(), due_date=due.isoformat(),
                            amount=round(amt, 2), billing=random.choice(["Monthly", "Monthly", "Monthly", "Annual"]), months_back=back))
scale = target_ar / sum(r["amount"] for r in ar_rows)
for r in ar_rows:
    r["amount"] = round(r["amount"] * scale, 2)
asof = dt.date(2026, 11, 30)
# expected payment month follows the collection profile; oldest invoices are doubtful
for r in ar_rows:
    due = dt.date.fromisoformat(r["due_date"])
    od = (asof - due).days
    r["days_overdue"] = max(0, od)
    r["ageing_bucket"] = "Current" if od <= 0 else ("1-30" if od <= 30 else ("31-60" if od <= 60 else ("61-90" if od <= 90 else "90+")))
    back = r.pop("months_back")
    if back == 3:
        r["status"] = "Doubtful - escalate"
        r["expected_payment_date"] = ""
    else:
        # share of what's still open that lands next month vs later
        p_next = profile[back + 1] / open_share[back]
        later = random.random() > p_next
        mth_off = 1 + (1 if later else 0)
        y, mth = 2026, 11 + mth_off
        y += (mth - 1) // 12; mth = (mth - 1) % 12 + 1
        d = next_bday(dt.date(y, mth, random.randint(2, 26)))
        r["expected_payment_date"] = d.isoformat()
        r["status"] = "Overdue - chase" if od > 30 else ("Overdue" if od > 0 else "Not yet due")
ar_rows.sort(key=lambda r: r["invoice_date"])

# receipts: open AR by expected date + new Dec/Jan/Feb invoices collected per profile
for r in ar_rows:
    if r["expected_payment_date"] and r["expected_payment_date"] < "2027-03-01":
        add(dt.date.fromisoformat(r["expected_payment_date"]), "Customer receipts", "Receipts", r["amount"], r["customer"])
for k_off, (y, mth) in enumerate([(2026, 12), (2027, 1), (2027, 2)]):
    k = IDX_LAST + 1 + k_off
    for lag in range(3 - k_off):
        amt = base[k]["billings_incl_vat"] * profile[lag]
        yy, mm = y, mth + lag
        yy += (mm - 1) // 12; mm = (mm - 1) % 12 + 1
        days = [dt.date(yy, mm, d) for d in range(1, 29) if bday(dt.date(yy, mm, d))]
        w = [1.6 if d.day >= 15 else 1.0 for d in days]
        for d, wt in zip(days, w):
            add(d, "Customer receipts", "Receipts", amt * wt / sum(w), "New invoices")

for k_off, (y, mth) in enumerate([(2026, 12), (2027, 1), (2027, 2)]):
    r = base[IDX_LAST + 1 + k_off]
    add(prev_bday(dt.date(y, mth, 25)), "Payroll (net pay)", "People", r["cash_net_pay"], "Employees")
    add(prev_bday(dt.date(y, mth, 22)), "HMRC PAYE & NIC", "People", r["cash_hmrc"], "HMRC")
    add(prev_bday(dt.date(y, mth, 19)), "Pension", "People", r["cash_pension"], "Pension provider")
    add(next_bday(dt.date(y, mth, 3)), "Hosting & data", "Suppliers", r["cash_hosting_data"], "Cloud & data providers")
    add(next_bday(dt.date(y, mth, 1)), "Software", "Suppliers", r["cash_software"], "SaaS tools")
    last_day = calendar.monthrange(y, mth)[1]
    fridays = [dt.date(y, mth, d) for d in range(1, last_day + 1) if dt.date(y, mth, d).weekday() == 4 and bday(dt.date(y, mth, d))]
    fridays = [f for f in fridays if f <= dt.date(2027, 2, 26)]
    for fdate in fridays:
        add(fdate, "Supplier payment run", "Suppliers", r["cash_suppliers"] / len(fridays), "AP run")
    if r["cash_rent"]:
        add(prev_bday(dt.date(y, mth, 25)) - dt.timedelta(days=1), "Rent (quarter in advance)", "Premises", r["cash_rent"], "Landlord")
    if r["cash_insurance"]:
        add(next_bday(dt.date(y, mth, 15)), "Insurance (annual)", "Other", r["cash_insurance"], "Insurer")
    if r["cash_vat"]:
        add(prev_bday(dt.date(y, mth, 7)), "VAT (quarter)", "Tax", r["cash_vat"], "HMRC VAT")

# make the three forecast months equal the sum of their daily events (single source of truth)
for k_off, (y, mth) in enumerate([(2026, 12), (2027, 1), (2027, 2)]):
    k = IDX_LAST + 1 + k_off
    tot = sum(e["amount"] for e in events if e["line"] == "Customer receipts" and e["date"].startswith(f"{y}-{mth:02d}"))
    base[k]["cash_customer_receipts"] = tot
# re-roll base cash after aligning receipts
def reroll(rows):
    cash = rows[0]["closing_cash"] - (rows[0]["cash_customer_receipts"] + rows[0]["cash_rd_tax_credit"] + rows[0]["cash_funding"]
                                      + sum(rows[0][c] for c in OUT_COLS))  # opening
    for r in rows:
        net_op = r["cash_customer_receipts"] + r["cash_rd_tax_credit"] + sum(r[c] for c in OUT_COLS)
        r["net_burn"] = -net_op
        r["gross_burn"] = -sum(r[c] for c in OUT_COLS)
        cash += net_op + r["cash_funding"]
        r["closing_cash"] = cash
OUT_COLS = ["cash_net_pay", "cash_hmrc", "cash_pension", "cash_suppliers", "cash_hosting_data", "cash_software",
            "cash_rent", "cash_insurance", "cash_vat"]
reroll(base)
add_metrics(base)
for sc, rows in results.items():
    zc, _ = zero_cash(rows)
    if zc:
        k = [r["date"] for r in rows].index(zc) if zc in [r["date"] for r in rows] else None
        if k is not None:
            runway = (k - IDX_LAST - 1) + rows[k - 1]["closing_cash"] / max(1, rows[k]["net_burn"])
        else:
            _, more = zero_cash(rows)
            runway = (len(rows) - 1 - IDX_LAST) + more
    else:
        runway = 99
    summary[sc] = dict(zero_cash_month=zc, runway_months=round(runway, 1), buffer_breach_month=first_below(rows, MIN_CASH),
                       cash_dec_2027=round(rows[-1]["closing_cash"]))

events.sort(key=lambda e: (e["date"], e["category"]))

# --- open AP at 30 Nov
ap_rows = []
sup_names = ["Cloudnine Hosting", "Mapline Data", "Brightside Media", "Clearcut Legal", "Kite Accountants", "Northpoint Recruitment",
             "Paperless Office", "Signal Ads", "Orbit Events", "Fieldwork Research", "Greenway Travel", "Halo Design"]
ap_total = base[IDX_LAST]["ap"]
w = [random.paretovariate(1.8) for _ in range(28)]
for j, wt in enumerate(w):
    bdate = dt.date(2026, 11, random.randint(1, 28))
    ap_rows.append(dict(bill_id=f"BILL-{8100 + j}", supplier=random.choice(sup_names), bill_date=bdate.isoformat(),
                        due_date=(bdate + dt.timedelta(days=30)).isoformat(), amount=round(ap_total * wt / sum(w), 2)))

# ---------------------------------------------------------------- write files
def wcsv(name, rows, cols=None):
    cols = cols or list(rows[0].keys())
    with open(os.path.join(DATA, name), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        wr.writeheader()
        for r in rows:
            wr.writerow({c: (round(v, 4) if isinstance(v, float) else ("" if v is None else v)) for c, v in r.items() if c in cols})

monthly = [r for sc in results for r in results[sc]]
metric_cols = list(results["Base"][-1].keys())
wcsv("fact_monthly.csv", monthly, metric_cols)
wcsv("fact_cash_daily.csv", events)
wcsv("fact_ar_open.csv", ar_rows)
wcsv("fact_ap_open.csv", ap_rows)
with open(os.path.join(DATA, "dim_date.csv"), "w", newline="") as f:
    wr = csv.writer(f, lineterminator="\n")
    wr.writerow(["date", "year", "month_no", "month", "quarter", "is_actual"])
    for i, (y, m) in enumerate(MONTHS):
        wr.writerow([ym(i), y, m, dt.date(y, m, 1).strftime("%b"), f"Q{(m - 1) // 3 + 1}", int(is_actual(i))])
with open(os.path.join(DATA, "dim_scenario.csv"), "w", newline="") as f:
    wr = csv.writer(f, lineterminator="\n")
    wr.writerow(["scenario", "description", "sort_order"])
    wr.writerow(["Base", "Board-approved plan: 13-20 new customers a month, logo churn 1.9%", 1])
    wr.writerow(["Downside", "Sales slow to 10-12 a month, logo churn rises to 2.8%", 2])
    wr.writerow(["Upside", "Sales reach 27 a month, logo churn improves to 1.3%", 3])

# cash tied up at 30 Nov 2026 because collections slowed from the 2025 profile to today's
_open = lambda p: sum(base[IDX_LAST - k]["billings_incl_vat"] * (1 - sum(p[:k + 1])) for k in range(3))
cash_release = _open(PROFILE_NOW) - _open(PROFILE_2025)

meta = dict(company="Routewise Ltd", cash_release_2025_collections=round(cash_release), as_of="2026-11-30", min_cash=MIN_CASH, summary=summary,
            hires_plan=[(ym(k), t, TEAM_SALARY[t]) for k, t in HIRES_PLAN], profile_now=PROFILE_NOW, profile_2025=PROFILE_2025,
            employer_oncost=EMPLOYER_ONCOST)
os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
with open(os.path.join(DATA, "model_summary.json"), "w") as f:
    json.dump(meta, f, indent=2)
print(json.dumps(summary, indent=2))
nov = results["Base"][IDX_LAST]
print({k: round(v, 3) if isinstance(v, float) else v for k, v in nov.items() if k in
       ("closing_cash", "net_burn", "net_burn_3m_avg", "runway_months_trailing", "arr", "customers_close", "arr_growth_yoy",
        "nrr_12m", "grr_12m", "burn_multiple_q", "cac", "cac_payback_months", "ltv_cac", "rule_of_40", "dso", "dpo", "ar",
        "deferred_revenue", "gross_margin", "headcount", "revenue", "ebitda", "logo_churn")})
