"""The review: the headline in one look, the actions largest first, and one tab per check."""
import json

import pandas as pd
import streamlit as st

import ai_memo
import checks
import exports
import report

source = st.session_state.get("source", ("example", "food"))
if source[0] == "example":
    review = report.example_review(source[1])
    label = f"{report.SECTORS[source[1]]} · example"
else:
    review = report.build_review(source[1])
    label = "Your plant"
case, result, ranked, totals = review["case"], review["result"], review["ranked"], review["totals"]
size = report.plant_size(case)
skipped = set(case.get("skipped", []))

# ---- choose another example, right here ----
with st.container(horizontal=True, vertical_alignment="center"):
    st.markdown(f"### {report.md(case['company'])}")
    bits = [label, size["year"]] + ([f"{size['products']} products"] if size["products"] else []) + \
           ([f"{size['lines']} lines"] if size["lines"] else []) + \
           ([f"direct cost {report.money(size['direct'])}" if "production" in case else f"purchases {report.money(size['direct'])}"]
            if size["direct"] else [])
    st.caption(" · ".join(b for b in bits if b))
    st.space()
    for sector, name in report.SECTORS.items():
        if st.button(name, key=f"switch_{sector}", type="tertiary", disabled=(source == ("example", sector))):
            st.session_state["source"] = ("example", sector)
            st.rerun()

if case.get("notes"):
    if skipped:
        st.warning(f"Checks skipped because their sheets are missing: {', '.join(sorted(skipped))}.", icon=":material/rule:")
    with st.expander(f"What the reader did with your file ({len(case['notes'])} notes)"):
        st.markdown("\n".join(f"- {n}" for n in case["notes"]))

# ---- the dashboard: five KPIs, then where the money is ----
cash = ranked[ranked.counted]
largest = cash.iloc[0] if not cash.empty else None
owners = cash.groupby("owner").amount_usd.sum().sort_values(ascending=False)
k = st.columns(5, border=True)
report.kpi(k[0], "Savings found", report.money(totals["total"]), sub="a year",
           help=f"{totals['count'] - totals['cash_count']} more findings are shown but not added "
                f"({report.money(totals['shown_not_counted'])}), so no dollar is counted twice.")
report.kpi(k[1], "Of direct cost", f"{totals['total'] / size['direct']:.1%}" if size["direct"] else "n/a",
           sub=f"direct cost {report.money(size['direct'])}" if size["direct"] else None)
report.kpi(k[2], "Actions", f"{totals['cash_count']}", sub=f"{int((cash.confidence == 'High').sum())} with high confidence")
report.kpi(k[3], "Largest action", report.money(largest.amount_usd) if largest is not None else "n/a",
           sub=largest["item"] if largest is not None else None)
report.kpi(k[4], "Most to do", owners.index[0] if len(owners) else "n/a",
           sub=f"{report.money(owners.iloc[0])} in {int((cash.owner == owners.index[0]).sum())} actions" if len(owners) else None)

g = st.columns([2, 2, 4], border=True)
with g[0]:
    st.markdown("**By check**")
    if not cash.empty:
        st.altair_chart(report.chart_donut(totals["by_check"], totals["total"]), width="stretch")
with g[1]:
    st.markdown("**By owner**")
    if not cash.empty:
        st.altair_chart(report.chart_by_owner(ranked), width="stretch")
with g[2]:
    st.markdown("**The actions, largest first**")
    if not cash.empty:
        st.altair_chart(report.chart_findings(ranked), width="stretch")
st.html(report.legend_html([c for c in report.CHECKS if totals["by_check"].get(c, 0) > 0]))

# ---- where to look first ----
st.subheader("Where to look first")
top = cash.head(5)
for _, r in top.iterrows():
    st.html(report.finding_row_html(r))
rest = ranked[~ranked["rank"].isin(top["rank"])]
if not rest.empty:
    with st.expander(f"The other {report.plural(len(rest), 'finding', 'findings')}"):
        for _, r in rest.iterrows():
            st.html(report.finding_row_html(r))

# ---- exports and the memo ----
memo_key = f"memo_{source[0]}_{source[1] if source[0] == 'example' else 'upload'}"
memo = st.session_state.get(memo_key)
ai_paragraphs = [text for text, _ in memo["paragraphs"]] if memo else None
with st.container(horizontal=True):
    st.download_button("Excel: findings and detail tables", exports.excel_bytes(review), file_name="cost_intelligence_review.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table_view:")
    st.download_button("Word: the memo", exports.memo_docx_bytes(review, ai_paragraphs), file_name="cost_intelligence_memo.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", icon=":material/description:")

with st.expander("The memo" + (" · written by AI, every number checked" if memo else " · assembled by code"), expanded=False):
    if memo:
        for text, sources in memo["paragraphs"]:
            st.write(text)
            st.caption("Source: " + "; ".join(sources))
        st.caption(f"Drafted by {memo['model']} on {memo['date']} from {len(memo['facts'])} numbered facts. Code checked that every "
                   "number in it appears in those facts and that every paragraph names its source.")
    else:
        for text in exports.memo_paragraphs(review):
            st.write(text)
    st.divider()
    st.markdown("**Let AI write it** · the model gets the numbered facts, writes the prose, and code rejects any draft with a number "
                "that is not in the facts. Your own OpenAI key, used for one call and dropped.")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        key = st.text_input("OpenAI API key", type="password", key="visitor_key_memo", value=st.session_state.get("visitor_key", ""))
        if st.button("Draft the memo with AI", icon=":material/auto_awesome:", disabled=not key):
            with st.spinner("Drafting and checking..."):
                try:
                    drafted = ai_memo.draft(review, key)
                except Exception as error:
                    drafted = None
                    st.error(f"The call failed: {error}")
            if drafted is not None:
                if drafted["problems"]:
                    st.warning("The draft was rejected by the checks, so the memo by code stays:\n" +
                               "\n".join(f"- {p}" for p in drafted["problems"]))
                    with st.expander("The rejected draft"):
                        st.code(drafted["raw"])
                else:
                    st.session_state[memo_key] = drafted
                    st.rerun()

# ---- one tab per check ----
st.subheader("The five checks, one by one")
tabs = st.tabs(report.CHECKS)


def findings_of(check):
    return ranked[ranked.check == check]


def cards(check):
    for _, r in findings_of(check).iterrows():
        st.html(report.finding_row_html(r, rank_label=False))


def headline(check):
    st.markdown(f"#### <span style='color:{report.COLOR[check]}'>{report.QUESTION[check]}</span>", unsafe_allow_html=True)


with tabs[0]:
    check = report.CHECKS[0]
    headline(check)
    if check in skipped:
        st.warning("Skipped: the workbook has no standards or production sheet.")
    else:
        v = result["variances"]
        actual, std = v.actual_cost.sum(), v.std_cost.sum()
        gap = actual - std
        k = st.columns(3, border=True)
        report.kpi(k[0], "Actual direct cost", report.money(actual))
        report.kpi(k[1], "Standard at the real volume", report.money(std))
        report.kpi(k[2], "Above the standard" if gap > 0 else "Below the standard", report.money(gap), delta=f"{gap / std:+.1%}",
                   delta_color="inverse", help="Bars to the right of zero are cost above the standard.")
        st.altair_chart(report.chart_variances(v), width="stretch")
        cards(check)

with tabs[1]:
    check = report.CHECKS[1]
    headline(check)
    if check in skipped:
        st.warning("Skipped: the workbook has no purchases sheet.")
    else:
        f = findings_of(check)
        series, sup = result["index_series"], result["suppliers"].copy()
        spend = (case["purchases"].quantity_kg * case["purchases"].unit_price_usd).sum()
        k = st.columns(3, border=True)
        report.kpi(k[0], "Purchases", report.money(spend))
        report.kpi(k[1], "Paid above the best supplier", report.money(sup.premium.clip(lower=0).sum()) if not sup.empty else "$0",
                   help="Same material, same months, the gap to the cheapest supplier.")
        report.kpi(k[2], "Paid above the market's move", report.money(series.excess.clip(lower=0).sum()) if not series.empty else "$0",
                   help="What last year's relation between your price and the public index would have given.")
        if not series.empty:
            flagged = [m for m in f.item if m in set(series.material)]
            materials = flagged + [m for m in series.material.unique() if m not in flagged]
            material = st.selectbox("Material against its public index", materials, key="idx_material")
            g = series[series.material == material]
            src = case["market"].loc[case["market"]["index"] == g.index_name.iloc[0], "source"].iloc[0]
            st.altair_chart(report.chart_index(series, material), width="stretch")
            st.caption(f"Index: {src}.")
        if not sup.empty:
            sup["premium_pct"] = sup.premium / sup.spend
            sup = sup[sup.material.map(sup.groupby("material").supplier.nunique()) > 1]
            with st.expander("Suppliers of the same material, same months"):
                st.dataframe(sup.sort_values(["material", "premium"], ascending=[True, False]).rename(columns={
                    "material": "Material", "supplier": "Supplier", "spend": "Spend $", "premium": "Above the best price $",
                    "premium_pct": "Above the best price", "kg": "kg"}), hide_index=True, width="stretch",
                    column_config={"Spend $": st.column_config.NumberColumn(format="$%d"),
                                   "Above the best price $": st.column_config.NumberColumn(format="$%d"),
                                   "Above the best price": st.column_config.NumberColumn(format="percent"),
                                   "kg": st.column_config.NumberColumn(format="%d")})
        cards(check)

with tabs[2]:
    check = report.CHECKS[2]
    headline(check)
    if check in skipped:
        st.warning("Skipped: the workbook has no energy, machines or tariff sheet.")
    else:
        idle, flex, split = result["idle"], result["flexible"], result["energy_split"]
        machines = case["machines"]
        flexible = set(machines.loc[machines.can_shift_hours.str.lower() == "yes", "machine_group"])
        fs = split.loc[split.index.isin(flexible)]
        peak_share = fs["Peak"].sum() / fs.sum().sum() if len(fs) and fs.sum().sum() else 0.0
        left_on = int((idle.ratio >= checks.IDLE_RATIO).sum())
        k = st.columns(3, border=True)
        t = case["tariff"]
        tariff = "; ".join(f"{s}: " + ", ".join(f"{p} ${r:.2f}" for p, r in zip(g.period, g.usd_per_kwh))
                           for s, g in t.groupby("season", sort=False)) + " per kWh"
        report.kpi(k[0], "Flexible loads in peak hours", f"{peak_share:.0%}", sub=f"target {checks.PEAK_TARGET['Peak']:.0%}",
                   help=f"Share of the energy of the loads that could move, used in the dearest tariff period. Tariff: {tariff}.")
        report.kpi(k[1], "Power drawn with no production", report.money(idle.idle_cost.sum()) + " / year")
        report.kpi(k[2], "Equipment left on", f"{left_on} of {len(idle)}", help=f"Idle draw above {checks.IDLE_RATIO:.0%} of the running draw.")
        a, b = st.columns(2)
        with a:
            st.markdown("**When each machine group uses its energy**")
            st.altair_chart(report.chart_energy_split(split, machines), width="stretch")
        with b:
            st.markdown("**Power drawn with no production**")
            st.altair_chart(report.chart_idle(idle), width="stretch")
        cards(check)

with tabs[3]:
    check = report.CHECKS[3]
    headline(check)
    if check in skipped:
        st.warning("Skipped: the workbook has no activity or overhead sheet.")
    else:
        m, oh = result["margins"], case["overhead"]
        losers = m[m.margin_by_activity < 0]
        k = st.columns(3, border=True)
        report.kpi(k[0], "Products losing money", f"{len(losers)} of {len(m)}", help="Margin below zero once overhead follows activity.")
        report.kpi(k[1], "Their revenue", report.money(losers.revenue.sum()))
        report.kpi(k[2], "Overhead that moves between products", report.money((m.overhead_by_activity - m.overhead_by_volume).clip(lower=0).sum()),
                   help="Overhead pools: " + ", ".join(f"{p.pool} {report.money(p.annual_cost_usd)} by {p.driver.replace('_', ' ')}"
                                                      for p in oh.itertuples()) + ".")
        st.altair_chart(report.chart_margins(m), width="stretch")
        cards(check)

with tabs[4]:
    check = report.CHECKS[4]
    headline(check)
    if check in skipped:
        st.warning("Skipped: the workbook has no log sheet.")
    else:
        down, f = result["downtime"], findings_of(check)
        top_cause = result["pareto"].groupby("reason").minutes.sum().sort_values(ascending=False)
        classified = (down.reason != "Unclassified").mean()
        k = st.columns(3, border=True)
        report.kpi(k[0], "Hours stopped", f"{down.minutes.sum() / 60:,.0f} h", sub=f"{down.line.nunique()} lines")
        report.kpi(k[1], "Biggest cause", top_cause.index[0] if len(top_cause) else "n/a",
                   sub=f"{top_cause.iloc[0] / top_cause.sum():.0%} of the hours" if len(top_cause) else None)
        report.kpi(k[2], "Scrap", f"{result['scrap'].scrap_kg.sum():,.0f} kg", sub=f"{classified:.0%} of notes read by code",
                   help="Reasons read from the operators' notes by a keyword classifier, English and Hebrew.")
        a, b = st.columns(2)
        with a:
            lines = list(result["pareto"].line.unique())
            flagged_lines = [l for l in f[f.kind == "One cause dominates the downtime"].item if l in lines]
            line = st.selectbox("Line", flagged_lines + [l for l in lines if l not in flagged_lines], key="pareto_line")
            st.markdown(f"**Why {line} stopped** · {down[down.line == line].minutes.sum() / 60:,.0f} hours")
            st.altair_chart(report.chart_pareto(result["pareto"], line), width="stretch")
        with b:
            products = list(result["scrap"]["product"].unique())
            flagged_products = [p for p in f[f.kind == "Scrap far above the usual months"].item if p in products]
            product = st.selectbox("Product", flagged_products + [p for p in products if p not in flagged_products], key="scrap_product")
            st.markdown(f"**Scrap by month: {product}**")
            st.altair_chart(report.chart_scrap(result["scrap"], product), width="stretch")
            st.caption("Dashed: the usual month. Red: more than twice the usual.")
        with st.expander("The notes and how they were read"):
            st.dataframe(down[["date", "line", "product", "minutes", "note", "reason", "keyword"]].sort_values("date", ascending=False),
                         hide_index=True, width="stretch", height=300)
        cards(check)

# ---- the test ----
with st.expander("How this was measured"):
    summary = report.test_summary()
    if summary:
        k = st.columns(3, border=True)
        report.kpi(k[0], "Plants never seen before", f"{summary['cases']}", sub=f"{len(report.SECTORS)} sectors, 10 planted problems each")
        report.kpi(k[1], "Planted problems found", f"{summary['found_share']:.1%}", sub=f"{summary['found']} of {summary['planted']}")
        report.kpi(k[2], "False alarms", f"{summary['false_alarms']}", sub=f"{summary['false_alarms_per_case']:.2f} per plant")
        by = pd.DataFrame(summary["by_check"]).T.reset_index().rename(columns={"index": "Check", "found": "Found", "planted": "Planted", "share": "Share"})
        st.dataframe(by, hide_index=True, column_config={"Share": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
        st.caption(f"The note classifier named the right reason of a stop in {summary['note_classifier_accuracy']:.1%} of "
                   f"{summary['notes_scored']:,} notes. Invented plants are a fair test of the arithmetic, not a proof on real data.")
    else:
        st.caption("Run evaluate.py to produce the test numbers.")
