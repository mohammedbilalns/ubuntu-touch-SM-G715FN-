#!/usr/bin/env bash
# Handset-ready RAM-only mobile UI + fixed read-only USB diag responder.
# Leaves Trial 4, Trial 5, and QEMU mobile.cpio.gz artifacts untouched.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d "$PWD/out/mobile-diag.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/tree"/{dev,proc,sys}
python3 scripts/mobile-font.py > "$work/fonts.inc"
extra_flags=()
if [[ -f out/super-extents.inc ]]; then
    cp out/super-extents.inc "$work/super-extents.inc"
    extra_flags+=(-DSUPER_EXTENTS_INC -DSUPER_PERSISTENT_RW)
elif [[ -f out/super-rootfs.SHA256SUMS ]]; then
    super_sha=$(sed -n 's/^raw_sha256=//p' out/super-rootfs.SHA256SUMS)
    extra_flags+=(-DSUPER_ROOT_SHA256="\"$super_sha\"")
elif [[ -f out/cache-root.ext4 ]]; then
    cache_sha=$(sha256sum out/cache-root.ext4 | awk '{ print $1 }')
    extra_flags+=(-DCACHE_ROOT_SHA256="\"$cache_sha\"")
fi
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s \
    -DMOBILE_FBDEV -DMOBILE_FBDEV_PID1 "${extra_flags[@]}" -I"$work" \
    linux/mobile.c linux/mobile-fbdev.c linux/touch.c linux/usb-diag.c linux/cache-probe.c -lm \
    -o "$work/tree/init"
(
    cd "$work/tree"
    fd --no-ignore --hidden --print0 . | xargs -0 -r touch -h -d @0 --
    fd --no-ignore --hidden --print0 . | LC_ALL=C sort -z |
        cpio --quiet --null --reproducible --owner=0:0 -o -H newc | gzip -n -9
) > "$work/mobile-diag.cpio.gz"
mv -fT "$work/mobile-diag.cpio.gz" out/mobile-diag.cpio.gz
stat -c '%n %s bytes' out/mobile-diag.cpio.gz