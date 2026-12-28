#!/usr/bin/env bash
# Build only the QEMU initramfs. Never package it into a handset image.
set -euo pipefail
cd "$(dirname "$0")/.."
echo '075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  out/downloads/ubuntu-base.tar.gz' | sha256sum -c -
work=$(mktemp -d "$PWD/out/mobile.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tree"
tar -xzf out/downloads/ubuntu-base.tar.gz --no-same-owner -C "$work/tree"
install -m755 linux/mobile-init "$work/tree/init"
python3 scripts/mobile-font.py > "$work/fonts.inc"
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -Werror -static -s -I"$work" linux/mobile.c -lm -o "$work/tree/usr/sbin/mobile"
(
    cd "$work/tree"
    fd --no-ignore --hidden --print0 . | xargs -0 -r touch -h -d @0 --
    fd --no-ignore --hidden --print0 . | LC_ALL=C sort -z |
        cpio --quiet --null --reproducible --owner=0:0 -o -H newc | gzip -1n
) > "$work/mobile.cpio.gz"
mv -fT "$work/mobile.cpio.gz" out/mobile.cpio.gz
