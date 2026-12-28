#!/usr/bin/env bash
# Offline layout using the owner's stock DTB, SEANDROIDENFORCE and an unsigned AVB footer.
# Leaves vbmeta untouched and never flashes or contacts the phone.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dtb=private/stock/boot/dtb
partition_size=61865984
echo "5121da3b7bd75875783220d9842ced1aaab17c2b1238b03860e4515f6145c1ca  $dtb" | sha256sum -c -
work=$(mktemp -d "$PWD/private/stock/layout.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
out="$work/compact.host-only.img"
mkbootimg --header_version 2 --pagesize 2048 --base 0x10000000 \
    --kernel_offset 0x8000 --ramdisk_offset 0x1000000 --dtb_offset 0 \
    --tags_offset 0x100 --os_version 13.0.0 --os_patch_level 2024-02 \
    --cmdline loop.max_part=7 --kernel out/obj/arch/arm64/boot/Image \
    --dtb "$dtb" --ramdisk out/compact.cpio.gz --output "$out"
printf 'SEANDROIDENFORCE' >> "$out"
(( $(stat -c %s "$out") <= partition_size - 131072 ))
salt=$(sha256sum "$out" | awk '{ print $1 }')
avbtool add_hash_footer --image "$out" --partition_size "$partition_size" \
    --partition_name boot --hash_algorithm sha256 --algorithm NONE --salt "$salt"
(( $(stat -c %s "$out") == partition_size ))
mv -fT "$out" private/stock/compact.host-only.img
