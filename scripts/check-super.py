#!/usr/bin/env python3
"""Read the owner's AP on the host. Keep one temporary set of logical images."""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from stock import WORK, require
from csc_integrity import verification_view

AP = WORK / "AP_G715FNXXSDFXA1_QB76687873_REV00_user_low_ship_meta_OS13.tar.md5"
AP_SHA = "03ca31c3281c6a1926fb0557c2d685cbe4ccd30e9d1ded2fe536089745724042"
SIZE = 6644826112
BLOCK = 4096
PARTS = {"system", "vendor", "product", "odm"}


def extents(work, header):
    # Present only the LP metadata in a sparse regular host file to lpdump.
    path = work / "metadata.img"
    with path.open("xb") as dst:
        dst.write(header)
        dst.truncate(SIZE)
    info = subprocess.check_output(["lpdump", path], text=True)
    require(f"Size: {SIZE} bytes" in info, "unexpected super capacity")
    rows = re.findall(r"^super: (\d+) \.\. (\d+): (\w+) \((\d+) sectors\)$", info, re.M)
    require(len(rows) == 4 and {row[2] for row in rows} == PARTS, "unexpected logical layout")
    result = []
    last = len(header)
    for begin, end, name, sectors in rows:
        a, b = int(begin) * 512, int(end) * 512
        require(last <= a < b <= SIZE and b - a == int(sectors) * 512, "bad extent")
        require(a % BLOCK == b % BLOCK == 0, "unaligned extent")
        result.append((a, b, name))
        last = b
    return result


def read_exact(stream, count):
    data = stream.read(count)
    require(len(data) == count, "truncated sparse data")
    return data


def chunks(stream):
    """Stream bounded Android sparse v1 chunks without creating a second 6 GiB copy."""
    magic, major, minor, header, stride, block, blocks, count, _ = struct.unpack(
        "<I4H4I", read_exact(stream, 28))
    require((magic, major, minor, header, stride, block, blocks * block) ==
            (0xed26ff3a, 1, 0, 28, 12, BLOCK, SIZE), "wrong super format")
    pos = 0
    for _ in range(count):
        kind, _, n, size = struct.unpack("<2H2I", read_exact(stream, 12))
        length = n * block
        require(0 < length <= SIZE - pos, "bad sparse chunk bounds")
        if kind == 0xcac1:
            require(size == 12 + length, "raw length")
            fill = None
        elif kind == 0xcac2:
            require(size == 16, "fill length")
            fill = read_exact(stream, 4)
        else:
            require(kind == 0xcac3 and size == 12, "unsupported sparse chunk")
            fill = bytes(4)
        while length:
            step = min(length, 4 << 20)
            yield pos, read_exact(stream, step) if fill is None else fill * (step // 4)
            pos += step
            length -= step
    require(pos == SIZE and not stream.read(1), "unexpected super length")


def split_super(stream, work):
    metadata = bytearray()
    layout = []
    boundary = 1 << 20
    for offset, data in chunks(stream):
        if offset < boundary:
            metadata.extend(data[:boundary - offset])
            if len(metadata) == boundary:
                layout = extents(work, metadata)
                for start, end, name in layout:
                    with (work / (name + ".img")).open("xb") as out:
                        out.truncate(end - start)
                    print("Located", name, end - start, "bytes", flush=True)
        for start, end, name in layout:
            a, b = max(offset, start), min(offset + len(data), end)
            if a < b:
                with (work / (name + ".img")).open("r+b") as out:
                    out.seek(a - start)
                    out.write(data[a - offset:b - offset])
    require(len(layout) == 4, "missing logical partitions")


def verify_partitions(work):
    for name in ("vbmeta_samsung", "vbmeta", "boot", "bootloader", "cm", "dtbo", "recovery"):
        source = WORK / "images" / (name + ".img")
        require(source.is_file() and not source.is_symlink(), "missing " + name)
        (work / source.name).symlink_to(source)
    subprocess.run(["avbtool", "verify_image", "--image", work / "vbmeta_samsung.img"], check=True)
    print("PASS four logical partitions match Samsung vbmeta", flush=True)


def check_chain_reference(work):
    # The as-delivered CSC result from check-csc.py remains a separate failure.
    # Use its in-memory comparison only to test consistency of the signed chain.
    with ExitStack() as views:
        fds = []
        for name in ("prism", "optics"):
            sparse = WORK / "images" / (name + ".img")
            require(sparse.is_file() and not sparse.is_symlink(), "run check-csc.py first")
            raw = work / (name + ".raw")
            subprocess.run(["simg2img", sparse, raw], check=True)
            info = subprocess.check_output(["avbtool", "info_image", "--image", raw], text=True)
            fields = dict(re.findall(r"^      ([a-zA-Z ]+): +([^\n]+)", info, re.M))
            require(fields["Partition Name"] == name, "CSC name mismatch")
            view, fd = views.enter_context(verification_view(raw, name, fields))
            fds.append(fd)
            (work / (name + ".img")).symlink_to(view)
        print("DIAGNOSTIC ONLY: using sealed CSC comparison views", flush=True)
        subprocess.run(["avbtool", "verify_image", "--image", work / "vbmeta.img",
                        "--follow_chain_partitions"], pass_fds=tuple(fds), check=True)
        print("PASS reference chain against embedded keys. Original CSC checks remain failed.", flush=True)


def main():
    os.umask(0o077)
    require(AP.is_file() and not AP.is_symlink(), "regular stock AP required")
    require(shutil.disk_usage(WORK).free > SIZE + (1 << 30), "insufficient temporary space")
    with AP.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == AP_SHA, "AP checksum")
    print("PASS pinned AP TAR", flush=True)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        work = Path(tmp)
        with subprocess.Popen(["tar", "-xOf", AP, "super.img.lz4"], stdout=subprocess.PIPE) as tar:
            with subprocess.Popen(["lz4", "-dq"], stdin=tar.stdout, stdout=subprocess.PIPE) as decoder:
                tar.stdout.close()
                split_super(decoder.stdout, work)
                require(decoder.wait() == 0 and tar.wait() == 0, "super decompression failed")
        verify_partitions(work)
        check_chain_reference(work)


if __name__ == "__main__":
    main()
