# SPDX-License-Identifier: GPL-2.0-only
import json
import re
import sys


overview = json.load(sys.stdin)
raw_versions = overview.get("latest", [overview.get("stable_version")])
versions = [
    version for version in raw_versions
    if isinstance(version, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
]
if not versions:
    sys.exit("ImmortalWrt did not advertise a stable version")
print(max(versions, key=lambda version: tuple(map(int, version.split(".")))))
