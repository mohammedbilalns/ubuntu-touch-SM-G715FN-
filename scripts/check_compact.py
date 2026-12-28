#!/usr/bin/env python3
"""Cross-check the private offline layout and export only its ramdisk to QEMU."""
import gzip
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from stock import ROOT, WORK, matches_descriptor, require, stock_hashes
from validate import check_kernel

OUT = ROOT / "out"
IMAGE = WORK / "compact.host-only.img"
STOCK_SHA = "bd2a09d60ddd04bdef77b893f23cf2e523fb72db1a1fa4a27f2b90171c5a68d2"
CAPACITY = 61865984
MAGIC = b"SEANDROIDENFORCE"


def unpack(image, dest):
    text = subprocess.check_output(["unpack_bootimg", "--boot_img", image, "--out", dest], text=True)
    return dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)


def verify_avb(image):
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        target = Path(tmp) / "boot.img"
        target.symlink_to(image.resolve())
        subprocess.run(["avbtool", "verify_image", "--image", target], check=True, stdout=subprocess.DEVNULL)


def check(work, image=IMAGE, export=OUT / "checked-compact.cpio.gz",
          expected_ramdisk=OUT / "compact.cpio.gz"):
    original = WORK / "images/boot.img"
    require(hashlib.sha256(original.read_bytes()).hexdigest() == STOCK_SHA, "stock build mismatch")
    before, after = work / "stock", work / "test"
    reference = unpack(original, before)
    candidate = unpack(image, after)
    for key in ("boot magic", "boot image header version", "boot header size", "page size",
                "kernel load address", "ramdisk load address", "dtb address", "kernel tags load address",
                "dtb size", "second bootloader size", "recovery dtbo size",
                "os version", "os patch level"):
        require(candidate[key] == reference[key], key)
    require(candidate["command line args"] == "loop.max_part=7" and
            not candidate["additional command line args"], "unexpected boot argument")
    require((before / "dtb").read_bytes() == (after / "dtb").read_bytes(), "stock DTB table")
    kernel = (after / "kernel").read_bytes()
    require(kernel == (OUT / "obj/arch/arm64/boot/Image").read_bytes(), "unexpected kernel")
    check_kernel(kernel, "RD_GZIP")
    ramdisk = (after / "ramdisk").read_bytes()
    require(ramdisk == expected_ramdisk.read_bytes(), "ramdisk round trip")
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
    data = image.read_bytes()
    payload_end = end + len(MAGIC)
    require(len(data) == CAPACITY and payload_end <= CAPACITY - 131072, "unexpected partition size")
    require(data[end:payload_end] == MAGIC, "missing SEANDROIDENFORCE trailer")
    info = subprocess.check_output(["avbtool", "info_image", "--image", image], text=True)
    for field, value in (("Algorithm", "NONE"), ("Partition Name", "boot"),
                         ("Image Size", f"{payload_end} bytes"), ("Hash Algorithm", "sha256")):
        require(re.search(rf"^ *{field}: +{value}$", info, re.M), f"unexpected {field}")
    verify_avb(image)
    boot = stock_hashes()["boot"]
    require(matches_descriptor(original, boot), "stock BOOT descriptor mismatch")
    matches_stock = matches_descriptor(image, boot)
    print("Signed stock vbmeta BOOT descriptor: backup MATCH, compact",
          "MATCH" if matches_stock else "MISMATCH")
    print("PASS v2 layout, load fields, stock DTB, SEANDROIDENFORCE, AVB0/AVBf footer, ARM64 kernel and static init")
    print("gzip bytes", len(ramdisk), "stock", len(stock_ram))
    print("expanded bytes", len(gzip.decompress(ramdisk)), "stock", len(gzip.decompress(stock_ram)))
    print("payload bytes", payload_end, "image bytes", len(data), "sha256", hashlib.sha256(data).hexdigest())
    print("BLOCKED: no hardware boot approval, verified vbmeta policy or recovery route")
    (after / "ramdisk").replace(export)
    return matches_stock


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        if not check(Path(temp)):
            raise SystemExit(2)
