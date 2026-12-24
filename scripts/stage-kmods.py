# SPDX-License-Identifier: GPL-2.0-only
"""Copy only validated flat module files out of the release artifact."""
from pathlib import Path
import hashlib
import json
import re
import sys
import tarfile

release, checkout = map(Path, sys.argv[1:3])
tag = sys.argv[3]
if not re.fullmatch(r"er1-v[0-9]+\.[0-9]+\.[0-9]+-r[1-9][0-9]*", tag):
    sys.exit("Invalid ER1 tag")
build = json.loads((release/"er1-build.json").read_text())
if build["release_tag"] != tag or build["board"] != "jdcloud,re-cs-07":
    sys.exit("Incorrect ER1 release")
dest = checkout / tag
dest.mkdir()
with tarfile.open(release/f"{tag}-kmods.tar.gz", "r:gz") as archive:
    for item in archive:
        if item.isdir() and item.name == tag:
            continue
        parent, _, name = item.name.partition("/")
        if (not item.isfile() or parent != tag or item.size > 32*1024**2 or
            not re.fullmatch(r"packages\.adb|kmods\.json|SHA256SUMS|kmod-[a-zA-Z0-9._+~-]+\.apk", name)):
            sys.exit("Unexpected repository member")
        with (dest/name).open("xb") as out:
            out.write(archive.extractfile(item).read())
metadata = json.loads((dest / "kmods.json").read_text())
checks = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n"
                 for f in sorted(dest.iterdir()) if f.name != "SHA256SUMS")
if (not (dest/"packages.adb").is_file() or metadata["release"] != tag or
        metadata["firmware_sha256"] != build["sha256"] or metadata["board"] != build["board"] or
        metadata["count"] != len(list(dest.glob("*.apk"))) or not metadata["count"] or
        "~" + build["kernel_abi"] + "-" not in metadata["kernel"] or
        (dest/"SHA256SUMS").read_text() != checks):
    sys.exit("Module repository mismatch")
print(f"{tag}: {metadata['count']} verified files for {metadata['kernel']}")
