"""Participation sheet for one tender PDF: Step 0, then the three fields.

Shared by the command line (__main__.py) and the web demo (streamlit_app.py), so
both show exactly the pipeline that was evaluated, only presented differently.
"""

from dataclasses import dataclass, field as dataclass_field
from pathlib import Path

from tender_analyzer.document_check import DEFAULT_MODEL, classify_document
from tender_analyzer.field_extraction import extract_field_with_second_look, quote_found
from tender_analyzer.pages import extract_pages

# Same cache folders as the evaluation scripts, so a PDF already processed there
# costs no tokens here. Assumes the package runs from the repository (editable
# install), which is also how the demo is deployed.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CACHE_ROOT = PROJECT_ROOT / "data" / "processed" / "llm_cache"
MODEL_FOLDER = DEFAULT_MODEL.replace("/", "_")
CHECK_CACHE_DIR = CACHE_ROOT / MODEL_FOLDER
FIELDS_CACHE_DIR = CACHE_ROOT / "fields" / MODEL_FOLDER

FULL_TENDER = "full_tender"
FIELDS = ("deadline", "estimated_value", "bid_guarantee")

DOCUMENT_NAMES = {
    "full_tender": "πλήρης διακήρυξη",
    "summary": "περίληψη διακήρυξης",
    "eu_notice": "προκήρυξη ΕΕ",
    "decision": "απόφαση",
    "extension": "παράταση",
    "other": "άλλο έγγραφο",
}
FIELD_NAMES = {"deadline": "Προθεσμία", "estimated_value": "Αξία", "bid_guarantee": "Εγγύηση"}
# Statuses whose answer is the value itself; the rest are described in words.
VALUE_STATUSES = {"stated", "required"}
STATUS_TEXT = {
    "explicitly_not_required": "Δεν απαιτείται",
    "optional": "Προαιρετική",
    "refers_elsewhere": "Παραπέμπει αλλού",
    "not_mentioned": "Δεν αναφέρεται",
}


@dataclass
class Analysis:
    check: object
    # Kept so a front end can show the cited page without reading the PDF again.
    pages: list = dataclass_field(default_factory=list)
    fields: list = dataclass_field(default_factory=list)
    # Checked here, not at display time, so every front end gets the same verdict.
    quote_ok: dict = dataclass_field(default_factory=dict)

    @property
    def tokens(self):
        # Cached answers keep the token counts of their original call;
        # only fresh calls cost anything now.
        items = [self.check, *self.fields]
        return sum(item.prompt_tokens + item.completion_tokens for item in items if not item.cached)


def analyze(pdf_path, client, progress=None):
    """Run Step 0 and, for a full tender, the three fields.

    progress, if given, is called with a short Greek description before each step,
    so a front end can show where a run that may take a minute currently is.
    """
    report = progress or (lambda step: None)

    report("Ανάγνωση του PDF")
    pages = extract_pages(pdf_path)
    report("Βήμα 0: είναι πλήρης διακήρυξη;")
    check = classify_document(pages, client, cache_dir=CHECK_CACHE_DIR)
    analysis = Analysis(check=check, pages=pages)
    # Fields were only measured on full tenders; on anything else the answers
    # would come with no known accuracy, so we stop rather than guess.
    if check.label != FULL_TENDER:
        return analysis

    text_by_page = {page.number: page.text for page in pages}
    for name in FIELDS:
        report(f"Αναζήτηση: {FIELD_NAMES[name]}")
        answer = extract_field_with_second_look(pages, name, client, cache_dir=FIELDS_CACHE_DIR)
        analysis.fields.append(answer)
        page_text = text_by_page.get(answer.page, "")
        analysis.quote_ok[name] = bool(answer.quote) and quote_found(answer.quote, page_text)
    return analysis


def field_text(answer):
    """The answer as the reader should see it: the value, or its status in words."""
    if answer.status is None:
        return f"σφάλμα ({answer.error})"
    if answer.status in VALUE_STATUSES:
        return answer.value or "(χωρίς τιμή)"
    return STATUS_TEXT.get(answer.status, answer.status)


def indicator(answer, quote_ok):
    """Return (is_confident, message) for an answer that cites a page."""
    # An unverified quote is the stronger warning: the evidence itself is in doubt.
    if not quote_ok:
        return False, "⚠️ η απόδειξη δεν ταιριάζει ακριβώς, έλεγξε τη σελίδα"
    if answer.second_look:
        return False, "⚠️ χαμηλότερη βεβαιότητα, έλεγξε τη σελίδα"
    return True, "✅"
