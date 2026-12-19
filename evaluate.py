"""The fair test: factories the checks have never seen, with known problems planted.

For every sector, build_case() is run on fresh seeds; each case plants ten problems. We count how
many the five checks find, how many findings point at an item with nothing planted (false alarms),
and how often the note classifier names the right reason of a stop. Results go to evaluation/.

    python evaluate.py            100 cases per sector (seeds 5001-5100)
    python evaluate.py 20         fewer cases, for a quick look
"""
import json
import sys
from pathlib import Path

import pandas as pd

import checks
import make_data
import notes
import ranking

HERE = Path(__file__).resolve().parent
OUT = HERE / "evaluation"


def score(case):
    result = checks.run_all(case)
    ranked = ranking.rank(result["findings"], case["standards"].set_index("product")["material"].to_dict())
    planted = case["planted"]
    rows = []
    for p in planted.itertuples():
        hit = ranked[(ranked.check == p.check) & (ranked.item == p.item)]
        rows.append(dict(sector=case["sector"], check=p.check, problem=p.problem, item=p.item,
                         found=not hit.empty, amount=hit.amount_usd.max() if not hit.empty else 0))
    planted_items = set(planted.item)
    # a product whose material has a planted purchase problem shows a price above standard: that is the same
    # problem seen from check 1 (the ranking does not add it), not a false alarm
    material_of = case["standards"].set_index("product")["material"].to_dict()
    consequence = (ranked.kind == "Material price above standard") & ranked.item.map(material_of).isin(planted_items)
    stale = ranked.kind == "Material price above a stale standard"          # the market moved: shown, not counted
    alarms = ranked[~ranked.item.isin(planted_items) & ~consequence & ~stale]
    alarms = alarms.assign(sector=case["sector"])[["sector", "check", "kind", "item", "amount_usd"]]
    log = case["log_truth"]
    down = log[log.event == "Downtime"]
    guessed, _ = notes.classify_all(down.note)
    right = sum(g == t for g, t in zip(guessed, down.reason))
    return rows, alarms, right, len(down)


def main(n_cases=100, first_seed=5001):
    planted_rows, alarm_frames, right, total = [], [], 0, 0
    for sector in make_data.SECTORS:
        for seed in range(first_seed, first_seed + n_cases):
            rows, alarms, r, t = score(make_data.build_case(sector, seed))
            planted_rows += rows
            alarm_frames.append(alarms)
            right += r
            total += t
    planted = pd.DataFrame(planted_rows)
    alarms = pd.concat(alarm_frames, ignore_index=True)
    cases = n_cases * len(make_data.SECTORS)
    by_check = planted.groupby("check").found.agg(["sum", "count"])
    by_check["share"] = by_check["sum"] / by_check["count"]
    summary = {
        "cases": cases, "seeds": f"{first_seed}-{first_seed + n_cases - 1}",
        "planted": int(len(planted)), "found": int(planted.found.sum()), "found_share": round(planted.found.mean(), 4),
        "false_alarms": int(len(alarms)), "cases_with_a_false_alarm": int(alarms.groupby(["sector"]).size().sum() and
                                                                           alarms.drop_duplicates(["sector", "item", "check"]).shape[0]),
        "false_alarms_per_case": round(len(alarms) / cases, 3),
        "by_check": {k: {"found": int(v["sum"]), "planted": int(v["count"]), "share": round(v["share"], 4)}
                     for k, v in by_check.iterrows()},
        "by_sector": {k: round(v, 4) for k, v in planted.groupby("sector").found.mean().items()},
        "by_problem": {k: round(v, 4) for k, v in planted.groupby("problem").found.mean().items()},
        "false_alarms_by_check": {k: int(v) for k, v in alarms.groupby("check").size().items()},
        "note_classifier_accuracy": round(right / total, 4), "notes_scored": total,
    }
    OUT.mkdir(exist_ok=True)
    planted.to_csv(OUT / "test_planted_problems.csv", index=False)
    alarms.to_csv(OUT / "test_false_alarms.csv", index=False)
    (OUT / "test_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
