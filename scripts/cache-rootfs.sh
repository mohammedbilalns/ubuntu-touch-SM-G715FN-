#!/usr/bin/env bash
# Host-only prototype matching the SM-G715FN CACHE partition capacity (209,715,200 B).
# Disposable regular files under out/ only. No mounts, loop devices, sudo or phone access.
set -euo pipefail
cd "$(dirname "$0")/.."
cache_bytes=209715200
mkdir -p out
work=$(mktemp -d "$PWD/out/cache-root.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tree"
echo '075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  out/downloads/ubuntu-base.tar.gz' | sha256sum -c -
python3 scripts/mobile-font.py > "$work/fonts.inc"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DMOBILE_FBDEV -I"$work" \
    linux/mobile.c linux/mobile-fbdev.c linux/touch.c -lm -o "$work/mobile-fbdev"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DUSB_DIAG_MAIN \
    linux/usb-diag.c -o "$work/usb-diag"
fakeroot bash -eu -c '
    tar --numeric-owner -xpf out/downloads/ubuntu-base.tar.gz -C "$1/tree"
    install -m755 linux/linux-init "$1/tree/usr/sbin/linux-init"
    install -m755 "$1/mobile-fbdev" "$1/tree/usr/sbin/mobile-fbdev"
    install -m755 "$1/usb-diag" "$1/tree/usr/sbin/usb-diag"
    /usr/bin/mke2fs -q -F -t ext4 -b 4096 -L linux-root -O ^orphan_file,^metadata_csum_seed \
        -E lazy_itable_init=0,lazy_journal_init=0 -d "$1/tree" "$1/cache-root.ext4" 200M
' bash "$work"
test "$(stat -c %s "$work/cache-root.ext4")" -eq "$cache_bytes"
e2fsck -fn "$work/cache-root.ext4"
# Wrap in a disposable 204 MiB GPT UFS disk (4096-byte sectors) for QEMU testing.
truncate -s 204M "$work/cache-ufs.raw"
printf 'label: gpt\nstart=256, size=51200, type=linux, name="linux-root"\n' |
    sfdisk --quiet --sector-size 4096 "$work/cache-ufs.raw"
dd if="$work/cache-root.ext4" of="$work/cache-ufs.raw" bs=1M seek=1 conv=notrunc status=none
# Build matching verification initramfs with the exact SHA-256 of cache-root.ext4.
initrd="$work/initrd"
mkdir -p "$initrd"/{bin,proc,sys,dev,rootfs,modules}
bsdtar -xOf out/downloads/busybox.deb data.tar.xz | bsdtar -xOf - ./bin/busybox > "$initrd/bin/busybox"
chmod 755 "$initrd/bin/busybox"
install -m755 linux/init "$initrd/init"
modules=(scsi_common scsi_mod sd_mod ufshcd-core ufshcd-pci crc32c_generic jbd2 mbcache crc16 ext4)
for i in "${!modules[@]}"; do
    path=$(fd --no-ignore --type file "^${modules[i]}\\.ko\\.xz$" out/debian/usr/lib/modules)
    xz -dc "$path" > "$initrd/modules/$i-${modules[i]}.ko"
done
sha256sum "$work/cache-root.ext4" | cut -d' ' -f1 > "$initrd/vm.sha256"
echo "$cache_bytes" > "$initrd/vm.size"
(
    cd "$initrd"
    touch -h -d @0 . */* *
    printf '%s\0' . * */* | LC_ALL=C sort -z | cpio --null --quiet --reproducible --owner=0:0 -o -H newc | gzip -n -9
) > "$work/cache-vm.cpio.gz"
mv -fT "$work/cache-root.ext4" out/cache-root.ext4
mv -fT "$work/cache-ufs.raw" out/cache-ufs.raw
mv -fT "$work/cache-vm.cpio.gz" out/cache-vm.cpio.gz
sha256sum out/cache-root.ext4 out/cache-ufs.raw out/cache-vm.cpio.gz > out/cache-rootfs.SHA256SUMS
cat out/cache-rootfs.SHA256SUMS