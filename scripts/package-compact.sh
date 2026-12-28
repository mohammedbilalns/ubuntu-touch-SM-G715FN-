#!/usr/bin/env bash
# Offline layout study using the owner's stock DTB. No Samsung installer or AVB edits.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dtb=private/stock/boot/dtb
echo "5121da3b7bd75875783220d9842ced1aaab17c2b1238b03860e4515f6145c1ca  $dtb" | sha256sum -c -
work=$(mktemp -d "$PWD/private/stock/layout.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkbootimg --header_version 2 --pagesize 2048 --base 0x10000000 \
    --kernel_offset 0x8000 --ramdisk_offset 0x1000000 --dtb_offset 0 \
    --tags_offset 0x100 --kernel out/obj/arch/arm64/boot/Image --dtb "$dtb" \
    --ramdisk out/compact.cpio.gz --output "$work/compact.host-only.img"
(( $(stat -c %s "$work/compact.host-only.img") <= 61865984 - 131072 ))
mv -fT "$work/compact.host-only.img" private/stock/compact.host-only.img
