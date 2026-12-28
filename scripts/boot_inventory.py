#!/usr/bin/env python3
"""On explicit request only, collect redacted startup facts using standard ADB reads."""
import argparse
import json
import re
import subprocess

from mode_gate import android_for_reading

BUILD = "G715FNXXSDFXA1"
IDENTITY = {
    "ro.product.model": "SM-G715FN",
    "ro.product.device": "xcoverpro",
    "ro.bootloader": BUILD,
    "sys.boot_completed": "1",
}
CHOSEN = "/sys/firmware/devicetree/base/chosen/"
FILES = {
    "cmdline": "/proc/cmdline",
    "bootargs": CHOSEN + "bootargs",
    "bootargs_ext": CHOSEN + "bootargs_ext",
    "start": CHOSEN + "linux,initrd-start",
    "end": CHOSEN + "linux,initrd-end",
    "panic": "/proc/sys/kernel/panic",
    "watchdog0": "/sys/class/watchdog/watchdog0/state",
    "watchdog1": "/sys/class/watchdog/watchdog1/state",
}
BOOT_PROPERTIES = {
    "ro.hardware": {"exynos9611", "exynos9610"},
    "ro.boot.hardware": {"exynos9611", "exynos9610"},
    "ro.boot.boot_devices": {"13520000.ufs"},
    "ro.boot.dtbo_idx": {"2"},
    "ro.boot.revision": {"4"},
    "ro.boot.force_normal_boot": {"0", "1"},
    "ro.boot.mode": {"normal", "unknown"},
    "ro.boot.verifiedbootstate": {"green", "orange", "yellow", "red"},
    "ro.boot.vbmeta.device_state": {"locked", "unlocked"},
    "ro.boot.veritymode": {"enforcing", "eio", "disabled"},
    "ro.boot.warranty_bit": {"0", "1"},
}


def adb(*args, optional=False):
    result = subprocess.run(["adb", *args], capture_output=True, timeout=10)
    if result.returncode:
        if optional and result.returncode == 1 and result.stderr.startswith(b"cat: "):
            if b"Permission denied" in result.stderr or b"No such file" in result.stderr:
                return None
        raise ValueError("ADB read failed, stopping")
    return result.stdout


def inspect_arguments(data):
    if not data or not data.strip(b"\0\n "):
        return "unavailable or empty"
    args = data.rstrip(b"\0\n").split()
    # Do not output the raw command line. It can contain unique identifiers.
    facts = {"skip_initramfs": b"skip_initramfs" in args}
    allowed = {b"/init", b"/dev/ram0", b"13520000.ufs", b"0", b"1", b"5", b"10", b"-1"}
    for name in ("rdinit", "init", "root", "panic", "androidboot.boot_devices",
                 "androidboot.force_normal_boot", "s3c2410_wdt.tmr_atboot", "initrd"):
        prefix = name.encode() + b"="
        values = [arg[len(prefix):] for arg in args if arg.startswith(prefix)]
        if values:
            facts[name] = [v.decode() if v in allowed else "other" for v in values]
    return facts


def inventory(*, properties_only=False, expected_serial=None):
    phone = android_for_reading(adb("devices", "-l").decode(), expected=expected_serial)
    shell = ("-s", phone.serial, "shell", "-T", "-n")
    for prop, expected in IDENTITY.items():
        if adb(*shell, "getprop", prop).decode().strip() != expected:
            raise ValueError(f"unexpected {prop}")
    fingerprint = adb(*shell, "getprop", "ro.build.fingerprint").decode().strip()
    if not re.fullmatch(r"samsung/xcoverproxx/xcoverpro:13/[^/]+/" + BUILD + ":user/release-keys", fingerprint):
        raise ValueError("unexpected firmware fingerprint")
    battery = adb(*shell, "dumpsys", "battery")
    level = re.search(rb"(?m)^\s*level: (\d+)\s*$", battery)
    if not level or b"USB powered: true" not in battery or not 0 < int(level[1]) <= 100:
        raise ValueError("USB power or battery unavailable")
    result = {"model": IDENTITY["ro.product.model"], "build": BUILD, "android": 13,
              "usb_power": True, "charge": int(level[1])}
    for prop, allowed in BOOT_PROPERTIES.items():
        value = adb(*shell, "getprop", prop).decode().strip()
        result[prop] = value if value in allowed else ("other" if value else "unavailable")
    if properties_only:
        android_for_reading(adb("devices", "-l").decode(), expected=phone.serial)
        return result
    data = {name: adb(*shell, "cat", path, optional=True) for name, path in FILES.items()}
    android_for_reading(adb("devices", "-l").decode(), expected=phone.serial)
    for name in ("cmdline", "bootargs", "bootargs_ext"):
        result[name] = inspect_arguments(data[name])
    for name in ("panic", "watchdog0", "watchdog1"):
        value = (data[name] or b"").strip()
        result[name] = value.decode() if re.fullmatch(rb"-?\d{1,10}|active|inactive", value) else "unavailable"
    start, end = data["start"], data["end"]
    result["initrd_bytes"] = "unavailable"
    if start and end and len(start) == len(end) and len(start) in (4, 8):
        length = int.from_bytes(end, "big") - int.from_bytes(start, "big")
        if 0 < length < 256 * 1024**2:
            result["initrd_bytes"] = length
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--read-only", action="store_true", help="read the single authorized USB SM-G715FN")
    parser.add_argument("--properties-only", action="store_true", help="skip optional kernel files")
    args = parser.parse_args()
    if not args.read_only:
        print("Dry run. No ADB access. Use --read-only to inspect the current Android boot.")
    else:
        try:
            print(json.dumps(inventory(properties_only=args.properties_only), indent=2))
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            raise SystemExit("Cannot complete ADB reads. Stopped without retry.") from None
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
