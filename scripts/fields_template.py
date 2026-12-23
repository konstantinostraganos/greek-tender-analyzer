"""Create the empty field-label file for the readable full tenders of a set.

The rows are generated so that every document and field appears exactly once
and nothing has to be typed except the answers. An existing file is never
overwritten, because it holds manual work.

Usage: python scripts\\fields_template.py [--set test]
"""

import csv
import sys

from tender_analyzer.pages import extract_pages

# Works because Python puts this script's own folder (scripts/) on the import path.
from document_sets import PROJECT_ROOT, load_document_labels, pop_set_option
from evaluate_document_check import POSITIVE_LABEL

FIELDS = ("deadline", "estimated_value", "bid_guarantee")
COLUMNS = ("adam", "field", "status", "value", "page", "notes", "quote")

# Same threshold as the Step 0 checker: such documents cannot be read, so a value
# labeled from the PDF could never be found in their text by any method.
MAX_UNRELIABLE_SHARE = 0.5


def main():
    doc_set, extra = pop_set_option(sys.argv[1:])
    if extra:
        raise SystemExit(f"unexpected arguments: {' '.join(extra)}")

    out_path = doc_set.field_labels
    if out_path.exists():
        print(f"{out_path.relative_to(PROJECT_ROOT)} already exists, left unchanged")
        return

    adams, skipped = [], []
    for adam, label in load_document_labels(doc_set.document_labels).items():
        if label != POSITIVE_LABEL:
            continue
        pages = extract_pages(doc_set.pdf_dir / f"{adam}.pdf")
        unreliable_share = sum(1 for page in pages if not page.reliable) / max(len(pages), 1)
        (skipped if unreliable_share > MAX_UNRELIABLE_SHARE else adams).append(adam)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for adam in adams:
            for field in FIELDS:
                writer.writerow([adam, field, "", "", "", "", ""])

    print(f"Wrote {out_path.relative_to(PROJECT_ROOT)}: {len(adams)} documents x {len(FIELDS)} fields")
    print(f"Skipped as unreadable: {', '.join(skipped) or 'none'}")


if __name__ == "__main__":
    main()
