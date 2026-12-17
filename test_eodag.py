import csv
import os
import time
from datetime import datetime, timezone

from pystac_client import Client

CATALOGUE = "https://catalogue.services.eodc.eu/"

TESTS = [
    {"name": "biomass_area1", "file": "biomass.csv", "collection": "BiomassLevel2a", "bbox": [122, -35, 127, -30],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 10, "pause": 3},
    {"name": "biomass_area2", "file": "biomass.csv", "collection": "BiomassLevel2a", "bbox": [-86, -2, -81, 3],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 5, "pause": 3},
    {"name": "nisar", "file": "nisar.csv", "collection": "NISAR_L1_RSLC_BETA_V1_1", "bbox": [-112, 55, -107, 60],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 5, "pause": 3},
    {"name": "nisar", "file": "nisar.csv", "collection": "NISAR_L1_RSLC_BETA_V1_1", "bbox": [163,77,168,82],
     "datetime": "2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", "limit": 50, "runs": 5, "pause": 3},
    {"name": "sentinel2", "file": "sentinel2.csv", "collection": "S2_MSI_L2A", "bbox": [-112, 55, -111, 56],
     "datetime": "2025-06-01T00:00:00Z/2025-06-08T00:00:00Z", "limit": 50, "runs": 3, "pause": 10},
]

RESULTS_DIR = "results"
FIELDS = ["timestamp_utc", "test", "collection", "bbox", "run", "status", "pages", "items", "seconds", "error"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write(path, rows):
    new_file = not os.path.exists(path)
    with open(path, "a", newline="") as f:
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
    os.makedirs(RESULTS_DIR, exist_ok=True)
    try:
        client = Client.open(CATALOGUE)
    except Exception as e:
        msg = f"{type(e).__name__}: {e}".replace("\n", " ")[:500]
        print(f"could not open catalogue: {msg}")
        for t in TESTS:
            write(os.path.join(RESULTS_DIR, t["file"]), [{
                "timestamp_utc": now(), "test": t["name"], "collection": t["collection"],
                "bbox": " ".join(map(str, t["bbox"])), "run": 0, "status": "error", "pages": "", "items": "",
                "seconds": "", "error": msg}])
        return

    all_rows = []
    for t in TESTS:
        rows = run_test(client, t)
        write(os.path.join(RESULTS_DIR, t["file"]), rows)
        all_rows += rows

    print("\nsummary:")
    for t in TESTS:
        rows = [r for r in all_rows if r["test"] == t["name"]]
        ok = [r for r in rows if r["status"] == "ok"]
        median = sorted(r["seconds"] for r in ok)[len(ok) // 2] if ok else None
        print(f"  {t['name']:15} {len(ok)}/{len(rows)} ok" + (f", median {median:.1f}s" if median is not None else ""))
    files = ", ".join(dict.fromkeys(os.path.join(RESULTS_DIR, t["file"]) for t in TESTS))
    print(f"results appended to {files}")


if __name__ == "__main__":
    main()
