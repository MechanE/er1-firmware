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
fi
git apply --check "$project/patches/immortalwrt.patch"
git apply "$project/patches/immortalwrt.patch"

download="https://downloads.immortalwrt.org/releases/$version/targets/qualcommax/ipq60xx"
curl -fsSL --retry 3 "$download/feeds.buildinfo" -o feeds.conf
cp feeds.conf "$work/upstream-feeds.buildinfo"
curl -fsSL --retry 3 "$download/version.buildinfo" -o "$work/upstream-version.buildinfo"
cat >> feeds.conf <<'FEEDS'
src-git nss_packages https://github.com/laipeng668/nss-packages.git^f9cb6823d1f182990a3bf508af0999ce3f241305
src-git lucky_addons https://github.com/gdy666/luci-app-lucky.git^b07f65c28bb5fa3da1fea4b8af5ce24a1488e79a
FEEDS
./scripts/feeds update -a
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
fetch_source maofan https://github.com/huladabang/luci-theme-maofan.git 938b93a515b83aab98c50393a21174984af80de6
mkdir -p package/er1-addons
for name in honk luci-app-honk luci-lib-daeuniverse vmlinux-btf-builtin; do
    cp -a "$work/honk-feed/$name" package/er1-addons/
done
cp -a "$work/maofan/packages/." package/er1-addons/
git apply --check --directory=package/er1-addons "$project/patches/maofan.patch"
git apply --directory=package/er1-addons "$project/patches/maofan.patch"
git apply --directory=package/er1-addons "$project/patches/honk-prebuilt.patch"
bash "$project/scripts/fetch-honk.sh" package/er1-addons/honk "$work"

cp -a "$project/files/." files/
chmod 0755 files/usr/libexec/er1-* files/etc/init.d/er1-update
printf 'UPSTREAM_VERSION=%s\nPROJECT_REVISION=%s\nGITHUB_REPOSITORY=%s\n' \
    "$version" "$revision" "$repository" > files/etc/er1-build
cp "$project/config/re-cs-07.seed" .config
if [[ -n ${ER1_DL_DIR:-} ]]; then
    test -d "$ER1_DL_DIR"
    ln -s "$(cd "$ER1_DL_DIR" && pwd)" dl
fi
make defconfig
while IFS= read -r option; do
    grep -Fx "$option" .config
done < "$project/config/required-options"
make -j"$jobs" download
make -j"$jobs" || make -j1 V=s

commit=$(git rev-parse HEAD)
python3 "$project/scripts/verify-image.py" "bin/targets/qualcommax/ipq60xx" \
    "$work/release" "$version" "$revision" "$commit"
cp .config "$work/release/config.buildinfo"
cp feeds.conf "$work/release/feeds.buildinfo"
cp "$work"/upstream-*.buildinfo "$work/release/"
