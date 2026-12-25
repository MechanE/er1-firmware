#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# In a private mount namespace run the target script against a disposable
# ext4 file and a fake sysfs tree. No host block device enters the chroot.
set -eu
if [ "${1:-}" != --private ]; then
   exec unshare -m --propagation private bash "$0" --private "$@"
fi
shift
root=$(realpath "$1")
qemu=$(realpath "$2")
tmp=$(mktemp -d)
disk=
cleanup() {
    for p in merged c/overlay c/tmp/er1-storage check; do
        if mountpoint -q "$tmp/$p"; then umount "$tmp/$p" || return; fi
    done
    if [ -n "$disk" ]; then losetup -d "$disk" || return; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
cd "$tmp"
mkdir -p c/{bin,dev,lib,overlay,tmp/{sysinfo,overlay},sys/class/block/mmcblk0p27,sys/block/loop0/loop,proc/sys/kernel/random} check lower merged
cp "$qemu" c/qemu
cp -a "$root"/lib/{libgcc_s.so.1,libc.so,ld-musl-aarch64.so.1} c/lib/
cp "$root/bin/busybox" c/bin/
cp "$root/lib/er1-overlay" c/
cat > wrap.c <<'C'
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
#include <sys/wait.h>
#include <string.h>
int main(int n, char **v) {
    char **a = calloc(n+3, sizeof(*a));
    a[0]="/qemu"; a[1]="/bin/busybox";
    a[2]=strrchr(v[0],'/') ? strrchr(v[0],'/')+1 : v[0];
    for (int i=1;i<n;i++) a[i+2]=v[i];
    /* Reflect successful mounts in the private proc fixture for df. */
    if (!strcmp(a[2],"mount") && !strcmp(v[n-1],"/tmp/er1-storage")) {
        int status;
        pid_t child=fork();
        if (child<0) return 1;
        if (child) {
            if (waitpid(child, &status, 0)<0 || status) return 1;
            FILE *m=fopen("/proc/mounts","a");
            if (!m) return 1;
            fputs("/dev/mmcblk0p27 /tmp/er1-storage ext4 rw,noatime 0 0\n", m);
            return fclose(m)!=0;
        }
    }
    execv(a[0],a);
    return 126;
}
C
gcc -static -o c/wrap wrap.c
for app in cat grep awk ls mount umount mkdir rmdir sync cp mv df sh; do ln -s /wrap "c/bin/$app"; done
truncate -s 4400M data.ext4
mkfs.ext4 -q -F data.ext4
disk=$(losetup --find --show "$tmp/data.ext4")
cp -a "$disk" c/dev/mmcblk0p27
mount -t ext4 "$disk" check
echo keep >check/preexisting
chmod 777 check
umount check
echo jdcloud,re-cs-07 > c/tmp/sysinfo/board_name
echo 5767202 > c/sys/class/block/mmcblk0p27/start
echo 9174765 > c/sys/class/block/mmcblk0p27/size
echo PARTNAME=storage > c/sys/class/block/mmcblk0p27/uevent
echo /dev/mmcblk0p18 > c/sys/block/loop0/loop/backing_file
echo '/dev/loop0 /tmp/overlay ext4 rw,noatime 0 0' >c/proc/mounts
newuuid() { cat /proc/sys/kernel/random/uuid >c/proc/sys/kernel/random/uuid; }
run() {
    rc=0
    PATH=/bin:/usr/sbin chroot c /bin/sh /er1-overlay || rc=$?
    sed -i '/mmcblk0p27/d' c/proc/mounts
    return "$rc"
}
mkdir c/etc
ln -s /proc/mounts c/etc/mtab
failcase() { if run || mountpoint -q c/overlay || mountpoint -q c/tmp/er1-storage; then echo "invalid acceptance $1";exit 1;fi;echo "rejected $1"; }
newuuid
echo 'restore test' >c/tmp/overlay/sysupgrade.tgz
run
mountpoint -q c/overlay
cmp c/tmp/overlay/sysupgrade.tgz c/overlay/sysupgrade.tgz
rm c/tmp/overlay/sysupgrade.tgz c/overlay/sysupgrade.tgz
key=c/tmp/overlay/.er1-generation
first=$(cat "$key")
merge() { mount -t overlay overlay -o lowerdir=lower,upperdir=c/overlay/upper,workdir=c/overlay/work merged; }
merge
df -h merged
dd if=/dev/zero of=merged/big bs=1M count=64 status=none
echo keep-settings >merged/settings
umount merged
umount c/overlay
newuuid
# Also exercise the relative path observed after pivot.
echo /mmcblk0p18 > c/sys/block/loop0/loop/backing_file
run
merge
[ "$(cat merged/settings)" = keep-settings ]
[ "$(stat -c %s merged/big)" = 67108864 ]
echo "reboot: 64 MiB and settings persisted"
umount merged
umount c/overlay
rm "$key"
run
[ ! -e c/overlay/upper/settings ]
[ "$first" != "$(cat "$key")" ]
umount c/overlay
echo 'fresh upgrade isolated'
mkdir c/tmp/overlay/upper
failcase fallback
rmdir c/tmp/overlay/upper
mount -t ext4 "$disk" check
[ "$(cat check/preexisting)" = keep ]
[ "$(cat "check/.er1-$first/upper/settings")" = keep-settings ]
echo "pre-existing data and previous generation retained"
last=check/.er1-$(cat "$key")
mv "$last/upper" "$last/old"
ln -s / "$last/upper"
umount check
failcase symlink
echo ../invalid > "$key"
failcase invalid-key
rm "$key"
echo 1 >c/sys/class/block/mmcblk0p27/start
failcase unexpected-layout
echo 5767202 >c/sys/class/block/mmcblk0p27/start
echo /mmcblk0p20 >c/sys/block/loop0/loop/backing_file
failcase unexpected-slot
echo /dev/mmcblk0p20 >c/sys/block/loop0/loop/backing_file
failcase unexpected-slot-preinit
echo /dev/mmcblk0p180 >c/sys/block/loop0/loop/backing_file
failcase partial-match
echo 'STORAGE TEST OK'
