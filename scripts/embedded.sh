#!/usr/bin/env bash
# Ubuntu Base in RAM, no dependency on a provisioned Linux volume.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d "$PWD/out/embedded.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tree"
echo '075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  out/downloads/ubuntu-base.tar.gz' | sha256sum -c -
tar -xzf out/downloads/ubuntu-base.tar.gz --no-same-owner -C "$work/tree"
install -m755 linux/embedded-init "$work/tree/init"
# Use the GPL-2.0 Linux 8x16 bitmap font from the pinned tree.
awk '/^[[:space:]]*0x[[:xdigit:]][[:xdigit:]],/ { print $1 }' out/kernel/lib/fonts/font_8x16.c > "$work/font.inc"
test "$(wc -l < "$work/font.inc")" -eq 4096
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -Werror -static -s -I"$work" linux/boot-status.c linux/touch.c -o "$work/tree/usr/sbin/boot-status"
(
    cd "$work/tree"
    fd --no-ignore --hidden --print0 . | xargs -0 -r touch -h -d @0 --
    fd --no-ignore --hidden --print0 . | LC_ALL=C sort -z |
        cpio --quiet --null --reproducible --owner=0:0 -o -H newc | xz -T1 -6 -C crc32
) > "$work/embedded.cpio.xz"
mv -fT "$work/embedded.cpio.xz" out/embedded.cpio.xz
