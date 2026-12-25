#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
version=$1 revision=$2 repository=$3
cp -a "$project/files/." files/
chmod 0755 files/lib/er1-overlay files/usr/libexec/er1-* files/etc/init.d/er1-update files/etc/uci-defaults/10-cpufreq
printf 'UPSTREAM_VERSION=%s\nPROJECT_REVISION=%s\nGITHUB_REPOSITORY=%s\n' \
    "$version" "$revision" "$repository" > files/etc/er1-build
mkdir -p files/etc/apk/repositories.d
printf 'https://raw.githubusercontent.com/%s/kmods/er1-v%s-r%s/packages.adb\n' \
    "$repository" "$version" "$revision" > files/etc/apk/repositories.d/er1-kmods.list
cp "$project/scripts/official-packages.py" scripts/er1-packages.py
printf '%s\n' "$version" > er1-version
