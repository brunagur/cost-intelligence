"""What the screens show, built from the findings. No AI is called in this file.

The review of a case is a dict:
    case      the tables (make_data.build_case or reader.read_upload)
    result    what checks.run_all returned (findings and the detail tables)
    ranked    the findings in order, with `counted` (in the cash total) and `why_not`
    totals    cash total, split by check and by owner
"""
import html
import json
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import checks
import make_data
import ranking

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SECTORS = {"food": "Food plant", "pharma": "Pharmaceutical plant", "plastics": "Plastics plant"}
SEEDS = {"food": 2027, "pharma": 2028, "plastics": 2029}

CHECKS = checks.CHECKS
COLOR = {"Cost vs standard": "#60A5FA", "Purchases vs market": "#FBBF24", "Energy by hour": "#34D399",
         "Hidden-loss products": "#A78BFA", "Downtime and scrap": "#F87171"}
ICON = {"Cost vs standard": ":material/difference:", "Purchases vs market": ":material/shopping_cart:",
        "Energy by hour": ":material/bolt:", "Hidden-loss products": ":material/inventory_2:",
        "Downtime and scrap": ":material/build:"}
ONE_LINE = {
    "Cost vs standard": "Actual cost against the standard at the real volume, split into price, yield, usage, energy and hours.",
    "Purchases vs market": "What you paid against the other suppliers and against the public index of the material.",
    "Energy by hour": "Flexible loads running in the dear hours, and equipment that keeps drawing power with no production.",
    "Hidden-loss products": "Margin per product once setups, tests and batches are charged to the products that cause them.",
    "Downtime and scrap": "Where the lines stop and why (the operators' notes, read by code), and the months when scrap jumps.",
}
QUESTION = {
    "Cost vs standard": "Which products cost more than planned?",
    "Purchases vs market": "Did we pay more than the market?",
    "Energy by hour": "Are we running in the dear hours?",
    "Hidden-loss products": "Which products really lose money?",
    "Downtime and scrap": "Why do the lines stop?",
}
CONFIDENCE_DOTS = {"High": 3, "Medium": 2, "Low": 1}
OWNER_ICON = {"Purchasing": ":material/shopping_cart:", "Production": ":material/precision_manufacturing:",
              "Plant engineering": ":material/bolt:", "Sales and pricing": ":material/sell:", "Finance": ":material/payments:"}
INK, MUTED, RULE, CARD = "#E5E7EB", "#9AA6B8", "#2A3649", "#162032"


# ---------- small helpers ----------

def money(value):
    """$1.2M, $180K, $640."""
    if value is None or pd.isna(value):
        return "n/a"
    value = abs(float(value))
    if value >= 999_500:
        return f"${value / 1e6:.1f}M"
    if value >= 1_000:
        return f"${value / 1e3:.0f}K"
    return f"${value:,.0f}"


def md(text):
    return re.sub(r"([\\`*_\[\]$#~|<>])", r"\\\1", str(text))


def e(text):
    return html.escape(str(text))


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


# ---------- building a review ----------

def build_review(case):
    result = checks.run_all(case)
    materials_of = case["standards"].set_index("product")["material"].to_dict() if "standards" in case else {}
    ranked = ranking.rank(result["findings"], materials_of)
    return dict(case=case, result=result, ranked=ranked, totals=ranking.totals(ranked))


@st.cache_data(show_spinner=False)
def example_review(sector):
    """The example of a sector, built once per server."""
    return build_review(make_data.build_case(sector, SEEDS[sector]))


def example_file(sector):
    return (DATA / sector / "factory_year.xlsx").read_bytes()


def plant_size(case):
    """Size of the plant for captions. Without a production sheet, the purchases stand in for the direct cost."""
    if "production" in case:
        p = case["production"]
        direct = (p.material_kg_used * p.material_price_paid_usd_kg + p.packaging_and_other_usd
                  + p.energy_kwh * p.energy_price_usd_kwh + p.labour_hours * p.labour_rate_usd).sum()
        products, months, year = p["product"].nunique(), p.month.nunique(), p.month.max()[:4]
    elif "purchases" in case:
        p = case["purchases"]
        direct = (p.quantity_kg * p.unit_price_usd).sum()
        products, months, year = 0, p.month.nunique(), p.month.max()[:4]
    else:
        direct, products, months, year = 0.0, 0, 0, ""
    lines = case["lines"]["line"].nunique() if "lines" in case else 0
    return dict(direct=direct, products=products, months=months, lines=lines, year=year)


def test_summary():
    """The numbers of the last run of evaluate.py, or None before the first run."""
    try:
        return json.loads((HERE / "evaluation" / "test_summary.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


# ---------- the hand-made pieces of HTML ----------

def hero_html(title, subtitle, chips):
    chips_html = "".join(f'<span style="display:inline-block;padding:.25rem .7rem;border:1px solid {RULE};'
                         f'border-radius:999px;font-size:.85rem;color:{MUTED};margin:.15rem .3rem .15rem 0">{e(c)}</span>'
                         for c in chips)
    return (f'<div style="padding:.2rem 0 .6rem 0"><h1 style="margin:0 0 .3rem 0;font-size:2.2rem;line-height:1.15">{e(title)}</h1>'
            f'<p style="font-size:1.1rem;color:{MUTED};margin:0 0 .6rem 0;max-width:52rem">{e(subtitle)}</p>{chips_html}</div>')


def finding_card_html(r, rank_label=True):
    color = COLOR[r.check]
    head = f'<span style="color:{color};font-weight:600">{e(r.check)}</span>'
    if rank_label:
        head = f'<span style="color:{MUTED}">#{r["rank"]}</span> &nbsp; ' + head
    counted = "" if r.counted else (f'<div style="color:{MUTED};font-size:.85rem;margin-top:.35rem">Shown, not added: {e(r.why_not)}</div>')
    detail = f' <span style="color:{MUTED}">· {e(r.detail)}</span>' if r.detail else ""
    since = f' <span style="color:{MUTED}">· since {e(r.since)}</span>' if r.since else ""
    return (f'<div style="border-left:4px solid {color};padding:.6rem .9rem;margin:.35rem 0;background:{CARD};border-radius:10px">'
            f'<div style="display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap">'
            f'<div style="font-size:.85rem">{head}</div>'
            f'<div style="font-size:1.25rem;font-weight:600">{money(r.amount_usd)}<span style="color:{MUTED};font-size:.8rem;font-weight:400"> / year</span></div></div>'
            f'<div style="font-size:1.05rem;font-weight:600;margin:.15rem 0">{e(r.kind)}: {e(r["item"])}{detail}{since}</div>'
            f'<div style="color:{INK};font-size:.95rem">{e(r.note)}</div>'
            f'<div style="margin-top:.4rem;font-size:.9rem"><span style="color:{MUTED}">Owner</span> {e(r.owner)} &nbsp;·&nbsp; '
            f'<span style="color:{MUTED}">Confidence</span> {e(r.confidence)} &nbsp;·&nbsp; <span style="color:{MUTED}">First step</span> {e(r.action)}</div>'
            f'{counted}</div>')


def confidence_html(confidence):
    """Three dots: filled for the confidence level, dim for the rest."""
    n = CONFIDENCE_DOTS.get(confidence, 1)
    dots = "".join(f'<span style="color:{INK if i < n else RULE}">&#9679;</span>' for i in range(3))
    return f'<span style="letter-spacing:.1rem;font-size:.75rem">{dots}</span> <span style="color:{MUTED}">{e(confidence)}</span>'


def chip(text, color=MUTED):
    return (f'<span style="display:inline-block;padding:.1rem .55rem;border:1px solid {RULE};border-radius:999px;'
            f'font-size:.8rem;color:{color};white-space:nowrap">{e(text)}</span>')


def finding_row_html(r, rank_label=True):
    """A finding in three short lines: what and how much, who and the next step, and the why behind a click."""
    color = COLOR[r.check]
    rank = f'<span style="color:{MUTED};font-size:.9rem;margin-right:.5rem">#{r["rank"]}</span>' if rank_label else ""
    detail = f' <span style="color:{MUTED};font-weight:400">· {e(r.detail)}</span>' if r.detail and r.detail != r["item"] else ""
    since = f' <span style="color:{MUTED};font-weight:400;font-size:.85rem">since {e(r.since)}</span>' if r.since else ""
    not_added = "" if r.counted else f'<div style="margin-top:.3rem">{chip("Shown, not added: " + r.why_not, "#FBBF24")}</div>'
    return (f'<div style="border-left:4px solid {color};padding:.55rem .9rem .5rem .9rem;margin:.3rem 0;background:{CARD};border-radius:10px">'
            f'<div style="display:flex;justify-content:space-between;gap:1rem;align-items:baseline;flex-wrap:wrap">'
            f'<div style="font-size:1.05rem;font-weight:600;min-width:0">{rank}{e(r["item"])}{detail}'
            f'<span style="color:{color};font-weight:500;font-size:.9rem"> &nbsp;{e(r.kind)}</span> {since}</div>'
            f'<div style="font-size:1.35rem;font-weight:700;white-space:nowrap">{money(r.amount_usd)}'
            f'<span style="color:{MUTED};font-size:.8rem;font-weight:400"> /yr</span></div></div>'
            f'<div style="display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin-top:.35rem;font-size:.9rem">'
            f'{chip(r.owner, INK)} {confidence_html(r.confidence)}'
            f'<span style="color:{MUTED}">&#8594;</span><span>{e(r.action)}</span></div>'
            f'<details style="margin-top:.3rem;font-size:.88rem;color:{MUTED}"><summary style="cursor:pointer;color:{MUTED}">Why</summary>'
            f'<div style="padding:.3rem 0 0 .2rem;color:{INK}">{e(r.note)}</div></details>{not_added}</div>')


def legend_html(keys=None):
    """The colour of each check, as small chips."""
    keys = keys or list(COLOR)
    return '<div style="display:flex;gap:.9rem;flex-wrap:wrap;margin:.2rem 0 .4rem 0">' + "".join(
        f'<span style="font-size:.82rem;color:{MUTED}"><span style="display:inline-block;width:.7rem;height:.7rem;'
        f'border-radius:3px;background:{COLOR[k]};margin-right:.35rem;vertical-align:-1px"></span>{e(k)}</span>' for k in keys) + "</div>"


def kpi(col, label, value, sub=None, delta=None, delta_color="off", help=None, icon=None, border=False):
    """A KPI tile: a real delta shows an arrow and a colour; a plain sub-line shows neither."""
    with col:
        if delta is not None:
            st.metric(label, value, delta, delta_color=delta_color, help=help, icon=icon, border=border)
        else:
            st.metric(label, value, sub, delta_color="off", delta_arrow="off", help=help, icon=icon, border=border)


# ---------- charts ----------

def chart_by_owner(ranked):
    cash = ranked[ranked.counted].groupby("owner", as_index=False).amount_usd.sum().sort_values("amount_usd", ascending=False)
    cash["label"] = cash.amount_usd.map(money)
    bars = alt.Chart(cash).mark_bar(cornerRadiusEnd=4, color="#60A5FA").encode(
        y=alt.Y("owner:N", sort="-x", title=None), x=alt.X("amount_usd:Q", title=None, axis=None),
        tooltip=[alt.Tooltip("owner:N", title="Owner"), alt.Tooltip("amount_usd:Q", title="$ a year", format=",.0f")])
    text = alt.Chart(cash).mark_text(align="left", dx=6, color=INK, fontSize=13).encode(
        y=alt.Y("owner:N", sort="-x"), x="amount_usd:Q", text="label:N")
    return styled((bars + text).properties(height=34 * len(cash) + 10)).configure_axis(domainOpacity=0, tickOpacity=0,
                                                                                         labelLimit=0, labelColor=INK, labelFontSize=13)


def chart_by_check(ranked):
    cash = ranked[ranked.counted].groupby("check", as_index=False).amount_usd.sum()
    cash["label"] = cash.amount_usd.map(money)
    order = [c for c in CHECKS if c in set(cash.check)]
    bars = alt.Chart(cash).mark_bar(cornerRadiusEnd=4).encode(
        y=alt.Y("check:N", sort=order, title=None), x=alt.X("amount_usd:Q", title=None, axis=None),
        color=alt.Color("check:N", scale=alt.Scale(domain=list(COLOR), range=list(COLOR.values())), legend=None),
        tooltip=[alt.Tooltip("check:N", title="Check"), alt.Tooltip("amount_usd:Q", title="$ a year", format=",.0f")])
    text = alt.Chart(cash).mark_text(align="left", dx=6, color=INK, fontSize=13).encode(
        y=alt.Y("check:N", sort=order), x="amount_usd:Q", text="label:N")
    return styled((bars + text).properties(height=34 * len(cash) + 10)).configure_axis(domainOpacity=0, tickOpacity=0,
                                                                                         labelLimit=0, labelColor=INK, labelFontSize=13)


def styled(chart, label_color=INK):
    """The same look for every chart: no frame, soft grid, labels never cut short."""
    return (chart.configure_view(strokeWidth=0)
            .configure_axis(labelColor=label_color, titleColor=MUTED, gridColor=RULE, domainColor=RULE, labelLimit=0,
                            labelFontSize=12, titleFontSize=12)
            .configure_legend(labelColor=INK, titleColor=MUTED, labelLimit=0, labelFontSize=12, symbolSize=90)
            .configure_axisY(labelPadding=6))


MONTH_SHORT = {f"{m:02d}": n for m, n in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}


def month_label(month):
    return MONTH_SHORT.get(str(month)[5:7], str(month))


VARIANCE_NAMES = {"material_price": "Material price", "yield": "Yield", "material_usage": "Material usage",
                  "energy_price": "Energy price", "energy_use": "Energy use", "labour_rate": "Labour rate",
                  "labour_hours_var": "Labour hours"}


def chart_variances(variances):
    """Per product, the parts of the gap between actual and standard cost (above zero = cost above standard)."""
    v = variances.groupby("product")[list(VARIANCE_NAMES)].sum().reset_index().melt("product", var_name="part", value_name="usd")
    v["part"] = v.part.map(VARIANCE_NAMES)
    order = variances.groupby("product").std_cost.sum().sort_values(ascending=False).index.tolist()
    parts = list(VARIANCE_NAMES.values())
    palette = ["#34D399", "#F472B6", "#A78BFA", "#60A5FA", "#FBBF24", "#9AA6B8", "#F87171"]
    chart = alt.Chart(v).mark_bar().encode(
        y=alt.Y("product:N", sort=order, title=None, axis=alt.Axis(labelOverlap=False)),
        x=alt.X("usd:Q", title="Above (+) or below (−) the standard, $ a year", axis=alt.Axis(format="$,.0f")),
        color=alt.Color("part:N", title=None, scale=alt.Scale(domain=parts, range=palette),
                        legend=alt.Legend(orient="bottom", columns=7, direction="horizontal")),
        tooltip=[alt.Tooltip("product:N"), alt.Tooltip("part:N"), alt.Tooltip("usd:Q", format="$,.0f")])
    return styled(chart.properties(height=30 * len(order) + 130))


def chart_index(series, material):
    """Paid price against the price last year's relation to the index would give."""
    g = series[series.material == material].copy()
    g["label"] = g.month.map(month_label)
    long = g.melt(["month", "label"], value_vars=["paid_price", "fair_price"], var_name="series", value_name="usd_kg")
    names = {"paid_price": "What you paid", "fair_price": "What last year's relation to the index would give"}
    long["series"] = long.series.map(names)
    chart = alt.Chart(long).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("label:N", title=None, sort=list(g.label), axis=alt.Axis(labelAngle=0)),
        y=alt.Y("usd_kg:Q", title="$ per kg", scale=alt.Scale(zero=False)),
        color=alt.Color("series:N", title=None, scale=alt.Scale(domain=list(names.values()), range=["#FBBF24", "#9AA6B8"]),
                        legend=alt.Legend(orient="bottom")),
        strokeDash=alt.StrokeDash("series:N", scale=alt.Scale(domain=list(names.values()), range=[[1, 0], [6, 4]]), legend=None),
        tooltip=[alt.Tooltip("month:N"), alt.Tooltip("series:N"), alt.Tooltip("usd_kg:Q", format=".3f")])
    return styled(chart.properties(height=260))


def chart_energy_split(split, machines):
    s = split.reset_index().melt("machine_group", var_name="period", value_name="kwh")
    total = s.groupby("machine_group").kwh.transform("sum")
    s["share"] = s.kwh / total
    flexible = set(machines.loc[machines.can_shift_hours.str.lower() == "yes", "machine_group"])
    s["group"] = [f"{g}  (flexible)" if g in flexible else g for g in s.machine_group]
    s["period_order"] = s.period.map({"Peak": 0, "Shoulder": 1, "Off-peak": 2})
    peak = s[s.period == "Peak"].set_index("group").share
    order = peak.sort_values(ascending=False).index.tolist()
    chart = alt.Chart(s).mark_bar().encode(
        y=alt.Y("group:N", title=None, sort=order, axis=alt.Axis(labelOverlap=False)),
        x=alt.X("share:Q", title="Share of the energy by tariff period", axis=alt.Axis(format="%"), stack="normalize"),
        color=alt.Color("period:N", title=None, sort=["Peak", "Shoulder", "Off-peak"],
                        scale=alt.Scale(domain=["Peak", "Shoulder", "Off-peak"], range=["#F87171", "#FBBF24", "#34D399"]),
                        legend=alt.Legend(orient="bottom")),
        order=alt.Order("period_order:Q"),
        tooltip=[alt.Tooltip("machine_group:N"), alt.Tooltip("period:N"), alt.Tooltip("share:Q", format=".0%"),
                 alt.Tooltip("kwh:Q", format=",.0f")])
    return styled(chart.properties(height=28 * len(order) + 120))


def chart_idle(idle):
    d = idle[["machine_group", "ratio"]].copy()
    d["label"] = d.ratio.map(lambda x: f"{x:.0%}")
    d["flag"] = d.ratio >= checks.IDLE_RATIO
    bars = alt.Chart(d).mark_bar(cornerRadiusEnd=4).encode(
        y=alt.Y("machine_group:N", sort="-x", title=None),
        x=alt.X("ratio:Q", title="Power drawn with no production, as a share of the running power", axis=alt.Axis(format="%")),
        color=alt.Color("flag:N", scale=alt.Scale(domain=[True, False], range=["#F87171", "#34D399"]), legend=None),
        tooltip=[alt.Tooltip("machine_group:N"), alt.Tooltip("ratio:Q", format=".0%")])
    text = alt.Chart(d).mark_text(align="left", dx=5, color=INK).encode(y=alt.Y("machine_group:N", sort="-x"), x="ratio:Q", text="label:N")
    return styled((bars + text).properties(height=28 * len(d) + 80))


def chart_margins(margins):
    m = margins[["product", "margin_by_volume_pct", "margin_by_activity_pct", "revenue"]].copy()
    long = m.melt(["product", "revenue"], var_name="basis", value_name="margin")
    long["basis"] = long.basis.map({"margin_by_volume_pct": "Overhead spread by volume",
                                    "margin_by_activity_pct": "Overhead charged by activity"})
    order = m.sort_values("revenue", ascending=False)["product"].tolist()
    rule = alt.Chart(m).mark_rule(color=RULE).encode(y=alt.Y("product:N", sort=order),
                                                      x="margin_by_volume_pct:Q", x2="margin_by_activity_pct:Q")
    points = alt.Chart(long).mark_point(filled=True, size=140, opacity=1).encode(
        y=alt.Y("product:N", sort=order, title=None, axis=alt.Axis(labelOverlap=False)),
        x=alt.X("margin:Q", title="Margin after overhead, % of revenue", axis=alt.Axis(format="%")),
        color=alt.Color("basis:N", title=None, scale=alt.Scale(range=["#9AA6B8", "#A78BFA"]),
                        legend=alt.Legend(orient="bottom", labelColor=INK)),
        tooltip=[alt.Tooltip("product:N"), alt.Tooltip("basis:N"), alt.Tooltip("margin:Q", format=".1%"),
                 alt.Tooltip("revenue:Q", title="Revenue", format="$,.0f")])
    zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#F87171", strokeDash=[4, 4]).encode(x="x:Q")
    m["label"] = m.margin_by_activity_pct.map(lambda x: f"{x:+.0%}")
    # the label belongs to the grey point (overhead charged by activity); it goes to its right unless the purple point sits there
    gap = m.margin_by_volume_pct - m.margin_by_activity_pct
    m["side"] = ["left" if 0 < g < 0.045 else "right" for g in gap]
    m["label_x"] = m.margin_by_activity_pct + [-0.012 if side == "left" else 0.012 for side in m.side]
    labels = []
    for side in ("left", "right"):
        part = m[m.side == side]
        if len(part):
            labels.append(alt.Chart(part).mark_text(color="#E5E7EB", fontSize=12, fontWeight="bold",
                                                    align="right" if side == "left" else "left").encode(
                y=alt.Y("product:N", sort=order), x="label_x:Q", text="label:N"))
    layers = [rule, points] + labels + [zero]
    return styled(alt.layer(*layers).properties(height=32 * len(order) + 120))


def chart_pareto(pareto, line):
    g = pareto[pareto.line == line].copy()
    g["hours"] = g.minutes / 60
    g["share"] = g.hours / g.hours.sum()
    g["label"] = [f"{h:,.0f} h · {s:.0%}" for h, s in zip(g.hours, g.share)]
    bars = alt.Chart(g).mark_bar(cornerRadiusEnd=4, color="#F87171").encode(
        y=alt.Y("reason:N", sort="-x", title=None), x=alt.X("hours:Q", title="Hours stopped", axis=None),
        tooltip=[alt.Tooltip("reason:N"), alt.Tooltip("hours:Q", format=",.0f"), alt.Tooltip("share:Q", format=".0%")])
    text = alt.Chart(g).mark_text(align="left", dx=5, color=INK).encode(y=alt.Y("reason:N", sort="-x"), x="hours:Q", text="label:N")
    return styled((bars + text).properties(height=28 * len(g) + 20)).configure_axis(domainOpacity=0, tickOpacity=0, labelLimit=0,
                                                                                    labelColor=INK)


def chart_scrap(scrap, product):
    g = scrap[scrap["product"] == product].copy()
    g["label"] = g.month.map(month_label)
    usual = g.scrap_kg.median()
    g["flag"] = g.scrap_kg > checks.SCRAP_SPIKE * usual
    bars = alt.Chart(g).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("label:N", title=None, sort=list(g.label), axis=alt.Axis(labelAngle=0)), y=alt.Y("scrap_kg:Q", title="Scrap, kg"),
        color=alt.Color("flag:N", scale=alt.Scale(domain=[True, False], range=["#F87171", "#60A5FA"]), legend=None),
        tooltip=[alt.Tooltip("month:N"), alt.Tooltip("scrap_kg:Q", format=",.0f")])
    line = alt.Chart(pd.DataFrame({"y": [usual]})).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(y="y:Q")
    return styled((bars + line).properties(height=220))


def chart_findings(ranked):
    """Every counted action as one bar, largest first, coloured by the check that found it."""
    cash = ranked[ranked.counted].copy()
    cash["label"] = [f"#{k}  {i}" for k, i in zip(cash["rank"], cash["item"])]
    cash["text"] = cash.amount_usd.map(money)
    order = cash.label.tolist()
    bars = alt.Chart(cash).mark_bar(cornerRadiusEnd=4).encode(
        y=alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelOverlap=False)),
        x=alt.X("amount_usd:Q", title=None, axis=None),
        color=alt.Color("check:N", scale=alt.Scale(domain=list(COLOR), range=list(COLOR.values())), legend=None),
        tooltip=[alt.Tooltip("item:N", title="Item"), alt.Tooltip("kind:N", title="Found"), alt.Tooltip("check:N", title="Check"),
                 alt.Tooltip("owner:N", title="Owner"), alt.Tooltip("amount_usd:Q", title="$ a year", format=",.0f")])
    text = alt.Chart(cash).mark_text(align="left", dx=6, color=INK, fontSize=13, fontWeight="bold").encode(
        y=alt.Y("label:N", sort=order), x="amount_usd:Q", text="text:N")
    return styled((bars + text).properties(height=30 * len(cash) + 10)).configure_axis(domainOpacity=0, tickOpacity=0, labelLimit=0,
                                                                                       labelColor=INK, labelFontSize=13)


def chart_split_bar(by_check, height=26):
    """One thin stacked bar: the share of the savings each check found."""
    d = pd.DataFrame({"check": list(by_check), "usd": list(by_check.values())})
    d = d[d.usd > 0]
    d["order"] = d.check.map({c: i for i, c in enumerate(CHECKS)})
    d["share"] = d.usd / d.usd.sum()
    chart = alt.Chart(d).mark_bar(cornerRadius=4).encode(
        x=alt.X("usd:Q", stack="normalize", axis=None, title=None),
        color=alt.Color("check:N", scale=alt.Scale(domain=list(COLOR), range=list(COLOR.values())), legend=None),
        order=alt.Order("order:Q"),
        tooltip=[alt.Tooltip("check:N", title="Check"), alt.Tooltip("usd:Q", title="$ a year", format=",.0f"),
                 alt.Tooltip("share:Q", title="Share", format=".0%")])
    return styled(chart.properties(height=height, padding=0))


def split_bar_html(by_check, height=12):
    """One stacked bar in plain HTML: the share of the savings each check found. Hover a segment for the amount."""
    total = sum(v for v in by_check.values() if v > 0) or 1
    parts = "".join(f'<div title="{e(c)}: {money(by_check[c])} a year ({by_check[c] / total:.0%})" '
                    f'style="width:{100 * by_check[c] / total:.2f}%;background:{COLOR[c]}"></div>'
                    for c in CHECKS if by_check.get(c, 0) > 0)
    return (f'<div style="display:flex;height:{height}px;border-radius:6px;overflow:hidden;gap:2px;margin:.2rem 0 .6rem 0">'
            f'{parts}</div>')


def chart_donut(by_check, total):
    """The savings by check as a ring, the total in the middle."""
    d = pd.DataFrame({"check": list(by_check), "usd": list(by_check.values())})
    d = d[d.usd > 0]
    d["order"] = d.check.map({c: i for i, c in enumerate(CHECKS)})
    d["share"] = d.usd / d.usd.sum()
    ring = alt.Chart(d).mark_arc(innerRadius=62, outerRadius=92, cornerRadius=3, padAngle=0.02).encode(
        theta=alt.Theta("usd:Q", stack=True), order=alt.Order("order:Q"),
        color=alt.Color("check:N", scale=alt.Scale(domain=list(COLOR), range=list(COLOR.values())), legend=None),
        tooltip=[alt.Tooltip("check:N", title="Check"), alt.Tooltip("usd:Q", title="$ a year", format=",.0f"),
                 alt.Tooltip("share:Q", title="Share", format=".0%")])
    centre = pd.DataFrame({"t": [money(total)], "s": ["a year"]})
    big = alt.Chart(centre).mark_text(fontSize=24, fontWeight="bold", color=INK, dy=-6).encode(text="t:N")
    small = alt.Chart(centre).mark_text(fontSize=12, color=MUTED, dy=14).encode(text="s:N")
    return styled((ring + big + small).properties(height=200, padding=0))
