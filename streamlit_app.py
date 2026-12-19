"""Cost Intelligence: where a factory loses money, and what to do first.

Run:  streamlit run streamlit_app.py
"""
import streamlit as st

st.set_page_config(page_title="Cost Intelligence", page_icon=":material/query_stats:", layout="wide")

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
