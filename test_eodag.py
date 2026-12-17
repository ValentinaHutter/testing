import csv
import os
import time
from datetime import datetime, timezone

from pystac_client import Client

CATALOGUE = "https://catalogue.services.eodc.eu/"
COLLECTION = "BiomassLevel2a"
BBOX = [122, -35, 127, -30]
DATETIME = "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z"
LIMIT = 50
RUNS = 10
RESULTS = os.path.join("results", "biomass_search.csv")
FIELDS = ["timestamp_utc", "run", "status", "pages", "items", "seconds", "error"]


def main():
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    new_file = not os.path.exists(RESULTS)
    rows = []
    try:
        client = Client.open(CATALOGUE)
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"[:500]
        print(f"could not open catalogue: {msg}")
        rows.append({"timestamp_utc": now(), "run": 0, "status": "error", "pages": "", "items": "",
                     "seconds": "", "error": msg})
        write(rows, new_file)
        return

    for run in range(1, RUNS + 1):
        t0 = time.perf_counter()
        pages = []
        status, error = "ok", ""
        try:
            search = client.search(collections=[COLLECTION], bbox=BBOX, datetime=DATETIME, limit=LIMIT)
            for page in search.pages():
                pages.append(len(page.items))
        except Exception as e:
            status, error = "error", f"{type(e).__name__}: {e}".replace("\n", " ")[:500]
        seconds = time.perf_counter() - t0
        if status == "ok":
            print(f"run {run}: ok, pages {pages}, {seconds:.1f}s")
        else:
            print(f"run {run}: ERROR after pages {pages} ({seconds:.1f}s):\n  {error}")
        rows.append({"timestamp_utc": now(), "run": run, "status": status, "pages": " ".join(map(str, pages)),
                     "items": sum(pages), "seconds": round(seconds, 2), "error": error})
        if run < RUNS:
            time.sleep(3)

    write(rows, new_file)
    failed = sum(r["status"] != "ok" for r in rows)
    print(f"\n{RUNS - failed}/{RUNS} ok, results appended to {RESULTS}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write(rows, new_file):
    with open(RESULTS, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()