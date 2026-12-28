#!/usr/bin/env bash
# Handset-ready RAM-only mobile UI + fixed read-only USB diag responder.
# Leaves Trial 4, Trial 5, and QEMU mobile.cpio.gz artifacts untouched.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d "$PWD/out/mobile-diag.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/tree"/{dev,proc,sys}
python3 scripts/mobile-font.py > "$work/fonts.inc"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s \
    -DMOBILE_FBDEV -DMOBILE_FBDEV_PID1 -I"$work" \
    linux/mobile.c linux/mobile-fbdev.c linux/touch.c linux/usb-diag.c -lm \
    -o "$work/tree/init"
(
    cd "$work/tree"
    fd --no-ignore --hidden --print0 . | xargs -0 -r touch -h -d @0 --
    fd --no-ignore --hidden --print0 . | LC_ALL=C sort -z |
        cpio --quiet --null --reproducible --owner=0:0 -o -H newc | gzip -n -9
) > "$work/mobile-diag.cpio.gz"
mv -fT "$work/mobile-diag.cpio.gz" out/mobile-diag.cpio.gz
stat -c '%n %s bytes' out/mobile-diag.cpio.gz