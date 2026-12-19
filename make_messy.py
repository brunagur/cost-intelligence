"""Messy versions of a clean example, for testing the reader the way real exports test it.

Each variant takes the clean tables of a case and breaks their *shape* without changing their
*content*, so the checks must find the same planted problems in the messy file as in the clean one.

    python make_messy.py            writes every variant to tests/messy/ (for uploading by hand)

Variants:
    titled       title rows above the header, blank rows and columns, headers in synonyms with units,
                 numbers as text with separators and currency signs, months as "Mar 2025"
    hebrew       Hebrew sheet names and headers, months as 202503, dates day-first, yes/no as כן/לא,
                 events and tariff periods in Hebrew
    partial      no energy, machines, tariff or activity sheets, log sheet called "Downtime", no lines,
                 yields as percentages, names with stray spaces and case, duplicate rows, blank and
                 negative numbers, a few months that cannot be read
    flat_tariff  tariff without seasons, "Off peak" spelling, months as real dates, dates as Excel serials
    csv          the purchases table alone, as a CSV with ';' separators and European numbers (1.250,50)
    wrong        a shopping list: nothing the reader can use
"""
import io
import random
from pathlib import Path

import numpy as np
import pandas as pd

import make_data

HERE = Path(__file__).parent
OUT = HERE / "tests" / "messy"
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _book(sheets, titles=None, blank_cols=False):
    """An xlsx in memory. titles: rows written above the header of every sheet."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df = df.copy()
            if blank_cols:
                df.insert(1, " ", "")
                df["Unnamed: 99"] = np.nan
            start = 0
            if titles:
                pd.DataFrame(titles).to_excel(xw, sheet_name=name, index=False, header=False)
                start = len(titles) + 1
            df.to_excel(xw, sheet_name=name, index=False, startrow=start)
    buf.seek(0)
    buf.name = "messy.xlsx"
    return buf


def _text_number(x, money=False, rng=None):
    if pd.isna(x):
        return ""
    style = (rng or random).choice(["plain", "comma", "money", "space"])
    if style == "plain":
        return f"{x:.4f}".rstrip("0").rstrip(".")
    if style == "comma":
        return f"{x:,.4f}".rstrip("0").rstrip(".")
    if style == "money" and money:
        return f"${x:,.4f}"
    return f"{x:,.3f}".replace(",", " ").rstrip("0").rstrip(".")


def _month_name(m):
    y, mm = m.split("-")
    return f"{MONTH_NAMES[int(mm) - 1]} {y}"


def titled(case, seed=1):
    rng = random.Random(seed)
    t = {k: case[k].copy() for k in make_data.TABLES}
    t["production"]["month"] = t["production"]["month"].map(_month_name)
    t["purchases"]["month"] = t["purchases"]["month"].map(lambda m: f"{MONTH_NAMES[int(m[5:]) - 1]}-{m[2:4]}")
    t["energy"]["month"] = t["energy"]["month"].map(lambda m: f"{m[5:]}/{m[:4]}")
    for col in ["quantity_kg", "unit_price_usd"]:
        t["purchases"][col] = t["purchases"][col].map(lambda x: _text_number(x, money=(col == "unit_price_usd"), rng=rng))
    for col in ["material_kg_used", "energy_kwh", "labour_hours"]:
        t["production"][col] = t["production"][col].map(lambda x: _text_number(x, rng=rng))
    t["standards"]["std_yield"] = t["standards"]["std_yield"].map(lambda x: f"{x * 100:.1f}%")
    t["purchases"] = t["purchases"].rename(columns={"material": "Material ", "supplier": "Vendor", "quantity_kg": "Qty (kg)",
                                                    "unit_price_usd": "Unit Price (USD/kg)", "month": "Month / Year"})
    t["production"] = t["production"].rename(columns={"product": "Product Name", "units_good": "Good units", "units_started": "Started units",
                                                      "labour_hours": "Labor hours", "labour_rate_usd": "Labor rate (USD)"})
    t["log"] = t["log"].rename(columns={"note": "Remarks", "minutes": "Duration (min)", "scrap_kg": "Waste kg", "event": "Event type"})
    t["machines"] = t["machines"].rename(columns={"machine_group": "Equipment", "can_shift_hours": "Flexible?"})
    t["lines"] = t["lines"].rename(columns={"fixed_cost_per_hour_usd": "Cost per hour"})
    t["activity"] = t["activity"].rename(columns={"units_sold": "Volume", "unit_price_usd": "Selling price", "qc_tests": "QC"})
    sheets = {"Standards": t["standards"], "Production ": t["production"], "PURCHASES": t["purchases"], "Materials": t["materials"],
              "Energy": t["energy"], "Machines": t["machines"], "Tariff": t["tariff"], "Overhead": t["overhead"],
              "Activity": t["activity"], "Log": t["log"], "Lines": t["lines"]}
    titles = [[f"{case['company']} - cost export", "", ""], ["Generated 2026-01-05 by the ERP", "", ""], ["", "", ""]]
    return _book(sheets, titles=titles, blank_cols=True)


def hebrew(case, seed=2):
    t = {k: case[k].copy() for k in make_data.TABLES}
    t["purchases"]["month"] = t["purchases"]["month"].map(lambda m: int(m.replace("-", "")))
    t["production"]["month"] = t["production"]["month"].map(lambda m: int(m.replace("-", "")))
    t["log"]["date"] = pd.to_datetime(t["log"]["date"]).dt.strftime("%d/%m/%Y")
    t["machines"]["can_shift_hours"] = t["machines"]["can_shift_hours"].map({"yes": "כן", "no": "לא"})
    t["log"]["event"] = t["log"]["event"].map({"Downtime": "השבתה", "Scrap": "פסולת"})
    per = {"Peak": "פסגה", "Shoulder": "גבע", "Off-peak": "שפל", "No production": "ללא ייצור"}
    t["energy"]["period"] = t["energy"]["period"].map(per)
    t["tariff"]["period"] = t["tariff"]["period"].map(per)
    t["tariff"]["season"] = t["tariff"]["season"].map(lambda s: {"S": "קיץ", "W": "חורף", "T": "מעבר"}[s[0]])
    t["purchases"] = t["purchases"].rename(columns={"month": "חודש", "material": "חומר גלם", "supplier": "ספק", "quantity_kg": "כמות",
                                                    "unit_price_usd": "מחיר"})
    t["log"] = t["log"].rename(columns={"date": "תאריך", "line": "קו", "product": "מוצר", "event": "אירוע", "minutes": "דקות",
                                        "scrap_kg": "פסולת", "note": "הערות"})
    t["machines"] = t["machines"].rename(columns={"machine_group": "מכונה", "can_shift_hours": "גמיש"})
    sheets = {"תקנים": t["standards"], "ייצור": t["production"], "רכש": t["purchases"], "חומרים": t["materials"], "אנרגיה": t["energy"],
              "מכונות": t["machines"], "תעריף": t["tariff"], "עקיפות": t["overhead"], "פעילות": t["activity"], "יומן": t["log"],
              "קווים": t["lines"]}
    return _book(sheets)


def partial(case, seed=3):
    rng = np.random.default_rng(seed)
    t = {k: case[k].copy() for k in ["standards", "production", "purchases", "materials", "overhead", "log"]}
    t["standards"]["std_yield"] = (t["standards"]["std_yield"] * 100).round(1)
    prod = t["production"]
    prod["product"] = [p.upper() if i % 3 == 0 else (p + "  " if i % 3 == 1 else p) for i, p in enumerate(prod["product"])]
    prod = pd.concat([prod, prod.sample(5, random_state=1)], ignore_index=True)          # duplicates
    junk = prod.sample(4, random_state=2).copy()
    junk["month"] = "??"                                                                 # unreadable months
    bad = prod.sample(3, random_state=3).copy()
    bad["units_good"] = ["", "n/a", -5]                                                  # blanks and a negative
    t["production"] = pd.concat([prod, junk, bad], ignore_index=True)
    t["purchases"]["supplier"] = t["purchases"]["supplier"].str.lower()
    t["log"]["line"] = t["log"]["line"].str.upper()
    sheets = {"standards": t["standards"], "production": t["production"], "purchases": t["purchases"], "materials": t["materials"],
              "overhead": t["overhead"], "Downtime": t["log"], "Notes": pd.DataFrame({"a": ["free text", "nothing useful"]})}
    return _book(sheets, titles=[["Plant export", ""]])


def flat_tariff(case, seed=4):
    t = {k: case[k].copy() for k in make_data.TABLES}
    t["tariff"] = t["tariff"][t["tariff"]["season"].str.startswith("Transition")].drop(columns="season")
    t["tariff"]["period"] = t["tariff"]["period"].replace({"Off-peak": "Off peak"})
    t["energy"]["period"] = t["energy"]["period"].replace({"Off-peak": "off peak", "No production": "Idle"})
    t["energy"]["month"] = pd.to_datetime(t["energy"]["month"] + "-01")
    t["production"]["month"] = pd.to_datetime(t["production"]["month"] + "-15")
    t["log"]["date"] = (pd.to_datetime(t["log"]["date"]) - pd.Timestamp("1899-12-30")).dt.days      # Excel serials
    return _book({k: t[k] for k in make_data.TABLES})


def csv_purchases(case, seed=5):
    p = case["purchases"].copy()
    p["quantity_kg"] = p["quantity_kg"].map(lambda x: f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    p["unit_price_usd"] = p["unit_price_usd"].map(lambda x: f"{x:.4f}".replace(".", ","))
    p["month"] = p["month"].map(lambda m: f"01.{m[5:]}.{m[:4]}")
    text = p.to_csv(index=False, sep=";")
    buf = io.BytesIO(text.encode("utf-8-sig"))
    buf.name = "purchases_export.csv"
    return buf


def wrong(case=None, seed=6):
    df = pd.DataFrame({"Item": ["Milk", "Bread", "Eggs"], "Qty": [2, 1, 12], "Shop": ["Corner", "Corner", "Market"]})
    return _book({"Shopping": df})


VARIANTS = {"titled": titled, "hebrew": hebrew, "partial": partial, "flat_tariff": flat_tariff, "csv": csv_purchases, "wrong": wrong}
# which checks each variant can still support (the others are skipped by design)
EXPECTED_SKIPPED = {"titled": [], "hebrew": [], "flat_tariff": [], "wrong": None,
                    "partial": ["Energy by hour", "Hidden-loss products"],
                    "csv": ["Cost vs standard", "Energy by hour", "Hidden-loss products", "Downtime and scrap"]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    case = make_data.build_case("food", 2027)
    for name, fn in VARIANTS.items():
        buf = fn(case)
        ext = ".csv" if name == "csv" else ".xlsx"
        (OUT / f"{name}{ext}").write_bytes(buf.getvalue())
        print("wrote", OUT / f"{name}{ext}")


if __name__ == "__main__":
    main()
