"""Paths of the two document sets, so every script reads dev or test the same way.

The development set (30 documents, January-June 2024) was used to design the
pipeline. The test set (15 documents, December 2025 - November 2026) is scored
once, with the frozen code, to measure it on documents it was not designed on.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LABELS_DIR = PROJECT_ROOT / "data" / "labels"
PREDICTIONS_DIR = PROJECT_ROOT / "data" / "processed" / "predictions"


@dataclass(frozen=True)
class DocumentSet:
    name: str
    manifest: Path
    pdf_dir: Path
    document_labels: Path
    field_labels: Path
    predictions_dir: Path


# Separate folders keep the sets apart, so a development script can never
# read a test document or a test label by accident.
SETS = {
    "dev": DocumentSet(
        name="dev",
        manifest=PROJECT_ROOT / "data" / "sample_manifest.csv",
        pdf_dir=PROJECT_ROOT / "data" / "raw" / "pdfs",
        document_labels=LABELS_DIR / "document_types.csv",
        field_labels=LABELS_DIR / "fields.csv",
        predictions_dir=PREDICTIONS_DIR,
    ),
    "test": DocumentSet(
        name="test",
        manifest=PROJECT_ROOT / "data" / "test_manifest.csv",
        pdf_dir=PROJECT_ROOT / "data" / "raw" / "test_pdfs",
        document_labels=LABELS_DIR / "test" / "document_types.csv",
        field_labels=LABELS_DIR / "test" / "fields.csv",
        predictions_dir=PREDICTIONS_DIR / "test",
    ),
}


def pop_set_option(argv):
    """Remove '--set NAME' from an argument list; return (set, remaining arguments).

    Scripts keep their existing positional arguments, and dev stays the default,
    so every command already documented for the development set still works.
    """
    args = list(argv)
    if "--set" not in args:
        return SETS["dev"], args
    index = args.index("--set")
    if index + 1 >= len(args) or args[index + 1] not in SETS:
        raise SystemExit(f"--set must be followed by one of: {', '.join(SETS)}")
    chosen = SETS[args[index + 1]]
    del args[index:index + 2]
    return chosen, args


def load_document_labels(path):
    # utf-8-sig reads the file correctly whether or not Excel added a BOM.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {row["adam"].strip(): row["label"].strip() for row in csv.DictReader(handle)}
