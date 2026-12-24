# SPDX-License-Identifier: GPL-2.0-only
"""Decide whether a build is due. Input: GitHub releases, including prereleases."""
import json
import re
import sys


def decide(version, revision, releases, scheduled):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or not re.fullmatch(r"[1-9][0-9]*", revision):
        raise ValueError("Expected a numeric stable version and a positive revision")
    tag = f"er1-v{version}-r{revision}"
    desired = tuple(map(int, version.split(".")))
    if not isinstance(releases, list):
        raise ValueError("Missing GitHub release data")
    for item in releases:
        if item.get("draft", True):
            continue
        candidate = item["tag_name"]
        if candidate == tag:
            return tag, "already published"
        match = re.fullmatch(r"er1-v([0-9]+\.[0-9]+\.[0-9]+)-r[1-9][0-9]*", candidate)
        if scheduled and match and tuple(map(int, match[1].split("."))) >= desired:
            return tag, "same or newer upstream already published"
    return tag, ""


if __name__ == "__main__":
    version, revision, event, check = sys.argv[1:]
    tag, reason = decide(version, revision, json.load(sys.stdin), event == "schedule")
    print(f"tag={tag}\nversion={version}\nrevision={revision}")
    print(f"build={'false' if reason or check == 'true' else 'true'}")
    print("reason=" + (reason or ("check only" if check == "true" else "new build")))
