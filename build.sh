#!/usr/bin/env bash
# Builds the DSS plugin bundle into dist/dss-plugin-<id>-<version>.zip
set -euo pipefail

cd "$(dirname "$0")"

ID=$(python3 -c 'import json; print(json.load(open("plugin.json"))["id"])')
VERSION=$(python3 -c 'import json; print(json.load(open("plugin.json"))["version"])')
OUT="dist/dss-plugin-${ID}-${VERSION}.zip"

mkdir -p dist
rm -f "$OUT"

# Only plugin content goes in the bundle; plugin.json must sit at the archive root.
FILES=(plugin.json README.md python-runnables)
[ -d docs ] && FILES+=(docs)
[ -d python-lib ] && FILES+=(python-lib)
[ -d code-env ] && FILES+=(code-env)

zip -rq "$OUT" "${FILES[@]}" -x '*.DS_Store' '*__pycache__*' '*.pyc'

echo "Built $PWD/$OUT"
unzip -l "$OUT"
