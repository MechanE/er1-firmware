#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Export only this build's kernel modules. Run from the ImmortalWrt tree."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

def require(condition, message):
    if not condition:
        raise SystemExit(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def apk(*args):
    return subprocess.check_output([str(tool), *map(str, args)], text=True)

def dump(path):
    return json.loads(apk("adbdump", "--format", "json", path))

config = Path(".config").read_text()
tool = Path("staging_dir/host/bin/apk").resolve()
pub, key = Path("public-key.pem").resolve(), Path("private-key.pem").resolve()
release = Path(sys.argv[1]).resolve()
dest = Path(sys.argv[2]).resolve()
build = json.loads((release / "er1-build.json").read_text())
tag = build["release_tag"]
require(re.fullmatch(r"er1-v[0-9]+\.[0-9]+\.[0-9]+-r[1-9][0-9]*", tag), "Bad ER1 release tag")
require(build["board"] == "jdcloud,re-cs-07" and build["target"] == "qualcommax/ipq60xx", "Wrong device")
manifest = dict(line.split(" - ", 1) for line in (release / "packages.manifest").read_text().splitlines() if line.strip())
kernel = manifest["kernel"]
require(kernel == Path("staging_dir/target-aarch64_cortex-a53_musl/kernel.version").read_text().strip(), "Staging ABI mismatch")
require("~" + build["kernel_abi"] + "-" in kernel, "Wrong kernel ABI")
selected = dict(re.findall(r"^CONFIG_PACKAGE_(kmod-[^=\s]+)=([ym])$", config, re.M))
installed = {k for k in manifest if k.startswith("kmod-")}
required = {k for k, v in selected.items() if v == "y"}
require(len(selected) > 0 and not dest.exists(), "Empty selection or destination already exists")
dest.parent.mkdir(parents=True, exist_ok=True)
require("CONFIG_SIGNED_PACKAGES=y" in config, "Signed APK packages required")
packages = {}
with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
    out = Path(temp) / "repo"
    out.mkdir()
    keys = Path(temp) / "keys"
    keys.mkdir()
    shutil.copyfile(pub, keys / pub.name)
    for path in sorted(Path("bin/targets/qualcommax/ipq60xx/packages").glob("kmod-*.apk")):
        require(path.is_file() and not path.is_symlink(), "Unexpected kmod symlink")
        meta = dump(path)["info"]
        name, version = meta["name"], meta["version"]
        require(name in selected and name not in packages, f"Unexpected or duplicate module {name}")
        require(re.fullmatch(r"kmod-[a-zA-Z0-9._+-]+-[a-zA-Z0-9._+~-]+\.apk", path.name)
                and path.name == f"{name}-{version}.apk", "Invalid package filename")
        require(meta["arch"] == "aarch64_cortex-a53", "Wrong CPU architecture")
        require([d for d in meta["depends"] if d.startswith("kernel=")] == ["kernel=" + kernel], f"Foreign kernel dependency: {name}")
        require(name not in installed or manifest[name] == version, f"Version mismatch: {name}")
        target = out / path.name
        shutil.copyfile(path, target)
        # OpenWrt signs the repository index; its locally built APKs may be unsigned.
        # Sign only the validated local copy. No untrusted mode on the router.
        apk("adbsign", "--allow-untrusted", "--reset-signatures", "--sign-key", key, target)
        require(dump(target)["info"] == meta, f"Metadata changed while signing {name}")
        packages[name] = target
    require(set(packages) == set(selected), f"Missing kmods: {sorted(set(selected)-set(packages))}")
    index = out / "packages.adb"
    apk("mkndx", "--keys-dir", keys, "--sign-key", key, "--output", index, *packages.values())
    apk("verify", "--keys-dir", keys, index, *packages.values())
    items = dump(index)["packages"]
    require(len(items) == len(packages) and {p["name"] for p in items} == set(packages), "Index mismatch")
    for p in items:
        for dep in p.get("depends", []):
            if dep.startswith("kmod-"):
                require(re.split(r"[=<>~]", dep)[0] in packages, f"Missing kmod dependency: {dep}")
    # NSS ECM adds conditional module dependencies when optional tunnel support is built.
    pending = list(required)
    by_name = {p["name"]: p for p in items}
    while pending:
        for dep in by_name[pending.pop()].get("depends", []):
            name = re.split(r"[=<>~]", dep)[0]
            if name.startswith("kmod-") and name not in required:
                required.add(name)
                pending.append(name)
    require(installed == required, f"Unexpected installed module set: {sorted(installed ^ required)}")
    if set(packages) - installed:
        root, = Path("build_dir").glob("target-*/root-qualcommax")
        apk("--root", root.resolve(), "--keys-dir", keys, "--arch", "aarch64_cortex-a53",
            "--repositories-file", "/dev/null", "--no-cache", "--repository", index.as_uri(),
            "add", "--simulate", "kmod-ipt-core", "kmod-ipt-conntrack", "kmod-ipt-nat",
            "kmod-ipt-fullconenat", "kmod-nft-compat")
    metadata = {"release": tag, "board": build["board"], "kernel": kernel, "architecture": "aarch64_cortex-a53",
                "firmware_sha256": build["sha256"], "apk_public_key_sha256": sha(pub), "count": len(items),
                "installed": len(installed), "optional": sorted(set(packages)-installed)}
    (out / "kmods.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (out / "SHA256SUMS").write_text("".join(f"{sha(f)}  {f.name}\n" for f in sorted(out.iterdir())))
    out.rename(dest)
print(f"{tag}: {len(items)} signed kmods, {len(installed)} built in, {len(items)-len(installed)} optional; kernel {kernel}")
