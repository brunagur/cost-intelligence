"""Reads a visitor's workbook into the tables the checks use. Nothing is written to disk.

The workbook follows the template (the example file of any sector, downloadable on the start page):
one sheet per table. Real exports are rarely that tidy, so the reader also copes with:

* title rows above the header, blank rows and blank columns, exact duplicate rows;
* sheet names and column names written differently (case, spaces, synonyms, Hebrew headers), and a
  sheet with the right columns under any name at all;
* numbers typed as text ("1,250.50", "$1 250", "12%", "(300)" for a negative, "n/a" for nothing);
* months in many shapes (2025-03, 03/2025, Mar 2025, March-25, 202503, a real date, an Excel serial);
* dates day-first or month-first, decided from the data itself;
* yields given as 96 instead of 0.96; yes/no columns written y/n, true/false, 1/0, כן/לא;
* product, material, line and supplier names that differ between sheets only by case or spacing;
* a CSV instead of a workbook (one table), or several files at once.

A sheet that is missing, or that has no usable rows, only switches off the checks that need it; the
review says which. Every repair is reported in `notes`, so the visitor sees what was assumed.
"""
import io
import re

import numpy as np
import pandas as pd

import make_data

SHEETS = {
    "standards": ["product", "line", "material", "material_kg_per_unit", "energy_kwh_per_unit", "labour_hours_per_unit",
                  "std_yield", "std_material_price_usd_kg", "std_energy_price_usd_kwh", "std_labour_rate_usd"],
    "production": ["month", "product", "units_started", "units_good", "material_kg_used", "material_price_paid_usd_kg",
                   "energy_kwh", "energy_price_usd_kwh", "labour_hours", "labour_rate_usd"],
    "purchases": ["month", "material", "supplier", "quantity_kg", "unit_price_usd"],
    "materials": ["material", "market_index"],
    "energy": ["month", "machine_group", "period", "hours", "kwh"],
    "machines": ["machine_group", "can_shift_hours"],
    "tariff": ["period", "usd_per_kwh"],
    "overhead": ["pool", "driver", "annual_cost_usd"],
    "activity": ["product", "unit_price_usd", "units_sold", "setups", "qc_tests", "batches", "machine_hours"],
    "log": ["date", "line", "product", "event", "minutes", "scrap_kg", "note"],
    "lines": ["line", "fixed_cost_per_hour_usd"],
}
OPTIONAL_COLUMNS = {"production": {"planned_units": 0, "packaging_and_other_usd": 0.0},
                    "standards": {"family": "", "unit_price_usd": 0.0, "units_per_month": 0},
                    "machines": {"line": "", "note": ""}, "materials": {"std_price_usd_kg": 0.0},
                    "tariff": {"season": ""}}
TEXT_COLUMNS = {"product", "line", "material", "supplier", "machine_group", "period", "season", "pool", "driver",
                "event", "note", "can_shift_hours", "market_index", "family", "month", "date"}
NAME_COLUMNS = ["product", "material", "line", "supplier", "machine_group"]     # harmonised across sheets
SHEET_NAMES = {"standard": "standards", "std": "standards", "bom": "standards", "recipes": "standards", "recipe": "standards",
               "prod": "production", "output": "production", "actuals": "production", "actual": "production",
               "purchase": "purchases", "po": "purchases", "buying": "purchases", "procurement": "purchases", "spend": "purchases",
               "material": "materials", "indices": "materials", "index": "materials",
               "electricity": "energy", "power": "energy", "kwh": "energy",
               "machine": "machines", "equipment": "machines", "assets": "machines",
               "tariffs": "tariff", "rates": "tariff", "electricity_tariff": "tariff", "tou": "tariff",
               "overheads": "overhead", "indirect": "overhead", "pools": "overhead",
               "sales": "activity", "abc": "activity", "drivers": "activity",
               "downtime": "log", "events": "log", "stoppages": "log", "stops": "log", "shift_log": "log", "journal": "log",
               "line": "lines", "line_cost": "lines"}
SYNONYMS = {"sku": "product", "item": "product", "product_name": "product", "product_code": "product", "article": "product",
            "period_month": "month", "yyyymm": "month", "month_year": "month", "year_month": "month", "mes": "month",
            "qty_kg": "quantity_kg", "quantity": "quantity_kg", "qty": "quantity_kg", "kg": "quantity_kg", "kg_bought": "quantity_kg",
            "price_usd": "unit_price_usd", "unit_price": "unit_price_usd", "price_per_kg": "unit_price_usd", "price": "unit_price_usd",
            "usd_per_kg": "unit_price_usd", "selling_price": "unit_price_usd", "sales_price_usd": "unit_price_usd",
            "vendor": "supplier", "supplier_name": "supplier", "machine": "machine_group", "equipment": "machine_group",
            "asset": "machine_group", "group": "machine_group", "kwh_used": "kwh", "energy_kwh_used": "kwh", "consumption_kwh": "kwh",
            "tariff_period": "period", "time_band": "period", "band": "period", "rate_usd_per_kwh": "usd_per_kwh",
            "usd_kwh": "usd_per_kwh", "rate": "usd_per_kwh", "price_usd_per_kwh": "usd_per_kwh", "tariff_usd_per_kwh": "usd_per_kwh",
            "flexible": "can_shift_hours", "shiftable": "can_shift_hours", "can_shift": "can_shift_hours", "movable": "can_shift_hours",
            "comment": "note", "remarks": "note", "remark": "note", "reason_text": "note", "notes": "note", "description": "note",
            "duration_min": "minutes", "duration": "minutes", "min": "minutes", "downtime_minutes": "minutes", "minutes_lost": "minutes",
            "scrap": "scrap_kg", "waste_kg": "scrap_kg", "waste": "scrap_kg", "rejects_kg": "scrap_kg",
            "units": "units_sold", "volume": "units_sold", "sold": "units_sold", "sales_units": "units_sold",
            "good_units": "units_good", "good": "units_good", "output_units": "units_good", "units_produced": "units_good",
            "started_units": "units_started", "started": "units_started", "input_units": "units_started",
            "labor_hours": "labour_hours", "labor_rate_usd": "labour_rate_usd", "labor_hours_per_unit": "labour_hours_per_unit",
            "labour_rate": "labour_rate_usd", "labor_rate": "labour_rate_usd", "std_labor_rate_usd": "std_labour_rate_usd",
            "std_labour_rate": "std_labour_rate_usd", "hours_per_unit": "labour_hours_per_unit",
            "index": "market_index", "public_index": "market_index", "benchmark": "market_index", "commodity": "market_index",
            "cost_per_hour": "fixed_cost_per_hour_usd", "line_cost_per_hour": "fixed_cost_per_hour_usd", "usd_per_hour": "fixed_cost_per_hour_usd",
            "fixed_cost_per_hour": "fixed_cost_per_hour_usd", "hourly_cost_usd": "fixed_cost_per_hour_usd",
            "yield": "std_yield", "standard_yield": "std_yield", "std_yield_pct": "std_yield",
            "std_material_price": "std_material_price_usd_kg", "standard_material_price_usd_kg": "std_material_price_usd_kg",
            "std_energy_price": "std_energy_price_usd_kwh", "material_price_usd_kg": "material_price_paid_usd_kg",
            "material_price_paid": "material_price_paid_usd_kg", "price_paid_usd_kg": "material_price_paid_usd_kg",
            "kg_used": "material_kg_used", "material_used_kg": "material_kg_used", "kwh_per_unit": "energy_kwh_per_unit",
            "kg_per_unit": "material_kg_per_unit", "energy_price": "energy_price_usd_kwh", "labour_rate_paid_usd": "labour_rate_usd",
            "setup": "setups", "setups_count": "setups", "changeovers": "setups", "qc": "qc_tests", "tests": "qc_tests",
            "quality_tests": "qc_tests", "batch": "batches", "batch_count": "batches", "lots": "batches",
            "machine_hrs": "machine_hours", "run_hours": "machine_hours", "cost_pool": "pool", "overhead_pool": "pool",
            "cost_driver": "driver", "annual_cost": "annual_cost_usd", "cost_usd": "annual_cost_usd", "yearly_cost_usd": "annual_cost_usd",
            "event_type": "event", "type": "event", "day": "date", "shift_date": "date", "timestamp": "date",
            # Hebrew headers
            "מוצר": "product", "מוצרים": "product", "מקט": "product", "חודש": "month", "תאריך": "date", "קו": "line", "קו_ייצור": "line",
            "חומר": "material", "חומר_גלם": "material", "ספק": "supplier", "כמות": "quantity_kg", "כמות_קג": "quantity_kg",
            "מחיר": "unit_price_usd", "מחיר_ליחידה": "unit_price_usd", "הערה": "note", "הערות": "note", "דקות": "minutes",
            "פסולת": "scrap_kg", "אירוע": "event", "מכונה": "machine_group", "קבוצת_מכונות": "machine_group", "תקופה": "period",
            "שעות": "hours", "תעריף": "usd_per_kwh", "עונה": "season", "יחידות_שנמכרו": "units_sold", "יחידות_טובות": "units_good",
            "יחידות_שהתחילו": "units_started", "שעות_עבודה": "labour_hours", "תפוקה": "std_yield", "גמיש": "can_shift_hours"}
NEEDS = {"Cost vs standard": ["standards", "production"], "Purchases vs market": ["purchases"],
         "Energy by hour": ["energy", "machines", "tariff"], "Hidden-loss products": ["production", "activity", "overhead"],
         "Downtime and scrap": ["log", "lines", "standards"]}
PERIODS = {"peak": "Peak", "shoulder": "Shoulder", "mid": "Shoulder", "offpeak": "Off-peak", "off": "Off-peak", "night": "Off-peak",
           "low": "Off-peak", "noproduction": "No production", "idle": "No production", "standby": "No production",
           "none": "No production", "stopped": "No production", "ללאייצור": "No production", "מושבת": "No production",
           "פסגה": "Peak", "גבע": "Shoulder", "שפל": "Off-peak"}
SEASONS = {"summer": "Summer (Jun-Sep)", "winter": "Winter (Dec-Feb)", "transition": "Transition (Mar-May, Oct-Nov)",
           "spring": "Transition (Mar-May, Oct-Nov)", "autumn": "Transition (Mar-May, Oct-Nov)", "fall": "Transition (Mar-May, Oct-Nov)",
           "קיץ": "Summer (Jun-Sep)", "חורף": "Winter (Dec-Feb)", "מעבר": "Transition (Mar-May, Oct-Nov)"}
YES = {"yes", "y", "true", "1", "1.0", "x", "flexible", "כן"}
NO = {"no", "n", "false", "0", "0.0", "", "fixed", "לא", "nan", "none"}
EVENTS = {"downtime": "Downtime", "stop": "Downtime", "stoppage": "Downtime", "down": "Downtime", "breakdown": "Downtime",
          "השבתה": "Downtime", "עצירה": "Downtime", "scrap": "Scrap", "waste": "Scrap", "reject": "Scrap", "rejects": "Scrap", "פסולת": "Scrap"}
DRIVERS = {"setup": "setups", "setups": "setups", "changeover": "setups", "changeovers": "setups", "qc": "qc_tests", "qc_tests": "qc_tests",
           "tests": "qc_tests", "test": "qc_tests", "quality": "qc_tests", "batch": "batches", "batches": "batches", "lots": "batches",
           "machine_hours": "machine_hours", "hours": "machine_hours", "machine": "machine_hours", "run_hours": "machine_hours"}
MONTHS = {m.lower(): i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS.update({"sept": 9, "january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8, "september": 9,
               "october": 10, "november": 11, "december": 12})
MISSING = {"", "-", "—", "–", "n/a", "na", "nan", "none", "null", "#n/a", "#ref!", "#value!", "#div/0!", "?", "tbd"}
MAX_HEADER_ROW = 25
KNOWN = {c for cols in SHEETS.values() for c in cols} | {c for cols in OPTIONAL_COLUMNS.values() for c in cols}


def _norm(name):
    name = str(name).strip().lower()
    name = re.sub(r"\(.*?\)", " ", name)                     # units in brackets: "price (usd/kg)"
    name = re.sub(r"[^a-z0-9\u0590-\u05ff]+", "_", name).strip("_")
    if name in KNOWN or name in SYNONYMS:
        return SYNONYMS.get(name, name)
    stripped = re.sub(r"_(usd|kg|kwh|hours|h|units|pct|percent|number|no)$", "", name)
    return SYNONYMS.get(stripped, name)


def _sheet_key(name):
    key = re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")
    key = re.sub(r"^(tbl|table|sheet|data)_", "", key)
    return SHEET_NAMES.get(key, key)


def _number(value):
    """A float from whatever a spreadsheet cell may hold; NaN when it holds nothing numeric."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip().lower()
    if text in MISSING:
        return np.nan
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace("$", "").replace("₪", "").replace("€", "").replace("usd", "").replace("nis", "")
    text = text.replace("\u00a0", "").replace(" ", "").replace("'", "")
    percent = text.endswith("%")
    text = text.rstrip("%")
    # European style: 1.250.000 / 1.250,50 / 1,5 — but "142,213" is read the English way (142213)
    if (re.fullmatch(r"-?\d{1,3}(\.\d{3}){2,}", text) or re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", text)
            or re.fullmatch(r"-?\d+,\d{1,2}", text) or re.fullmatch(r"-?\d+,\d{4,}", text)):
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        x = float(text)
    except ValueError:
        return np.nan
    if percent:
        x /= 100
    return -x if negative else x


def _month(value):
    """'YYYY-MM' from a month cell in any common shape; None when it cannot be read."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, (pd.Timestamp, np.datetime64)):
        return pd.Timestamp(value).strftime("%Y-%m")
    if hasattr(value, "year") and hasattr(value, "month"):
        return f"{value.year:04d}-{value.month:02d}"
    if isinstance(value, (int, float, np.integer, np.floating)):
        v = int(value)
        if 190001 <= v <= 210012 and 1 <= v % 100 <= 12:                      # 202503
            return f"{v // 100:04d}-{v % 100:02d}"
        if 20000 <= v <= 80000:                                                # an Excel serial date
            return (pd.Timestamp("1899-12-30") + pd.Timedelta(days=v)).strftime("%Y-%m")
        return None
    text = str(value).strip().lower().replace("\u00a0", " ")
    if text in MISSING:
        return None
    m = re.fullmatch(r"(\d{4})[-/. ]?(\d{1,2})", text)                           # 2025-03, 2025/3, 202503
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{1,2})[-/. ](\d{4})", text)                            # 03/2025
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"([a-z]{3,9})[-/. ',]*(\d{2}|\d{4})", text)                # Mar 2025, March-25, mar'25
    if m and m.group(1) in MONTHS:
        year = int(m.group(2)); year = year + 2000 if year < 100 else year
        return f"{year:04d}-{MONTHS[m.group(1)]:02d}"
    m = re.fullmatch(r"(\d{2}|\d{4})[-/. ]*([a-z]{3,9})", text)                  # 2025-Mar
    if m and m.group(2) in MONTHS:
        year = int(m.group(1)); year = year + 2000 if year < 100 else year
        return f"{year:04d}-{MONTHS[m.group(2)]:02d}"
    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text)                # 01/03/2025: a day of the month
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        month = b if a > 12 or (b <= 12 and a <= 12) else a                    # day-first unless impossible
        return f"{int(m.group(3)):04d}-{month:02d}" if 1 <= month <= 12 else None
    try:
        return pd.Timestamp(text).strftime("%Y-%m")
    except (ValueError, TypeError):
        return None


def _dates(series):
    """Dates as 'YYYY-MM-DD', deciding day-first from the data (any first part above 12 means day-first)."""
    raw = series.copy()
    numeric = pd.to_numeric(raw, errors="coerce")
    out = pd.Series([pd.NaT] * len(raw), index=raw.index, dtype="datetime64[ns]")
    serial = numeric.between(20000, 80000)
    out[serial] = pd.Timestamp("1899-12-30") + pd.to_timedelta(numeric[serial], unit="D")
    rest = raw[~serial]
    texts = rest.astype(str).str.strip()
    firsts = texts.str.extract(r"^(\d{1,2})[-/.]\d{1,2}[-/.]\d{2,4}")[0].dropna().astype(int)
    dayfirst = bool(len(firsts)) and (firsts > 12).any()
    parsed = pd.to_datetime(texts, errors="coerce", dayfirst=dayfirst, format="mixed")
    out[~serial] = parsed
    return out.dt.strftime("%Y-%m-%d")


def _find_header(raw, required):
    """The index of the header row: the row whose cells name the most required columns."""
    best, best_hits = 0, -1
    for i in range(min(MAX_HEADER_ROW, len(raw))):
        names = {_norm(v) for v in raw.iloc[i].tolist() if not (isinstance(v, float) and np.isnan(v))}
        hits = len(names & set(required))
        if hits > best_hits:
            best, best_hits = i, hits
        if hits == len(required):
            break
    return best, best_hits


def _frame(raw, required):
    """A frame with normalised column names from a raw sheet (header row found, blanks dropped)."""
    header, hits = _find_header(raw, required)
    if hits <= 0:
        return None, 0
    df = raw.iloc[header + 1:].copy()
    df.columns = [_norm(c) for c in raw.iloc[header].tolist()]
    df = df.loc[:, [c for c in df.columns if c and not str(c).startswith("unnamed")]]
    df = df.loc[:, ~pd.Index(df.columns).duplicated()]
    df = df.dropna(how="all").dropna(axis=1, how="all")
    return df.reset_index(drop=True), hits


def _load(file):
    """{sheet name: raw frame without header} from one uploaded file (xlsx, xls or csv)."""
    name = getattr(file, "name", str(file)).lower()
    if name.endswith(".csv") or name.endswith(".txt"):
        data = file.read() if hasattr(file, "read") else open(file, "rb").read()
        for encoding in ("utf-8-sig", "cp1255", "latin-1"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        sep = ";" if text.count(";") > text.count(",") else ("\t" if text.count("\t") > text.count(",") else ",")
        stem = re.sub(r"\.(csv|txt)$", "", name.split("/")[-1].split("\\")[-1])
        return {stem: pd.read_csv(io.StringIO(text), sep=sep, header=None, dtype=object, skip_blank_lines=False)}
    return pd.read_excel(file, sheet_name=None, header=None, dtype=object)


def read_upload(files):
    """A dict of tables (same keys as make_data.build_case) plus `notes`, `skipped`, `index_of`, `market`."""
    if not isinstance(files, (list, tuple)):
        files = [files]
    raw_sheets = {}
    for f in files:
        for name, raw in _load(f).items():
            raw_sheets[name] = raw
    if not raw_sheets:
        raise ValueError("the file has no sheets")
    case = {"sector": "upload", "company": "Your plant", "what": "the workbook you uploaded"}
    notes, used = [], set()
    # 1. match sheets by name, then any leftover sheet by its columns
    frames = {}
    for name, raw in raw_sheets.items():
        key = _sheet_key(name)
        if key in SHEETS and key not in frames:
            df, hits = _frame(raw, SHEETS[key])
            if df is not None:
                frames[key] = (df, name); used.add(name)
    for name, raw in raw_sheets.items():
        if name in used:
            continue
        scores = []
        for key, required in SHEETS.items():
            if key in frames:
                continue
            df, hits = _frame(raw, required)
            if df is not None:
                scores.append((hits / len(required), -len(required), key, df))
        if scores:
            score, _, key, df = max(scores, key=lambda s: (s[0], s[1]))
            if score >= 0.6:
                frames[key] = (df, name); used.add(name)
                notes.append(f"Sheet '{name}' was read as '{key}' from its columns.")
    for name in raw_sheets:
        if name not in used:
            notes.append(f"Sheet '{name}' was not recognised and was ignored.")
    # 2. clean each table
    for sheet, required in SHEETS.items():
        if sheet not in frames:
            notes.append(f"No '{sheet}' sheet.")
            continue
        df, name = frames[sheet]
        missing = [c for c in required if c not in df.columns]
        if missing:
            notes.append(f"Sheet '{name}' is missing the columns {missing}; it was not used.")
            continue
        before = len(df)
        for col, default in OPTIONAL_COLUMNS.get(sheet, {}).items():
            if col not in df.columns:
                df[col] = default
        for col in df.columns:
            if col in TEXT_COLUMNS:
                df[col] = df[col].map(lambda v: "" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v))
                df[col] = df[col].str.replace("\u00a0", " ").str.strip().str.replace(r"\s+", " ", regex=True)
            elif col in required or col in OPTIONAL_COLUMNS.get(sheet, {}):
                df[col] = df[col].map(_number)
        if "month" in df.columns:
            df["month"] = df["month"].map(lambda v: _month(v) or "")
            bad = (df["month"] == "").sum()
            df = df[df["month"] != ""]
            if bad:
                notes.append(f"'{name}': {bad} rows had a month that could not be read and were dropped.")
        if "date" in df.columns:
            df["date"] = _dates(df["date"])
            bad = df["date"].isna().sum()
            df = df.dropna(subset=["date"])
            if bad:
                notes.append(f"'{name}': {bad} rows had a date that could not be read and were dropped.")
        # the number columns the check cannot do without
        numeric_required = [c for c in required if c not in TEXT_COLUMNS]
        if numeric_required:
            empty = df[numeric_required].isna().all(axis=1)
            df = df[~empty]
            if sheet != "log":
                key_numbers = df[numeric_required].isna().any(axis=1)
                if key_numbers.any():
                    notes.append(f"'{name}': {int(key_numbers.sum())} rows had blank or unreadable numbers and were dropped.")
                    df = df[~key_numbers]
                negative = (df[numeric_required] < 0).any(axis=1)
                if negative.any():
                    notes.append(f"'{name}': {int(negative.sum())} rows with negative numbers were dropped.")
                    df = df[~negative]
            else:
                df[numeric_required] = df[numeric_required].fillna(0.0).clip(lower=0)
        dupes = df.duplicated().sum()
        if dupes:
            df = df.drop_duplicates()
            notes.append(f"'{name}': {int(dupes)} duplicate rows were removed.")
        # categories
        if sheet == "standards" and (df["std_yield"] > 1.5).any():
            df["std_yield"] = np.where(df["std_yield"] > 1.5, df["std_yield"] / 100, df["std_yield"])
            notes.append("Standard yields above 1.5 were read as percentages (96 → 0.96).")
        if "period" in df.columns:
            df["period"] = df["period"].map(lambda p: PERIODS.get(re.sub(r"[^a-z\u0590-\u05ff]", "", p.lower()), p))
        if "season" in df.columns:
            df["season"] = df["season"].map(lambda s: next((v for k, v in SEASONS.items() if k in s.lower()), s))
        if "can_shift_hours" in df.columns:
            df["can_shift_hours"] = df["can_shift_hours"].map(lambda v: "yes" if v.lower() in YES else ("no" if v.lower() in NO else v))
        if "event" in df.columns:
            df["event"] = df["event"].map(lambda v: EVENTS.get(re.sub(r"[^a-z\u0590-\u05ff]", "", v.lower()), v))
            df.loc[(df["event"] == "") & (df["scrap_kg"] > 0), "event"] = "Scrap"
            df.loc[(df["event"] == "") & (df["minutes"] > 0), "event"] = "Downtime"
        if sheet == "tariff" and (df["season"] == "").all():
            df = pd.concat([df.drop(columns="season").assign(season=s) for s in dict.fromkeys(SEASONS.values())], ignore_index=True)
            notes.append("The tariff has no seasons: the same rates were used all year.")
        if "driver" in df.columns:
            df["driver"] = df["driver"].map(lambda v: DRIVERS.get(_norm(v), _norm(v)))
        if len(df) == 0:
            notes.append(f"Sheet '{name}' had no usable rows and was not used.")
            continue
        if len(df) < before and sheet in {"production", "purchases", "energy", "log"} and len(df) < 0.5 * before:
            notes.append(f"Only {len(df)} of {before} rows of '{name}' could be used; the results for it are partial.")
        case[sheet] = df.reset_index(drop=True)
    # 3. the same names everywhere: trust the standards sheet, then the first sheet that names the thing
    canon = {}
    for col in NAME_COLUMNS:
        seen = {}
        for sheet in ["standards"] + [s for s in SHEETS if s != "standards"]:
            if sheet in case and col in case[sheet].columns:
                for v in case[sheet][col].unique():
                    key = re.sub(r"\s+", " ", str(v).strip().lower())
                    seen.setdefault(key, v)
        canon[col] = seen
    renamed = 0
    for sheet in SHEETS:
        if sheet not in case:
            continue
        for col in NAME_COLUMNS:
            if col in case[sheet].columns:
                fixed = case[sheet][col].map(lambda v: canon[col].get(re.sub(r"\s+", " ", str(v).strip().lower()), v))
                renamed += int((fixed != case[sheet][col]).sum())
                case[sheet][col] = fixed
    if renamed:
        notes.append(f"{renamed} names that differed only by case or spacing were made the same across sheets.")
    # 4. tables the checks need even when the sheet is missing
    if "standards" in case and "lines" not in case:
        case["lines"] = pd.DataFrame({"line": case["standards"]["line"].unique(), "fixed_cost_per_hour_usd": 0.0})
        notes.append("No 'lines' sheet (cost of a line per hour): downtime is shown in hours in its tab, but no downtime finding is priced.")
    if "overhead" in case and "activity" in case:
        drivers = set(case["overhead"]["driver"])
        unknown = drivers - set(case["activity"].columns)
        if unknown:
            notes.append(f"Overhead drivers {sorted(unknown)} are not columns of 'activity'; those pools were left out.")
            case["overhead"] = case["overhead"][~case["overhead"]["driver"].isin(unknown)]
            if case["overhead"].empty:
                del case["overhead"]
    if "materials" in case:
        case["index_of"] = {r.material: r.market_index for r in case["materials"].itertuples() if r.market_index}
    else:
        case["index_of"] = {}
        notes.append("No 'materials' sheet: purchases are compared between suppliers only, not with a public index.")
    case["market"] = pd.read_csv(make_data.DATA / "market_indices.csv")
    known = set(case["market"]["index"].unique())
    unknown_idx = {m: i for m, i in case["index_of"].items() if i and i not in known}
    if unknown_idx:
        notes.append(f"Index names not in the public series {sorted(set(unknown_idx.values()))}: those materials are compared "
                     f"between suppliers only. Known: {', '.join(sorted(known))}.")
        case["index_of"] = {m: i for m, i in case["index_of"].items() if i in known}
    skipped = [check for check, needs in NEEDS.items() if any(n not in case for n in needs)]
    for check in skipped:
        notes.append(f"Check '{check}' skipped: it needs the sheets {NEEDS[check]}.")
    if len(skipped) == len(NEEDS):
        raise ValueError("none of the sheets could be read; start from the template on this page")
    case["notes"] = notes
    case["skipped"] = skipped
    return case
