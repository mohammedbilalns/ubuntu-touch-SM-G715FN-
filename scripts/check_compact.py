#!/usr/bin/env python3
"""Cross-check the private offline layout and export only its ramdisk to QEMU."""
import gzip
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from stock import ROOT, WORK, require
from validate import check_kernel

OUT = ROOT / "out"
IMAGE = WORK / "compact.host-only.img"
STOCK_SHA = "bd2a09d60ddd04bdef77b893f23cf2e523fb72db1a1fa4a27f2b90171c5a68d2"


def unpack(image, dest):
    text = subprocess.check_output(["unpack_bootimg", "--boot_img", image, "--out", dest], text=True)
    return dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)


def check(work, image=IMAGE):
    original = WORK / "images/boot.img"
    require(hashlib.sha256(original.read_bytes()).hexdigest() == STOCK_SHA, "stock build mismatch")
    before, after = work / "stock", work / "test"
    reference = unpack(original, before)
    candidate = unpack(image, after)
    for key in ("boot magic", "boot image header version", "boot header size", "page size",
                "kernel load address", "ramdisk load address", "dtb address", "kernel tags load address",
                "dtb size", "second bootloader size", "recovery dtbo size"):
        require(candidate[key] == reference[key], key)
    require(not candidate["command line args"] and not candidate["additional command line args"],
            "unexpected boot argument")
    require((before / "dtb").read_bytes() == (after / "dtb").read_bytes(), "stock DTB table")
    kernel = (after / "kernel").read_bytes()
    require(kernel == (OUT / "obj/arch/arm64/boot/Image").read_bytes(), "unexpected kernel")
    check_kernel(kernel, "RD_GZIP")
    ramdisk = (after / "ramdisk").read_bytes()
    require(ramdisk == (OUT / "compact.cpio.gz").read_bytes(), "ramdisk round trip")
    stock_ram = (before / "ramdisk").read_bytes()
    require(len(ramdisk) <= len(stock_ram) and
            len(gzip.decompress(ramdisk)) <= len(gzip.decompress(stock_ram)), "ramdisk size budget")
    init = subprocess.check_output(["bsdtar", "-xOf", after / "ramdisk", "init"])
    require(init[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", init, 18)[0] == 183,
            "init is not an ARM64 executable")
    (work / "init").write_bytes(init)
    headers = subprocess.check_output(["readelf", "-lW", work / "init"], text=True)
    require("INTERP" not in headers and "DYNAMIC" not in headers, "init must be static")
    end = 2048
    for blob in ("kernel", "ramdisk", "dtb"):
        end += ((after / blob).stat().st_size + 2047) // 2048 * 2048
    require(image.stat().st_size == end <= 61865984 - 131072, "unexpected padding or trailer")
    print("PASS v2 layout, load fields, stock DTB, ARM64 kernel and static init")
    print("gzip bytes", len(ramdisk), "stock", len(stock_ram))
    print("expanded bytes", len(gzip.decompress(ramdisk)), "stock", len(gzip.decompress(stock_ram)))
    print("host-only bytes", end, "sha256", hashlib.sha256(image.read_bytes()).hexdigest())
    print("BLOCKED: no hardware boot approval, verified loader behavior or recovery route")
    (after / "ramdisk").replace(OUT / "checked-compact.cpio.gz")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        check(Path(temp))
