import csv
import os
import time
from datetime import datetime, timedelta, timezone

from eodc_connect.auth import EODCConnection
from pystac_client import Client
import requests

user = str(os.getenv("USERNAME"))
pwd = str(os.getenv("PASSWORD"))
conn = EODCConnection(user, pwd)
token = conn.get_access_token()

CATALOGUE = "https://catalogue.services.eodc.eu/"

TESTS = [
    {"name": "nisar_soil_moisture", "file": "nisar_soil_moisture.csv", 
     "collection": "NISAR_L3_SME2_PROVISIONAL_V1", "limit": 50, "runs": 10, "pause": 60},
]

RESULTS_DIR = "results"
FIELDS = ["timestamp_utc", "test", "collection", "run", "status", "seconds", "error"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today():
    start = datetime.now(timezone.utc) - timedelta(3)
    end = start = datetime.now(timezone.utc) - timedelta(2)
    return start.strftime("%Y-%m-%d") + "/" + end.strftime("%Y-%m-%d")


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
    t['datetime'] = today()
    print(f"\n== {t['name']}: {t['collection']} {t['datetime']}")
    pages, status, error = [], "ok", ""
    try:
        search = client.search(collections=[t["collection"]], datetime=t["datetime"],
                                limit=t["limit"])
        item = list(search.items())[0]
        for asset in item.assets:
            href = item.assets[asset].href
    except Exception as e:
        status, error = "error", f"{type(e).__name__}: {e}".replace("\n", " ")[:500]
    t0 = time.perf_counter()
    for run in range(1, t["runs"] + 1):
        if conn.is_token_expired():
            conn.refresh()
        token = conn.get_access_token()
        response = requests.get(
            href,
            headers={"Authorization": f"Bearer {token}"},
            allow_redirects=False,
            timeout=60,
        )
        print(response.status_code, response.text)
        if response.status_code == 302:
            break
        if run < t["runs"]:
            time.sleep(t["pause"])
    seconds = time.perf_counter() - t0
    rows.append({"timestamp_utc": now(), "test": t["name"], "collection": t["collection"],
                    "run": run, "status": status, "seconds": round(seconds, 2), "error": error})
    if status == "error" and is_rate_limited(error):
        print(f"  rate limited (HTTP 429): skipping the remaining runs of {t['name']}")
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
                "run": 0, "status": "error", "seconds": "", "error": msg}])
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
