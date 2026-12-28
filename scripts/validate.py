#!/usr/bin/env python3
"""Verify host artifacts. Success never authorizes a device write or boot."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
BOOT = OUT / "obj/arch/arm64/boot"
IMAGE = OUT / "xcoverpro.host-only.img"
# SHA-256 of individual payloads from the 2026-11-02 SM-G715FN community release.
OVERLAYS = {
    (0, 0): "5705b712ccf09880c7bf77a06226e44d7d64d17890baebfec73e6fb744c270b6",
    (1, 2): "c1780a814916111fa7449e20e6ce801cbe2f4bed21baf3360f16fe59a62c6c17",
    (3, 4): "1c54d20ce7afdcaafa37ffd8d4d082891a7b08acb750047b9c9eb6af05d40ab9",
    (5, 255): "0cb5322001c1765bc05bc6f214bbe426180b9bbd78c82189efa367cb2334c755",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_boards(work):
    table = (OUT / "base.table").read_bytes()
    require(digest(table) == "d01ea262e10663e4e000bf66f64a8bbfcdf5a9ea04d0924b1bf33108e1d85037", "base DTB table")
    base = BOOT / "dts/exynos/exynos9610.dtb"
    require(table[64:134936] == base.read_bytes(), "base DTB")
    data = (OUT / "overlays.table").read_bytes()
    magic, size, header, stride, count, offset, page, version = struct.unpack_from(">8I", data)
    require((magic, header, stride, count, offset, page, version) ==
            (0xd7b7ab1e, 32, 32, 4, 32, 2048, 0), "overlay table header")
    require(size <= len(data) <= 8388608, "overlay capacity")
    for i, ((lo, hi), expected) in enumerate(OVERLAYS.items()):
        length, start, *metadata = struct.unpack_from(">8I", data, offset + i * stride)
        require(metadata == [0, 0, lo, hi, 0, 0], "revision range")
        overlay = BOOT / f"dts/samsung/exynos9611-xcoverpro_eur_open_{lo:02}.dtbo"
        require(start + length <= size and data[start:start+length] == overlay.read_bytes()
                and digest(overlay.read_bytes()) == expected, overlay.name)
        merged = work / "merged.dtb"
        subprocess.run(["fdtoverlay", "-i", base, "-o", merged, overlay], check=True)
        values = subprocess.check_output(["fdtget", "-t", "s", merged, "/ufs@0x13520000",
                                          "compatible", "/chosen", "bootargs_ext"], text=True).splitlines()
        require(values == ["samsung,exynos-ufs", "root=/dev/ram0 androidboot.boot_devices=13520000.ufs"],
                "unexpected UFS binding or boot arguments")
    print("PASS base DTB and four revision overlays, merged UFS bindings")


def check_kernel(kernel, codec):
    require(kernel[56:60] == b"ARMd", "ARM64 kernel magic")
    # Check the configuration actually compiled into the packaged kernel.
    start = kernel.index(b"IKCFG_ST") + 8
    embedded = zlib.decompress(kernel[start:], 31)
    require(embedded == (OUT / "obj/.config").read_bytes(), "stale kernel configuration")
    config = set(embedded.decode().splitlines())
    for option in ("SCSI", "BLK_DEV_SD", "SCSI_UFSHCD", "SCSI_UFS_EXYNOS", "EFI_PARTITION",
                   "BLK_DEV_INITRD", codec, "EXT4_FS", "DEVTMPFS", "BINFMT_SCRIPT", "BINFMT_ELF",
                   "SYSFS", "PROC_FS", "FB", "INPUT_EVDEV", "TOUCHSCREEN_NOVATEK_NT36672A"):
        require(f"CONFIG_{option}=y" in config, option)
    require(b"XCover Linux: retaining touch controller firmware" in kernel,
            "missing touch firmware protection")
    require("CONFIG_PANIC_TIMEOUT=0" in config, "panic timeout")
    for key in ("DEBUG_SNAPSHOT_PANIC_REBOOT", "DEBUG_SNAPSHOT_WATCHDOG_RESET"):
        require(f"CONFIG_{key}=y" not in config, key)
    print("PASS embedded kernel configuration and panic reset settings")


def check_image(work):
    data = IMAGE.read_bytes()
    require(len(data) <= 61865984 - 131072, "image capacity")
    require(data[:8] == b"ANDROID!" and struct.unpack_from("<II", data, 36) == (2048, 2), "header")
    subprocess.run(["unpack_bootimg", "--boot_img", IMAGE, "--out", work], check=True)
    blobs = {"kernel": BOOT / "Image", "ramdisk": OUT / "embedded.cpio.xz", "dtb": OUT / "base.table"}
    end = 2048
    for name, original in blobs.items():
        payload = (work / name).read_bytes()
        require(payload == original.read_bytes(), f"{name} round trip")
        end += (len(payload) + 2047) // 2048 * 2048
    require(len(data) == end, "unexpected trailer")
    check_kernel((work / "kernel").read_bytes(), "RD_XZ")
    init = subprocess.check_output(["bsdtar", "-xOf", work / "ramdisk", "init"])
    require(init == (ROOT / "linux/embedded-init").read_bytes(), "PID 1")
    print("PASS ARM64 kernel, initramfs and DTB round trip")
    print(f"Host-only image: {len(data)} bytes, SHA-256 {digest(data)}")
    print("BLOCKED: loader relocation, image acceptance and safe control unverified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        check_boards(Path(directory))
        check_image(Path(directory))
