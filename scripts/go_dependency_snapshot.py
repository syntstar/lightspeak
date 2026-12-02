"""Print a GitHub dependency snapshot for server/go.mod (Dependency Submission API).

GitHub's own Go graph job only runs on Dependabot's schedule, so security
alerts would otherwise lag behind go.mod by up to a month. CI submits this
snapshot on every push to main.

Usage (from server/): python3 ../scripts/go_dependency_snapshot.py <sha> <ref> <run-id>
"""
from datetime import datetime, timezone
import json
import subprocess
import sys


def modules() -> list[dict]:
    out = subprocess.run(["go", "list", "-m", "-json", "all"], check=True, capture_output=True, text=True).stdout
    # `go list -json` prints concatenated objects, not a JSON array.
    dec, i, mods = json.JSONDecoder(), 0, []
    while True:
        while i < len(out) and out[i].isspace():
            i += 1
        if i >= len(out):
            return mods
        obj, i = dec.raw_decode(out, i)
        mods.append(obj)


def direct_requires() -> set[str]:
    mod = json.loads(subprocess.run(["go", "mod", "edit", "-json"], check=True, capture_output=True, text=True).stdout)
    return {r["Path"] for r in mod.get("Require") or [] if not r.get("Indirect")}


def snapshot(mods: list[dict], direct: set[str], sha: str, ref: str, run: str) -> dict:
    resolved = {}
    for m in mods:
        if m.get("Main") or not m.get("Version"):
            continue
        purl = f"pkg:golang/{m['Path']}@{m['Version']}"
        resolved[purl] = {
            "package_url": purl,
            "relationship": "direct" if m["Path"] in direct else "indirect",
            "scope": "runtime",
        }
    return {
        "version": 0,
        "sha": sha,
        "ref": ref,
        "job": {"correlator": "lightspeak-go-server", "id": run},
        "detector": {"name": "lightspeak-go-list", "version": "1", "url": "https://github.com/syntstar/lightspeak"},
        "scanned": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifests": {
            "server/go.mod": {
                "name": "server/go.mod",
                "file": {"source_location": "server/go.mod"},
                "resolved": resolved,
            }
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    json.dump(snapshot(modules(), direct_requires(), *sys.argv[1:]), sys.stdout)
