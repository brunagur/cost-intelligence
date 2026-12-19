"""The memo guardrails: a draft with a number that is not in the facts, or a paragraph without a source, is rejected."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ai_memo  # noqa: E402
import make_data  # noqa: E402
import report  # noqa: E402

REVIEW = report.build_review(make_data.build_case("food", 2027))


def test_facts_cover_the_total_and_the_top_findings():
    given = ai_memo.facts(REVIEW)
    assert "F0" in given and len(given) >= 4
    assert report.money(REVIEW["totals"]["total"]) in given["F0"][0]


def test_good_draft_passes():
    given = ai_memo.facts(REVIEW)
    text = given["F0"][0] + " [F0]\n\n" + given["F1"][0] + " [F1]"
    paragraphs, problems = ai_memo.check_draft(text, given)
    assert problems == [] and len(paragraphs) == 2
    assert paragraphs[1][1] == [given["F1"][1]]


def test_invented_number_is_rejected():
    given = ai_memo.facts(REVIEW)
    paragraphs, problems = ai_memo.check_draft("The plant can save $987,654 next year. [F0]", given)
    assert any("Numbers not in the facts" in p for p in problems)


def test_paragraph_without_source_is_rejected():
    given = ai_memo.facts(REVIEW)
    _, problems = ai_memo.check_draft("Purchasing should start this month.", given)
    assert any("without a valid source" in p for p in problems)


def test_short_amount_may_be_written_in_full():
    given = {"F0": ("Savings of $35K a year.", "summary")}
    _, problems = ai_memo.check_draft("Savings of $35,000 a year. [F0]", given)
    assert problems == []
