#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

package=${1:?Specify the Honk package directory}
cache=${2:?Specify the download directory}
tag=v0.1.0-beta.7
name="honk-core-$tag-aarch64-unknown-linux-musl-stock-full"
archive="$cache/$name.tar.gz"
mkdir -p "$cache" "$package/prebuilt"
if [[ ! -s $archive ]]; then
    curl -fsSL --retry 4 --retry-all-errors --connect-timeout 10 --max-time 120 \
        "https://github.com/daeuniverse/honk/releases/download/$tag/$name.tar.gz" -o "$archive.part"
    mv "$archive.part" "$archive"
fi
printf '%s  %s\n' 56edb7a721a843e5f447fbfaaa7c119526bcb247fc982b59d8d3033b1a8b3f03 "$archive" | sha256sum -c -
tar --extract --gzip --file="$archive" --directory="$package/prebuilt" --strip-components=1 \
    "$name/honk-core" "$name/LICENSE" "$name/doona" "$name/doona-lite"
printf '%s  %s\n' 10938a3f3602cafb71258429ae42a87fca3165258ce38b03f3624e0641ce2d9f "$package/prebuilt/honk-core" | sha256sum -c -
