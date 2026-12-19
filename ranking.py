"""One list of savings, largest first, with every dollar counted once.

The five checks look at the same factory from five sides, so the same money can show up twice.
These are the rules (they are also shown on screen, so a reader can disagree with them):

  1. A material price above standard (check 1) and a purchase above the market (check 2) are the
     same money. When check 2 has a finding for the material, the check 1 price findings of the
     products that use it are shown but not added.
  2. Scrap (check 5) is material used above the recipe (check 1). When check 1 already flags the
     material usage or the yield of that product, the scrap finding is shown but not added.
  3. Downtime (check 5) is capacity, not cash: the line cost is paid whether it runs or stops. It is
     shown with its cost and kept out of the cash total.
  4. Energy price and labour rate (check 1) move with the market and the wage agreement. They are
     shown with low confidence and kept out of the total; the hours and the usage are in.
"""
import pandas as pd

CASH_KINDS_OUT = {"Energy price above standard", "Labour rate above standard", "One cause dominates the downtime"}


def rank(findings, materials_of_products):
    """Adds `counted` (in the total or not) and `why_not` to the findings and sorts them by amount.

    materials_of_products: product -> main material, to link check 1 and check 2.
    """
    f = findings.copy()
    f["counted"] = True
    f["why_not"] = ""
    f.loc[f.kind.isin(CASH_KINDS_OUT), "counted"] = False
    f.loc[f.kind == "One cause dominates the downtime", "why_not"] = "Capacity, not cash: the line cost is paid either way"
    f.loc[f.kind == "Material price above a stale standard", ["counted", "why_not"]] = [False, "The market moved: a standard to update, not a saving"]
    f.loc[f.kind.isin({"Energy price above standard", "Labour rate above standard"}), "why_not"] = \
        "Moves with the market or the wage agreement"

    market_materials = set(f.loc[f.check == "Purchases vs market", "item"])
    for i, r in f[f.kind == "Material price above standard"].iterrows():
        if materials_of_products.get(r["item"]) in market_materials:
            f.loc[i, ["counted", "why_not"]] = [False, f"Counted in check 2 ({materials_of_products[r['item']]})"]

    usage_flagged = set(f.loc[f.kind.isin({"Material used above the recipe", "Yield below standard"}), "item"])
    for i, r in f[f.kind == "Scrap far above the usual months"].iterrows():
        if r["item"] in usage_flagged:
            f.loc[i, ["counted", "why_not"]] = [False, "Inside the material usage of check 1"]

    f = f.sort_values("amount_usd", ascending=False).reset_index(drop=True)
    f.insert(0, "rank", range(1, len(f) + 1))
    return f


def totals(ranked):
    """Cash total and the split by check and by owner, for the headline cards."""
    cash = ranked[ranked.counted]
    return dict(total=cash.amount_usd.sum(), by_check=cash.groupby("check").amount_usd.sum().to_dict(),
                by_owner=cash.groupby("owner").amount_usd.sum().sort_values(ascending=False).to_dict(),
                shown_not_counted=ranked.loc[~ranked.counted, "amount_usd"].sum(), count=len(ranked), cash_count=len(cash))
