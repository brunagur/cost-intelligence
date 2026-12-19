"""The review: the headline, the list of savings, and one tab per check."""
import json

import pandas as pd
import streamlit as st

import ai_memo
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
    skipped = case.get("skipped") or []
    if skipped:
        st.warning(f"Checks skipped because their sheets are missing: {', '.join(skipped)}.", icon=":material/rule:")
    with st.expander(f"What the reader did with your file ({len(case['notes'])} notes)"):
        st.markdown("\n".join(f"- {n}" for n in case["notes"]))

# ---- the headline ----
cash = ranked[ranked.counted]
head = st.columns([2, 3, 3], border=True)
with head[0]:
    st.metric("Savings found", report.money(totals["total"]) + " / year",
              f"{totals['cash_count']} actions" + (f" · {totals['total'] / size['direct']:.1%} of direct cost" if size["direct"] else ""),
              delta_color="off")
    st.caption(f"{totals['count'] - totals['cash_count']} more findings are shown but not added "
               f"({report.money(totals['shown_not_counted'])}), so no dollar is counted twice.")
with head[1]:
    st.markdown("**Who acts**")
    if not cash.empty:
        st.altair_chart(report.chart_by_owner(ranked), width="stretch")
with head[2]:
    st.markdown("**Which check found it**")
    if not cash.empty:
        st.altair_chart(report.chart_by_check(ranked), width="stretch")

# ---- where to look first ----
st.subheader("Where to look first")
st.caption("Largest first. Each card says what was found, how sure the arithmetic is, who owns it and the first step.")
top = cash.head(5)
for _, r in top.iterrows():
    st.html(report.finding_card_html(r))
rest = ranked[~ranked["rank"].isin(top["rank"])]
if not rest.empty:
    with st.expander(f"The other {report.plural(len(rest), 'finding', 'findings')}"):
        for _, r in rest.iterrows():
            st.html(report.finding_card_html(r))

# ---- the memo: assembled by code, or drafted by AI under rules code enforces ----
memo_key = f"memo_{source[0]}_{source[1] if source[0] == 'example' else 'upload'}"
memo = st.session_state.get(memo_key)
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
                    result = ai_memo.draft(review, key)
                except Exception as error:
                    result = None
                    st.error(f"The call failed: {error}")
            if result is not None:
                if result["problems"]:
                    st.warning("The draft was rejected by the checks, so the memo by code stays:\n" +
                               "\n".join(f"- {p}" for p in result["problems"]))
                    with st.expander("The rejected draft"):
                        st.code(result["raw"])
                else:
                    st.session_state[memo_key] = result
                    st.rerun()

# ---- exports ----
ai_paragraphs = [text for text, _ in memo["paragraphs"]] if memo else None
with st.container(horizontal=True):
    st.download_button("Excel: findings and detail tables", exports.excel_bytes(review), file_name="cost_intelligence_review.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table_view:")
    st.download_button("Word: the memo", exports.memo_docx_bytes(review, ai_paragraphs), file_name="cost_intelligence_memo.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", icon=":material/description:")

# ---- one tab per check ----
st.subheader("The five checks, one by one")
tabs = st.tabs([f"{c}" for c in report.CHECKS])
skipped = set(case.get("skipped", []))


def findings_of(check):
    return ranked[ranked.check == check]


with tabs[0]:
    check = report.CHECKS[0]
    st.write(report.ONE_LINE[check])
    if check in skipped:
        st.warning("Skipped: the workbook has no standards or production sheet.")
    else:
        v = result["variances"]
        gap = v.actual_cost.sum() - v.std_cost.sum()
        st.caption(f"Actual direct cost {report.money(v.actual_cost.sum())} against a standard of {report.money(v.std_cost.sum())} "
                   f"at the real volume: {'above' if gap > 0 else 'below'} by {report.money(gap)} ({gap / v.std_cost.sum():+.1%}). "
                   "Bars to the right are cost above the standard.")
        st.altair_chart(report.chart_variances(v), width="stretch")
        for _, r in findings_of(check).iterrows():
            st.html(report.finding_card_html(r, rank_label=False))

with tabs[1]:
    check = report.CHECKS[1]
    st.write(report.ONE_LINE[check])
    if check in skipped:
        st.warning("Skipped: the workbook has no purchases sheet.")
    else:
        f = findings_of(check)
        series = result["index_series"]
        if not series.empty:
            flagged = [m for m in f.item if m in set(series.material)]
            materials = flagged + [m for m in series.material.unique() if m not in flagged]
            material = st.selectbox("Material against its public index", materials, key="idx_material")
            g = series[series.material == material]
            src = case["market"].loc[case["market"]["index"] == g.index_name.iloc[0], "source"].iloc[0]
            st.altair_chart(report.chart_index(series, material), width="stretch")
            st.caption(f"Dashed: the price that last year's relation between what you paid and the index would give this year. "
                       f"Index: {src}.")
        sup = result["suppliers"].copy()
        if not sup.empty:
            sup["premium_pct"] = sup.premium / sup.spend
            sup = sup[sup.material.map(sup.groupby("material").supplier.nunique()) > 1]
            st.markdown("**Suppliers of the same material, same months**")
            st.dataframe(sup.sort_values(["material", "premium"], ascending=[True, False]).rename(columns={
                "material": "Material", "supplier": "Supplier", "spend": "Spend $", "premium": "Above the best price $",
                "premium_pct": "Above the best price", "kg": "kg"}), hide_index=True, width="stretch",
                column_config={"Spend $": st.column_config.NumberColumn(format="$%d"),
                               "Above the best price $": st.column_config.NumberColumn(format="$%d"),
                               "Above the best price": st.column_config.NumberColumn(format="percent"),
                               "kg": st.column_config.NumberColumn(format="%d")})
        for _, r in f.iterrows():
            st.html(report.finding_card_html(r, rank_label=False))

with tabs[2]:
    check = report.CHECKS[2]
    st.write(report.ONE_LINE[check])
    if check in skipped:
        st.warning("Skipped: the workbook has no energy, machines or tariff sheet.")
    else:
        a, b = st.columns(2)
        with a:
            st.markdown("**When each machine group uses its energy**")
            st.altair_chart(report.chart_energy_split(result["energy_split"], case["machines"]), width="stretch")
        with b:
            st.markdown("**What keeps drawing power with no production**")
            st.altair_chart(report.chart_idle(result["idle"]), width="stretch")
        t = case["tariff"]
        st.caption("Tariff used: " + "; ".join(f"{s}: " + ", ".join(f"{p} ${r:.2f}" for p, r in zip(g.period, g.usd_per_kwh))
                                               for s, g in t.groupby("season", sort=False)) + " per kWh.")
        for _, r in findings_of(check).iterrows():
            st.html(report.finding_card_html(r, rank_label=False))

with tabs[3]:
    check = report.CHECKS[3]
    st.write(report.ONE_LINE[check])
    if check in skipped:
        st.warning("Skipped: the workbook has no activity or overhead sheet.")
    else:
        oh = case["overhead"]
        st.caption("Overhead pools: " + ", ".join(f"{p.pool} {report.money(p.annual_cost_usd)} (by {p.driver.replace('_', ' ')})"
                                                  for p in oh.itertuples()) + f". Total {report.money(oh.annual_cost_usd.sum())}.")
        st.altair_chart(report.chart_margins(result["margins"]), width="stretch")
        for _, r in findings_of(check).iterrows():
            st.html(report.finding_card_html(r, rank_label=False))

with tabs[4]:
    check = report.CHECKS[4]
    st.write(report.ONE_LINE[check])
    if check in skipped:
        st.warning("Skipped: the workbook has no log sheet.")
    else:
        down = result["downtime"]
        f = findings_of(check)
        a, b = st.columns(2)
        with a:
            lines = list(result["pareto"].line.unique())
            flagged_lines = [l for l in f[f.kind == "One cause dominates the downtime"].item if l in lines]
            line = st.selectbox("Line", flagged_lines + [l for l in lines if l not in flagged_lines], key="pareto_line")
            st.markdown(f"**Why {line} stopped** · {down[down.line == line].minutes.sum() / 60:,.0f} hours in the year")
            st.altair_chart(report.chart_pareto(result["pareto"], line), width="stretch")
            unread = (down.reason == "Unclassified").mean()
            st.caption(f"Reasons read from the operators' notes by a keyword classifier (English and Hebrew); "
                       f"{1 - unread:.0%} of the notes were classified.")
        with b:
            products = list(result["scrap"]["product"].unique())
            flagged_products = [p for p in f[f.kind == "Scrap far above the usual months"].item if p in products]
            product = st.selectbox("Product", flagged_products + [p for p in products if p not in flagged_products], key="scrap_product")
            st.markdown(f"**Scrap by month: {product}**")
            st.altair_chart(report.chart_scrap(result["scrap"], product), width="stretch")
            st.caption("Dashed line: the usual month (median). Red: more than twice the usual.")
        with st.expander("The notes and how they were read"):
            st.dataframe(down[["date", "line", "product", "minutes", "note", "reason", "keyword"]].sort_values("date", ascending=False),
                         hide_index=True, width="stretch", height=300)
        for _, r in f.iterrows():
            st.html(report.finding_card_html(r, rank_label=False))

# ---- the test ----
with st.expander("How this was measured"):
    summary = report.test_summary()
    if summary:
        st.markdown(
            f"**{summary['cases']} invented plants** the checks had never seen (seeds {summary['seeds']}, {len(report.SECTORS)} sectors), "
            f"each with ten planted problems. Found **{summary['found']} of {summary['planted']} ({summary['found_share']:.1%})**; "
            f"**{summary['false_alarms']} findings on items with nothing planted** ({summary['false_alarms_per_case']:.2f} per plant). "
            f"The note classifier named the right reason of a stop in **{summary['note_classifier_accuracy']:.1%}** of "
            f"{summary['notes_scored']:,} notes.")
        by = pd.DataFrame(summary["by_check"]).T.reset_index().rename(columns={"index": "Check", "found": "Found", "planted": "Planted", "share": "Share"})
        st.dataframe(by, hide_index=True, column_config={"Share": st.column_config.NumberColumn(format="percent")})
        st.caption("Invented plants are a fair test of the arithmetic, not a proof on real data. The weakest spot is the index check "
                   "when the index barely moved, and a yield loss on a product too small for the money to clear the threshold.")
    else:
        st.caption("Run evaluate.py to produce the test numbers.")
