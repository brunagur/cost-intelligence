"""Start screen: what the tool does, the three example plants, and the way in with your own workbook."""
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
    "Where a factory loses money, and what to do first. Five checks read a year of the plant's own tables and "
    "return one list of savings, largest first, with an owner and a first step for each.",
    ["Any sector: the checks do not care what the plant makes", "Every dollar counted once", "Arithmetic first, AI only writes",
     f"Measured on {SUMMARY['cases']} plants it had never seen" if SUMMARY else "Measured on plants it had never seen"]))

# ---- the examples ----
st.subheader("See it on an example plant")
cols = st.columns(3, border=True)
for col, (sector, label) in zip(cols, report.SECTORS.items()):
    review = report.example_review(sector)
    size = report.plant_size(review["case"])
    with col:
        st.markdown(f"**{label}**")
        st.caption(report.md(review["case"]["what"]).capitalize())
        st.metric("Savings found", report.money(review["totals"]["total"]) + " / year",
                  f"{review['totals']['cash_count']} actions", delta_color="off")
        st.caption(f"Invented company · {size['products']} products · {size['lines']} lines · "
                   f"{size['months']} months · direct cost {report.money(size['direct'])}")
        if st.button("Open the review", key=f"open_{sector}", type="primary", icon=":material/arrow_forward:",
                     icon_position="right", width="stretch"):
            open_example(sector)

# ---- the five checks ----
st.subheader("The five checks")
rows = [st.columns(3, border=True), st.columns(2, border=True)]
cells = rows[0] + rows[1]
for cell, check in zip(cells, report.CHECKS):
    with cell:
        st.markdown(f"<span style='color:{report.COLOR[check]};font-weight:600'>{check}</span>", unsafe_allow_html=True)
        st.write(report.ONE_LINE[check])

# ---- your own plant ----
st.subheader("Try it with your own plant")
left, right = st.columns([3, 2], border=True)
with left:
    st.write("Upload one Excel workbook laid out like the template: one sheet per table (standards, production, "
             "purchases, energy, machines, tariff, overhead, activity, log, lines). A sheet that is missing only switches "
             "off the checks that need it. Nothing is stored: the file lives in this browser session and is gone when you close it.")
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
    st.caption("Real exports are rarely tidy. The reader copes with title rows above the header, renamed or Hebrew columns, "
               "numbers typed as text, months in any shape, yes/no in any language, names that differ only by case, "
               "duplicate rows and missing sheets, and reports every repair it made.")
    with st.container(horizontal=True, vertical_alignment="center"):
        variant = st.selectbox("Messy export", list(MESSY.keys()), label_visibility="collapsed", key="messy_variant")
        if st.button("Try a messy export", icon=":material/science:", key="messy_go"):
            with st.spinner("Breaking the food example on purpose, then reading it back..."):
                case = reader.read_upload(MESSY[variant](make_data.build_case("food", report.SEEDS["food"])))
            st.session_state["source"] = ("upload", case)
            st.switch_page(REVIEW_PAGE)
with right:
    st.markdown("**The template**")
    st.write("The example files are the template. Download one, replace the numbers with yours, keep the sheet and column names.")
    for sector, label in report.SECTORS.items():
        st.download_button(f"{label} example (.xlsx)", report.example_file(sector), file_name=f"cost_intelligence_{sector}_example.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/download:",
                           key=f"dl_{sector}")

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
