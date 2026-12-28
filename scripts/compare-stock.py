#!/usr/bin/env python3
"""Compare stock and Linux boot components offline. Never prepares a flash package."""
import difflib
import hashlib
import json
import os
import re
import struct
import subprocess
import zlib

from stock import ROOT, WORK, require


def run(*args):
    return subprocess.check_output(args, text=True)


def matches_descriptor(image, fields):
    length = int(fields["Image Size"].removesuffix(" bytes"))
    require(length > 0 and fields["Hash Algorithm"] == "sha256", "hash layout")
    if image.stat().st_size < length:
        return False
    digest = hashlib.sha256(bytes.fromhex(fields["Salt"]))
    with image.open("rb") as stream:
        while length:
            chunk = stream.read(min(length, 1 << 20))
            require(chunk, "truncated image")
            digest.update(chunk)
            length -= len(chunk)
    return digest.hexdigest() == fields["Digest"]


def inspect_initrd(merged, fields):
    # Static DT values may be replaced by the loader before kernel entry.
    cells = run("fdtget", "-t", "x", merged, "/chosen", "linux,initrd-start",
                "/chosen", "linux,initrd-end").splitlines()
    start, end = (int(value, 16) for value in cells)
    require(0 < start < end <= 0xffffffff, "unexpected static initrd range")
    args = run("fdtget", "-t", "s", merged, "/chosen", "bootargs", "/chosen", "bootargs_ext")
    args += " " + fields["command line args"] + " " + fields["additional command line args"]
    overrides = [arg for arg in args.split() if arg == "skip_initramfs" or arg.startswith("rdinit=")]
    return {"start": start, "end": end, "span_bytes": end - start,
            "fits_static_span": int(fields["ramdisk size"]) <= end - start,
            "header_or_dt_overrides": overrides}


def entries(table):
    magic, size, header, stride, count, off, page, version = struct.unpack_from(">8I", table)
    require((magic, header, stride, off, page, version) == (0xd7b7ab1e, 32, 32, 32, 2048, 0)
            and size <= len(table) and count in (1, 4), "unexpected DT table")
    for i in range(count):
        length, start, _, _, lo, hi, _, _ = struct.unpack_from(">8I", table, off + i * stride)
        require(start >= off + count * stride and start + length <= size, "invalid DT entry bounds")
        yield lo, hi, table[start:start + length]


def main():
    os.umask(0o077)
    images = WORK / "images"
    out = ROOT / "out"
    report = {}
    for name in ("boot", "recovery", "dtbo"):
        image = images / (name + ".img")
        report[name + "_avb"] = run("avbtool", "verify_image", "--image", image)
        print(name, "signature and image hash match embedded metadata")
    for name in ("vbmeta", "vbmeta_samsung"):
        info = run("avbtool", "info_image", "--image", images / (name + ".img"))
        (WORK / (name + ".txt")).write_text(info)
        if name == "vbmeta":
            checked = []
            for desc in info.split("    Hash descriptor:")[1:]:
                fields = dict(re.findall(r"^      ([A-Za-z ]+): +([^\n]+)", desc.split("    Hashtree descriptor:")[0], re.M))
                part = fields["Partition Name"]
                require(part in ("boot", "bootloader", "cm"), "unexpected partition")
                require(matches_descriptor(images / (part + ".img"), fields), f"{part} digest mismatch")
                if part == "boot":
                    report["matches_stock_boot_descriptor"] = {"stock": True}
                    for name, path in (("full", out / "xcoverpro.host-only.img"),
                                       ("compact", WORK / "compact.host-only.img")):
                        if path.is_file():
                            match = matches_descriptor(path, fields)
                            report["matches_stock_boot_descriptor"][name] = match
                            print(name, "matches signed stock boot descriptor:", match)
                checked.append(part)
            require(sorted(checked) == ["boot", "bootloader", "cm"], "incomplete descriptors")
            report["direct_hashes"] = checked
            print("BL vbmeta matches stock boot, bootloader and cm")
    for name, image in [("boot", images / "boot.img"), ("recovery", images / "recovery.img"),
                        ("prototype", out / "xcoverpro.host-only.img")]:
        dest = WORK / name
        text = run("unpack_bootimg", "--boot_img", image, "--out", dest)
        fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)
        report[name] = fields
        print(name, fields["kernel_size"], "kernel bytes,", fields["ramdisk size"], "ramdisk bytes")
    for field in ("boot image header version", "page size", "kernel load address",
                  "ramdisk load address", "dtb address", "kernel tags load address"):
        require(report["boot"][field] == report["prototype"][field], field)
    kernel = (WORK / "boot/kernel").read_bytes()
    config = zlib.decompress(kernel[kernel.index(b"IKCFG_ST") + 8:], 31)
    require(b"Linux version 4.14.113-27176471 " in kernel and hashlib.sha256(config).hexdigest()
            == "3eb5500449fa855e0e4dd9f255393f3ac0f74f4fd2047512951760602859764c",
            "stock kernel differs from prior ADB observations")
    print("Stock kernel version and configuration match the handset inventory")
    stock = list(entries((images / "dtbo.img").read_bytes()))
    local = list(entries((out / "overlays.table").read_bytes()))
    require(len(stock) == 4 and stock == local, "overlay payloads or ranges differ")
    lo, hi, overlay = stock[2]
    require(lo <= 4 <= hi, "revision 4 not covered by overlay 2")
    (WORK / "revision4.dtbo").write_bytes(overlay)
    trees = []
    for name in ("boot", "prototype"):
        [(low, high, base)] = entries((WORK / name / "dtb").read_bytes())
        report[name]["dtb_custom"] = [low, high]
        src = WORK / (name + ".dtb")
        merged = WORK / (name + "-merged.dtb")
        src.write_bytes(base)
        run("fdtoverlay", "-i", src, "-o", merged, WORK / "revision4.dtbo")
        values = run("fdtget", "-t", "s", merged, "/ufs@0x13520000", "compatible",
                     "/chosen", "bootargs_ext").splitlines()
        require(values == ["samsung,exynos-ufs", "root=/dev/ram0 androidboot.boot_devices=13520000.ufs"],
                "unexpected UFS binding")
        info = inspect_initrd(merged, report[name])
        report[name]["static_initrd"] = info
        print(name, "static initrd span", info["span_bytes"], "bytes, fits", info["fits_static_span"],
              "header/DT overrides", info["header_or_dt_overrides"])
        trees.append(run("dtc", "-qq", "-I", "dtb", "-O", "dts", src).splitlines(True))
    diff = difflib.unified_diff(*trees, fromfile="stock", tofile="prototype")
    (WORK / "base.diff").write_text("".join(diff))
    (WORK / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Four overlay payloads match. Both revision 4 merges agree on UFS.")
    print("Review private/stock/base.diff. Full AVB chain and handset boot remain unverified.")


if __name__ == "__main__":
    main()
