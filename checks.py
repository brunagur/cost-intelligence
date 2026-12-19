"""The five checks of Cost Intelligence. Plain arithmetic on the factory's own tables; no AI here.

Each check returns findings with the same columns, so they can be ranked together:

    check       which of the five checks found it
    kind        the type of problem, in a few words
    item        the product, material, machine group or line
    detail      a supplier, a cause, a period
    amount_usd  money per year: what the problem costs, or what fixing it would save
    confidence  High / Medium / Low: how sure the arithmetic is that the money is real
    owner       who can act on it
    action      the first thing to do
    since       the first month the problem shows, when it has a start
    note        one sentence a manager can read

ranking.py decides which amounts add up (money is never counted twice) and orders them.
"""
import numpy as np
import pandas as pd

import notes

CHECKS = ["Cost vs standard", "Purchases vs market", "Energy by hour", "Hidden-loss products", "Downtime and scrap"]
MIN_AMOUNT = 5_000           # below this a finding is noise for a plant of this size
MIN_SHARE = 0.03             # a variance under 3% of the standard cost of that element is normal wobble
PEAK_TARGET = {"Peak": 0.08, "Shoulder": 0.22}   # what a flexible load can keep in the dear hours when scheduled
IDLE_RATIO = 0.20            # idle draw above 20% of the running draw means equipment left on
PASS_THROUGH_GAP = 0.05      # paying 5% more per index point than in Q1 is a price that did not follow the market
SUPPLIER_GAP = 0.04          # a supplier 4% above the best price of the same month and material
DOMINANT_CAUSE = 0.45        # one cause with 40% of a line's downtime deserves a project of its own
SCRAP_SPIKE = 2.0            # a month with twice the usual scrap

FIND_COLUMNS = ["check", "kind", "item", "detail", "amount_usd", "confidence", "owner", "action", "since", "note"]
SEASON_OF = {1: "Winter (Dec-Feb)", 2: "Winter (Dec-Feb)", 12: "Winter (Dec-Feb)", 6: "Summer (Jun-Sep)",
             7: "Summer (Jun-Sep)", 8: "Summer (Jun-Sep)", 9: "Summer (Jun-Sep)"}


def _f(check, kind, item, detail, amount, confidence, owner, action, note, since=""):
    return dict(check=check, kind=kind, item=item, detail=detail, amount_usd=float(round(amount)), confidence=confidence,
                owner=owner, action=action, since=since, note=note)


def month_name(month):
    return pd.Timestamp(month + "-01").strftime("%b")


def _since(flags):
    """The first month of the first run of three flagged months in a row ('' when there is none)."""
    months = list(flags.index)
    values = list(flags.values)
    for i in range(len(values) - 2):
        if values[i] and values[i + 1] and values[i + 2]:
            return month_name(months[i])
    return ""


# ---------- 1. cost vs standard ----------

def cost_vs_standard(production, standards):
    """Actual cost against the standard at the real volume, split into the reasons that moved it."""
    m = production.merge(standards, on="product", suffixes=("", "_std"))
    m["std_kg"] = m.units_good / m.std_yield * m.material_kg_per_unit
    m["material_price"] = (m.material_price_paid_usd_kg - m.std_material_price_usd_kg) * m.material_kg_used
    m["yield"] = (m.units_started - m.units_good / m.std_yield) * m.material_kg_per_unit * m.std_material_price_usd_kg
    m["material_usage"] = (m.material_kg_used - m.std_kg) * m.std_material_price_usd_kg - m["yield"]
    m["energy_price"] = (m.energy_price_usd_kwh - m.std_energy_price_usd_kwh) * m.energy_kwh
    m["energy_use"] = (m.energy_kwh - m.units_good * m.energy_kwh_per_unit) * m.std_energy_price_usd_kwh
    m["labour_rate"] = (m.labour_rate_usd - m.std_labour_rate_usd) * m.labour_hours
    m["labour_hours_var"] = (m.labour_hours - m.units_good * m.labour_hours_per_unit) * m.std_labour_rate_usd
    m["std_material_cost"] = m.std_kg * m.std_material_price_usd_kg
    m["std_energy_cost"] = m.units_good * m.energy_kwh_per_unit * m.std_energy_price_usd_kwh
    m["std_labour_cost"] = m.units_good * m.labour_hours_per_unit * m.std_labour_rate_usd
    m["std_cost"] = m.std_material_cost + m.std_energy_cost + m.std_labour_cost + m.packaging_and_other_usd
    m["actual_cost"] = (m.material_kg_used * m.material_price_paid_usd_kg + m.packaging_and_other_usd
                        + m.energy_kwh * m.energy_price_usd_kwh + m.labour_hours * m.labour_rate_usd)

    parts = {
        "material_price": ("Material price above standard", "std_material_cost", "Purchasing", "Medium",
                           "Compare with the market in check 2 before renegotiating"),
        "yield": ("Yield below standard", "std_material_cost", "Production", "High",
                  "Find the step where units are lost; every point of yield is material paid for and thrown away"),
        "material_usage": ("Material used above the recipe", "std_material_cost", "Production", "High",
                           "Check dosing, overfill and the recipe itself"),
        "energy_use": ("Energy per unit above standard", "std_energy_cost", "Plant engineering", "High",
                       "Check set points, idle running and the condition of the equipment"),
        "energy_price": ("Energy price above standard", "std_energy_cost", "Finance", "Low",
                         "A tariff or market change: review the contract, see check 3 for the hours"),
        "labour_hours_var": ("Labour hours per unit above standard", "Production", "Production", "High",
                             "Look at crewing, changeovers and the speed the line really runs at"),
        "labour_rate": ("Labour rate above standard", "std_labour_cost", "Finance", "Low",
                        "Overtime or wage changes: compare with the agreement"),
    }
    parts["labour_hours_var"] = ("Labour hours per unit above standard", "std_labour_cost", "Production", "High",
                                 "Look at crewing, changeovers and the speed the line really runs at")
    findings = []
    by_product = m.groupby("product")
    for product, g in by_product:
        g = g.set_index("month")
        for col, (kind, base, owner, confidence, action) in parts.items():
            amount = g[col].sum()
            base_cost = g[base].sum()
            if amount < MIN_AMOUNT or base_cost <= 0 or amount / base_cost < MIN_SHARE:
                continue
            share = amount / base_cost
            since = _since(g[col] / g[base] > MIN_SHARE)
            when = f" since {since}" if since else " all year"
            extra = ""
            if col == "yield":
                actual_yield = g.units_good.sum() / g.units_started.sum()
                extra = f" Yield {actual_yield:.1%} against a standard of {g.std_yield.iloc[0]:.1%}."
            findings.append(_f(CHECKS[0], kind, product, "", amount, confidence, owner, action,
                               f"{share:.0%} above the standard{when}, ${amount:,.0f} in the year.{extra}", since))
    table = m[["month", "product", "actual_cost", "std_cost", "material_price", "yield", "material_usage",
               "energy_price", "energy_use", "labour_rate", "labour_hours_var", "units_good"]].copy()
    return pd.DataFrame(findings, columns=FIND_COLUMNS), table


# ---------- 2. purchases vs market ----------

def purchases_vs_market(purchases, market):
    """Two questions per material: does one supplier charge more than the others, and did the price
    follow the public index down the way it followed it up."""
    findings = []
    p_all = purchases.assign(spend=purchases.quantity_kg * purchases.unit_price_usd)
    p = p_all[p_all.month >= p_all.month.max()[:4]].copy()      # the supplier comparison looks at the current year only
    best = p.groupby(["material", "month"])["unit_price_usd"].min().rename("best_price")
    p = p.join(best, on=["material", "month"])
    p["premium"] = (p.unit_price_usd - p.best_price) * p.quantity_kg
    suppliers = p.groupby(["material", "supplier"]).agg(spend=("spend", "sum"), premium=("premium", "sum"),
                                                        kg=("quantity_kg", "sum")).reset_index()
    counts = p.groupby("material")["supplier"].nunique()
    for r in suppliers.itertuples():
        if counts[r.material] < 2 or r.premium < MIN_AMOUNT or r.premium / r.spend < SUPPLIER_GAP:
            continue
        findings.append(_f(CHECKS[1], "Supplier above the others", r.material, r.supplier, r.premium, "Medium", "Purchasing",
                           "Ask for the best price of the month or move volume; check quality and terms first",
                           f"{r.supplier} charged {r.premium / r.spend:.0%} more than the best price paid for "
                           f"{r.material} in the same months: ${r.premium:,.0f} over the year."))

    paid = p_all.groupby(["material", "month"]).agg(spend=("spend", "sum"), kg=("quantity_kg", "sum")).reset_index()
    paid["paid_price"] = paid.spend / paid.kg
    year = paid.month.max()[:4]
    series = []
    for material, idx in purchases.attrs.get("index_of", {}).items():
        mk = market[market["index"] == idx].set_index("month")["value"]
        g = paid[paid.material == material].set_index("month").join(mk.rename("index_value")).dropna()
        before, this_year = g[g.index < year], g[g.index >= year]
        if len(before) < 6 or len(this_year) < 6:
            continue
        # last year's relation: price = a + b * index (ordinary least squares on last year's months)
        b, a = np.polyfit(before.index_value, before.paid_price, 1)
        g = this_year.copy()
        g["fair_price"] = a + b * g.index_value
        g["gap"] = g.paid_price / g.fair_price - 1
        g["excess"] = ((g.paid_price - g.fair_price) * g.kg).clip(lower=0)
        g["material"] = material
        g["index_name"] = idx
        series.append(g.reset_index())
        late_gap = g.gap.iloc[-3:].mean()
        if late_gap < PASS_THROUGH_GAP:
            continue
        flagged = g.gap > 0.03
        amount = g.loc[flagged, "excess"].sum()
        if amount < MIN_AMOUNT:
            continue
        peak_month = g.index_value.idxmax()
        index_move = g.index_value.iloc[-1] / g.index_value.max() - 1
        price_move = g.paid_price.iloc[-1] / g.paid_price.loc[peak_month] - 1
        pass_through = b * before.index_value.mean() / before.paid_price.mean()
        findings.append(_f(CHECKS[1], "Price did not follow the index down", material, idx, amount, "Medium", "Purchasing",
                           "Show the supplier the index and ask for last year's relation back",
                           f"Last year the price followed {pass_through:.0%} of the moves of the {idx} index. Since the index "
                           f"peaked in {month_name(peak_month)} it moved {index_move:+.0%}; your price moved {price_move:+.0%}. "
                           f"In the last quarter you pay {late_gap:.0%} above last year's relation: ${amount:,.0f} in the year.",
                           _since(flagged)))
    series = pd.concat(series) if series else pd.DataFrame()
    return pd.DataFrame(findings, columns=FIND_COLUMNS), suppliers, series


# ---------- 3. energy by hour ----------

def energy_by_hour(energy, machines, tariff):
    """Flexible loads running in dear hours, and equipment that keeps drawing power with no production."""
    findings = []
    rate = {(r.season, r.period): r.usd_per_kwh for r in tariff.itertuples()}
    e = energy.copy()
    e["season"] = e.month.str[5:].astype(int).map(lambda m: SEASON_OF.get(m, "Transition (Mar-May, Oct-Nov)"))
    e["rate"] = [rate.get((s, p if p != "No production" else "Off-peak"), np.nan) for s, p in zip(e.season, e.period)]
    e["cost"] = e.kwh * e.rate
    flexible = set(machines.loc[machines.can_shift_hours.str.lower() == "yes", "machine_group"])
    running = e[e.period != "No production"]
    split = running.pivot_table(index=["machine_group", "month", "season"], columns="period", values="kwh",
                                aggfunc="sum").fillna(0).reset_index()
    split["total"] = split[["Peak", "Shoulder", "Off-peak"]].sum(axis=1)
    rows = []
    for group in flexible:
        g = split[split.machine_group == group]
        saving = 0
        for r in g.itertuples():
            off = rate[(r.season, "Off-peak")]
            saving += max(0, r.Peak - PEAK_TARGET["Peak"] * r.total) * (rate[(r.season, "Peak")] - off)
            saving += max(0, r.Shoulder - PEAK_TARGET["Shoulder"] * r.total) * (rate[(r.season, "Shoulder")] - off)
        peak_share = g.Peak.sum() / g.total.sum()
        rows.append((group, peak_share, saving))
        if saving < MIN_AMOUNT:
            continue
        findings.append(_f(CHECKS[2], "Flexible load running in peak hours", group, "", saving, "Medium", "Plant engineering",
                           "Schedule it for the cheap hours (timers, buffers, tanks); confirm the line is not affected",
                           f"{peak_share:.0%} of its energy is used in peak hours; a flexible load can keep that near "
                           f"{PEAK_TARGET['Peak']:.0%}. Moving it to off-peak at the tariff saves ${saving:,.0f} a year."))
    idle = e[e.period == "No production"].groupby("machine_group").agg(idle_kwh=("kwh", "sum"), idle_hours=("hours", "sum"),
                                                                       idle_cost=("cost", "sum"))
    run = running.groupby("machine_group").agg(run_kwh=("kwh", "sum"), run_hours=("hours", "sum"))
    idle = idle.join(run)
    idle["idle_kw"] = idle.idle_kwh / idle.idle_hours
    idle["run_kw"] = idle.run_kwh / idle.run_hours
    idle["ratio"] = idle.idle_kw / idle.run_kw
    for group, r in idle.iterrows():
        if r.ratio < IDLE_RATIO:
            continue
        waste_kwh = (r.idle_kw - 0.08 * r.run_kw) * r.idle_hours
        amount = waste_kwh / r.idle_kwh * r.idle_cost
        if amount < MIN_AMOUNT:
            continue
        findings.append(_f(CHECKS[2], "Equipment drawing power with no production", group, "", amount, "High",
                           "Plant engineering", "Switch-off routine at the end of the shift; interlock or timer",
                           f"With no production it still draws {r.ratio:.0%} of its running power (others: under 10%). "
                           f"That is ${amount:,.0f} a year at the off-peak rate."))
    by_period = running.groupby(["machine_group", "period"]).kwh.sum().unstack().fillna(0)
    return (pd.DataFrame(findings, columns=FIND_COLUMNS), by_period, idle.reset_index(),
            pd.DataFrame(rows, columns=["machine_group", "peak_share", "saving"]))


# ---------- 4. hidden-loss products ----------

def hidden_loss_products(production, activity, overhead):
    """Margin per product when overhead follows the work each product causes, not its volume."""
    cost = production.assign(direct=production.material_kg_used * production.material_price_paid_usd_kg
                             + production.packaging_and_other_usd + production.energy_kwh * production.energy_price_usd_kwh
                             + production.labour_hours * production.labour_rate_usd).groupby("product")["direct"].sum()
    a = activity.set_index("product").join(cost)
    a["revenue"] = a.units_sold * a.unit_price_usd
    a["overhead_by_volume"] = overhead.annual_cost_usd.sum() * a.direct / a.direct.sum()
    a["overhead_by_activity"] = 0.0
    for pool in overhead.itertuples():
        a["overhead_by_activity"] += pool.annual_cost_usd * a[pool.driver] / a[pool.driver].sum()
    a["margin_by_volume"] = a.revenue - a.direct - a.overhead_by_volume
    a["margin_by_activity"] = a.revenue - a.direct - a.overhead_by_activity
    a["margin_by_volume_pct"] = a.margin_by_volume / a.revenue
    a["margin_by_activity_pct"] = a.margin_by_activity / a.revenue
    findings = []
    for product, r in a.iterrows():
        if r.margin_by_activity_pct < -0.02 and r.margin_by_volume >= 0:
            amount = -r.margin_by_activity
            if amount < MIN_AMOUNT:
                continue
            findings.append(_f(CHECKS[3], "Loses money once overhead follows activity", product, "", amount, "Medium",
                               "Sales and pricing", "Reprice, run it in larger batches, or review whether to keep it",
                               f"Shows {r.margin_by_volume_pct:+.0%} margin when overhead is spread by volume, "
                               f"{r.margin_by_activity_pct:+.0%} when setups, tests and batches are charged to the products "
                               f"that cause them: ${amount:,.0f} a year."))
    return pd.DataFrame(findings, columns=FIND_COLUMNS), a.reset_index()


# ---------- 5. downtime and scrap ----------

def downtime_and_scrap(log, lines, standards):
    """Where the lines stop and why, and the months when scrap jumps."""
    findings = []
    down = log[log.event.str.lower() == "downtime"].copy()
    reasons, words = notes.classify_all(down.note)
    down["reason"] = reasons
    down["keyword"] = words
    hourly = lines.set_index("line")["fixed_cost_per_hour_usd"]
    pareto = down.groupby(["line", "reason"]).minutes.sum().reset_index()
    for line, g in pareto.groupby("line"):
        g = g[g.reason != "Planned maintenance"]             # planned stops are not a problem to chase
        total = g.minutes.sum()
        top = g.sort_values("minutes", ascending=False).iloc[0]
        share = top.minutes / total
        if share < DOMINANT_CAUSE or top.reason == "Unclassified":
            continue
        amount = top.minutes / 60 * hourly.get(line, 0)
        if amount < MIN_AMOUNT:
            continue
        findings.append(_f(CHECKS[4], "One cause dominates the downtime", line, top.reason, amount, "Medium", "Production",
                           f"A short project on '{top.reason.lower()}' for this line; the other causes are spread thin",
                           f"'{top.reason}' is {share:.0%} of the {total / 60:,.0f} hours this line stopped: "
                           f"{top.minutes / 60:,.0f} hours, ${amount:,.0f} of line cost."))
    scrap = log[log.event.str.lower() == "scrap"].copy()
    scrap["month"] = scrap.date.str[:7]
    st = standards.set_index("product")
    price = ((st.material_kg_per_unit * st.std_material_price_usd_kg / st.std_yield
              + st.energy_kwh_per_unit * st.std_energy_price_usd_kwh + st.labour_hours_per_unit * st.std_labour_rate_usd)
             / st.material_kg_per_unit)          # standard cost of one kg of product
    monthly = scrap.groupby(["product", "month"]).scrap_kg.sum().reset_index()
    for product, g in monthly.groupby("product"):
        usual = g.scrap_kg.median()
        spikes = g[g.scrap_kg > SCRAP_SPIKE * usual]
        if spikes.empty:
            continue
        amount = (spikes.scrap_kg - usual).sum() * price.get(product, 0)
        if amount < MIN_AMOUNT:
            continue
        months = ", ".join(month_name(m) for m in spikes.month)
        findings.append(_f(CHECKS[4], "Scrap far above the usual months", product, months, amount, "High", "Production",
                           "Look at what changed in those months: material lot, crew, settings",
                           f"Scrap of {spikes.scrap_kg.sum():,.0f} kg in {months} against a usual {usual:,.0f} kg a month: "
                           f"${amount:,.0f} at standard cost.", month_name(spikes.month.iloc[0])))
    return pd.DataFrame(findings, columns=FIND_COLUMNS), pareto, monthly, down


# ---------- all together ----------

def index_change(market, name, year):
    """How much a public index moved: the average of `year` against the average of the year before (or, with one
    year only, the last three months against the first three). None when the index is unknown."""
    g = market[market["index"] == name].sort_values("month")
    if g.empty:
        return None
    this = g[g.month.str[:4] == str(year)]
    last = g[g.month.str[:4] == str(int(year) - 1)]
    if len(this) >= 6 and len(last) >= 6:
        return this.value.mean() / last.value.mean() - 1
    if len(this) >= 6:
        return this.value.tail(3).mean() / this.value.head(3).mean() - 1
    return None


def _stale_standards(findings, case, flagged_materials=()):
    """A material price above standard is not a purchasing problem when the public index of that material rose as
    much: the standard is stale. Such findings are re-labelled so the ranking shows them without counting them.
    A material check 2 already flagged (supplier premium, index not followed) keeps its label: that one is real."""
    if findings.empty or not case.get("index_of") or "market" not in case:
        return findings
    material_of = case["standards"].set_index("product")["material"].to_dict()
    year = case["production"].month.max()[:4]
    f = findings.copy()
    for i, r in f[f.kind == "Material price above standard"].iterrows():
        material = material_of.get(r["item"])
        if material in flagged_materials:
            continue
        name = case["index_of"].get(material)
        change = index_change(case["market"], name, year) if name else None
        if change is None:
            continue
        share = float(r["note"].split("%")[0]) / 100 if r["note"][:3].strip("% ").isdigit() else None
        if share is not None and change >= 0.6 * share:
            f.loc[i, "kind"] = "Material price above a stale standard"
            f.loc[i, "owner"] = "Finance"
            f.loc[i, "confidence"] = "High"
            label = material if name == material else f"{material} ({name})"
            f.loc[i, "action"] = f"Update the standard: the public index of {label} averaged {change:.0%} above last year"
            f.loc[i, "note"] = r["note"] + f" The {name} index averaged {change:.0%} above last year: the market moved, not the supplier."
    return f


def run_all(case):
    """Runs the five checks on a case (the dict of tables from make_data or reader) and returns everything the
    screens need. A check whose tables are missing is skipped and leaves empty tables behind."""
    empty = pd.DataFrame()
    out = dict(variances=empty, suppliers=empty, index_series=empty, energy_split=empty, idle=empty, flexible=empty,
               margins=empty, pareto=empty, scrap=empty, downtime=empty)
    parts = []
    has = lambda *names: all(name in case for name in names)
    flagged_materials = set()
    if has("purchases"):
        purchases = case["purchases"].copy()
        purchases.attrs["index_of"] = case.get("index_of") or {}
        f2, out["suppliers"], out["index_series"] = purchases_vs_market(purchases, case.get("market", empty))
        flagged_materials = set(f2["item"])
    if has("production", "standards"):
        f1, out["variances"] = cost_vs_standard(case["production"], case["standards"])
        f1 = _stale_standards(f1, case, flagged_materials)
        parts.append(f1)
    if has("purchases"):
        parts.append(f2)
    if has("energy", "machines", "tariff"):
        f3, out["energy_split"], out["idle"], out["flexible"] = energy_by_hour(case["energy"], case["machines"], case["tariff"])
        parts.append(f3)
    if has("production", "activity", "overhead"):
        f4, out["margins"] = hidden_loss_products(case["production"], case["activity"], case["overhead"])
        parts.append(f4)
    if has("log", "lines", "standards"):
        f5, out["pareto"], out["scrap"], out["downtime"] = downtime_and_scrap(case["log"], case["lines"], case["standards"])
        parts.append(f5)
    out["findings"] = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=FIND_COLUMNS)
    return out
