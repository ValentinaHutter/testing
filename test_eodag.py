import time
from pystac_client import Client
from pystac_client.exceptions import APIError
c = Client.open("https://catalogue.services.eodc.eu/")
for run in range(1, 11):
    t0 = time.perf_counter(); pages = []
    try:
        s = c.search(collections=["BiomassLevel2a"], bbox=[122, -35, 127, -30],
                     datetime="2025-12-01T00:00:00Z/2026-12-01T00:00:00Z", limit=50)
        for page in s.pages():
            pages.append(len(page.items))
        print(f"run {run}: ok, pages {pages}, {time.perf_counter() - t0:.1f}s")
    except APIError as e:
        print(f"run {run}: ERROR after pages {pages} ({time.perf_counter() - t0:.1f}s):\n  {str(e)[:800]}")
    time.sleep(3)