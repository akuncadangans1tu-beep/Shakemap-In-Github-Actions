#!/usr/bin/env bash
# Diagnostik: jangan pakai `set -e`, semua error boleh lanjut.
set -uo pipefail

OUTD="${SM_OUT:-$PWD/out}/doctor"
mkdir -p "$OUTD"

{
  date -u
  uname -a
  df -h /
  free -h
  command -v python; python -V
  micromamba --version 2>/dev/null || true
} > "$OUTD/system.txt" 2>&1

micromamba list > "$OUTD/conda-list.txt" 2>&1 || true

BINDIR="$(python -c 'import sys,os;print(os.path.dirname(sys.executable))')"
ls -1 "$BINDIR" | grep -Ei '^(shake|sm_|mapping|make_|grid)' > "$OUTD/binaries.txt" 2>&1 || true

: > "$OUTD/cli-help.txt"
while read -r b; do
  [ -z "$b" ] && continue
  {
    echo "==================== $b --help ===================="
    timeout 60 "$BINDIR/$b" --help </dev/null 2>&1 || true
    echo
  } >> "$OUTD/cli-help.txt"
done < "$OUTD/binaries.txt"

python - <<'PY' > "$OUTD/shakemap-internals.txt" 2>&1
import importlib.util, pkgutil
from pathlib import Path

for m in ("shakemap", "shakelib", "mapio", "impactutils", "libcomcat"):
    s = importlib.util.find_spec(m)
    print(m, "->", s.origin if s else "NOT FOUND")

spec = importlib.util.find_spec("shakemap")
if spec and spec.origin:
    pkg = Path(spec.origin).parent
    print("\npackage dir:", pkg)
    try:
        import shakemap.coremods as cm
        print("coremods:", sorted(m.name for m in pkgutil.iter_modules(cm.__path__)))
    except Exception as e:
        print("coremods error:", e)
    for pat in ("*.conf", "*.grd", "*.xml", "*.csv", "*.json"):
        hits = sorted(pkg.rglob(pat))
        print(f"\n== {pat} ({len(hits)}) ==")
        for h in hits[:80]:
            print(h.relative_to(pkg), h.stat().st_size)
PY

cat "$OUTD/system.txt" "$OUTD/binaries.txt"
echo "Doctor report -> $OUTD"
