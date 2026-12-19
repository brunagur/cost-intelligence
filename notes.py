"""Reads the free-text notes of the production log and names the reason of each stop.

Operators write short notes in whatever language and spelling they use ("waiting for raw mat",
"ממתינים לחומר גלם", "SETUP NEW SKU"). This classifier is a list of keywords per reason, in English
and Hebrew, and it is measured: evaluate.py scores it against the true reasons of the generated logs.
A fine-tuned small model is the next step for a real plant, where the notes are messier; the
keyword version has no cost, runs offline and is easy to audit.
"""
import re

REASONS = ["Changeover", "Breakdown", "Waiting for material", "Quality hold", "Planned maintenance", "No operator"]

KEYWORDS = {
    "Changeover": ["changeover", "change over", "setup", "set-up", "set up", "format change", "cleaning between", "cip",
                   "tool change", "החלפת מוצר", "סט-אפ", "סטאפ", "ניקוי בין", "החלפת תבנית", "החלפה"],
    "Breakdown": ["failure", "fault", "torn", "down", "jam", "bearing", "plc", "error", "broke", "תקלה", "קרע", "נתקע", "שבר"],
    "Waiting for material": ["waiting for raw", "raw mat", "no cartons", "no film", "not released", "pallet late",
                             "waiting forklift", "material", "ממתינים לחומר", "חומר גלם", "חסר אריז", "אין חומר", "מחסן"],
    "Quality hold": ["qc hold", "qc ", "quality", "out of spec", "re-inspection", "reinspection", "metal detector",
                     "label mismatch", "foreign body", "weight", "בדיקת איכות", "משקל", "חריגה", "איכות"],
    "Planned maintenance": ["pm ", "pm weekly", "planned maintenance", "preventive", "lubrication", "filter change",
                            "calibration", "טיפול מונע", "תחזוקה", "כיול"],
    "No operator": ["no operator", "short staff", "operator sick", "break overlap", "חסר עובד", "כוח אדם", "מחסור"],
}
# "material not released by QC" is a material wait, not a quality hold: the waiting rules win over the QC rules
ORDER = ["Planned maintenance", "Changeover", "Waiting for material", "No operator", "Quality hold", "Breakdown"]


def _norm(text):
    text = str(text).lower().replace("-", " ")
    return " " + re.sub(r"\s+", " ", text).strip() + " "


def classify(note):
    """The reason of one note, and the keyword that decided it ('Unclassified' when none matches)."""
    text = _norm(note)
    for reason in ORDER:
        for word in KEYWORDS[reason]:
            if word in text or word.replace(" ", "") in text.replace(" ", ""):
                return reason, word.strip()
    return "Unclassified", ""


def classify_all(notes):
    """Two lists, reasons and the keywords that decided them, for a series of notes."""
    pairs = [classify(n) for n in notes]
    return [p[0] for p in pairs], [p[1] for p in pairs]
