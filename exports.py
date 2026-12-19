"""The two files a visitor can take away: an Excel workbook with the findings and the detail tables,
and a Word memo. Both are assembled by code from the review; the AI memo, when there is one, is used
for the Word file's first page."""
import io
from datetime import date

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

import report

FINDING_COLUMNS = {"rank": "Rank", "check": "Check", "kind": "Finding", "item": "Item", "detail": "Detail",
                   "amount_usd": "$ a year", "counted": "In the total", "why_not": "If not, why", "confidence": "Confidence",
                   "owner": "Owner", "action": "First step", "since": "Since", "note": "Note"}


def excel_bytes(review):
    ranked, result, case = review["ranked"], review["result"], review["case"]
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as xl:
        f = ranked[list(FINDING_COLUMNS)].rename(columns=FINDING_COLUMNS)
        f["In the total"] = f["In the total"].map({True: "yes", False: "no"})
        f.to_excel(xl, sheet_name="Findings", index=False)
        sheets = [("Cost vs standard", result["variances"]), ("Suppliers", result["suppliers"]),
                  ("Price vs index", result["index_series"]), ("Energy by period", result["energy_split"].reset_index()),
                  ("Idle power", result["idle"]), ("Margins", result["margins"]), ("Downtime causes", result["pareto"]),
                  ("Scrap by month", result["scrap"]), ("Notes as read", result["downtime"]),
                  ("Market indices", case.get("market", pd.DataFrame()))]
        for name, table in sheets:
            if not table.empty:
                table.to_excel(xl, sheet_name=name, index=False)
        for sheet in xl.sheets.values():
            for column in sheet.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in column[:200])
                sheet.column_dimensions[column[0].column_letter].width = min(max(10, width + 2), 60)
            sheet.freeze_panes = "A2"
    return buffer.getvalue()


def memo_paragraphs(review):
    """The memo assembled by code: fixed sentences around the numbers."""
    case, ranked, totals = review["case"], review["ranked"], review["totals"]
    size = report.plant_size(case)
    cash = ranked[ranked.counted]
    share = f"{totals['total'] / size['direct']:.1%} of the direct cost, " if size["direct"] and "production" in case else ""
    scope = (f"({size['products']} products, {size['lines']} lines, direct cost {report.money(size['direct'])})" if "production" in case
             else f"(purchases of {report.money(size['direct'])})")
    out = [f"The five checks of Cost Intelligence read {size['months']} months of {case['company']}'s tables {scope}. They found "
           f"{report.money(totals['total'])} a year of savings in {totals['cash_count']} actions, {share}with every dollar counted "
           f"once. {totals['count'] - totals['cash_count']} more findings are shown without being added."]
    if not cash.empty:
        owners = ", ".join(f"{o} {report.money(v)}" for o, v in totals["by_owner"].items())
        out.append(f"By owner: {owners}.")
        for _, r in cash.head(5).iterrows():
            detail = f" ({r.detail})" if r.detail else ""
            out.append(f"{r['rank']}. {r.kind}: {r["item"]}{detail}, {report.money(r.amount_usd)} a year. {r.note} "
                       f"Owner: {r.owner}. First step: {r.action}.")
    shown = ranked[~ranked.counted]
    if not shown.empty:
        out.append("Shown but not added, so the total stays honest: " + "; ".join(
            f"{r.kind} ({r["item"]}, {report.money(r.amount_usd)}: {r.why_not.lower()})" for _, r in shown.iterrows()) + ".")
    out.append("Every amount is a difference between what was paid and a reference the plant already has: its standard cost, "
               "the best price paid to another supplier, last year's relation to a public index, its own tariff and overhead pools. "
               "The next step is to confirm the top items with their owners and turn each into a dated action.")
    return out


def memo_docx_bytes(review, ai_memo=None):
    case = review["case"]
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    title = doc.add_paragraph()
    run = title.add_run("Cost Intelligence · review memo")
    run.bold = True
    run.font.size = Pt(18)
    sub = doc.add_paragraph(f"{case['company']} · {report.plant_size(case)['year']} · prepared {date.today():%d %b %Y}")
    sub.runs[0].font.color.rgb = RGBColor(0x5B, 0x64, 0x72)
    for text in (ai_memo or memo_paragraphs(review)):
        p = doc.add_paragraph(text)
        p.paragraph_format.space_after = Pt(8)
    doc.add_paragraph()
    h = doc.add_paragraph()
    h.add_run("All findings").bold = True
    ranked = review["ranked"]
    table = doc.add_table(rows=1, cols=6)
    table.style = "Light Grid Accent 1"
    for cell, name in zip(table.rows[0].cells, ["#", "Check", "Finding", "Item", "$ / year", "Owner"]):
        cell.text = name
    for _, r in ranked.iterrows():
        cells = table.add_row().cells
        values = [str(r["rank"]), r.check, r.kind + (f" ({r.detail})" if r.detail else ""), r["item"],
                  f"{r.amount_usd:,.0f}" + ("" if r.counted else " *"), r.owner]
        for cell, value in zip(cells, values):
            cell.text = value
    note = doc.add_paragraph("* shown, not added to the total (see the review for the reason)")
    note.runs[0].font.size = Pt(9)
    note.alignment = WD_ALIGN_PARAGRAPH.LEFT
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
