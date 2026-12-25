# SPDX-License-Identifier: GPL-2.0-only
"""Refresh the just-installed build root using only the matching official release."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
version = sys.argv[2]
if not re.fullmatch(r'\d+\.\d+\.\d+', version) or root.parent.parent != Path.cwd() / "build_dir":
    sys.exit("Expected an ImmortalWrt release and an isolated build root")
arch = "aarch64_cortex-a53"
top = f"https://downloads.immortalwrt.org/releases/{version}"
feeds = ["targets/qualcommax/ipq60xx/packages"] + [
    f"packages/{arch}/{name}" for name in ("base", "luci", "packages", "routing", "telephony")]
apk = str(Path("staging_dir/host/bin/apk").resolve())
os.environ.update(LC_ALL="C", LANG="C")
report = {"source": top, "architecture": arch, "indexes": {}, "updates": []}


def download(file):
    file.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                    "--retry", "4", "--max-time", "180", "--connect-timeout", "15",
                    f"{top}/{file.relative_to(cache)}", "-o", file], check=True)


def plan():
    result = subprocess.check_output(args + ["upgrade", "--simulate"], text=True)
    print(result, flush=True)
    changes = []
    for line in result.splitlines():
        if not line.startswith("("):
            continue
        match = re.fullmatch(r"\(\s*\d+/\d+\) Upgrading ([\w.+-]+) \(([\w.+~-]+) -> ([\w.+~-]+)\)", line)
        if not match:
            sys.exit("Review dependency or package set changes before publishing: " + line)
        name, old, new = match.groups()
        if name in ("base-files", "kernel", "fstools", "libc", "vmlinux-btf-builtin") or any(
                part in name for part in ("kmod-", "qca-", "nss-", "maofan", "honk", "daeuniverse", "lucky")):
            sys.exit("Refusing to replace device-specific software: " + name)
        changes.append((name, old, new))
    return changes


with TemporaryDirectory(prefix="er1-official-", dir=Path.cwd()/"tmp") as temp:
    cache = Path(temp)
    keys = cache / "keys"
    keys.mkdir()
    series = version.rsplit(".", 1)[0]
    for vendor in ("immortalwrt", "openwrt"):
        shutil.copyfile(root / f"etc/apk/keys/{vendor}-{series}.pem", keys / f"{vendor}-{series}.pem")
    args = [apk, "--root", str(root), "--arch", arch, "--keys-dir", str(keys),
            "--repositories-file", "/dev/null", "--no-cache", "--no-scripts"]
    indexes = [cache/feed/"packages.adb" for feed in feeds]
    packages = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(download, indexes))
        for index in indexes:
            subprocess.run([apk, "--keys-dir", keys, "verify", index], check=True)
            report["indexes"][str(index.relative_to(cache))] = hashlib.sha256(index.read_bytes()).hexdigest()
            args.extend(["--repository", index.as_uri()])
            for pkg in json.loads(subprocess.check_output([apk, "adbdump", "--format", "json", index]))["packages"]:
                packages.setdefault((pkg["name"], pkg["version"]), []).append(index.parent)
        files = []
        for name, old, new in plan():
            dirs = packages[name, new]
            report["updates"].append({"name": name, "from": old, "to": new})
            files.extend(path/f"{name}-{new}.apk" for path in dirs)
        list(pool.map(download, files))
    # APK checks package hashes against the signed indexes, keeping the original world constraints.
    subprocess.run(args + ["upgrade"], check=True)
    if plan() or list(root.rglob("*.apk-new")):
        sys.exit("Incomplete refresh or unresolved configuration file")

db = (root/"lib/apk/db/installed").read_text()
installed = dict(re.findall(r"^P:(.+)\nV:(.+)$", db, re.M))
published = {name for name, ver in packages}
report["kernel_modules"] = sum(name.startswith("kmod-") for name in installed)
report["device_packages"] = {}
report["outside_official_feeds"] = {}
report["matching_official_versions"] = {}
for name, ver in sorted(installed.items()):
    if name.startswith("kmod-"):
        continue
    if name in ("kernel", "base-files", "fstools"):
        report["device_packages"][name] = ver
    elif name not in published:
        report["outside_official_feeds"][name] = ver
    elif (name, ver) in packages:
        report["matching_official_versions"][name] = ver
    else:
        sys.exit("Review changed official package versions: " + name)
Path("er1-packages.json").write_text(json.dumps(report, indent=2) + "\n")
