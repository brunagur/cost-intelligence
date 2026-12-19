"""The review memo written by AI, under rules that code enforces.

The AI receives a numbered list of facts taken from the ranked findings and writes the memo from them.
It does no arithmetic. Before a draft is accepted, code checks two things:

  1. every number in the text appears in one of the facts it was given (a $35K fact may be written $35,000);
  2. every paragraph names at least one fact, so each paragraph can show its source.

A draft that breaks either rule is rejected and the memo assembled by code (exports.memo_paragraphs) is used
instead. The API key is passed in for one call and dropped; nothing is stored on the server.
"""
import re
from datetime import date

import report

MODEL = "gpt-4.1-mini"
MAX_FACTS = 8

INSTRUCTIONS = """You draft the memo a plant's finance manager sends to the plant manager after a cost review.

Write from the numbered facts only. Rules:
- 3 to 5 short paragraphs, plain business English, no headings and no bullet points.
- Start with the total and what it is a share of, then the two or three biggest findings with who owns each and
  the first step, then what is shown but not counted and why, then one closing sentence on what to do this month.
- Use only numbers that appear in the facts, written exactly as they appear there. Do not add, subtract, round,
  convert or estimate anything. If a number is not in the facts, write the sentence without it.
- End every paragraph with the ids of the facts it relies on, in square brackets, e.g. [F2, F5].
- Do not invent causes. Where the facts do not say why, say what to check."""

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SHORT = re.compile(r"\$(\d+(?:\.\d+)?)([KM])\b")


def facts(review):
    """The facts the AI may use: id -> (text, source)."""
    ranked, totals, case = review["ranked"], review["totals"], review["case"]
    size = report.plant_size(case)
    cash = ranked[ranked.counted]
    first = (f"The five checks found {report.money(totals['total'])} a year of savings in {totals['cash_count']} actions"
             + (f", {totals['total'] / size['direct']:.1%} of the direct cost of {report.money(size['direct'])}" if size["direct"] else "")
             + f". {totals['count'] - totals['cash_count']} more findings are shown but not added "
             f"({report.money(totals['shown_not_counted'])}), so no dollar is counted twice.")
    out = {"F0": (first, "Cost Intelligence summary")}
    n = 1
    for _, r in cash.head(MAX_FACTS).iterrows():
        out[f"F{n}"] = (f"#{r['rank']} {r['check']}: {r['kind']} ({r['item']}{' · ' + r['detail'] if r['detail'] else ''}). "
                        f"{r['note']} Owner: {r['owner']}. Confidence: {r['confidence']}. First step: {r['action']}.",
                        f"{r['check']} · {r['item']}")
        n += 1
    shown = ranked[~ranked.counted].head(3)
    for _, r in shown.iterrows():
        out[f"F{n}"] = (f"Shown, not added: {r['kind']} ({r['item']}), {report.money(r['amount_usd'])} a year. Why not: {r['why_not']}.",
                        f"{r['check']} · {r['item']}")
        n += 1
    return out


def _numbers(text):
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def _allowed(text):
    """The numbers in a fact, plus short amounts written out in full: $35K may appear as $35,000 or 35000."""
    numbers = _numbers(text)
    for value, unit in SHORT.findall(text):
        full = float(value) * (1_000 if unit == "K" else 1_000_000)
        numbers.add(f"{full:.0f}")
        numbers.add(f"{full / 1_000_000:g}") if unit == "M" else None
    return numbers


def check_draft(text, given):
    """Return (paragraphs, problems). paragraphs: [(text without the ids, [source, ...])]."""
    allowed = set().union(*(_allowed(t) for t, _s in given.values()))
    problems, paragraphs = [], []
    for block in [b.strip() for b in text.split("\n") if b.strip()]:
        cited = re.findall(r"\[((?:F\d+\s*,?\s*)+)\]", block)
        ids = [i.strip() for group in cited for i in group.split(",") if i.strip()]
        body = re.sub(r"\s*\[(?:F\d+\s*,?\s*)+\]", "", block).strip()
        if not ids or any(i not in given for i in ids):
            problems.append(f"Paragraph without a valid source: {body[:60]}…")
        unknown = sorted(n for n in _numbers(body) - allowed if not (n.isdigit() and (int(n) < 20 or 1990 <= int(n) <= 2100)))
        if unknown:
            problems.append(f"Numbers not in the facts: {', '.join(unknown)}")
        sources = list(dict.fromkeys(given[i][1] for i in ids if i in given))
        paragraphs.append((body, sources))
    if not paragraphs:
        problems.append("The draft is empty.")
    return paragraphs, problems


def draft(review, api_key, model=MODEL):
    """Ask the AI for a memo and check it. Returns a dict; "problems" is empty when the draft passed."""
    from openai import OpenAI  # imported here so the app runs without it until someone asks for a draft

    given = facts(review)
    listing = "\n".join(f"{i}: {text}" for i, (text, _source) in given.items())
    response = OpenAI(api_key=api_key).responses.create(
        model=model, instructions=INSTRUCTIONS, temperature=0.2,
        input=f"Plant: {review['case']['company']}\n\nFacts:\n{listing}")
    paragraphs, problems = check_draft(response.output_text, given)
    usage = response.usage
    return {"paragraphs": paragraphs, "problems": problems, "model": response.model, "date": date.today().isoformat(),
            "raw": response.output_text, "facts": given,
            "tokens": {"input": usage.input_tokens, "output": usage.output_tokens} if usage else None}
