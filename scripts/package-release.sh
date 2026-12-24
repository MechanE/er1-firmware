#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
work=$1 version=$2 revision=$3
tag="er1-v$version-r$revision"
commit=$(git rev-parse HEAD)
python3 "$project/scripts/verify-image.py" "bin/targets/qualcommax/ipq60xx" \
    "$work/release" "$version" "$revision" "$commit"
cp .config "$work/release/config.buildinfo"
cp feeds.conf "$work/release/feeds.buildinfo"
cp "$work"/upstream-*.buildinfo "$work/release/"
cp er1-packages.json "$work/release/official-packages.json"
python3 "$project/scripts/make-kmods.py" "$work/release" "$work/kmods/$tag"
tar -C "$work/kmods" -czf "$work/release/$tag-kmods.tar.gz" "$tag"
(cd "$work/release" && sha256sum *.bin *.json *.buildinfo *.manifest *.tar.gz > SHA256SUMS)
