#!/usr/bin/env bash
# Host layout experiment only. No AVB changes, partition images or device access.
set -euo pipefail
cd "$(dirname "$0")/.."
boot=out/obj/arch/arm64/boot
work=$(mktemp -d "$PWD/out/package.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdtboimg cfg_create "$work/base.table" configs/base.cfg -d "$boot/dts/exynos"
mkdtboimg cfg_create "$work/overlays.table" configs/xcoverpro.cfg -d "$boot/dts/samsung"
# The boot header fields come from the SM-G715FN community board configuration.
# Stock semantics and address relocation remain unknown. Never deploy this file.
mkbootimg --header_version 2 --pagesize 2048 --base 0x10000000 \
    --kernel_offset 0x8000 --ramdisk_offset 0x1000000 --dtb_offset 0 \
    --tags_offset 0x100 --kernel "$boot/Image" --dtb "$work/base.table" \
    --ramdisk out/embedded.cpio.xz --output "$work/xcoverpro.host-only.img"
# Leave room for metadata, even though this prototype is deliberately unsigned.
(( $(stat -c %s "$work/xcoverpro.host-only.img") <= 61865984 - 131072 ))
for name in base.table overlays.table xcoverpro.host-only.img; do
    mv -fT "$work/$name" "out/$name"
done
