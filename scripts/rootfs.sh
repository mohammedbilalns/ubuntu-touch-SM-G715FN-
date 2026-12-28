#!/usr/bin/env bash
# Generate only disposable regular files. No mounts, loop devices, sudo or phone access.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p out
work=$(mktemp -d "$PWD/out/root.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tree"
echo '075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  out/downloads/ubuntu-base.tar.gz' | sha256sum -c -
fakeroot bash -eu -c '
    tar --numeric-owner -xpf out/downloads/ubuntu-base.tar.gz -C "$1/tree"
    install -m755 linux/linux-init "$1/tree/usr/sbin/linux-init"
    /usr/bin/mke2fs -q -F -t ext4 -b 4096 -L linux-root -O ^orphan_file,^metadata_csum_seed \
        -E lazy_itable_init=0,lazy_journal_init=0 -d "$1/tree" "$1/root.ext4" 128M
' bash "$work"
e2fsck -fn "$work/root.ext4"
# QEMU's UFS logical unit uses 4096-byte sectors. The test layout has no handset addresses.
truncate -s 132M "$work/ufs.raw"
printf 'label: gpt\nstart=256, size=32768, type=linux, name="linux-root"\n' |
    sfdisk --quiet --sector-size 4096 "$work/ufs.raw"
dd if="$work/root.ext4" of="$work/ufs.raw" bs=1M seek=1 conv=notrunc status=none
mv -fT "$work/ufs.raw" out/ufs.raw
mv -fT "$work/root.ext4" out/root.ext4
