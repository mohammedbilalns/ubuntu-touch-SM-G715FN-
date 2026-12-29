#!/usr/bin/env bash
# Offline builder for SM-G715FN Halium 13 boot image (private/halium/halium-boot.host-only.img).
# Never writes to any physical device. Keeps stock vbmeta untouched.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

source halium/deviceinfo
kernel="out/halium-obj/arch/arm64/boot/Image"
base_initrd="private/halium/initrd.img-touch-arm64"
dtb="private/stock/boot/dtb"
partition_size="$deviceinfo_bootimg_partition_size"

test -f "$kernel" || { echo "Missing $kernel (run scripts/kernel-halium.sh)" >&2; exit 1; }
test -f "$base_initrd" || { echo "Missing $base_initrd" >&2; exit 1; }
echo "5121da3b7bd75875783220d9842ced1aaab17c2b1238b03860e4515f6145c1ca  $dtb" | sha256sum -c -

work=$(mktemp -d "$PWD/private/halium/boot-build.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/initrd"

# Unpack Halium initrd and apply SM-G715FN safety overlay (qmult=2 + usb-diag + no reboot -f).
zcat "$base_initrd" | cpio -D "$work/initrd" -idmu --quiet
cp -a halium/ramdisk-overlay/. "$work/initrd/"
mkdir -p "$work/initrd/usr/sbin"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DUSB_DIAG_MAIN \
    linux/usb-diag.c -o "$work/initrd/usr/sbin/usb-diag"
chmod 755 "$work/initrd/scripts/panic/telnet" "$work/initrd/usr/sbin/usb-diag" "$work/initrd/scripts/xcover-seed-helpers.sh"

# Bundle updated SM-G715FN overlay fixes so xcover-seed-helpers.sh syncs them into xcover_data.
mkdir -p "$work/initrd/opt/xcover-overlay"
cp -f halium/overlay/system/etc/systemd/system/mount-android-partitions.service.d/10-xcover-mounts.conf \
      halium/overlay/system/etc/systemd/system/lxc-android-config.service.d/override.conf \
      halium/overlay/system/usr/local/sbin/xcover-usb-setup.sh \
      halium/overlay/system/usr/lib/udev/rules.d/70-xcoverpro.rules \
      halium/overlay/system/etc/deviceinfo/devices/halium.yaml \
      halium/overlay/system/etc/ofono/binder.conf \
      halium/overlay/system/usr/local/sbin/xcover-power-key.py \
      halium/overlay/system/etc/systemd/system/xcover-power-key.service \
      halium/overlay/system/usr/local/sbin/xcover-dl-daemon.py \
      halium/overlay/system/etc/systemd/system/xcover-dl-daemon.service \
      halium/overlay/system/etc/systemd/system/xcover-gnss-ready.service \
      halium/overlay/system/etc/NetworkManager/conf.d/99-xcover-wifi.conf \
      halium/overlay/system/opt/halium-overlay/system/etc/init/init.disabled.rc \
      "$work/initrd/opt/xcover-overlay/"

# Include locally extracted ABOX/audio DSP firmware in initrd:/vendor/firmware/ so samsung-abox
# loads calliope_*.bin at t=1.8s before /android/vendor is mounted (kept gitignored in private/).
if [[ -d private/halium/firmware ]]; then
    mkdir -p "$work/initrd/vendor/firmware"
    cp -f private/halium/firmware/*.bin "$work/initrd/vendor/firmware/"
fi

# Ensure initrd scripts never force-reboot on failure (broken power button).
for s in "$work/initrd/scripts/halium" "$work/initrd/scripts/functions"; do
    if [[ -f "$s" ]]; then
        sed -i 's/\breboot -f\b/while :; do sleep 60; done/g; s/^\([[:space:]]*\)reboot[[:space:]]*$/\1while :; do sleep 60; done/' "$s"
    fi
done

# Harden scripts/halium for SM-G715FN:
# 1) Parse super dynamic partitions BEFORE resolving datapart= (enables super-only /dev/mapper/xcover_data).
# 2) Support datapart=tmpfs (RAM-only /userdata for zero-write first bring-up).
# 3) Never run e2fsck/mke2fs/mount on physical userdata (sda32) without xcover_allow_userdata=1.
# 4) Guard the duplicate parse-android-dynparts call so dmsetup doesn't re-run on already-mapped LVs.
python3 - "$work/initrd/scripts/halium" <<'PY'
import sys
path = sys.argv[1]
with open(path, "r") as f:
    src = f.read()

early_dynparts = """
	# SM-G715FN: parse Android dynamic partitions in super BEFORE resolving datapart=.
	_super_dev=""
	_tries=0
	while [ $_tries -lt 10 ]; do
		if [ -b /dev/disk/by-partlabel/super ]; then
			_super_dev=/dev/disk/by-partlabel/super
			break
		elif [ -b /dev/disk/by-name/super ]; then
			_super_dev=/dev/disk/by-name/super
			break
		elif [ -b /dev/sda25 ]; then
			_super_dev=/dev/sda25
			break
		fi
		_tries=$((_tries + 1))
		sleep 0.5 2>/dev/null || sleep 1
	done
	if [ -n "$_super_dev" ] && [ ! -e /dev/mapper/vendor ]; then
		tell_kmsg "early parse-android-dynparts on $_super_dev"
		/sbin/parse-android-dynparts "$_super_dev" | sh
		dmsetup mknodes
	fi
"""

anchor_vg = "\t# First check if LVM volume group has userdata\n"
assert anchor_vg in src, "missing anchor_vg"
src = src.replace(anchor_vg, early_dynparts + "\n" + anchor_vg, 1)

old_dup = "\tif [ -b /dev/disk/by-partlabel/super ]; then\n"
new_dup = "\tif [ -b /dev/disk/by-partlabel/super ] && [ ! -e /dev/mapper/vendor ]; then\n"
assert old_dup in src, "missing old_dup"
src = src.replace(old_dup, new_dup, 1)

old_data_block = """\tif [ -z "$path" ]; then
\t\thalium_panic "Couldn't find data partition."
\tfi

\t# When LVM support is missing from the ramdisk, or halium_lvm_vg= is unset or names the"""

new_data_block = """\t# SM-G715FN: sboot replaces mkbootimg --cmdline, so default to our super dynamic
\t# partitions whenever present instead of falling back to physical sda32:userdata.
\tif [ -e /dev/mapper/xcover_data ] && ! grep -q datapart= /proc/cmdline; then
\t\tpath=/dev/mapper/xcover_data
\tfi

\tif [ -z "$path" ]; then
\t\thalium_panic "Couldn't find data partition."
\tfi

\tif [ "$path" = "tmpfs" ]; then
\t\ttell_kmsg "SM-G715FN: mounting tmpfs (512m) at /tmpmnt (userdata untouched)"
\t\tmount -t tmpfs -o rw,nosuid,nodev,size=512m tmpfs /tmpmnt || halium_panic "Failed to mount tmpfs /tmpmnt."
\telse
\t\tcase "$path" in
\t\t*sda32*|*userdata*|*USERDATA*|*UDA*|*DATAFS*)
\t\t\tif ! grep -qw xcover_allow_userdata=1 /proc/cmdline; then
\t\t\t\thalium_panic "Refusing to touch physical userdata ($path) without xcover_allow_userdata=1"
\t\t\tfi
\t\t\t;;
\t\tesac
\t# When LVM support is missing from the ramdisk, or halium_lvm_vg= is unset or names the"""

assert old_data_block in src, "missing old_data_block"
src = src.replace(old_data_block, new_data_block, 1)

old_syspart_anchor = "\tidentify_file_layout\n"
new_syspart_anchor = """\tif [ -z "$_syspart" ] && [ -e /dev/mapper/ubuntu ]; then
\t\t_syspart=/dev/mapper/ubuntu
\t\t_syspart_options=rw
\t\ttell_kmsg "SM-G715FN: defaulting systempart=$_syspart ($_syspart_options)"
\tfi

\tidentify_file_layout
"""
assert old_syspart_anchor in src, "missing old_syspart_anchor"
src = src.replace(old_syspart_anchor, new_syspart_anchor, 1)

old_after_mount = """\tmount -o discard,$OPTIONS $path /tmpmnt

\t# setup super partition if exists"""
new_after_mount = """\tmount -o discard,$OPTIONS $path /tmpmnt
\tfi

\t# setup super partition if exists"""
assert old_after_mount in src, "missing old_after_mount"
src = src.replace(old_after_mount, new_after_mount, 1)

old_after_bm = "\t\tprocess_bind_mounts\n"
new_after_bm = """\t\tprocess_bind_mounts

\t\t# SM-G715FN: ensure /userdata/user-data/phablet exists so LightDM autologin succeeds.
\t\tif [ ! -d "${rootmnt}/userdata/user-data/phablet" ] && [ -d "${rootmnt}/home/phablet" ]; then
\t\t\ttell_kmsg "SM-G715FN: seeding /userdata/user-data/phablet (32011:32011)"
\t\t\tmkdir -p "${rootmnt}/userdata/user-data"
\t\t\tcp -aR "${rootmnt}/home/phablet" "${rootmnt}/userdata/user-data/phablet"
\t\t\tchown -R 32011:32011 "${rootmnt}/userdata/user-data/phablet"
\t\tfi
\t\t# Also ensure /userdata/system-data/var/lib/extrausers/passwd exists for phablet (32011).
\t\tif [ ! -f "${rootmnt}/userdata/system-data/var/lib/extrausers/passwd" ] && [ -f "${rootmnt}/var/lib/extrausers/passwd" ]; then
\t\t\ttell_kmsg "SM-G715FN: seeding /userdata/system-data/var/lib/extrausers"
\t\t\tmkdir -p "${rootmnt}/userdata/system-data/var/lib"
\t\t\tcp -aR "${rootmnt}/var/lib/extrausers" "${rootmnt}/userdata/system-data/var/lib/extrausers"
\t\tfi
\t\t# Seed button-free Reboot-to-Download Mode app, script, and systemd path watcher.
\t\tif [ -x /scripts/xcover-seed-helpers.sh ]; then
\t\t\t/scripts/xcover-seed-helpers.sh "${rootmnt}" || tell_kmsg "SM-G715FN: xcover-seed-helpers failed"
\t\tfi
"""
assert old_after_bm in src, "missing old_after_bm"
src = src.replace(old_after_bm, new_after_bm, 1)

with open(path, "w") as f:
    f.write(src)
print("Patched scripts/halium cleanly")
PY
# SM-G715FN: Samsung sboot passes console=ram, so /dev/console returns ENODEV.
# Point run-init at /dev/tty0 (backed by dummy_con) so switch_root into systemd succeeds.
python3 - "$work/initrd/init" <<'PY'
import sys
path = sys.argv[1]
with open(path, "r") as f:
    src = f.read()
old_val = 'run-init -n "${rootmnt}" "${1}"'
new_val = 'run-init -n -c /dev/tty0 "${rootmnt}" "${1}"'
assert old_val in src, "missing validate_init run-init"
src = src.replace(old_val, new_val, 1)
old_exec = 'exec run-init ${drop_caps} ${rootmnt} ${init} "$@" <${rootmnt}/dev/console >${rootmnt}/dev/console 2>&1'
new_exec = '''# SM-G715FN: bring up USB ACM + RNDIS (qmult=2, 10.15.19.82/24) before switch_root
# so key-only SSH and usb-diag survive even if systemd delays xcover-usb-diag.service.
mkdir -p /config
mount -t configfs none /config 2>/dev/null || true
if [ -d /config/usb_gadget ]; then
	_G=/config/usb_gadget/xcover-halium
	mkdir -p "$_G/strings/0x409" "$_G/configs/c.1/strings/0x409" "$_G/functions/acm.usb0" "$_G/functions/rndis.usb0"
	printf '%s' "0x0525" > "$_G/idVendor" 2>/dev/null || true
	printf '%s' "0xa4aa" > "$_G/idProduct" 2>/dev/null || true
	printf '%s' "0xef" > "$_G/bDeviceClass" 2>/dev/null || true
	printf '%s' "0x02" > "$_G/bDeviceSubClass" 2>/dev/null || true
	printf '%s' "0x01" > "$_G/bDeviceProtocol" 2>/dev/null || true
	printf '%s' "Halium" > "$_G/strings/0x409/manufacturer" 2>/dev/null || true
	printf '%s' "XCover Pro Ubuntu Touch" > "$_G/strings/0x409/product" 2>/dev/null || true
	printf '%s' "acm+rndis" > "$_G/configs/c.1/strings/0x409/configuration" 2>/dev/null || true
	printf '%s' "2" > "$_G/functions/rndis.usb0/qmult" 2>/dev/null || true
	[ -e "$_G/configs/c.1/acm.usb0" ] || ln -s "$_G/functions/acm.usb0" "$_G/configs/c.1/acm.usb0" 2>/dev/null || true
	[ -e "$_G/configs/c.1/rndis.usb0" ] || ln -s "$_G/functions/rndis.usb0" "$_G/configs/c.1/rndis.usb0" 2>/dev/null || true
	_UDC="$(ls "${rootmnt}/sys/class/udc" /sys/class/udc 2>/dev/null | grep -v dummy | head -n 1)"
	[ -n "$_UDC" ] && printf '%s' "$_UDC" > "$_G/UDC" 2>/dev/null || true
	sleep 1
	/bin/busybox ifconfig rndis0 10.15.19.82 netmask 255.255.255.0 up 2>/dev/null || \
		/bin/busybox ifconfig usb0 10.15.19.82 netmask 255.255.255.0 up 2>/dev/null || true
fi
exec run-init -c /dev/tty0 ${drop_caps} ${rootmnt} ${init} "$@" <${rootmnt}/dev/tty0 >${rootmnt}/dev/tty0 2>&1'''
assert old_exec in src, "missing exec run-init"
src = src.replace(old_exec, new_exec, 1)
with open(path, "w") as f:
    f.write(src)
print("Patched /init run-init console -> /dev/tty0")
PY
sh -n "$work/initrd/init"
sh -n "$work/initrd/scripts/halium"
sh -n "$work/initrd/scripts/functions"
sh -n "$work/initrd/scripts/panic/telnet"

# Repack initrd (gzip, matching deviceinfo_ramdisk_compression).
(
    cd "$work/initrd"
    find . -print0 | LC_ALL=C sort -z |
        cpio --quiet --null --reproducible --owner=0:0 -o -H newc | gzip -n -9
) > "$work/halium-initrd.cpio.gz"

out="$work/halium-boot.host-only.img"
mkbootimg --header_version "$deviceinfo_bootimg_header_version" \
    --pagesize "$deviceinfo_flash_pagesize" \
    --base "$deviceinfo_flash_offset_base" \
    --kernel_offset "$deviceinfo_flash_offset_kernel" \
    --ramdisk_offset "$deviceinfo_flash_offset_ramdisk" \
    --dtb_offset "$deviceinfo_flash_offset_dtb" \
    --tags_offset "$deviceinfo_flash_offset_tags" \
    --os_version "$deviceinfo_bootimg_os_version" \
    --os_patch_level "$deviceinfo_bootimg_os_patch_level" \
    --cmdline "$deviceinfo_kernel_cmdline" \
    --kernel "$kernel" \
    --dtb "$dtb" \
    --ramdisk "$work/halium-initrd.cpio.gz" \
    --output "$out"

printf 'SEANDROIDENFORCE' >> "$out"
(( $(stat -c %s "$out") <= partition_size - 131072 ))
salt=$(sha256sum "$out" | awk '{ print $1 }')
avbtool add_hash_footer --image "$out" --partition_size "$partition_size" \
    --partition_name boot --hash_algorithm sha256 --algorithm NONE --salt "$salt"
(( $(stat -c %s "$out") == partition_size ))
mv -fT "$out" private/halium/halium-boot.host-only.img
sha256sum "$work/halium-initrd.cpio.gz" private/halium/halium-boot.host-only.img > out/halium-boot.SHA256SUMS
cat out/halium-boot.SHA256SUMS
