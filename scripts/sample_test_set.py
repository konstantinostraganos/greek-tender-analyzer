"""Draw the test set: a fixed random sample of newer tender notices.

Same source and filters as the development sample (open procedures, services
and supplies), but from a later period, so the frozen pipeline is measured on
documents that played no part in designing it.
"""

import csv
import random
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests

# Imported rather than copied, so the test set is guaranteed to use exactly
# the same API filters and metadata fields as the development sample.
from feasibility_spike import (
    BASE_URL,
    CONTRACT_TYPES,
    MAX_PAGES,
    PROCEDURE_TYPE_OPEN,
    post_with_retry,
    summarize_notice,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEV_MANIFEST_PATH = PROJECT_ROOT / "data" / "sample_manifest.csv"
TEST_MANIFEST_PATH = PROJECT_ROOT / "data" / "test_manifest.csv"

# The last twelve full months before the test set was drawn (December 2026).
PERIOD_START = date(2025, 12, 1)
PERIOD_END = date(2026, 11, 30)
# The API silently shrinks longer ranges; the development window spanned 179 days.
MAX_WINDOW_DAYS = 180

TEST_SIZE = 15
# Fixed before any test document was seen; never change it to redraw the sample.
RANDOM_SEED = 2026

# The registry now throttles long listings well before its documented limit,
# so pages are fetched more slowly than in the 2024 spike.
PAGE_PAUSE_SECONDS = 2


def windows(start, end):
    while start <= end:
        stop = min(start + timedelta(days=MAX_WINDOW_DAYS - 1), end)
        yield start, stop
        start = stop + timedelta(days=1)


def post_page(url, payload, attempts=5):
    # post_with_retry gives up after short waits (RuntimeError) and does not
    # retry dropped connections at all; both mean "slow down", so wait longer.
    for attempt in range(1, attempts + 1):
        try:
            return post_with_retry(url, payload)
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError, RuntimeError) as exc:
            # A 4xx error means our request is wrong and waiting will not fix it;
            # a 5xx error is the registry's own trouble and usually passes.
            if isinstance(exc, requests.HTTPError) and exc.response.status_code < 500:
                raise
            if attempt == attempts:
                raise
            wait = 30 * attempt
            print(f"    throttled by the registry, waiting {wait} s")
            time.sleep(wait)


def fetch_notices(contract_type, date_from, date_to):
    payload = {
        "contractType": contract_type,
        "procedureType": PROCEDURE_TYPE_OPEN,
        "dateFrom": date_from.isoformat(),
        "dateTo": date_to.isoformat(),
        "isModified": False,
    }
    notices = []
    for page in range(MAX_PAGES):
        data = post_page(f"{BASE_URL}/notice?page={page}", payload)
        notices.extend(data.get("content", []))
        print(f"    page {page + 1}/{data.get('totalPages', '?')}  ({len(notices)} notices)")
        if data.get("last", True):
            break
        time.sleep(PAGE_PAUSE_SECONDS)
    return notices


def dev_adams():
    with DEV_MANIFEST_PATH.open(encoding="utf-8-sig", newline="") as f:
        return {row["adam"] for row in csv.DictReader(f)}


def main():
    if TEST_MANIFEST_PATH.exists():
        # Redrawing after seeing documents would let the sample be picked, not drawn.
        sys.exit(f"{TEST_MANIFEST_PATH.name} already exists; the test set is drawn only once.")

    rows = []
    for code, label in CONTRACT_TYPES.items():
        for start, stop in windows(PERIOD_START, PERIOD_END):
            print(f"  {label}: {start} to {stop}")
            rows.extend(summarize_notice(n) for n in fetch_notices(code, start, stop))

    notices = list({row["adam"]: row for row in rows if row["adam"]}.values())
    excluded = dev_adams()
    candidates = [n for n in notices if not n["is_amendment"] and n["adam"] not in excluded]

    # Sorting first makes the draw depend only on the seed, not on API response order.
    candidates.sort(key=lambda n: n["adam"])
    sample = random.Random(RANDOM_SEED).sample(candidates, TEST_SIZE)

    # BOM so Greek text displays correctly when the file is opened in Excel.
    with TEST_MANIFEST_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(sample[0]))
        writer.writeheader()
        writer.writerows(sample)

    print(f"\n{len(notices)} notices listed, {len(candidates)} candidates, {TEST_SIZE} drawn")
    print(f"Wrote {TEST_MANIFEST_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
