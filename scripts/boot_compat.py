#!/usr/bin/env python3
"""Compare boot inputs offline. Image format agreement cannot authorize a device operation."""
import hashlib
import re
import struct
import subprocess
import zlib

from check_compact import IMAGE, OUT, STOCK_SHA, WORK, verify_avb
from stock import matches_descriptor, require, stock_hashes

REFERENCE = OUT / "reference/boot.img"
REFERENCE_SHA = "b1d6e2937e0589a343fa8b05806fb8804856e7fcfe2c92f00b307281ece29fb9"
CAPACITY = 61865984
PAGE = 2048


def config_values(config):
    values = {}
    for line in config.decode().splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def verify_container(data):
    # mkbootimg v2's legacy ID covers the five blobs and their little-endian
    # lengths, including zero-length second and recovery_dtbo. It is not AVB.
    require(not any(data[1660:PAGE]), "nonzero header padding")
    identifier = hashlib.sha1(usedforsecurity=False)
    end = PAGE
    for position in (8, 16, 24, 1632, 1648):
        length = struct.unpack_from("<I", data, position)[0]
        limit = end + length
        require(limit <= len(data), "component bounds")
        identifier.update(memoryview(data)[end:limit])
        identifier.update(data[position:position + 4])
        end = (limit + PAGE - 1) // PAGE * PAGE
        require(end <= len(data) and not any(data[limit:end]), "invalid component padding")
    require(data[576:608] == identifier.digest().ljust(32, b"\0"), "boot image ID mismatch")
    if len(data) == end:
        return end, None
    require(len(data) == CAPACITY, "unexpected trailer length")
    magic, major, minor, original, offset, length = struct.unpack_from(">4sIIQQQ", data, len(data) - 64)
    require((magic, major, minor) == (b"AVBf", 1, 0), "invalid AVB footer")
    require(end <= original <= offset and offset % 4096 == 0 and length >= 256 and
            offset + length <= len(data) - 64 and data[offset:offset + 4] == b"AVB0",
            "AVB metadata bounds")
    return end, original


def parse(data):
    require(1660 <= len(data) <= CAPACITY and data.startswith(b"ANDROID!"), "invalid boot container")
    size, address, ram_size, ram_addr, second, _, tags, page, version = struct.unpack_from("<9I", data, 8)
    recovery, _, header, dtb_size, dtb_addr = struct.unpack_from("<IQIIQ", data, 1632)
    require((page, version, header, second, recovery) == (PAGE, 2, 1660, 0, 0),
            "expected a v2 normal boot image")

    def aligned(n):
        return (n + page - 1) // page * page

    ram_start = page + aligned(size)
    dtb_start = ram_start + aligned(ram_size)
    require(size >= 64 and ram_size >= 2 and dtb_size >= 32 and
            dtb_start + aligned(dtb_size) <= len(data), "component bounds")
    kernel = data[page:page + size]
    require(kernel[56:60] == b"ARMd", "expected uncompressed ARM64 Image")
    offset, memory, flags = struct.unpack_from("<QQQ", kernel, 8)
    require(memory >= size and flags == 10, "unexpected ARM64 size or flags")
    require(data[ram_start:ram_start + 2] == b"\x1f\x8b", "expected gzip")
    end, original = verify_container(data)
    config = zlib.decompress(kernel[kernel.index(b"IKCFG_ST") + 8:], 31)
    return {
        "addresses": (address, ram_addr, tags, dtb_addr),
        "os_field": struct.unpack_from("<I", data, 44)[0],
        "product": data[48:64].rstrip(b"\0"),
        "cmdline": (data[64:576].rstrip(b"\0"), data[608:1632].rstrip(b"\0")),
        "arm64": (offset, memory, flags),
        "kernel": hashlib.sha256(kernel).digest(),
        "dtb": hashlib.sha256(data[dtb_start:dtb_start + dtb_size]).digest(),
        "ram_bytes": ram_size,
        "spans": {"header": (0, header), "kernel": (page, page + size),
                  "ramdisk": (ram_start, ram_start + ram_size),
                  "dtb": (dtb_start, dtb_start + dtb_size)},
        "footer": original is not None,
        "magic": data[end:end + 16] == b"SEANDROIDENFORCE",
        "payload_end": end,
        "avb_input": original,
        "config": config_values(config),
        "literal_base_aligned": (address - offset) % (2 << 20) == 0,
        "literal_overlap": address < ram_addr + ram_size and ram_addr < address + memory,
    }


def inspect(path, expected=None):
    data = path.read_bytes()
    if expected:
        require(hashlib.sha256(data).hexdigest() == expected, "reference digest mismatch")
    result = parse(data)
    algorithm = "no footer"
    if result["footer"]:
        output = subprocess.check_output(["avbtool", "info_image", "--image", path], text=True)
        algorithm = re.search(r"^Algorithm:\s+(\S+)", output, re.M)[1]
        verify_avb(path)
    print(path.name, len(data), "bytes, ARM64 memory", result["arm64"][1],
          "gzip", result["ram_bytes"], "AVB", algorithm)
    print("  Page-aligned payload end:", result["payload_end"], "AVB input:", result["avb_input"])
    print("  OS/patch field:", hex(result["os_field"]), "product:", result["product"],
          "command line fields:", result["cmdline"])
    print("  Literal header base aligned:", result["literal_base_aligned"],
          "ramdisk overlaps kernel:", result["literal_overlap"])
    return result


def audit_stock_boot(path, parsed, descriptor):
    """Cross-check the pinned stock layout against the separate vbmeta partition."""
    size = int(descriptor["Image Size"].removesuffix(" bytes"))
    require(descriptor["Partition Name"] == "boot" and size == parsed["avb_input"]
            and size == parsed["payload_end"] + 544, "stock BOOT coverage drift")
    require(matches_descriptor(path, descriptor), "stock BOOT digest mismatch")
    for name, (start, end) in parsed["spans"].items():
        require(0 <= start < end <= parsed["payload_end"], "outside stock BOOT payload")
        print(f"Stock {name} [{start}, {end}) inside verified {size}-byte BOOT range")
    for option in ("CONFIG_KEXEC", "CONFIG_KEXEC_FILE", "CONFIG_EFI", "CONFIG_EFI_STUB"):
        print("Stock kernel", option, parsed["config"].get(option, "not enabled"))


def compare(stock, reference, candidate):
    require(stock["avb_input"] == stock["payload_end"] + 544, "stock trailer drift")
    require(reference["avb_input"] == reference["payload_end"], "community trailer drift")
    require(candidate["avb_input"] == candidate["payload_end"] + 16 and candidate["magic"],
            "expected SEANDROIDENFORCE and AVB footer in compact image")
    require(candidate["os_field"] == stock["os_field"] and not candidate["product"] and
            candidate["cmdline"] == (b"loop.max_part=7", b""),
            "unexpected Android header metadata in compact image")
    require(stock["addresses"] == reference["addresses"] == candidate["addresses"], "header address drift")
    require(stock["dtb"] == candidate["dtb"], "stock DTB drift")
    require(reference["arm64"] == candidate["arm64"], "ARM64 runtime footprint drift")
    left, right = reference["config"], candidate["config"]
    changes = {key: (left.get(key, "n"), right.get(key, "n")) for key in left.keys() | right.keys()
               if left.get(key, "n") != right.get(key, "n")}
    require(changes == {"CONFIG_PANIC_TIMEOUT": ("5", "0"),
                        "CONFIG_DEBUG_SNAPSHOT_PANIC_REBOOT": ("y", "n"),
                        "CONFIG_DEBUG_SNAPSHOT_WATCHDOG_RESET": ("y", "n")}, "unexpected config delta")
    for key, (old, new) in sorted(changes.items()):
        print(key, old, "->", new)
    print("Community and local kernel byte-identical:", reference["kernel"] == candidate["kernel"])
    print("PASS layout comparison only. Actual load addresses and loader acceptance remain unknown.")


if __name__ == "__main__":
    print("Stock, community and compact Linux normal boot images")
    path = WORK / "images/boot.img"
    stock = inspect(path, STOCK_SHA)
    audit_stock_boot(path, stock, stock_hashes()["boot"])
    compare(stock, inspect(REFERENCE, REFERENCE_SHA), inspect(IMAGE))
