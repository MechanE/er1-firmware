#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

project=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
version=${1:?Usage: bash scripts/build.sh VERSION WORK_DIRECTORY [OWNER/REPO]}
work=${2:?Specify a writable build directory on a Linux filesystem}
repository=${3:-MechanE/er1-firmware}
revision=${ER1_REVISION:-1}
jobs=${ER1_JOBS:-$(nproc)}

[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ $revision =~ ^[1-9][0-9]*$ && $jobs =~ ^[1-9][0-9]*$ ]]
[[ -z $repository || $repository =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]
mkdir -p "$work"
work=$(cd "$work" && pwd)
src="$work/immortalwrt"
[[ ! -e $src ]] || { echo 'Choose a work directory without an existing checkout.' >&2; exit 1; }

git clone --depth 1 --branch "v$version" https://github.com/immortalwrt/immortalwrt.git "$src"
cd "$src"
if [[ $version == 25.12.2 ]]; then
    test "$(git rev-parse HEAD)" = 4fc16f2985a358bd43bb522e43f05395fcbd6ed5
elif [[ $version == 25.12.3 ]]; then
    test "$(git rev-parse HEAD)" = cc895f1679a728eb0a7eb8d4bdfd936252ee95a5
fi
git apply --check "$project/patches/immortalwrt.patch"
git apply "$project/patches/immortalwrt.patch"
# Linux 6.12.122 passes a separate flags bitmap to __gre_xmit().
# Retain the original call sites when rebuilding the 25.12.2 images.
gre=nss-gre.patch
if grep -q '^LINUX_KERNEL_HASH-6\.12\.103 ' target/linux/generic/kernel-6.12; then
    gre=nss-gre-6.12.103.patch
fi
install -m 644 "$project/patches/$gre" target/linux/qualcommax/patches-6.12/0600-1a-qca-nss-gre.patch
git apply "$project/patches/kmods.patch"
install -m 644 "$project/patches/er1-overlay.patch" package/system/fstools/patches/900-er1-overlay.patch
install -m 644 "$project/patches/er1-factory-mount.patch" package/system/fstools/patches/901-er1-factory-mount.patch

download="https://downloads.immortalwrt.org/releases/$version/targets/qualcommax/ipq60xx"
curl -fsSL --retry 3 "$download/feeds.buildinfo" -o feeds.conf
cp feeds.conf "$work/upstream-feeds.buildinfo"
curl -fsSL --retry 3 "$download/version.buildinfo" -o "$work/upstream-version.buildinfo"
cat >> feeds.conf <<'FEEDS'
src-git nss_packages https://github.com/laipeng668/nss-packages.git^f9cb6823d1f182990a3bf508af0999ce3f241305
src-git lucky_addons https://github.com/gdy666/luci-app-lucky.git^b07f65c28bb5fa3da1fea4b8af5ce24a1488e79a
FEEDS
./scripts/feeds update -a
# LuCI uses the last commit touching each package or translation as its
# version. A depth-one feed labels every package with the feed tip instead.
luci_commit=$(awk '$2 == "luci" { split($3, ref, /\^/); print ref[2] }' feeds.conf)
[[ $luci_commit =~ ^[0-9a-f]{40}$ ]]
test "$(git -C feeds/luci rev-parse HEAD)" = "$luci_commit"
git -C feeds/luci fetch --no-tags --depth=512 origin "$luci_commit"
git -C feeds/luci rev-parse --verify 'HEAD^' >/dev/null
git -C feeds/lucky_addons apply --check "$project/patches/lucky.patch"
git -C feeds/lucky_addons apply "$project/patches/lucky.patch"
./scripts/feeds install -a

fetch_source() {
    local name=$1 url=$2 commit=$3
    git init -q "$work/$name"
    git -C "$work/$name" fetch -q --depth 1 "$url" "$commit"
    git -C "$work/$name" checkout -q --detach FETCH_HEAD
    test "$(git -C "$work/$name" rev-parse HEAD)" = "$commit"
}
fetch_source honk-feed https://github.com/daeuniverse/openwrt-packages.git 2feceaca37f9f54754a95a574a86220f508854ac
fetch_source maofan https://github.com/huladabang/luci-theme-maofan.git 9567391b59f43eb4e06151b61697de656cc37c48
mkdir -p package/er1-addons
for name in honk luci-app-honk luci-lib-daeuniverse vmlinux-btf-builtin; do
    cp -a "$work/honk-feed/$name" package/er1-addons/
done
cp -a "$work/maofan/packages/." package/er1-addons/
git apply --directory=package/er1-addons "$project/patches/honk-prebuilt.patch"
bash "$project/scripts/fetch-honk.sh" package/er1-addons/honk "$work"
bash "$project/scripts/fetch-geodata.sh" package/er1-addons/honk "$work"

bash "$project/scripts/image-settings.sh" "$version" "$revision" "$repository"
cat "$project/config/re-cs-07.seed" "$project/config/kmods.seed" > .config
if [[ -n ${ER1_DL_DIR:-} ]]; then
    test -d "$ER1_DL_DIR"
    ln -s "$(cd "$ER1_DL_DIR" && pwd)" dl
fi
make defconfig
while IFS= read -r option; do
    grep -Fx "$option" .config
done < <(cat "$project/config/required-options"; grep '^CONFIG_' "$project/config/kmods.seed")
make -j"$jobs" download
make -j"$jobs" || make -j1 V=s

bash "$project/scripts/package-release.sh" "$work" "$version" "$revision"
