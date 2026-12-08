#!/usr/bin/env bash
set -euo pipefail

: "${SHAKE_HOME_DIR:?}" "${SHAKE_DATA_DIR:?}" "${SM_OUT:?}"
mkdir -p "$SHAKE_HOME_DIR" "$SHAKE_DATA_DIR" "$SM_OUT/logs"

python -V
python - <<'PY'
import shakemap
print("shakemap:", getattr(shakemap, "__version__", "unknown"), shakemap.__file__)
PY

df -h /
free -h
