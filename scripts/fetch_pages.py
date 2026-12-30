"""Download old and new copies of public home pages from the Wayback Machine.

One request every few seconds, each page once. Stops at the first sign that the
Archive wants less traffic (HTTP 429), so run it again later to carry on.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "selectormend-research/0.1 (generic research client)"
DELAY = 6.0


def main() -> int:
    plan = json.loads((ROOT / "scripts/pages.json").read_text())
    out = ROOT / "data/pages"
    out.mkdir(parents=True, exist_ok=True)
    index_path = out / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    for split in ("dev", "test"):
        for site, spec in plan[split].items():
            url = spec["url"]
            for date in spec["dates"]:
                key = f"{site}-{date[:4]}"
                if key in index:
                    continue
                req = urllib.request.Request(
                    f"https://web.archive.org/web/{date}id_/{url}",
                    headers={"User-Agent": UA, "Accept-Encoding": "identity"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        body, final = resp.read(), resp.geturl()
                except urllib.error.HTTPError as err:
                    print(key, "HTTP", err.code, flush=True)
                    if err.code == 429:
                        print("The Archive asked us to slow down. Stopping.")
                        return 2
                    time.sleep(DELAY)
                    continue
                except OSError as err:
                    print(key, "failed:", err, flush=True)
                    time.sleep(DELAY)
                    continue
                if body[:2] == b"\x1f\x8b":
                    import gzip
                    body = gzip.decompress(body)
                (out / f"{key}.html").write_bytes(body)
                index[key] = {"site": site, "split": split, "snapshot": final, "bytes": len(body),
                              "fetched": time.strftime("%Y-%m-%d")}
                index_path.write_text(json.dumps(index, indent=1))
                print(key, len(body), final, flush=True)
                time.sleep(DELAY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
