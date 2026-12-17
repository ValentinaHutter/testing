import csv
import os
import time
from datetime import datetime, timezone

from pystac_client import Client

CATALOGUE = "https://catalogue.services.eodc.eu/"

TESTS = [
    {"name": "biomass_area1", "collection": "BiomassLevel2a", "bbox": [122, -35, 127, -30],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 10, "pause": 3},
    {"name": "biomass_area2", "collection": "BiomassLevel2a", "bbox": [-86, -2, -81, 3],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 5, "pause": 3},
    {"name": "nisar", "collection": "NISAR_L1_RSLC_BETA_V1_1", "bbox": [-112, 55, -107, 60],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 5, "pause": 3},
    {"name": "sentinel2", "collection": "S2_MSI_L2A", "bbox": [-112, 55, -111, 56],
     "datetime": "2025-06-01T00:00:00Z/2025-06-08T00:00:00Z", "limit": 50, "runs": 3, "pause": 10},
]

RESULTS = os.path.join("results", "search_tests.csv")
OLD_RESULTS = os.path.join("results", "biomass_search.csv")  # first version, Biomass area 1 only
FIELDS = ["timestamp_utc", "test", "collection", "bbox", "run", "status", "pages", "items", "seconds", "error"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def migrate_old_results():
    """Move rows of the first version (Biomass area 1 only) into the new file."""
    if not os.path.exists(OLD_RESULTS) or os.path.exists(RESULTS):
        return
    t = TESTS[0]
    with open(OLD_RESULTS, newline="") as f:
        old = list(csv.DictReader(f))
    with open(RESULTS, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in old:
            w.writerow({**{k: r.get(k, "") for k in FIELDS}, "test": t["name"], "collection": t["collection"],
                        "bbox": " ".join(map(str, t["bbox"]))})
    os.remove(OLD_RESULTS)
    print(f"moved {len(old)} rows from {OLD_RESULTS} to {RESULTS}")


def write(rows):
    new_file = not os.path.exists(RESULTS)
    with open(RESULTS, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        w.writerows(rows)


def is_rate_limited(error):
    return '"429"' in error or "429 Client Error" in error or "Too Many Requests" in error


def run_test(client, t):
    rows = []
    bbox = " ".join(map(str, t["bbox"]))
    print(f"\n== {t['name']}: {t['collection']} bbox {t['bbox']} {t['datetime']}")
    for run in range(1, t["runs"] + 1):
        t0 = time.perf_counter()
        pages, status, error = [], "ok", ""
        try:
            search = client.search(collections=[t["collection"]], bbox=t["bbox"], datetime=t["datetime"],
                                   limit=t["limit"])
            for page in search.pages():
                pages.append(len(page.items))
        except Exception as e:
            status, error = "error", f"{type(e).__name__}: {e}".replace("\n", " ")[:500]
        seconds = time.perf_counter() - t0
        if status == "ok":
            print(f"run {run}: ok, pages {pages}, {seconds:.1f}s")
        else:
            print(f"run {run}: ERROR after pages {pages} ({seconds:.1f}s):\n  {error}")
        rows.append({"timestamp_utc": now(), "test": t["name"], "collection": t["collection"], "bbox": bbox,
                     "run": run, "status": status, "pages": " ".join(map(str, pages)), "items": sum(pages),
                     "seconds": round(seconds, 2), "error": error})
        if status == "error" and is_rate_limited(error):
            print(f"  rate limited (HTTP 429): skipping the remaining runs of {t['name']}")
            break
        if run < t["runs"]:
            time.sleep(t["pause"])
    ok = sum(r["status"] == "ok" for r in rows)
    print(f"{t['name']}: {ok}/{len(rows)} ok")
    return rows


def main():
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    migrate_old_results()
    try:
        client = Client.open(CATALOGUE)
    except Exception as e:  # catalogue not reachable at all: record it for every test and stop
        msg = f"{type(e).__name__}: {e}".replace("\n", " ")[:500]
        print(f"could not open catalogue: {msg}")
        write([{"timestamp_utc": now(), "test": t["name"], "collection": t["collection"],
                "bbox": " ".join(map(str, t["bbox"])), "run": 0, "status": "error", "pages": "", "items": "",
                "seconds": "", "error": msg} for t in TESTS])
        return

    all_rows = []
    for t in TESTS:
        rows = run_test(client, t)
        write(rows)
        all_rows += rows

    print("\nsummary:")
    for t in TESTS:
        rows = [r for r in all_rows if r["test"] == t["name"]]
        ok = [r for r in rows if r["status"] == "ok"]
        median = sorted(r["seconds"] for r in ok)[len(ok) // 2] if ok else None
        print(f"  {t['name']:15} {len(ok)}/{len(rows)} ok" + (f", median {median:.1f}s" if median is not None else ""))
    print(f"results appended to {RESULTS}")


if __name__ == "__main__":
    main()