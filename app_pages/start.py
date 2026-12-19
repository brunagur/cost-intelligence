"""Start screen: what the tool does in one look, the three example plants, and the way in with your own workbook."""
import streamlit as st

import make_data
import make_messy
import reader
import report

REVIEW_PAGE = "app_pages/review.py"
SUMMARY = report.test_summary()
MESSY = {"Title rows, renamed columns, numbers as text, months as 'Mar 2025'": make_messy.titled,
         "Hebrew sheet names and headers, months as 202503, day-first dates": make_messy.hebrew,
         "Four sheets missing, yields as %, duplicates, blanks, stray spaces": make_messy.partial,
         "Tariff without seasons, real dates, Excel serial dates": make_messy.flat_tariff,
         "Only the purchases table, as a CSV with ';' and 1.250,50 numbers": make_messy.csv_purchases}


def show_notes(case):
    """What the reader repaired or could not use, in one quiet box."""
    if case["notes"]:
        with st.expander(f"What the reader did with the file ({len(case['notes'])} notes)", expanded=bool(case["skipped"])):
            st.markdown("\n".join(f"- {n}" for n in case["notes"]))


def open_example(sector):
    st.session_state["source"] = ("example", sector)
    st.switch_page(REVIEW_PAGE)


st.html(report.hero_html(
    "Cost Intelligence",
    "Where a factory loses money, and what to do first.",
    ["Any sector", "Every dollar counted once", "Arithmetic first, AI only writes",
     f"Tested on {SUMMARY['cases']} plants, {SUMMARY['found_share']:.0%} of planted problems found" if SUMMARY else "Tested on invented plants"]))

# ---- how it works, in three steps ----
steps = st.columns(3, border=True)
for col, (icon, title, text) in zip(steps, [
        (":material/upload_file:", "1 · A year of the plant's tables", "Standards, production, purchases, energy, overhead, stop log."),
        (":material/fact_check:", "2 · Five checks run", "Plain arithmetic against references the plant already has. No forecast, no model."),
        (":material/checklist:", "3 · One list of savings", "Largest first, each with an owner, a confidence and a first step.")]):
    with col:
        st.markdown(f"#### {icon} {title}")
        st.caption(text)

# ---- the examples ----
st.subheader("See it on an example plant")
cols = st.columns(3, border=True)
for col, (sector, label) in zip(cols, report.SECTORS.items()):
    review = report.example_review(sector)
    size = report.plant_size(review["case"])
    totals = review["totals"]
    with col:
        st.markdown(f"**{label}** &nbsp; <span style='color:{report.MUTED};font-size:.85rem'>{report.md(review['case']['what']).capitalize()}</span>",
                    unsafe_allow_html=True)
        st.metric("Savings found", report.money(totals["total"]) + " / year",
                  f"{totals['cash_count']} actions · {totals['total'] / size['direct']:.1%} of direct cost", delta_color="off", delta_arrow="off")
        st.html(report.split_bar_html(totals["by_check"]))
        if st.button("Open the review", key=f"open_{sector}", type="primary", icon=":material/arrow_forward:",
                     icon_position="right", width="stretch"):
            open_example(sector)
st.html(report.legend_html())

# ---- the five checks ----
st.subheader("The five checks")
cells = st.columns(5, border=True)
for cell, check in zip(cells, report.CHECKS):
    with cell:
        st.markdown(f"## {report.ICON[check]}")
        st.markdown(f"<span style='color:{report.COLOR[check]};font-weight:600'>{check}</span>", unsafe_allow_html=True)
        st.caption(report.QUESTION[check])

# ---- your own plant ----
st.subheader("Try it with your own plant")
left, right = st.columns([3, 2], border=True)
with left:
    st.markdown("**Upload the workbook** · one sheet per table, like the template. A missing sheet only switches off its checks. "
                "Nothing is stored.")
    files = st.file_uploader("Workbook (.xlsx) or CSV files", type=["xlsx", "xls", "csv"], accept_multiple_files=True,
                             label_visibility="collapsed")
    if files:
        with st.spinner("Reading the file..."):
            try:
                case = reader.read_upload(files)
            except Exception as error:
                st.error(f"Could not read the file: {error}")
                case = None
        if case is not None:
            show_notes(case)
            if st.button("Run the checks", type="primary", icon=":material/play_arrow:"):
                st.session_state["source"] = ("upload", case)
                st.switch_page(REVIEW_PAGE)
    st.caption("Messy exports are fine: title rows, renamed or Hebrew headers, numbers as text, any month format, "
               "duplicates, missing sheets. Every repair is reported.")
    with st.container(horizontal=True, vertical_alignment="center"):
        variant = st.selectbox("Messy export", list(MESSY.keys()), label_visibility="collapsed", key="messy_variant")
        if st.button("Try a messy export", icon=":material/science:", key="messy_go"):
            with st.spinner("Breaking the food example on purpose, then reading it back..."):
                case = reader.read_upload(MESSY[variant](make_data.build_case("food", report.SEEDS["food"])))
            st.session_state["source"] = ("upload", case)
            st.switch_page(REVIEW_PAGE)
with right:
    st.markdown("**The template** · download an example, replace the numbers, keep the sheet and column names.")
    for sector, label in report.SECTORS.items():
        st.download_button(f"{label} example (.xlsx)", report.example_file(sector), file_name=f"cost_intelligence_{sector}_example.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/download:",
                           key=f"dl_{sector}", width="stretch")

# ---- what the numbers rest on ----
with st.expander("What the numbers rest on"):
    st.markdown(f"""
- **The arithmetic is plain.** Every amount is a difference between what was paid and a reference the plant already has:
  its standard cost, the best price it paid another supplier, last year's relation to a public index, its own tariff,
  its own overhead pools. No forecast, no model.
- **Market prices are real.** The public index of a material comes from the World Bank Commodity Price Data (the Pink Sheet),
  monthly, in US dollars. The time-of-use tariff of the examples follows the structure of a seasonal three-period tariff;
  its rates are illustrative and a plant uploads its own.
- **Money is counted once.** A material price above standard and a purchase above the market are the same money, so when
  check 2 has a finding for the material, check 1's price findings are shown but not added. Scrap sits inside the material
  usage of check 1. Downtime is capacity, not cash, and stays out of the total. Energy price and labour rate move with the
  market and the wage agreement; they are shown with low confidence and kept out.
- **Thresholds.** A finding needs at least ${report.checks.MIN_AMOUNT:,} a year and, for the standard-cost check,
  {report.checks.MIN_SHARE:.0%} of the standard cost of that element; a flexible load is expected to keep peak hours near
  {report.checks.PEAK_TARGET['Peak']:.0%}; equipment is "left on" above {report.checks.IDLE_RATIO:.0%} of its running power;
  one cause of downtime counts as dominant above {report.checks.DOMINANT_CAUSE:.0%}; a scrap month counts as a spike above
  {report.checks.SCRAP_SPIKE:.0f}× the usual.
- **How it was measured.** {SUMMARY['cases'] if SUMMARY else 'Invented'} invented plants the checks had never seen, each with ten
  planted problems, found {f"{SUMMARY['found_share']:.1%}" if SUMMARY else '…'} of them: see the test numbers on the review page of any example.
- **What AI does here.** The operators' notes are read by a keyword classifier (measured against the true reasons), and the
  memo is written by a language model from numbered facts it is not allowed to change; the numbers never come from the AI.
""")
