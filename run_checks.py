"""Runs the five checks on an example case and compares the findings with the planted problems.

    python run_checks.py food        (or pharma, plastics)
"""
import sys

import pandas as pd

import checks
import make_data
import ranking

pd.set_option("display.width", 200)
pd.set_option("display.max_colwidth", 70)


def load_case(sector):
    seeds = {"food": 2027, "pharma": 2028, "plastics": 2029}
    return make_data.build_case(sector, seeds[sector])


def main(sector):
    case = load_case(sector)
    result = checks.run_all(case)
    ranked = ranking.rank(result["findings"], case["standards"].set_index("product")["material"].to_dict())
    t = ranking.totals(ranked)
    print(f"{case['company']} ({sector}): {t['count']} findings, cash total ${t['total']:,.0f} from {t['cash_count']}")
    print(ranked[["rank", "check", "kind", "item", "detail", "amount_usd", "confidence", "counted", "since"]].to_string(index=False))
    print("\nPlanted:")
    print(case["planted"].to_string(index=False))
    found = 0
    for p in case["planted"].itertuples():
        hit = ranked[(ranked.check == p.check) & (ranked.item == p.item)]
        found += int(not hit.empty)
        print(("  found   " if not hit.empty else "  MISSED  ") + f"{p.check}: {p.problem} ({p.item})")
    false_alarms = ranked[~ranked.item.isin(set(case["planted"].item))]
    print(f"\nfound {found} of {len(case['planted'])}; findings on items with nothing planted: {len(false_alarms)}")
    if not false_alarms.empty:
        print(false_alarms[["check", "kind", "item", "amount_usd"]].to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "food")
