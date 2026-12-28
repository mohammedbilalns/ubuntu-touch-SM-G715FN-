#!/usr/bin/env bash
# Build separate device (RAM only) and emulated UFS archives.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d "$PWD/out/ram.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{bin,proc,sys,dev,rootfs}
bsdtar -xOf out/downloads/busybox.deb data.tar.xz | bsdtar -xOf - ./bin/busybox > "$work/bin/busybox"
chmod 755 "$work/bin/busybox"
install -m755 linux/init "$work/init"
archive() {
    (cd "$work"
     touch -h -d @0 . */* *
     printf '%s\0' . * */* | LC_ALL=C sort -z | cpio --null --quiet --reproducible --owner=0:0 -o -H newc | gzip -n -9
    ) > "$work.gz"
    mv -fT "$work.gz" "out/$1.cpio.gz"
}
archive ram
mkdir "$work/modules"
modules=(scsi_common scsi_mod sd_mod ufshcd-core ufshcd-pci crc32c_generic jbd2 mbcache crc16 ext4)
for i in "${!modules[@]}"; do
    path=$(fd --no-ignore --type file "^${modules[i]}\\.ko\\.xz$" out/debian/usr/lib/modules)
    xz -dc "$path" > "$work/modules/$i-${modules[i]}.ko"
done
e2fsck -fn out/root.ext4 >/dev/null
sha256sum out/root.ext4 | cut -d' ' -f1 > "$work/vm.sha256"
archive vm
