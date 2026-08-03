#!/usr/bin/env bash
set -euo pipefail

core_source=${1:?Shadow Core source path required}
claw_source=${2:?Shadow Claw source path required}
python_bin=${PYTHON_BIN:-python3}
wheelhouse=build/wheelhouse

rm -rf "$wheelhouse"
mkdir -p "$wheelhouse"
"$python_bin" -m build --wheel "$core_source" --outdir "$wheelhouse"
"$python_bin" -m build --wheel "$claw_source" --outdir "$wheelhouse"
"$python_bin" -m build --wheel . --outdir "$wheelhouse"
"$python_bin" -m pip wheel --requirement requirements.lock --find-links "$wheelhouse" --wheel-dir "$wheelhouse"
"$python_bin" -m pip install --dry-run --no-index --find-links "$wheelhouse" shadow-fang==0.3.0.dev0
echo "Offline wheelhouse validated at $wheelhouse"
