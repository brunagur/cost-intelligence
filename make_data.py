"""Example data for Savings Finder: an invented factory, one year of monthly figures.

The same generator serves three sectors (food, pharma, plastics): the tables have the same shape,
only the products, materials and energy profile change. That is the point of the tool: the five
checks do not care what the factory makes.

Every case plants a known list of problems and writes it to planted_problems.csv, so the checks can
be scored (evaluate.py). Nothing here comes from a real company. The market prices in
data/market_indices.csv are real (World Bank Pink Sheet, see the file).

    python make_data.py                 writes the three example cases into data/<sector>/
    build_case("food", seed=123)        a case in memory, for tests and evaluation
"""
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
YEAR = 2025
MONTHS = [f"{YEAR}-{m:02d}" for m in range(1, 13)]

# ---------- the three sectors ----------
# product: (name, line, family, price $/unit, units per month, material, kg per unit, kWh per unit, labour h per unit)
# material: (price $/kg, market index or None, suppliers)
SECTORS = {
    "food": dict(
        company="Demo Foods Ltd", what="a food plant: frozen vegetables, sauces and snacks",
        lines=["Freezing line", "Sauce line", "Snack line"],
        products=[
            ("Frozen vegetable mix 1 kg", "Freezing line", "Frozen", 2.40, 180_000, "Vegetables", 1.08, 0.55, 0.012),
            ("Frozen peas 800 g", "Freezing line", "Frozen", 1.95, 150_000, "Vegetables", 0.86, 0.48, 0.010),
            ("Frozen corn 1 kg", "Freezing line", "Frozen", 2.10, 90_000, "Maize", 1.05, 0.52, 0.011),
            ("Tomato sauce 500 g", "Sauce line", "Ambient", 1.60, 120_000, "Vegetables", 0.62, 0.21, 0.009),
            ("Pasta sauce premium 350 g", "Sauce line", "Ambient", 2.90, 25_000, "Vegetables", 0.48, 0.24, 0.016),
            ("Corn snack 150 g", "Snack line", "Snacks", 1.25, 160_000, "Maize", 0.17, 0.14, 0.006),
            ("Wheat crackers 200 g", "Snack line", "Snacks", 1.45, 70_000, "Wheat", 0.22, 0.16, 0.007),
            ("Fried snack 120 g", "Snack line", "Snacks", 1.30, 40_000, "Vegetable oil", 0.09, 0.19, 0.008),
        ],
        materials={"Vegetables": (0.62, None, ["AgriFresh", "Valley Farms", "Negev Produce"]),
                   "Maize": (0.31, "Maize", ["GrainCo", "Import Grain"]),
                   "Wheat": (0.36, "Wheat", ["GrainCo", "Import Grain"]),
                   "Vegetable oil": (1.25, "Vegetable oil", ["OilTrade", "SunOil"]),
                   "Sugar": (0.55, "Sugar", ["SweetCo"]),
                   "Cartons": (0.95, None, ["PackIt", "BoxLine"]),
                   "Aluminium trays": (3.20, "Aluminium", ["MetalPack"])},
        extra_materials={"Cartons": 0.06, "Aluminium trays": 0.012, "Sugar": 0.02},   # kg per unit, every product
        machines=[("Freezing tunnel", "Freezing line", False, "must run with the line"),
                  ("Cold storage", "Freezing line", False, "runs 24 hours"),
                  ("Blanchers and cookers", "Sauce line", False, "must run with the line"),
                  ("Fryers and ovens", "Snack line", False, "must run with the line"),
                  ("Compressed air", None, True, "tanks can be filled in cheap hours"),
                  ("Ice bank and chillers", None, True, "ice can be made in cheap hours"),
                  ("Water treatment", None, True, "batches can be timed"),
                  ("Lighting and offices", None, False, "")],
        energy_split=[0.30, 0.22, 0.12, 0.14, 0.08, 0.08, 0.03, 0.03], energy_scale=1.6,
    ),
    "pharma": dict(
        company="Demo Pharma Ltd", what="a generic pharmaceutical plant: tablets, syrups and creams",
        lines=["Tablet line", "Liquids line", "Creams line"],
        products=[
            ("Pain relief tablets 500 mg x 20", "Tablet line", "Solid dose", 1.90, 400_000, "API A", 0.011, 0.09, 0.004),
            ("Allergy tablets 10 mg x 30", "Tablet line", "Solid dose", 2.60, 250_000, "API B", 0.0003, 0.08, 0.004),
            ("Vitamin tablets x 60", "Tablet line", "Solid dose", 3.10, 120_000, "Excipients", 0.07, 0.10, 0.005),
            ("Cough syrup 120 ml", "Liquids line", "Liquids", 2.30, 160_000, "Sugar", 0.08, 0.12, 0.007),
            ("Paediatric drops 20 ml", "Liquids line", "Liquids", 3.40, 30_000, "API A", 0.002, 0.15, 0.015),
            ("Antiseptic cream 30 g", "Creams line", "Semi-solids", 2.80, 90_000, "Base cream", 0.032, 0.11, 0.008),
            ("Moisturiser medical 100 g", "Creams line", "Semi-solids", 4.20, 60_000, "Base cream", 0.105, 0.13, 0.009),
            ("Sterile ointment 15 g", "Creams line", "Semi-solids", 5.10, 15_000, "Base cream", 0.017, 0.22, 0.030),
        ],
        materials={"API A": (6.2, None, ["PharmaChem IN", "SynthLab CN"]),
                   "API B": (2_600.0, None, ["SynthLab CN", "EuroAPI"]),
                   "Excipients": (3.80, None, ["ExcipCo", "FillerPro"]),
                   "Sugar": (0.58, "Sugar", ["SweetCo"]),
                   "Base cream": (6.40, "Vegetable oil", ["DermaBase", "CremaChem"]),
                   "Blister foil": (9.50, "Aluminium", ["FoilPack", "AluMed"]),
                   "Cartons and leaflets": (1.10, None, ["PackIt", "PrintMed"])},
        extra_materials={"Blister foil": 0.004, "Cartons and leaflets": 0.012},
        machines=[("Granulation and presses", "Tablet line", False, "must run with the line"),
                  ("Mixing vessels", "Liquids line", False, "must run with the line"),
                  ("Cream mixers", "Creams line", False, "must run with the line"),
                  ("HVAC clean rooms", None, False, "runs 24 hours, validated"),
                  ("Purified water plant", None, True, "tanks can be filled in cheap hours"),
                  ("Compressed air", None, True, "tanks can be filled in cheap hours"),
                  ("Chillers", None, True, "cold buffer can be built in cheap hours"),
                  ("Lighting and offices", None, False, "")],
        energy_split=[0.14, 0.08, 0.07, 0.38, 0.10, 0.09, 0.10, 0.04], energy_scale=6.0,
    ),
    "plastics": dict(
        company="Demo Plastics Ltd", what="a plastics plant: injection moulding, films and bottles",
        lines=["Injection line", "Film line", "Bottle line"],
        products=[
            ("Food container 1 L", "Injection line", "Containers", 0.42, 900_000, "PP resin", 0.028, 0.045, 0.0009),
            ("Storage box 20 L", "Injection line", "Containers", 3.80, 60_000, "PP resin", 0.62, 0.70, 0.010),
            ("Crate industrial", "Injection line", "Containers", 6.90, 25_000, "PE resin", 1.45, 1.40, 0.018),
            ("Stretch film 2 kg", "Film line", "Films", 5.20, 110_000, "PE resin", 2.04, 1.10, 0.006),
            ("Shrink film roll 15 kg", "Film line", "Films", 36.0, 12_000, "PE resin", 15.3, 7.90, 0.040),
            ("PET bottle 500 ml", "Bottle line", "Bottles", 0.085, 2_400_000, "PET resin", 0.021, 0.030, 0.0003),
            ("PET bottle 1.5 L", "Bottle line", "Bottles", 0.16, 1_100_000, "PET resin", 0.039, 0.048, 0.0004),
            ("Custom jar 250 ml", "Bottle line", "Bottles", 0.31, 80_000, "PET resin", 0.030, 0.090, 0.0030),
        ],
        materials={"PP resin": (1.28, "Crude oil", ["PolyTrade", "ResinHub", "MedPlast"]),
                   "PE resin": (1.22, "Crude oil", ["PolyTrade", "ResinHub"]),
                   "PET resin": (1.15, "Crude oil", ["PETsource", "ResinHub"]),
                   "Masterbatch": (4.60, None, ["ColorMix", "TintCo"]),
                   "Cartons": (0.95, None, ["PackIt", "BoxLine"]),
                   "Aluminium caps": (4.10, "Aluminium", ["MetalPack"])},
        extra_materials={"Masterbatch": 0.0012, "Cartons": 0.004, "Aluminium caps": 0.0025},
        machines=[("Injection presses", "Injection line", False, "must run with the line"),
                  ("Extruders", "Film line", False, "must run with the line"),
                  ("Blow moulders", "Bottle line", False, "must run with the line"),
                  ("Dryers and silos", None, True, "resin can be dried ahead in cheap hours"),
                  ("Chillers", None, True, "cold buffer can be built in cheap hours"),
                  ("Compressed air", None, True, "tanks can be filled in cheap hours"),
                  ("Granulators (regrind)", None, True, "regrind can be scheduled"),
                  ("Lighting and offices", None, False, "")],
        energy_split=[0.30, 0.20, 0.16, 0.09, 0.09, 0.08, 0.05, 0.03], energy_scale=2.5,
    ),
}

ENERGY_PRICE = 0.135           # $/kWh, the average the standard cost uses
LABOUR_RATE = 24.0             # $/hour
TARIFF = [                     # a time-of-use table shaped like Israel's (seasons x periods); the rates are illustrative
    ("Summer (Jun-Sep)", "Peak", 0.31), ("Summer (Jun-Sep)", "Shoulder", 0.16), ("Summer (Jun-Sep)", "Off-peak", 0.09),
    ("Winter (Dec-Feb)", "Peak", 0.27), ("Winter (Dec-Feb)", "Shoulder", 0.15), ("Winter (Dec-Feb)", "Off-peak", 0.09),
    ("Transition (Mar-May, Oct-Nov)", "Peak", 0.14), ("Transition (Mar-May, Oct-Nov)", "Shoulder", 0.12),
    ("Transition (Mar-May, Oct-Nov)", "Off-peak", 0.08),
]
SEASON = {1: "Winter (Dec-Feb)", 2: "Winter (Dec-Feb)", 12: "Winter (Dec-Feb)",
          6: "Summer (Jun-Sep)", 7: "Summer (Jun-Sep)", 8: "Summer (Jun-Sep)", 9: "Summer (Jun-Sep)"}
PERIOD_HOURS = {"Peak": 0.17, "Shoulder": 0.25, "Off-peak": 0.58}     # share of the hours of a month
OVERHEAD_POOLS = [("Changeovers and setups", "setups", 0.05), ("Quality control", "qc_tests", 0.04),
                  ("Batch records and planning", "batches", 0.02), ("Machine running cost", "machine_hours", 0.09)]
# overhead pool: (name, driver, size as a share of total direct cost)

REASONS = {
    "Changeover": ["changeover to new SKU", "setup {product}", "format change", "החלפת מוצר", "סט-אפ קו", "cleaning between products",
                   "CIP after {product}", "ניקוי בין מוצרים", "tool change", "החלפת תבנית"],
    "Breakdown": ["motor failure conveyor 2", "תקלה במנוע", "belt torn", "sensor fault, waiting technician", "קרע ברצועה",
                  "pump down", "תקלה חשמלית", "jam at infeed", "bearing noise - stopped", "PLC error"],
    "Waiting for material": ["waiting for raw mat from warehouse", "ממתינים לחומר גלם", "no cartons", "חסר אריזות",
                             "material not released by QC", "pallet late", "אין חומר - מחסן", "waiting forklift", "no film rolls"],
    "Quality hold": ["QC hold - sample", "עצירה בדיקת איכות", "out of spec weight", "משקל לא תקין", "re-inspection",
                     "metal detector alarm", "חריגה בטמפרטורה", "label mismatch", "foreign body check"],
    "Planned maintenance": ["PM weekly", "טיפול מונע", "planned maintenance", "lubrication stop", "תחזוקה מתוכננת",
                            "filter change", "calibration", "כיול"],
    "No operator": ["no operator shift B", "חסר עובד", "short staff", "operator sick", "מחסור בכוח אדם", "break overlap"],
}


def _case_id(sector, seed):
    return f"{sector}-{seed}"


def build_case(sector="food", seed=1, plant=True):
    """One factory, one year. Returns a dict of DataFrames plus the list of planted problems."""
    spec = SECTORS[sector]
    rng = np.random.default_rng(seed)
    r = random.Random(seed)
    products = pd.DataFrame(spec["products"], columns=["product", "line", "family", "unit_price_usd", "units_per_month",
                                                       "material", "material_kg_per_unit", "energy_kwh_per_unit",
                                                       "labour_hours_per_unit"])
    products["energy_kwh_per_unit"] = (products["energy_kwh_per_unit"] * spec["energy_scale"]).round(4)
    materials = spec["materials"]
    planted = []
    std_yield = 0.96 if sector != "pharma" else 0.985

    # --- choose what goes wrong this year (one problem per check, two for the busiest checks) ---
    extra_cost = sum(kg * materials[m][0] for m, kg in spec["extra_materials"].items())
    std_cost = (products["material_kg_per_unit"] * [materials[m][0] for m in products["material"]] / std_yield
                + extra_cost + products["energy_kwh_per_unit"] * ENERGY_PRICE
                + products["labour_hours_per_unit"] * LABOUR_RATE)
    by_size = products.assign(size=std_cost * products["units_per_month"]).sort_values("size", ascending=False)["product"].tolist()
    big, small = by_size[:5], by_size[5:]
    yield_product, energy_product, labour_product, scrap_product = r.sample(big, 4)
    hidden_product = r.choice(small)
    spend = {}
    for p in products.itertuples():
        spend[p.material] = spend.get(p.material, 0) + p.units_per_month * p.material_kg_per_unit * materials[p.material][0]
        for extra, kg in spec["extra_materials"].items():
            spend[extra] = spend.get(extra, 0) + p.units_per_month * kg * materials[extra][0]
    top_spend = sorted(spend, key=spend.get, reverse=True)[:4]          # the problems go where the money is
    priced_materials = [m for m in top_spend if len(materials[m][2]) >= 2]
    spread_material = r.choice(priced_materials)
    # "did not follow the index down" needs an index that came down from a spring peak this year
    market_all = pd.read_csv(DATA / "market_indices.csv")
    fell = set()
    for idx, g in market_all[market_all.month.str.startswith(str(YEAR))].groupby("index"):
        g = g.set_index("month").value
        if g.iloc[-1] < 0.95 * g.loc[:MONTHS[4]].max():
            fell.add(idx)
    candidates = [m for m in top_spend if materials[m][1] in fell and m != spread_material]
    candidates = candidates or [m for m in materials if materials[m][1] in fell and m != spread_material]
    passthrough_material = r.choice(candidates)
    shiftable = [m for m in spec["machines"] if m[2]]
    peak_group = r.choice(shiftable)[0]
    idle_group = r.choice([m[0] for m in spec["machines"] if m[1] is not None])   # line equipment left on at night
    downtime_line = r.choice(spec["lines"])
    downtime_reason = r.choice(["Waiting for material", "Changeover", "Breakdown"])
    if not plant:
        yield_product = energy_product = labour_product = scrap_product = hidden_product = None
        spread_material = passthrough_material = peak_group = idle_group = downtime_line = None

    # --- the work each product causes (setups, tests, batches): it does not grow with volume, which is
    #     why spreading overhead by volume flatters the small products ---
    counts = {}
    for p in products.itertuples():
        setups, qc, batches = int(rng.integers(20, 40)), int(rng.integers(50, 100)), int(rng.integers(40, 80))
        if p.product == hidden_product:
            setups, qc, batches = setups * 3, qc * 3, batches * 2       # the problem: a small, fussy product
        counts[p.product] = (setups, qc, batches)
    activity_counts = pd.DataFrame(counts, index=["setups", "qc_tests", "batches"]).T.loc[products["product"]]
    activity_counts["machine_hours"] = (products["units_per_month"] * 12 * products["labour_hours_per_unit"] * 0.6).values

    # --- selling prices: a realistic margin over the full cost, overhead charged by activity (the sector lists
    #     give the scale only). The planted product is priced below its full cost, but above its direct cost. ---
    yearly_units = products["units_per_month"] * 12
    direct_total = (std_cost * yearly_units).sum()
    overhead_per_unit = pd.Series(0.0, index=products.index)
    for name, driver, share in OVERHEAD_POOLS:
        pool = direct_total * share
        overhead_per_unit += pool * activity_counts[driver].values / activity_counts[driver].sum() / yearly_units
    margin = pd.Series(rng.uniform(0.08, 0.20, len(products)), index=products.index)
    margin[products["product"] == hidden_product] = -0.12
    products["unit_price_usd"] = ((std_cost + overhead_per_unit) / (1 - margin)).round(4)

    # --- market index, real figures ---
    market = pd.read_csv(DATA / "market_indices.csv")
    market = market[market["month"].str[:4].astype(int).isin([YEAR - 1, YEAR])]
    index_level = {(row.index, row.month): row.value for row in market.itertuples()}
    all_months = [f"{YEAR - 1}-{m:02d}" for m in range(1, 13)] + MONTHS

    # --- purchases: every material, every month, split across suppliers ---
    rows = []
    need = {}
    for p in products.itertuples():
        need[p.material] = need.get(p.material, 0) + p.units_per_month * p.material_kg_per_unit
        for extra, kg in spec["extra_materials"].items():
            need[extra] = need.get(extra, 0) + p.units_per_month * kg
    for material, (base_price, idx, suppliers) in materials.items():
        base_level = index_level.get((idx, all_months[0])) if idx else None
        shares = rng.dirichlet(np.ones(len(suppliers)) * 4)
        dear_supplier = r.choice(suppliers) if material == spread_material else None
        premium = r.uniform(0.08, 0.15) if dear_supplier else 0
        for i, month in enumerate(all_months):
            if idx:
                market_move = index_level[(idx, month)] / base_level - 1
                fair = base_price * (1 + 0.6 * market_move)          # 60% of the market move passes through
            else:
                fair = base_price * (1 + 0.0015 * i)                  # a slow drift
            if material == passthrough_material and i >= 16:
                # the problem: from May of this year the supplier keeps the price of the spring peak and never follows the index down
                peak = max(index_level[(idx, m)] / base_level - 1 for m in all_months[12:17])
                fair = max(fair, base_price * (1 + 0.6 * peak) * 1.04)
            qty_total = need[material] * rng.uniform(0.92, 1.08)
            for supplier, share in zip(suppliers, shares):
                price = fair * rng.uniform(0.985, 1.015) * (1 + premium if supplier == dear_supplier else 1)
                rows.append((month, material, supplier, round(qty_total * share, 1), round(price, 4)))
        if dear_supplier:
            spend = sum(q * pr for m, mat, s, q, pr in rows if mat == material and s == dear_supplier and m >= MONTHS[0])
            planted.append(("Purchases vs market", "supplier above the others", material, dear_supplier,
                            round(spend * premium / (1 + premium))))
        if material == passthrough_material:
            planted.append(("Purchases vs market", "price did not follow the index down", material, idx, None))
    purchases = pd.DataFrame(rows, columns=["month", "material", "supplier", "quantity_kg", "unit_price_usd"])
    paid = purchases.assign(spend=purchases.quantity_kg * purchases.unit_price_usd).groupby(["month", "material"]).agg(
        spend=("spend", "sum"), kg=("quantity_kg", "sum"))
    paid_price = (paid["spend"] / paid["kg"]).to_dict()

    # --- production: standard vs actual, month by month ---
    rows = []
    season_factor = {m: 1 + 0.08 * np.sin((i - 2) / 12 * 2 * np.pi) for i, m in enumerate(MONTHS)}
    for p in products.itertuples():
        for i, month in enumerate(MONTHS):
            planned = p.units_per_month * season_factor[month]
            started = planned * rng.uniform(0.93, 1.07)
            y = std_yield + rng.normal(0, 0.006)
            if p.product == yield_product and i >= 4:
                y -= 0.055                                            # the problem: yield falls from May
            good = started * y
            kg = started * p.material_kg_per_unit * rng.uniform(0.985, 1.015)
            kwh = good * p.energy_kwh_per_unit * rng.uniform(0.96, 1.04)
            if p.product == energy_product:
                kwh *= 1.13                                           # the problem: 13% more energy per unit all year
            hours = good * p.labour_hours_per_unit * rng.uniform(0.97, 1.03)
            if p.product == labour_product and i >= 6:
                hours *= 1.12                                         # the problem: 12% more hours per unit from July
            other = started * sum(kg_x * paid_price[(month, m_x)] for m_x, kg_x in spec["extra_materials"].items())
            rows.append((month, p.product, round(planned), round(started), round(good), round(kg, 1),
                         round(paid_price[(month, p.material)], 4), round(other), round(kwh),
                         round(ENERGY_PRICE * rng.uniform(0.97, 1.05), 4), round(hours, 1),
                         round(LABOUR_RATE * rng.uniform(0.99, 1.03), 2)))
    production = pd.DataFrame(rows, columns=["month", "product", "planned_units", "units_started", "units_good",
                                             "material_kg_used", "material_price_paid_usd_kg", "packaging_and_other_usd",
                                             "energy_kwh", "energy_price_usd_kwh", "labour_hours", "labour_rate_usd"])
    for name, kind in ((yield_product, "yield below standard"), (energy_product, "energy per unit above standard"),
                       (labour_product, "labour hours per unit above standard")):
        if name:
            planted.append(("Cost vs standard", kind, name, "", None))

    # --- standards table ---
    std = products.assign(std_yield=std_yield,
                          std_material_price_usd_kg=[materials[m][0] for m in products["material"]],
                          std_energy_price_usd_kwh=ENERGY_PRICE, std_labour_rate_usd=LABOUR_RATE)

    # --- energy by machine group and tariff period ---
    total_kwh = production.groupby("month")["energy_kwh"].sum()
    rows = []
    for (group, line, flexible, note), share in zip(spec["machines"], spec["energy_split"]):
        for month in MONTHS:
            kwh = total_kwh[month] * share * rng.uniform(0.97, 1.03)
            split = {"Peak": 0.17, "Shoulder": 0.25, "Off-peak": 0.58}
            if group == peak_group:
                split = {"Peak": 0.42, "Shoulder": 0.33, "Off-peak": 0.25}        # the problem: runs in the dear hours
            elif flexible:
                split = {"Peak": 0.08, "Shoulder": 0.22, "Off-peak": 0.70}
            hours_month = 730
            for period, s in split.items():
                rows.append((month, group, period, round(hours_month * PERIOD_HOURS[period] * 0.75), round(kwh * s)))
            # hours with no production: a well-managed group draws little; the problem group keeps drawing
            idle_hours = hours_month * 0.25
            idle_share = 0.40 if group == idle_group else rng.uniform(0.04, 0.10)
            running_kw = kwh / (hours_month * 0.75)
            rows.append((month, group, "No production", round(idle_hours), round(running_kw * idle_share * idle_hours)))
    energy = pd.DataFrame(rows, columns=["month", "machine_group", "period", "hours", "kwh"])
    machines = pd.DataFrame([(g, l or "Plant-wide", "yes" if f else "no", n) for g, l, f, n in spec["machines"]],
                            columns=["machine_group", "line", "can_shift_hours", "note"])
    tariff = pd.DataFrame(TARIFF, columns=["season", "period", "usd_per_kwh"])
    if peak_group:
        planted.append(("Energy by hour", "flexible load running in peak hours", peak_group, "", None))
    if idle_group:
        planted.append(("Energy by hour", "equipment drawing power with no production", idle_group, "", None))

    # --- overhead pools and activity drivers (for the hidden-loss check) ---
    direct = (production.material_kg_used * production.material_price_paid_usd_kg + production.packaging_and_other_usd
              + production.energy_kwh * production.energy_price_usd_kwh
              + production.labour_hours * production.labour_rate_usd).sum()
    overhead = pd.DataFrame([(n, d, round(direct * s)) for n, d, s in OVERHEAD_POOLS],
                            columns=["pool", "driver", "annual_cost_usd"])
    rows = []
    for p in products.itertuples():
        units = production.loc[production["product"] == p.product, "units_good"].sum()
        setups, qc, batches = counts[p.product]
        hours = units * p.labour_hours_per_unit * 0.6
        rows.append((p.product, round(p.unit_price_usd, 4), int(units), setups, qc, batches, round(hours)))
    activity = pd.DataFrame(rows, columns=["product", "unit_price_usd", "units_sold", "setups", "qc_tests", "batches",
                                           "machine_hours"])
    if hidden_product:
        planted.append(("Hidden-loss products", "loses money once overhead follows activity", hidden_product, "", None))

    # --- production log: downtime and scrap events with free-text notes ---
    rows = []
    truth = []
    line_products = {l: list(products.loc[products["line"] == l, "product"]) for l in spec["lines"]}
    weights = {"Changeover": 0.28, "Breakdown": 0.22, "Waiting for material": 0.16, "Quality hold": 0.12,
               "Planned maintenance": 0.14, "No operator": 0.08}
    start = date(YEAR, 1, 1)
    for line in spec["lines"]:
        w = dict(weights)
        if line == downtime_line:
            w[downtime_reason] = 1.2                                     # the problem: one cause dominates this line
        reasons, probs = zip(*w.items())
        probs = np.array(probs) / sum(probs)
        for _ in range(int(rng.integers(150, 190))):
            day = start + timedelta(days=int(rng.integers(0, 365)))
            if day.weekday() == 5:
                continue
            reason = str(rng.choice(reasons, p=probs))
            note = r.choice(REASONS[reason]).format(product=r.choice(line_products[line]))
            if r.random() < 0.25:
                note = note.upper() if r.random() < 0.3 else note.replace("a", "", 1) if len(note) > 12 else note
            minutes = int(rng.lognormal(3.4, 0.6))
            if reason == "Planned maintenance":
                minutes = int(rng.uniform(45, 90))
            rows.append((day.isoformat(), line, r.choice(line_products[line]), "Downtime", minutes, 0, note))
            truth.append(reason)
        for product in line_products[line]:
            kg_month = production.loc[production["product"] == product, "material_kg_used"].mean()
            for i, month in enumerate(MONTHS):
                scrap = kg_month * rng.uniform(0.02, 0.04)
                if product == scrap_product and i in (7, 8):
                    scrap *= 3.5                                          # the problem: two months of heavy scrap
                day = date(YEAR, i + 1, int(rng.integers(1, 28)))
                rows.append((day.isoformat(), line, product, "Scrap", 0, round(scrap), "monthly scrap record"))
                truth.append("")
    log = pd.DataFrame(rows, columns=["date", "line", "product", "event", "minutes", "scrap_kg", "note"])
    log_truth = log.assign(reason=truth)
    if downtime_line:
        planted.append(("Downtime and scrap", "one cause dominates the downtime of a line", downtime_line, downtime_reason, None))
    if scrap_product:
        planted.append(("Downtime and scrap", "scrap far above the usual months", scrap_product, "Aug-Sep", None))

    material_table = pd.DataFrame([(m, price, idx or "") for m, (price, idx, _) in materials.items()],
                                  columns=["material", "std_price_usd_kg", "market_index"])
    planted_df = pd.DataFrame(planted, columns=["check", "problem", "item", "detail", "amount_usd"])
    lines = pd.DataFrame([(l, round(rng.uniform(380, 650))) for l in spec["lines"]], columns=["line", "fixed_cost_per_hour_usd"])
    return dict(sector=sector, company=spec["company"], what=spec["what"], standards=std, production=production,
                purchases=purchases, materials=material_table, market=market, energy=energy, machines=machines,
                tariff=tariff, overhead=overhead, activity=activity, log=log, lines=lines, planted=planted_df,
                log_truth=log_truth, index_of={m: idx for m, (_, idx, _) in materials.items() if idx})


TABLES = ["standards", "production", "purchases", "materials", "energy", "machines", "tariff", "overhead", "activity",
          "log", "lines"]


def write_case(case, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(folder / "factory_year.xlsx") as xl:
        for name in TABLES:
            case[name].to_excel(xl, sheet_name=name, index=False)
    case["planted"].to_csv(folder / "planted_problems.csv", index=False)
    case["log_truth"].to_csv(folder / "log_with_true_reasons.csv", index=False)


if __name__ == "__main__":
    seeds = {"food": 2027, "pharma": 2028, "plastics": 2029}
    for sector, seed in seeds.items():
        case = build_case(sector, seed)
        write_case(case, DATA / sector)
        print(sector, case["company"], "-", len(case["planted"]), "planted problems")
        print(case["planted"].to_string(index=False))
