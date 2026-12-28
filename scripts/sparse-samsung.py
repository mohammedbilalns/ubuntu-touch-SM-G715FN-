#!/usr/bin/env python3
"""Convert an img2simg file to Samsung-native RAW+DONT_CARE and emit a C extent hash table."""
import hashlib
from pathlib import Path
import struct
import sys


def convert(src_path, dst_path, inc_path, expected_bytes, prefix_zero_bytes=0):
    extents = []
    out_chunks = []
    total = 0
    with open(src_path, "rb") as src:
        magic, maj, min_, fhdr, chdr, blksz, total_blks, total_chunks, csum = struct.unpack(
            "<IHHHHIIII", src.read(28)
        )
        assert magic == 0xED26FF3A and fhdr == 28 and chdr == 12, "invalid sparse header"
        assert blksz * total_blks == expected_bytes, f"unexpected expanded size {blksz * total_blks}"
        assert prefix_zero_bytes % blksz == 0, "prefix must align to block size"
        off = prefix_zero_bytes
        if prefix_zero_bytes:
            out_chunks.append((0xCAC3, prefix_zero_bytes // blksz, b""))
        for _ in range(total_chunks):
            ctype, _res, cblks, tsz = struct.unpack("<HHII", src.read(12))
            nbytes = cblks * blksz
            if ctype == 0xCAC1:  # RAW
                payload = src.read(tsz - 12)
                assert len(payload) == nbytes
                out_chunks.append((0xCAC1, cblks, payload))
                extents.append((off, nbytes, hashlib.sha256(payload).hexdigest()))
            elif ctype == 0xCAC2:  # FILL
                pat = src.read(4)
                if pat == b"\x00\x00\x00\x00":
                    out_chunks.append((0xCAC3, cblks, b""))  # DONT_CARE (matches stock super.sparse.img)
                else:
                    assert nbytes <= 16 * 1024 * 1024, f"unexpected large non-zero fill: {nbytes}"
                    payload = pat * (nbytes // 4)
                    out_chunks.append((0xCAC1, cblks, payload))
                    extents.append((off, nbytes, hashlib.sha256(payload).hexdigest()))
            elif ctype == 0xCAC3:  # DONT_CARE
                out_chunks.append((0xCAC3, cblks, b""))
            else:
                raise AssertionError(f"unsupported chunk type {ctype:#x}")
            off += nbytes
        total = off
    final_bytes = expected_bytes + prefix_zero_bytes
    final_blks = total_blks + (prefix_zero_bytes // blksz)
    assert total == final_bytes, f"decoded size {total} != {final_bytes}"

    with open(dst_path, "wb") as dst:
        dst.write(struct.pack("<IHHHHIIII", 0xED26FF3A, 1, 0, 28, 12, blksz, final_blks, len(out_chunks), 0))
        for ctype, cblks, payload in out_chunks:
            dst.write(struct.pack("<HHII", ctype, 0, cblks, 12 + len(payload)))
            if payload:
                dst.write(payload)

    # Verify output header & chunk counts.
    with open(dst_path, "rb") as chk:
        hdr = struct.unpack("<IHHHHIIII", chk.read(28))
        assert hdr[0] == 0xED26FF3A and hdr[5] * hdr[6] == final_bytes and hdr[7] == len(out_chunks)

    lines = ["static const struct ufs_extent SUPER_EXTENTS[] = {"]
    for off, nbytes, sha in extents:
        lines.append(f'    {{ {off}ULL, {nbytes}ULL, "{sha}" }},')
    lines.append("};")
    lines.append(f"static const unsigned SUPER_EXTENT_COUNT = {len(extents)};")
    Path(inc_path).write_text("\n".join(lines) + "\n")

    raw_total = sum(n for _, n, _ in extents)
    print(f"wrote {dst_path}: {Path(dst_path).stat().st_size} B, final={final_bytes} B, "
          f"prefix={prefix_zero_bytes} B, chunks={len(out_chunks)}, "
          f"raw_extents={len(extents)} ({raw_total/1048576:.2f} MiB)")
    print("sparse_sha256=" + hashlib.file_digest(open(dst_path, "rb"), "sha256").hexdigest())


if __name__ == "__main__":
    prefix = int(sys.argv[5]) if len(sys.argv) > 5 else 0
    convert(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), prefix)
