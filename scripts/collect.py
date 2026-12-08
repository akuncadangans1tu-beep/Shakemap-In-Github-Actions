#!/usr/bin/env python3
"""Kumpulkan produk ShakeMap ke out/products + tulis GitHub Step Summary."""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

WS = Path(os.environ.get("GITHUB_WORKSPACE") or Path.cwd()).resolve()
OUT = Path(os.environ.get("SM_OUT") or WS / "out").resolve()
MAX_BYTES = 60 * 1024 * 1024
PATTERNS = [
    "*.png", "*.jpg", "*.jpeg", "*.pdf", "*.svg",
    "grid.xml", "grid.json", "*.grd", "*.tif", "*.tiff",
    "stationlist.xml", "event.xml", "info.json",
    "*.json", "*.csv", "*.txt", "*.zip",
    "*.shp", "*.shx", "*.dbf", "*.prj", "*.kml", "*.kmz",
    "*.conf", "*.log",
]


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} GB"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True)
    args = ap.parse_args()

    status_file = OUT / f"run-{args.mode}.json"
    status = json.loads(status_file.read_text()) if status_file.exists() else {"events": []}

    rows = []
    for ev in status.get("events", []):
        label = ev.get("label") or ev.get("id") or "unknown"
        ed = Path(ev.get("event_dir") or "")
        dest = OUT / "products" / args.mode / label
        count = size = skipped = 0
        if ed.is_dir():
            for p in sorted(ed.rglob("*")):
                if not p.is_file():
                    continue
                if not any(fnmatch.fnmatch(p.name, pat) for pat in PATTERNS):
                    continue
                sz = p.stat().st_size
                if sz > MAX_BYTES:
                    skipped += 1
                    continue
                target = dest / p.relative_to(ed)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, target)
                count += 1
                size += sz
        else:
            print(f"[collect] event_dir tidak ada: {ed}")
        rows.append({"label": label, "id": ev.get("id"), "ok": ev.get("ok", False),
                     "files": count, "bytes": size, "skipped_large": skipped,
                     "stages": ev.get("stages", {})})

    manifest = {"mode": args.mode,
                "collected_at": datetime.now(timezone.utc).isoformat(),
                "events": rows}
    (OUT / f"manifest-{args.mode}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    for r in rows:
        print(f"[collect] {r['label']}: {r['files']} file ({human(r['bytes'])}), "
              f"skip besar={r['skipped_large']}, ok={r['ok']}")

    sp = os.environ.get("GITHUB_STEP_SUMMARY")
    if sp:
        with open(sp, "a", encoding="utf-8") as f:
            f.write(f"## ShakeMap `{args.mode}`\n\n")
            f.write("| Event | Status | File | Ukuran |\n|---|---|---:|---:|\n")
            for r in rows:
                f.write(f"| `{r['id']}` | {'✅' if r['ok'] else '❌'} | "
                        f"{r['files']} | {human(r['bytes'])} |\n")
            f.write("\nProduk + log ada di artifact "
                    f"`shakemap-{args.mode}-run<N>`.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
