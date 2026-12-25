# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import re
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


def check_udp_tracing(image, kernel_dir):
    """Check the actual arm64 patch sites, not just the requested Kconfig flags."""
    import struct

    flags = set((kernel_dir / ".config").read_text().splitlines())
    for option in ("BPF_SYSCALL", "DEBUG_INFO_BTF", "BPF_EVENTS", "FUNCTION_TRACER",
                   "DYNAMIC_FTRACE", "DYNAMIC_FTRACE_WITH_ARGS",
                   "DYNAMIC_FTRACE_WITH_CALL_OPS", "DYNAMIC_FTRACE_WITH_DIRECT_CALLS"):
        if f"CONFIG_{option}=y" not in flags:
            sys.exit(f"Missing kernel feature for Honk: {option}")
    names = {"__skb_recv_udp", "udp_recvmsg", "udpv6_recvmsg"}
    required = names | {"_text", "__start_mcount_loc", "__stop_mcount_loc", "register_ftrace_direct"}
    symbols = {}
    for line in (kernel_dir / "System.map").read_text().splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in required:
            symbols[fields[2]] = int(fields[0], 16)
    if missing := required - symbols.keys():
        sys.exit(f"Missing ftrace or UDP symbols: {sorted(missing)}")
    start = symbols["__start_mcount_loc"] - symbols["_text"]
    stop = symbols["__stop_mcount_loc"] - symbols["_text"]
    if not 0 <= start < stop <= len(image) or (stop - start) % 8:
        sys.exit("Invalid arm64 ftrace table")
    sites = {value for value, in struct.iter_unpack("<Q", image[start:stop])}
    # arm64 CALL_OPS uses -fpatchable-function-entry=4,2. Each instruction is 4 bytes.
    for name in sorted(names):
        if symbols[name] - 8 not in sites:
            sys.exit(f"No arm64 ftrace entry for {name}")
    print("Verified the three Honk UDP ftrace entries in the FIT kernel")


def check_fit(payload, scratch):
    import lzma
    import struct
    import zlib

    fit = Path(scratch) / "kernel.itb"
    fit.write_bytes(payload)
    def prop(blob, path, name, fmt="s"):
        return subprocess.check_output(["fdtget", "-t", fmt, str(blob), path, name], text=True).strip()

    conf = "config@cp03-c4"
    if prop(fit, "/configurations", "default") != conf:
        sys.exit("Unexpected ER1 FIT configuration")
    for node, kind in (("kernel-1", "kernel"), ("fdt-1", "fdt")):
        if prop(fit, "/configurations/" + conf, kind) != node:
            sys.exit("FIT configuration points to an unexpected image")

    magic, total, pos, strings = struct.unpack_from(">4I", payload)
    if magic != 0xd00dfeed or total > len(payload):
        sys.exit("Invalid FIT header")
    nodes, images = [], {}
    while pos < total:
        token, = struct.unpack_from(">I", payload, pos)
        pos += 4
        if token == 1:
            end = payload.index(0, pos)
            nodes.append(payload[pos:end].decode())
            pos = (end + 4) & ~3
        elif token == 2:
            nodes.pop()
        elif token == 3:
            size, key = struct.unpack_from(">II", payload, pos)
            pos += 8
            if payload.startswith(b"data\0", strings + key) and nodes[:2] == ["", "images"] and len(nodes) == 3:
                images[nodes[-1]] = payload[pos:pos + size]
            pos = (pos + size + 3) & ~3
        elif token == 9:
            break
        elif token != 4:
            sys.exit("Bad FIT token")

    for name in ("kernel-1", "fdt-1"):
        data = images[name]
        path = "/images/" + name
        for hash_node in ("hash-1", "hash-2"):
            key = path + "/" + hash_node
            algo = prop(fit, key, "algo")
            digest = struct.pack(">I", zlib.crc32(data)) if algo == "crc32" else hashlib.new(algo, data).digest()
            if digest != bytes(map(int, prop(fit, key, "value", "bu").split())):
                sys.exit(f"{name} {algo} mismatch")
    if prop(fit, "/images/kernel-1", "compression") != "lzma":
        sys.exit("Expected an LZMA kernel")
    kernel = lzma.decompress(images["kernel-1"], format=lzma.FORMAT_ALONE)
    if kernel[56:60] != b"ARM\x64":
        sys.exit("Expected a Linux arm64 Image")
    check_udp_tracing(kernel, kernel_dir)
    dtb = Path(scratch) / "er1.dtb"
    dtb.write_bytes(images["fdt-1"])
    if prop(dtb, "/", "compatible").split()[0] != "jdcloud,re-cs-07":
        sys.exit("Incorrect device tree")
    if "fstools_ignore_partname=1" not in prop(dtb, "/chosen", "bootargs-append"):
        sys.exit("Unsafe rootfs_data selection")
    for i, label in enumerate(("wan", "lan1", "lan2", "lan3")):
        path = prop(dtb, "/aliases", f"ethernet{i}")
        if prop(dtb, path, "label") != label or prop(dtb, path, "status") != "okay":
            sys.exit(f"Invalid Ethernet port: {label}")
    dts = subprocess.check_output(["dtc", "-q", "-I", "dtb", "-O", "dts", str(dtb)], text=True)
    if not re.search(r'wifi@c000000\s*\{[^{}]*?status = "disabled";', dts):
        sys.exit("Wi-Fi should be disabled in the device tree")
    print("Validated ER1 FIT, hashes, arm64 kernel, rootfs selection and wired ports")


build_dir, release_dir = map(Path, sys.argv[1:3])
version, revision, commit = sys.argv[3:6]
image, = build_dir.glob("*jdcloud_re-cs-07-squashfs-sysupgrade.bin")
root = "sysupgrade-jdcloud_re-cs-07"
image_sizes = {}
kernel_dir, = Path("build_dir").glob("target-*/linux-qualcommax_ipq60xx/linux-[0-9]*")
with tarfile.open(image, mode="r:") as archive:
    control = archive.extractfile(f"{root}/CONTROL").read().splitlines()
    if b"BOARD=jdcloud_re-cs-07" not in control:
        sys.exit("Unexpected sysupgrade board")
    for name, maximum, magic in (
        ("kernel", 6 * 1024**2, bytes.fromhex("d00dfeed")),
        ("root", 48 * 1024**2, b"hsqs"),
    ):
        member = archive.getmember(f"{root}/{name}")
        image_sizes[name] = member.size
        if not member.isfile() or not 4 <= member.size <= maximum:
            sys.exit(f"Invalid {name} payload size: {member.size}")
        if archive.extractfile(member).read(4) != magic:
            sys.exit(f"Unexpected {name} image format")

manifests = sorted(build_dir.glob("*.manifest"))
if len(manifests) != 1:
    sys.exit(f"Expected one device manifest, found {len(manifests)}")
manifest = manifests[0]
installed = {line.split()[0] for line in manifest.read_text().splitlines() if line.strip()}
required = {
    "honk", "luci-app-honk", "lucky", "luci-app-maofan", "luci-theme-maofan",
    "kmod-qca-nss-drv", "kmod-qca-nss-ecm", "luci-app-lucky", "maofan-data",
    "kmod-wireguard", "wireguard-tools", "luci-proto-wireguard", "vmlinux-btf-builtin",
    "kmod-fs-ext4", "e2fsprogs", "ca-bundle", "jsonfilter", "uclient-fetch",
    "kmod-zram", "zram-swap", "kmod-qca-nss-dp", "kmod-qca-ssdk",
    "nss-firmware-ipq60xx", "kmod-qca-nss-drv-bridge-mgr",
    "vlmcsd", "luci-app-vlmcsd", "luci-i18n-vlmcsd-zh-cn",
    "miniupnpd-nftables", "luci-app-upnp", "luci-i18n-upnp-zh-cn",
}
if missing := required - installed:
    sys.exit(f"Missing packages: {', '.join(sorted(missing))}")

with TemporaryDirectory(prefix="er1-verify-") as scratch, tarfile.open(image, mode="r:") as archive:
    check_fit(archive.extractfile(f"{root}/kernel").read(), scratch)
    info = json.loads(subprocess.check_output(["staging_dir/host/bin/fwtool", "-i", "/dev/stdout", str(image)]))
    if info["supported_devices"] != ["jdcloud,re-cs-07"] or info["version"]["version"] != version:
        sys.exit("Incorrect board or version in sysupgrade metadata")
    rootfs = Path(scratch) / "rootfs.squashfs"
    with rootfs.open("wb") as file, archive.extractfile(f"{root}/root") as member:
        shutil.copyfileobj(member, file)
    apk_database = subprocess.check_output(
        ["unsquashfs", "-cat", str(rootfs), "lib/apk/db/installed"], text=True
    )
    baked_in = {line[2:] for line in apk_database.splitlines() if line.startswith("P:")}
    actual = dict(re.findall(r"^P:(.+)\nV:(.+)$", apk_database, re.M))
    expected = dict(line.split(" - ", 1) for line in manifest.read_text().splitlines() if line)
    if expected != actual:
        sys.exit("Manifest package versions differ from SquashFS")
    report = json.loads(Path("er1-packages.json").read_text())
    if report["source"] != f"https://downloads.immortalwrt.org/releases/{version}" or len(report["indexes"]) != 6:
        sys.exit("Incomplete official software repository verification")
    versions = {**report["device_packages"], **report["outside_official_feeds"],
                **report["matching_official_versions"]}
    if versions != {k: v for k, v in actual.items() if not k.startswith("kmod-")}:
        sys.exit("Official package version report does not match the image")
    for item in report["updates"]:
        if actual.get(item["name"]) != item["to"]:
            sys.exit(f"Official update missing from image: {item['name']}")
    if actual.get("luci-theme-maofan") != "1.3.3-r1":
        sys.exit("Unexpected MaoFan theme version")
    for path in ("etc/apk/keys/public-key.pem", "etc/apk/repositories.d/er1-kmods.list"):
        content = subprocess.check_output(["unsquashfs", "-cat", str(rootfs), path])
        source = Path("public-key.pem") if path.endswith(".pem") else Path("files") / path
        if content != source.read_bytes():
            sys.exit("Incorrect ER1 repository or signing key")
    if not content.decode().strip().endswith(f"/kmods/er1-v{version}-r{revision}/packages.adb"):
        sys.exit("Kmod repository has the wrong release tag")
    if missing := required - baked_in:
        sys.exit(f"Packages absent from SquashFS: {', '.join(sorted(missing))}")
    system = subprocess.check_output(["unsquashfs", "-cat", str(rootfs), "etc/openwrt_release"], text=True)
    if f"DISTRIB_RELEASE='{version}'" not in system or "DISTRIB_TARGET='qualcommax/ipq60xx'" not in system:
        sys.exit("Installed OS version or target differs from requested release")
    if version == "25.12.2" and commit != "4fc16f2985a358bd43bb522e43f05395fcbd6ed5":
        sys.exit("Unexpected ImmortalWrt source commit")
    abi = (kernel_dir / ".vermagic").read_text().strip()
    sections = subprocess.check_output(["readelf", "-S", str(kernel_dir / "vmlinux")], text=True)
    if ".BTF " not in sections or "CONFIG_BPF_SYSCALL=y" not in (kernel_dir / ".config").read_text():
        sys.exit("Honk requires kernel BPF and BTF")
    feeds = subprocess.check_output(["unsquashfs", "-cat", str(rootfs), "etc/apk/repositories.d/distfeeds.list"])
    if set(feeds.decode().splitlines()) != {report["source"] + "/" + idx for idx in report["indexes"]}:
        sys.exit("Local build feed exposed as an upstream repository")
    if not any(line.startswith("kernel - ") and abi in line for line in manifest.read_text().splitlines()):
        sys.exit("Kernel ABI does not match the installed packages")
    forbidden = re.compile(r"^(ath\d+.*|ipq-wifi.*|kmod-(ath.*|mac80211.*|cfg80211.*|mt76.*)|wifi-scripts.*|ucode-mod-nl80211|wireless-regdb|hostapd.*|wpad.*|wpa-supplicant.*|iw|iw-full)$")
    if bad := sorted(pkg for pkg in installed | baked_in if forbidden.match(pkg)):
        sys.exit(f"Wireless packages detected: {bad}")
    if installed != baked_in:
        sys.exit(f"Manifest differs from SquashFS: {sorted(installed ^ baked_in)}")
    for filename in (
        "usr/libexec/er1-firmware-check",
        "www/luci-static/resources/view/system/er1-firmware.js",
        "etc/init.d/er1-update",
        "usr/libexec/er1-update-loop",
        "etc/uci-defaults/95-er1-theme",
        "www/luci-static/resources/view/status/include/09_er1.js",
        "usr/bin/honk-core",
        "usr/bin/wg",
        "usr/sbin/mke2fs",
        "etc/uci-defaults/10-cpufreq",
        "etc/init.d/zram",
        "usr/bin/vlmcsd",
        "usr/sbin/miniupnpd",
        "usr/share/luci/menu.d/luci-app-vlmcsd.json",
        "usr/share/luci/menu.d/luci-app-upnp.json",
        "lib/upgrade/re-cs-07.sh",
    ):
        content = subprocess.check_output(["unsquashfs", "-cat", str(rootfs), filename])
        if not content:
            sys.exit(f"Expected firmware adaptation absent: {filename}")

    links = subprocess.check_output(["unsquashfs", "-ll", str(rootfs), "etc/rc.d"], text=True)
    if "S99er1-update -> ../init.d/er1-update" not in links:
        sys.exit("Automatic update checks are not enabled")
    if b"/lib/er1-overlay" not in subprocess.check_output(["unsquashfs", "-cat", str(rootfs), "lib/libfstools.so"]):
        sys.exit("ER1 storage overlay hook missing")
    files = Path(__file__).resolve().parents[1] / "files"
    def read_image(path):
        return subprocess.check_output(["unsquashfs", "-cat", str(rootfs), path])

    for row in (files.parent / "config/geodata.sha256").read_text().splitlines():
        expected_hash, name = row.split()
        if hashlib.sha256(read_image("usr/share/honk/" + name)).hexdigest() != expected_hash:
            sys.exit(f"Bad embedded Geo asset: {name}")
    if {"v2ray-geoip", "v2ray-geosite"} & installed:
        sys.exit("Duplicate Geo databases installed")
    block = read_image("sbin/block")
    for part in (19, 20, 21):
        if f"mmcblk0p{part}".encode() + b"\0" not in block:
            sys.exit("Missing ER1 factory partition exception")
    contents = subprocess.check_output(["unsquashfs", "-l", str(rootfs)], text=True).splitlines()
    if "squashfs-root/usr/lib/lua/luci/controller/lucky.lua" in contents:
        sys.exit("Obsolete Lucky controller installed")
    if "squashfs-root/etc/uci-defaults/98-er1-lucky-disabled" in contents:
        sys.exit("First boot must not overwrite restored Lucky settings")
    if b"/etc/config/" not in read_image("lib/upgrade/keep.d/base-files").splitlines():
        sys.exit("Upgrade backup does not cover UCI settings")
    world = set(read_image("etc/apk/world").decode().splitlines())
    if any(f"{pkg}={actual[pkg]}" not in world for pkg in ("base-files", "kernel")):
        sys.exit("Kernel and base-files must remain pinned")
    pm_dir = "www/luci-static/resources/view/"
    pm = read_image(pm_dir + "package-manager.js")
    if b"if(dest===packages.available&&(item.name==='kernel'||item.name==='base-files'))continue;" not in pm:
        sys.exit("LuCI is missing the filter for pinned system packages")
    pm_action = json.loads(read_image("usr/share/luci/menu.d/luci-app-package-manager.json"))[
        "admin/system/package-manager"]["action"]
    pm_name = "package-manager-er1-" + hashlib.sha256(pm).hexdigest()[:16]
    if pm_action.get("type") != "view" or pm_action.get("path") != pm_name or read_image(pm_dir + pm_name + ".js") != pm:
        sys.exit("LuCI must load the content-versioned package manager script")
    menu = json.loads(read_image("usr/share/luci/menu.d/luci-app-lucky.json"))
    view = menu["admin/services/lucky"]["action"]
    if view["type"] != "view" or not re.fullmatch(r"lucky/config-[0-9_-]+", view["path"]):
        sys.exit("Unexpected Lucky LuCI menu")
    for suffix in (".js", ".css"):
        if not read_image("www/luci-static/resources/view/" + view["path"] + suffix):
            sys.exit("Missing Lucky LuCI asset")
    for src in files.rglob("*"):
        if src.is_file() and src.read_bytes() != subprocess.check_output(
                ["unsquashfs", "-cat", str(rootfs), str(src.relative_to(files))]):
            sys.exit(f"ER1 file mismatch: {src.name}")

    platform = subprocess.check_output(
        ["unsquashfs", "-cat", str(rootfs), "lib/upgrade/platform.sh"]
    )
    if b're_cs_07_check_image "$1"' not in platform or b're_cs_07_do_upgrade "$1" || exit 1' not in platform:
        sys.exit("RE-CS-07 upgrade checks are not wired into sysupgrade")

    for service, expected in (
        ("lucky", {"enabled": "0"}),
        ("vlmcsd", {"enabled": "0", "auto_activate": "0", "internet_access": "0"}),
        ("upnpd", {"enabled": "0", "secure_mode": "1", "internal_iface": "lan"}),
    ):
        config = subprocess.check_output(
            ["unsquashfs", "-cat", str(rootfs), f"etc/config/{service}"], text=True
        )
        options = {}
        for line in config.splitlines():
            fields = shlex.split(line, comments=True)
            if len(fields) == 3 and fields[0] == "option":
                options[fields[1]] = fields[2]
        if any(options.get(key) != value for key, value in expected.items()):
            sys.exit(f"Unexpected {service} defaults in the firmware")

    metadata = subprocess.check_output(
        ["unsquashfs", "-cat", str(rootfs), "etc/er1-build"], text=True
    ).splitlines()
    if f"UPSTREAM_VERSION={version}" not in metadata or f"PROJECT_REVISION={revision}" not in metadata:
        sys.exit("The firmware release metadata does not match the requested version and revision")

    defaults = subprocess.check_output(
        ["unsquashfs", "-cat", str(rootfs), "etc/uci-defaults/60-er1-zram"], text=True
    )
    if "zram_size_mb=128" not in defaults:
        sys.exit("The default ZRAM capacity is absent from the firmware")

    boot_link = subprocess.check_output(
        ["unsquashfs", "-ll", str(rootfs), "etc/rc.d/S15zram"], text=True
    )
    if "etc/rc.d/S15zram -> ../init.d/zram" not in boot_link:
        sys.exit("ZRAM swap is not enabled at boot")

    lucky_info = subprocess.check_output(
        ["unsquashfs", "-cat", str(rootfs), "usr/share/lucky/core-info"], text=True
    ).splitlines()
    lucky_core = subprocess.check_output(["unsquashfs", "-cat", str(rootfs), "usr/bin/lucky"])
    if len(lucky_info) != 3 or not all(lucky_info) or lucky_info[2] != hashlib.sha256(lucky_core).hexdigest():
        sys.exit("Packaged Lucky metadata does not match the installed executable")

    lucky_boot = subprocess.check_output(
        ["unsquashfs", "-ll", str(rootfs), "etc/rc.d/S98er1-lucky-cache"], text=True
    )
    if "etc/rc.d/S98er1-lucky-cache -> ../init.d/er1-lucky-cache" not in lucky_boot:
        sys.exit("The guarded Lucky cache warmup is not enabled at boot")

    modules = subprocess.check_output(["unsquashfs", "-ls", str(rootfs), "lib/modules"], text=True)
    for module in ("zram.ko", "zsmalloc.ko", "wireguard.ko"):
        if not any(path.endswith((f"/{module}", f"/{module}.gz", f"/{module}.xz", f"/{module}.zst"))
                   for path in modules.splitlines()):
            sys.exit(f"The firmware is missing {module}")

release_dir.mkdir(parents=True, exist_ok=True)
tag = f"er1-v{version}-r{revision}"
asset = f"{tag}-jdcloud_re-cs-07-squashfs-sysupgrade.bin"
digest = hashlib.sha256(image.read_bytes()).hexdigest()
shutil.copyfile(image, release_dir / asset)
shutil.copyfile(manifest, release_dir / "packages.manifest")
(release_dir / "SHA256SUMS").write_text(f"{digest}  {asset}\n")
(release_dir / "er1-build.json").write_text(json.dumps({
    "board": "jdcloud,re-cs-07",
    "target": "qualcommax/ipq60xx",
    "upstream_version": version,
    "upstream_commit": commit,
    "revision": int(revision),
    "release_tag": tag,
    "kernel_abi": abi,
    "kernel_bytes": image_sizes["kernel"],
    "rootfs_bytes": image_sizes["root"],
    "image": asset,
    "sha256": digest,
}, indent=2) + "\n")
