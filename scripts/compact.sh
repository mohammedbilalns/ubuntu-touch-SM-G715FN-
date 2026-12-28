#!/usr/bin/env bash
# Small gzip ramdisk. Shares the framebuffer implementation with the full Ubuntu VM.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d "$PWD/out/compact.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
archive=out/downloads/ubuntu-base.tar.gz
echo "075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  $archive" | sha256sum -c -
mkdir -p "$work/tree"/{bin,dev,etc,lib,proc,sys}
tar -xzf "$archive" --no-same-owner -C "$work" usr/bin/{dash,cat,uname} \
    usr/lib/os-release usr/lib/aarch64-linux-gnu/{ld-linux-aarch64.so.1,libc.so.6}
install -m755 "$work"/usr/bin/* "$work/tree/bin/"
install -m755 "$work"/usr/lib/aarch64-linux-gnu/* "$work/tree/lib/"
install -m644 "$work/usr/lib/os-release" "$work/tree/etc/os-release"
ln -s dash "$work/tree/bin/sh"
awk '/^[[:space:]]*0x[[:xdigit:]][[:xdigit:]],/ { print $1 }' out/kernel/lib/fonts/font_8x16.c > "$work/font.inc"
test "$(wc -l < "$work/font.inc")" -eq 4096
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DSTATUS_LIBRARY \
    -I"$work" linux/compact-init.c linux/boot-status.c linux/touch.c -o "$work/tree/init"
(
    cd "$work/tree"
    fd --no-ignore --hidden --print0 . | xargs -0 -r touch -h -d @0 --
    fd --no-ignore --hidden --print0 . | LC_ALL=C sort -z |
        cpio --quiet --null --reproducible --owner=0:0 -o -H newc | gzip -n -9
) > "$work/compact.cpio.gz"
# Use the measured stock size as a conservative test budget, not a firmware limit.
test "$(stat -c %s "$work/compact.cpio.gz")" -le 1476303
mv -fT "$work/compact.cpio.gz" out/compact.cpio.gz
stat -c '%n %s bytes' out/compact.cpio.gz
