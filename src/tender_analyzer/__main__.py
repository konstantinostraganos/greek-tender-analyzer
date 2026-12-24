"""Command line entry point: python -m tender_analyzer <tender.pdf>

Prints the participation sheet for one tender PDF: the Step 0 document check,
then the three fields, each with page, quote and a confidence indicator.
"""

import argparse
import sys
from pathlib import Path

from openai import RateLimitError

from tender_analyzer.document_check import make_client
from tender_analyzer.sheet import (
    DOCUMENT_NAMES,
    FIELD_NAMES,
    FULL_TENDER,
    analyze,
    field_text,
    indicator,
)


def _field_lines(answer, quote_ok):
    label = f"{FIELD_NAMES[answer.field]}:".ljust(11)
    text = field_text(answer)
    if answer.status is None or answer.page is None:
        return [f"{label}{text}"]
    return [
        f"{label}{text}  (σελ. {answer.page})  {indicator(answer, quote_ok)[1]}",
        f"           «{answer.quote}»",
    ]


def format_sheet(pdf_path, analysis):
    check = analysis.check
    lines = [f"Αρχείο: {Path(pdf_path).name}", ""]
    if check.label is None:
        lines.append(f"Έγγραφο: δεν ήταν δυνατό να κριθεί ⚠️  ({check.reason})")
        return "\n".join(lines)

    page = f" (σελ. {check.evidence_page})" if check.evidence_page else ""
    mark = "✅" if check.label == FULL_TENDER else "⛔"
    lines.append(f"Έγγραφο:   {DOCUMENT_NAMES.get(check.label, check.label)}{page} {mark}")
    if not check.quotes_verified:
        lines.append("           ⚠️ η απόδειξη δεν ταιριάζει ακριβώς, έλεγξε τη σελίδα")
    if check.label != FULL_TENDER:
        lines.append(f"           Λόγος: {check.reason}")
        lines.append("           Τα πεδία δεν εξάγονται: η ακρίβειά τους μετρήθηκε μόνο σε πλήρεις διακηρύξεις.")
        return "\n".join(lines)

    lines.append("")
    for answer in analysis.fields:
        lines.extend(_field_lines(answer, analysis.quote_ok[answer.field]))
    lines.append("")
    lines.append(f"Tokens: {analysis.tokens}" + ("  (όλα από την cache)" if analysis.tokens == 0 else ""))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m tender_analyzer",
        description="Participation sheet for a Greek public tender PDF.",
    )
    parser.add_argument("pdf", type=Path, help="path to the tender PDF")
    args = parser.parse_args(argv)
    if not args.pdf.is_file():
        parser.error(f"δεν βρέθηκε το αρχείο: {args.pdf}")

    try:
        analysis = analyze(args.pdf, make_client())
    except RateLimitError:
        # The client already retried; finished calls are cached, so a rerun resumes.
        print("Εξαντλήθηκε το όριο του Groq. Δοκίμασε αργότερα, ό,τι έγινε ήδη είναι στην cache.",
              file=sys.stderr)
        return 1
    print(format_sheet(args.pdf, analysis))
    return 0


if __name__ == "__main__":
    sys.exit(main())
