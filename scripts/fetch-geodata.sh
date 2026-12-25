#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
package=${1:?Specify the Honk package directory}
cache=${2:?Specify the download directory}
project=$(cd "$(dirname "$0")/.." && pwd)
commit=0e965f09d1cf93ef249de5ac9e5ddc0668388409
url="https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/$commit"
mkdir -p "$package/prebuilt" "$cache"
for file in geoip.dat geosite.dat; do
    if [[ ! -s "$cache/$file" ]]; then
        curl --proto '=https' --proto-redir '=https' -fsSL --retry 4 --retry-all-errors \
            --connect-timeout 10 --max-time 120 "$url/$file" -o "$cache/$file.part"
        mv "$cache/$file.part" "$cache/$file"
    fi
done
(cd "$cache" && sha256sum --strict -c "$project/config/geodata.sha256")
install -m 0644 "$cache/geoip.dat" "$cache/geosite.dat" "$package/prebuilt/"
