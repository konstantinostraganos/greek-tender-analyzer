"""Turn a tender PDF into per-page text ready for every later stage.

This is the only module that talks to the PDF library, so switching
libraries later (for example, to reduce deployment size) changes this file alone.
"""

import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from tender_analyzer.normalize import normalize_text
from tender_analyzer.reliability import assess_reliability


@dataclass(frozen=True)
class Page:
    number: int
    raw_text: str
    text: str
    reliable: bool
    issues: tuple[str, ...]


def _image_coverage(pdf_page):
    # Overlapping images may be counted twice, so the result is capped at 1.0;
    # the question is only whether a page is mostly image, not the exact share.
    page_area = pdf_page.rect.width * pdf_page.rect.height
    if page_area == 0:
        return 0.0
    covered = 0.0
    for info in pdf_page.get_image_info():
        box = pymupdf.Rect(info["bbox"]) & pdf_page.rect
        if not box.is_empty:
            covered += box.width * box.height
    return min(covered / page_area, 1.0)


def extract_pages(pdf_path):
    pages = []
    with pymupdf.open(Path(pdf_path)) as doc:
        for index, pdf_page in enumerate(doc):
            # raw_text is kept untouched so quotes shown to users match the PDF exactly;
            # all searching and matching happens on the normalized text instead.
            raw = pdf_page.get_text()
            text = normalize_text(raw)
            verdict = assess_reliability(text, image_coverage=_image_coverage(pdf_page))
            pages.append(
                Page(
                    # Physical page number, starting at 1, to match what a PDF viewer shows.
                    number=index + 1,
                    raw_text=raw,
                    text=text,
                    reliable=verdict.reliable,
                    issues=verdict.issues,
                )
            )
    return pages


# --- Evidence images for the demo -------------------------------------------------
# Added for the web demo; extract_pages above, which the evaluation measured, is
# unchanged. Kept here so this stays the only module that uses the PDF library.

# Fraction of the quote's words that must appear in one unbroken run before a
# partial match is highlighted; below it, nothing is highlighted rather than
# risking a mark on the wrong sentence.
MIN_PARTIAL_SHARE = 0.6
MIN_PARTIAL_WORDS = 3
# Space kept above and below the highlighted lines in a cropped image, in points.
CROP_MARGIN = 60
EDGE_PUNCTUATION = "«»\"'“”‘’()[]{},.;:·…!?-–—"


def _word_key(word):
    # Same normalization as the searchable text, so a quote verified on page.text
    # can be found among the raw words drawn on the page. Accents are dropped too,
    # because Greek capitals are usually written without them ("ΑΞΙΑΣ" vs "αξίας").
    text = normalize_text(word).strip(EDGE_PUNCTUATION).lower()
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _locate_quote(words, quote):
    """Return (indices of the matched page words, 'exact' | 'partial' | 'not_found')."""
    # Words that are only punctuation (a lone "," in "ημέρα , ώρα") are skipped on
    # both sides; positions keep track of where the rest sit among the page words.
    positions, page_keys = [], []
    for index, word in enumerate(words):
        key = _word_key(word[4])
        if key:
            positions.append(index)
            page_keys.append(key)
    quote_keys = [key for key in (_word_key(token) for token in quote.split()) if key]
    if not quote_keys:
        return [], "not_found"

    # Longest unbroken run of quote words found in the same order on the page.
    best_page_start, best_length = 0, 0
    for page_start in range(len(page_keys)):
        for quote_start in range(len(quote_keys)):
            length = 0
            while (page_start + length < len(page_keys)
                   and quote_start + length < len(quote_keys)
                   and page_keys[page_start + length] == quote_keys[quote_start + length]):
                length += 1
            if length > best_length:
                best_page_start, best_length = page_start, length
        if best_length == len(quote_keys):
            break

    indices = positions[best_page_start:best_page_start + best_length]
    if best_length == len(quote_keys):
        return indices, "exact"
    if best_length >= MIN_PARTIAL_WORDS and best_length >= MIN_PARTIAL_SHARE * len(quote_keys):
        return indices, "partial"
    return [], "not_found"


def render_evidence(pdf_bytes, page_number, quote, crop=True, zoom=2.0):
    """Draw one PDF page as a PNG with the quote highlighted.

    Returns (png_bytes, match) where match is 'exact', 'partial' or 'not_found'.
    With crop=True and a match, only a band of the page around the quote is drawn,
    so the evidence is readable at once; otherwise the whole page is drawn.
    """
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page = doc[page_number - 1]
        words = page.get_text("words")
        indices, match = _locate_quote(words, quote) if quote else ([], "not_found")

        # One highlight per text line reads like a marker pen; one per word leaves gaps.
        lines = {}
        for index in indices:
            x0, y0, x1, y1, _, block, line, _ = words[index]
            box = pymupdf.Rect(x0, y0, x1, y1)
            key = (block, line)
            lines[key] = lines[key] | box if key in lines else box
        for box in lines.values():
            page.add_highlight_annot(box)

        clip = page.rect
        if crop and lines:
            top = min(box.y0 for box in lines.values()) - CROP_MARGIN
            bottom = max(box.y1 for box in lines.values()) + CROP_MARGIN
            clip = pymupdf.Rect(page.rect.x0, max(top, page.rect.y0),
                                page.rect.x1, min(bottom, page.rect.y1))
        # The document is opened from memory and never saved, so the annotation
        # exists only in this image.
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, annots=True)
        return pixmap.tobytes("png"), match
