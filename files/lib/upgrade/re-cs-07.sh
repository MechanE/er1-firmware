#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only

re_cs_07_partition() {
	local sys="/sys/class/block/mmcblk0p$1"
	[ -b "/dev/mmcblk0p$1" ] &&
		[ "$(cat "$sys/start")" = "$2" ] &&
		[ "$(cat "$sys/size")" = "$3" ] &&
		grep -qxF "PARTNAME=$4" "$sys/uevent"
}

re_cs_07_primary() {
	# BOOTCONFIG v1, eight entries. Require HLOS and rootfs in slot zero.
	[ "$(hexdump -n 4 -e '1/4 "%08x"' "$1")" = a3a2a1a0 ] &&
		[ "$(hexdump -s 8 -n 4 -e '1/4 "%u"' "$1")" = 8 ] &&
		[ "$(hexdump -v -s 112 -n 40 -e '1/1 "%02x"' "$1")" = 303a484c4f530000000000000000000000000000726f6f7466730000000000000000000000000000 ]
}

re_cs_07_layout() {
	[ "$(cat /sys/class/block/mmcblk0/queue/logical_block_size)" = 512 ] &&
		re_cs_07_partition 2 1570 512 '0:BOOTCONFIG' &&
		re_cs_07_partition 3 2082 512 '0:BOOTCONFIG1' &&
		re_cs_07_partition 15 15906 1024 '0:ART' &&
		re_cs_07_partition 16 16930 12288 '0:HLOS' &&
		re_cs_07_partition 17 29218 12288 '0:HLOS_1' &&
		re_cs_07_partition 18 41506 122880 rootfs &&
		re_cs_07_partition 19 164386 8192 '0:WIFIFW' &&
		[ "$(cat /sys/class/block/mmcblk0p16/ro)" = 0 ] &&
		[ "$(cat /sys/class/block/mmcblk0p18/ro)" = 0 ] &&
		re_cs_07_partition 20 172578 122880 rootfs_1 &&
		re_cs_07_partition 21 295458 8192 '0:WIFIFW_1' &&
		re_cs_07_partition 22 303650 40960 rootfs_data &&
		re_cs_07_primary /dev/mmcblk0p2 &&
		re_cs_07_primary /dev/mmcblk0p3 || {
		echo 'RE-CS-07: unsupported eMMC layout or boot slot' >&2
		return 1
	}
}

re_cs_07_check_running_root() {
	local root_dev
	root_dev=$(cat /sys/class/block/mmcblk0p18/dev) &&
		awk -v dev="$root_dev" '$3 == dev && $5 == "/rom" && / - squashfs / {found=1} END {exit !found}' /proc/self/mountinfo || {
		echo 'RE-CS-07: this upgrade requires a system booted from the primary eMMC rootfs' >&2
		return 1
	}
}

re_cs_07_check_unmounted() {
	local dev kernel_dev root_dev loop backing
	kernel_dev=$(cat /sys/class/block/mmcblk0p16/dev) || return 1
	root_dev=$(cat /sys/class/block/mmcblk0p18/dev) || return 1
	for dev in "$kernel_dev" "$root_dev"; do
		awk -v dev="$dev" '$3 == dev {found=1} END {exit !!found}' /proc/self/mountinfo || return 1
	done
	for loop in /sys/class/block/loop*/loop/backing_file; do
		[ -r "$loop" ] || continue
		backing=$(cat "$loop" 2>/dev/null) || continue
		case "${backing##*/}" in
		mmcblk0p16|mmcblk0p18)
			# A detached but still active loop can retain write access to eMMC.
			return 1
			;;
		esac
	done
	awk 'NR > 1 && $1 ~ /^\/dev\/mmcblk0p(16|18)$/ {found=1} END {exit !!found}' /proc/swaps
}

re_cs_07_header() (
	set -o pipefail
	tar -xOf "$1" "$2" | {
		hexdump -n "$3" -e "$4" || return 1
		cat >/dev/null
	}
)

re_cs_07_image_info() (
	set -o pipefail
	local image="$1" dir=sysupgrade-jdcloud_re-cs-07 sizes kernel_bytes root_bytes header used offset
	sizes=$(tar -tvf "$image" | awk -v dir="$dir" '
		$1 ~ /^d/ && $NF == dir "/" {dirs++; next}
		$1 !~ /^-/ || $3 !~ /^[0-9]+$/ {exit 1}
		$NF == dir "/CONTROL" && $3 == 23 {control++; next}
		$NF == dir "/kernel" {kernels++; kernel=$3; next}
		$NF == dir "/root" {roots++; root=$3; next}
		{exit 1}
		END {if (dirs != 1 || control != 1 || kernels != 1 || roots != 1) exit 1; print kernel, root}
	') || return 1
	read -r kernel_bytes root_bytes <<EOF
$sizes
EOF
	[ "$kernel_bytes" -ge 40 ] && [ "$kernel_bytes" -le 6291456 ] &&
		[ "$root_bytes" -ge 96 ] && [ "$root_bytes" -le 50331648 ] || return 1
	[ "$(tar -xOf "$image" "$dir/CONTROL")" = 'BOARD=jdcloud_re-cs-07' ] || return 1
	[ "$(re_cs_07_header "$image" "$dir/kernel" 4 '4/1 "%02x"')" = d00dfeed ] || return 1
	header=$(re_cs_07_header "$image" "$dir/root" 48 '12/4 "%08x "') || return 1
	set -- $header
	# SquashFS uses little-endian words. bytes_used is the u64 at offset 40.
	[ "$#" -eq 12 ] && [ "$1" = 73717368 ] && [ "${12}" = 00000000 ] || return 1
	used=$((0x${11}))
	offset=$(( (used + 65535) / 65536 * 65536 ))
	[ "$used" -ge 96 ] && [ "$used" -le "$root_bytes" ] && [ "$root_bytes" -le "$offset" ] &&
		[ "$offset" -le 50331648 ] || return 1
	printf '%s %s %s\n' "$kernel_bytes" "$root_bytes" "$offset"
)

re_cs_07_check_image() {
	[ "${FWTOOL_DEVICE_MATCH:-0}" = 0 ] &&
		re_cs_07_layout && re_cs_07_check_running_root && re_cs_07_image_info "$1" >/dev/null || {
		echo 'RE-CS-07: firmware or device checks failed' >&2
		return 74
	}
}

re_cs_07_flush() {
	sync && printf '3\n' > /proc/sys/vm/drop_caches
}

re_cs_07_write_member() (
	set -o pipefail
	local image="$1" member="$2" target="$3" bytes="$4" padded="$5" expected actual
	expected=$(tar -xOf "$image" "$member" | sha256sum) || return 1
	{
		tar -xOf "$image" "$member" || exit 1
		head -c "$((padded - bytes))" /dev/zero
	} | dd of="$target" bs=128k conv=notrunc || return 1
	re_cs_07_flush || return 1
	actual=$(head -c "$bytes" "$target" | sha256sum) || return 1
	[ "$actual" = "$expected" ]
)

re_cs_07_write_overlay() (
	set -o pipefail
	local target="$1" offset="$2" backup="$3" bytes="$4" expected actual
	local block=$((offset / 512))
	# Clear ext4 and F2FS signatures before placing an optional backup.
	dd if=/dev/zero of="$target" bs=512 seek="$block" count=16 conv=notrunc || return 1
	if [ -n "$backup" ]; then
		expected=$(sha256sum < "$backup") || return 1
		dd if="$backup" of="$target" bs=512 seek="$block" conv=notrunc || return 1
		re_cs_07_flush || return 1
		actual=$(dd if="$target" bs=512 skip="$block" count="$(((bytes + 511) / 512))" 2>/dev/null | {
			head -c "$bytes" | sha256sum || return 1
			cat >/dev/null
		}) || return 1
		[ "$actual" = "$expected" ]
	else
		re_cs_07_flush || return 1
		expected=$(head -c 8192 /dev/zero | sha256sum) || return 1
		actual=$(dd if="$target" bs=512 skip="$block" count=16 2>/dev/null | sha256sum) || return 1
		[ "$actual" = "$expected" ]
	fi
)

re_cs_07_do_upgrade() {
	local image="$1" dir=sysupgrade-jdcloud_re-cs-07 info kernel_bytes root_bytes offset backup_bytes=0
	local backup="${UPGRADE_BACKUP:-}"
	re_cs_07_layout && re_cs_07_check_unmounted || {
		echo 'RE-CS-07: eMMC checks failed in the upgrade environment' >&2
		return 1
	}
	info=$(re_cs_07_image_info "$image") || return 1
	read -r kernel_bytes root_bytes offset <<EOF
$info
EOF
	if [ -n "$backup" ]; then
		backup_bytes=$(wc -c < "$backup") && gzip -t "$backup" &&
			[ "$backup_bytes" -le "$((62914560 - offset))" ] || return 1
	fi
	re_cs_07_write_member "$image" "$dir/root" /dev/mmcblk0p18 "$root_bytes" "$offset" &&
		re_cs_07_write_overlay /dev/mmcblk0p18 "$offset" "$backup" "$backup_bytes" &&
		re_cs_07_write_member "$image" "$dir/kernel" /dev/mmcblk0p16 "$kernel_bytes" "$(( (kernel_bytes + 511) / 512 * 512 ))" || {
		echo 'RE-CS-07: write or readback failed before upgrade completion' >&2
		return 1
	}
}
