"""Messy workbooks (titles above the header, synonyms, Hebrew, text numbers, odd months, missing sheets, CSV)
must give the same findings as the clean example, and a useless file must fail with a clear message."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import make_data  # noqa: E402
import make_messy  # noqa: E402
import reader  # noqa: E402
import report  # noqa: E402

CASE = make_data.build_case("food", 2027)
CLEAN = report.build_review(CASE)


def keys(ranked):
    return {(r["check"], r["kind"], r["item"].lower(), r["detail"].lower()) for _, r in ranked.iterrows()}


@pytest.mark.parametrize("variant", ["titled", "hebrew", "partial", "flat_tariff", "csv"])
def test_messy_variant_finds_the_same_problems(variant):
    case = reader.read_upload(make_messy.VARIANTS[variant](CASE))
    assert case["skipped"] == make_messy.EXPECTED_SKIPPED[variant], case["notes"]
    review = report.build_review(case)
    clean = {k for k in keys(CLEAN["ranked"]) if k[0] not in case["skipped"]}
    messy = keys(review["ranked"])
    if variant == "csv":                                   # no materials sheet: supplier comparison only
        clean = {k for k in clean if k[1] == "Supplier above the others"}
    if variant == "partial":                               # no line costs: downtime cannot be priced
        clean = {k for k in clean if k[1] != "One cause dominates the downtime"}
    if variant == "flat_tariff":                           # cheaper peak rates all year: the flexible-load saving shrinks
        clean = {k for k in clean if k[1] != "Flexible load running in peak hours"}
    missed = clean - messy
    assert not missed, f"missed in {variant}: {missed}\nnotes: {case['notes']}"
    extra = messy - clean
    assert len(extra) <= 1, f"extra in {variant}: {extra}"
    # the dollars agree too (the shape changed, the content did not)
    tol = 0.02 if variant != "partial" else 0.08           # partial drops a few deliberately broken rows
    for _, r in review["ranked"].iterrows():
        k = (r["check"], r["kind"], r["item"].lower(), r["detail"].lower())
        if k in clean and not (variant == "flat_tariff" and k[0] == "Energy by hour"):
            c = CLEAN["ranked"][(CLEAN["ranked"]["check"] == k[0]) & (CLEAN["ranked"]["kind"] == k[1]) &
                                (CLEAN["ranked"]["item"].str.lower() == k[2]) & (CLEAN["ranked"]["detail"].str.lower() == k[3])].iloc[0]
            assert abs(r["amount_usd"] - c["amount_usd"]) <= tol * max(c["amount_usd"], 1000), (k, r["amount_usd"], c["amount_usd"])


def test_partial_variant_reports_every_repair():
    case = reader.read_upload(make_messy.partial(CASE))
    text = " ".join(case["notes"])
    for phrase in ["percentages", "duplicate rows", "month that could not be read", "negative", "not recognised", "No 'energy' sheet",
                   "made the same across sheets", "Check 'Energy by hour' skipped"]:
        assert phrase in text, (phrase, case["notes"])


def test_wrong_file_fails_with_a_clear_message():
    with pytest.raises(ValueError, match="template"):
        reader.read_upload(make_messy.wrong())


def test_several_files_at_once():
    """A CSV of purchases plus a workbook without purchases: both are read into one case."""
    book = {k: CASE[k] for k in make_data.TABLES if k != "purchases"}
    xlsx = make_messy._book(book)
    case = reader.read_upload([xlsx, make_messy.csv_purchases(CASE)])
    assert "purchases" in case and "standards" in case
    assert case["skipped"] == []


@pytest.mark.parametrize("value, expected", [("2025-03", "2025-03"), ("2025/3", "2025-03"), ("03/2025", "2025-03"), (202503, "2025-03"),
                                             ("Mar 2025", "2025-03"), ("March-25", "2025-03"), ("mar'25", "2025-03"), ("2025-Mar", "2025-03"),
                                             ("15/03/2025", "2025-03"), ("03/15/2025", "2025-03"), (45731, "2025-03"), ("??", None), ("", None)])
def test_month_parsing(value, expected):
    assert reader._month(value) == expected


@pytest.mark.parametrize("value, expected", [("1,250.50", 1250.5), ("$1 250", 1250.0), ("12%", 0.12), ("(300)", -300.0), ("n/a", None),
                                             ("1.250,50", 1250.5), (" 7 ", 7.0), ("—", None), (3, 3.0), ("₪45.2", 45.2)])
def test_number_parsing(value, expected):
    got = reader._number(value)
    if expected is None:
        assert got != got            # NaN
    else:
        assert abs(got - expected) < 1e-9
