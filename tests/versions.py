# SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import runpy
import subprocess
import sys

scripts = Path(__file__).resolve().parents[1] / "scripts"
decide = runpy.run_path(str(scripts / "release-plan.py"))["decide"]
releases = [
    {"draft": False, "tag_name": "er1-v25.12.9-r3", "prerelease": True},
    {"draft": False, "tag_name": "other-v99.9.9-r1"},
    {"draft": True, "tag_name": "er1-v25.12.10-r1"},
]
assert decide("25.12.10", "1", releases, True) == ("er1-v25.12.10-r1", "")
assert decide("25.12.9", "1", releases, True)[1]
assert decide("25.12.9", "3", releases, False)[1]
assert not decide("25.12.9", "4", releases, False)[1]
assert decide("24.10.7", "1", releases, True)[1]
for data, expected in [
    ({"stable_version": "25.12.2", "upcoming_version": "26.1.0-rc1"}, "25.12.2"),
    ({"latest": ["25.12.9", "25.12.10", "26.1.0-rc1", "SNAPSHOT"]}, "25.12.10"),
    ({"latest": ["SNAPSHOT", "25.12.3-rc1"]}, None),
]:
    test = subprocess.run([sys.executable, str(scripts / "latest-immortalwrt.py")],
                          input=json.dumps(data), text=True, capture_output=True)
    if expected is None:
        assert test.returncode != 0
    else:
        assert test.returncode == 0 and test.stdout.strip() == expected
print("Release selection tests passed")
