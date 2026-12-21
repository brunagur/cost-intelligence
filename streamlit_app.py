"""Cost Intelligence: where a factory loses money, and what to do first.

Run:  streamlit run streamlit_app.py
"""
import sys
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Cost Intelligence", page_icon=":material/query_stats:", layout="wide")


def drop_stale_modules():
    """After an update, load this folder's modules again.

    Streamlit reloads a changed module only while a browser is connected. On the hosted app an update
    often arrives with nobody on the page, and the next visitor would get the new screens on top of the
    old modules. The newest modification time of the code stands for the version: when it moves, every
    module of this folder leaves memory, and the cached results go with it.
    """
    here = Path(__file__).resolve().parent
    version = max(f.stat().st_mtime for f in [*here.glob("*.py"), *here.glob("app_pages/*.py")])
    if getattr(sys, "_cost_intelligence_version", None) == version:
        return
    for name in {f.stem for f in here.glob("*.py")}:
        sys.modules.pop(name, None)
    st.cache_data.clear()
    sys._cost_intelligence_version = version


drop_stale_modules()

st.html("""<style>
.stPrintBorderedColumn { background: #162032; box-shadow: 0 1px 2px rgba(0,0,0,.4), 0 10px 28px -16px rgba(0,0,0,.7); }
[data-testid="stVerticalBlock"], [data-testid="stHorizontalBlock"], [data-testid="stElementContainer"],
[data-testid="stLayoutWrapper"] { min-width: 0; }
[data-testid="stMarkdownContainer"] table { display: block; overflow-x: auto; max-width: 100%; }
[data-testid="stMetricValue"] { font-size: clamp(1.3rem, 6.5vw, 2.25rem); }
[data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"] li { font-size: 0.9rem; color: #B4BDCB; }
.stPrintBorderedColumn [data-testid="stVegaLiteChart"], .stPrintBorderedColumn [data-testid="stVegaLiteChart"] > div,
.stPrintBorderedColumn .vega-embed, .stPrintBorderedColumn .vega-embed canvas, .stPrintBorderedColumn .vega-embed svg
{ background: transparent !important; }
</style>""")

page = st.navigation(
    [
        st.Page("app_pages/start.py", title="How it works", icon=":material/info:", default=True),
        st.Page("app_pages/review.py", title="Review", icon=":material/query_stats:"),
        st.Page("app_pages/ask.py", title="Ask", icon=":material/forum:"),
    ],
    position="top",
)
page.run()
