#!/usr/bin/env bash
# Build a host-only sparse ext4 rootfs matching SM-G715FN sda25:super (6,644,826,112 B).
# Never writes to any physical device. Uses streaming verification (no duplicate 6 GiB file).
set -euo pipefail
cd "$(dirname "$0")/.."
super_bytes=6644826112
super_blocks=1622272
mkdir -p out private/stock
work=$(mktemp -d "$PWD/out/super-root.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tree"
echo '075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  out/downloads/ubuntu-base.tar.gz' | sha256sum -c -
python3 scripts/mobile-font.py > "$work/fonts.inc"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DMOBILE_FBDEV -I"$work" \
    linux/mobile.c linux/mobile-fbdev.c linux/touch.c -lm -o "$work/mobile-fbdev"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DUSB_DIAG_MAIN \
    linux/usb-diag.c -o "$work/usb-diag"
fakeroot bash -eu -c '
    tar --numeric-owner -xpf out/downloads/ubuntu-base.tar.gz -C "$1/tree"
    install -m755 linux/linux-init "$1/tree/usr/sbin/linux-init"
    install -m755 "$1/mobile-fbdev" "$1/tree/usr/sbin/mobile-fbdev"
    install -m755 "$1/usb-diag" "$1/tree/usr/sbin/usb-diag"
    printf "target=super\ncapacity=%s\n" "$2" > "$1/tree/etc/xcover-rootfs"
    /usr/bin/mke2fs -q -F -t ext4 -b 4096 -L linux-root -O ^orphan_file,^metadata_csum_seed \
        -E lazy_itable_init=0,lazy_journal_init=0 -d "$1/tree" "$1/super-root.ext4" "$3"
' bash "$work" "$super_bytes" "$super_blocks"
test "$(stat -c %s "$work/super-root.ext4")" -eq "$super_bytes"
e2fsck -fn "$work/super-root.ext4"
du -h "$work/super-root.ext4"
raw_sha=$(sha256sum "$work/super-root.ext4" | awk '{ print $1 }')
img2simg "$work/super-root.ext4" "$work/super-root.sparse.img"
sparse_size=$(stat -c %s "$work/super-root.sparse.img")
sparse_sha=$(sha256sum "$work/super-root.sparse.img" | awk '{ print $1 }')
# Stream-decode Android sparse image in Python (no 6.19 GiB duplicate temp file).
rt_sha=$(python3 - "$work/super-root.sparse.img" "$super_bytes" <<'PY'
import hashlib, struct, sys
path, expected = sys.argv[1], int(sys.argv[2])
h = hashlib.sha256()
total = 0
with open(path, "rb") as f:
    hdr = f.read(28)
    magic, maj, min_, fhdr, chdr, blksz, total_blks, total_chunks, csum = struct.unpack("<IHHHHIIII", hdr)
    assert magic == 0xED26FF3A and fhdr == 28 and chdr == 12, "bad sparse header"
    assert blksz * total_blks == expected, f"bad expanded size {blksz * total_blks}"
    zeros = b"\x00" * (1 << 20)
    for _ in range(total_chunks):
        ctype, _res, cblks, tsz = struct.unpack("<HHII", f.read(12))
        out_len = cblks * blksz
        if ctype == 0xCAC1:  # RAW
            rem = tsz - 12
            assert rem == out_len
            while rem:
                buf = f.read(min(rem, 1 << 20))
                assert buf
                h.update(buf)
                rem -= len(buf)
        elif ctype == 0xCAC2:  # FILL
            pat = f.read(4)
            blk = pat * (blksz // 4)
            rem = cblks
            chunk = blk * 64
            while rem >= 64:
                h.update(chunk)
                rem -= 64
            for _ in range(rem):
                h.update(blk)
        elif ctype == 0xCAC3:  # DONT_CARE
            rem = out_len
            while rem:
                n = min(rem, len(zeros))
                h.update(zeros[:n])
                rem -= n
        elif ctype == 0xCAC4:  # CRC32
            f.read(4)
        else:
            raise AssertionError(f"unknown chunk {ctype:#x}")
        total += out_len
assert total == expected, f"decoded {total} != {expected}"
print(h.hexdigest())
PY
)
test "$rt_sha" = "$raw_sha"
mv -fT "$work/super-root.sparse.img" private/stock/super-root.sparse.img
cat > out/super-rootfs.SHA256SUMS <<EOF
raw_bytes=$super_bytes
raw_sha256=$raw_sha
sparse_bytes=$sparse_size
sparse_sha256=$sparse_sha
EOF
cat out/super-rootfs.SHA256SUMS