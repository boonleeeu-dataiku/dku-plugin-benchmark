#!/bin/sh
# Layer C tools on the runner: the Python packages, Apache Bench, and the pinned vegeta release, checked against
# its published SHA-256 (VEGETA_VERSION and VEGETA_SHA256 come from .github/workflows/layer-c.yml).
set -eu
pip install -r requirements-dev.txt paramiko kubernetes
command -v ab || { sudo apt-get update -q && sudo apt-get install -y -q apache2-utils; }
cd "$RUNNER_TEMP"
curl -fsSLO "https://github.com/tsenart/vegeta/releases/download/v${VEGETA_VERSION}/vegeta_${VEGETA_VERSION}_linux_amd64.tar.gz"
echo "${VEGETA_SHA256}  vegeta_${VEGETA_VERSION}_linux_amd64.tar.gz" | sha256sum -c -
tar -xzf "vegeta_${VEGETA_VERSION}_linux_amd64.tar.gz" vegeta
sudo install -m 755 vegeta /usr/local/bin/vegeta
vegeta -version; ab -V | head -1
mkdir -p "$RUNNER_TEMP/layer-c-out"
echo "LAYER_C_OUT=$RUNNER_TEMP/layer-c-out" >> "$GITHUB_ENV"
