#!/usr/bin/env python3
"""Read-only checks for an authorized SM-G715FN. Never request a mode change."""
import argparse
import gzip
import hashlib
import re
import subprocess

from boot_inventory import adb, inventory
from mode_gate import android_for_reading
from stock import WORK, ROOT, require

COMPACT = WORK / "compact.host-only.img"
RAMDISK = ROOT / "out/checked-compact.cpio.gz"


def stream_checks(image, archive, firmware_digest):
    phone = android_for_reading(adb("devices", "-l").decode())
    state = inventory(properties_only=True, expected_serial=phone.serial, expected_port=phone.port)
    require(state["ro.hardware"] == "exynos9611" and
            state["ro.boot.boot_devices"] == "13520000.ufs" and
            state["ro.boot.revision"] == "4" and state["ro.boot.dtbo_idx"] == "2",
            "hardware profile mismatch")
    print("Verified Android build", state["build"], "USB powered, charge", state["charge"])
    base = ("-s", phone.serial, "shell", "-T", "-e", "none")
    reported = adb(*base, "-n", "getprop", "ro.boot.vbmeta.digest").strip().lower()
    match = "unavailable"
    if re.fullmatch(rb"[0-9a-f]{64}", reported):
        match = "match" if reported == firmware_digest else "different"
    print("Android-reported vbmeta digest vs local chain:", match, flush=True)
    # Remote utilities consume stdin only. No file path or executable payload is sent as a command.
    plain = gzip.decompress(archive)
    require(len(plain) <= 3250944, "unexpected archive expansion")
    for args, payload, action in [
        (("sha256sum",), image, "compact image SHA-256"),
        (("gunzip", "-c"), archive, "decompressed Linux archive"),
    ]:
        android_for_reading(adb("devices", "-l").decode(), expected=phone.serial, port=phone.port)
        result = subprocess.run(["adb", *base, "/system/bin/toybox", *args], input=payload,
                                capture_output=True, timeout=60)
        require(result.returncode == 0 and not result.stderr, f"Android {action} failed")
        if args == ("sha256sum",):
            require(result.stdout.split()[:1] == [hashlib.sha256(image).hexdigest().encode()],
                    "image checksum mismatch")
        else:
            require(result.stdout == plain, "archive content mismatch")
        print("PASS", action, len(payload), "bytes sent", flush=True)
    android_for_reading(adb("devices", "-l").decode(), expected=phone.serial, port=phone.port)
    print("Android remained connected. These checks do not test bootloader acceptance or start Linux.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--read-only", action="store_true", help="compare on the connected USB phone")
    if not parser.parse_args().read_only:
        print("Dry run. No device access. --read-only uses Android stdin and stdout only for payloads.")
        return
    digest = subprocess.check_output(["avbtool", "calculate_vbmeta_digest", "--image",
                                      WORK / "images/vbmeta.img", "--hash_algorithm", "sha256"]).strip()
    require(re.fullmatch(rb"[0-9a-f]{64}", digest), "missing local vbmeta digest")
    require(COMPACT.is_file() and not COMPACT.is_symlink() and COMPACT.stat().st_size <= 61865984,
            "invalid local boot image")
    require(RAMDISK.is_file() and not RAMDISK.is_symlink() and RAMDISK.stat().st_size <= 1476303,
            "invalid checked ramdisk")
    image, archive = COMPACT.read_bytes(), RAMDISK.read_bytes()
    require(image.startswith(b"ANDROID!") and archive in image and archive.startswith(b"\x1f\x8b"),
            "run the compact package validator before this test")
    stream_checks(image, archive, digest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise SystemExit("Check failed. No retries or mode changes.") from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
