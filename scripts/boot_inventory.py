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
    "boot_stat": "/proc/boot_stat",
    "bootargs": CHOSEN + "bootargs",
    "bootargs_ext": CHOSEN + "bootargs_ext",
    "start": CHOSEN + "linux,initrd-start",
    "end": CHOSEN + "linux,initrd-end",
    "panic": "/proc/sys/kernel/panic",
    "watchdog0": "/sys/class/watchdog/watchdog0/state",
    "watchdog1": "/sys/class/watchdog/watchdog1/state",
}
# Only allow known categories. Do not print arbitrary vendor reboot strings.
BOOT_REASONS = {"normal", "cold", "warm", "hard", "reboot", "reboot,recovery",
                "reboot,factory_reset", "reboot,userrequested,recovery",
                "recovery", "watchdog", "kernel_panic", "shutdown", "unknown"}
BOOT_PROPERTIES = {
    "ro.boot.bootreason": BOOT_REASONS,
    "sys.boot.reason": BOOT_REASONS,
    "sys.boot.reason.last": BOOT_REASONS,
    "ro.boot.flash.locked": {"0", "1"},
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


def inspect_boot_stat(data):
    """Return Samsung timer values in milliseconds. Never emit log text or service names."""
    labels = {
        b"start kernel timer": "timer_start",
        b"!@Boot: start init process": "init",
        b"!@Boot: Begin of preload()": "preload",
        b"!@Boot: Entered the Android system server!": "system_server",
        b"!@Boot: End PackageManagerService": "packages_ready",
        b"!@Boot: bootcomplete": "boot_complete",
    }
    times = {}
    for line in (data or b"").splitlines():
        match = re.fullmatch(rb"(.+?) +([0-9]{1,9}) +([0-9]{1,9}) +-?[0-9]{1,9}(?: +.*)?", line)
        if not match or match[1] not in labels:
            continue
        key = labels[match[1]]
        total, kernel = int(match[2]), int(match[3])
        # The driver adds the same counter offset to each local kernel timestamp.
        if key == "timer_start":
            if kernel != 0:
                return "unavailable"
        elif total - kernel != times.get("timer_start"):
            return "unavailable"
        if key in times:
            return "unavailable"
        times[key] = total
    return times if "timer_start" in times and "init" in times else "unavailable"


def recovery_markers(data):
    """Report only fixed markers. A record can be partial or from a later boot."""
    patterns = {
        "prompt_and_wipe_data": rb"--prompt_and_wipe_data\b",
        "fs_mgr_mount_all": rb"--reason=fs_mgr_mount_all\b",
        "set_policy_failed": rb"--reason=set_policy_failed\b",
        "enablefilecrypto_failed": rb"\benablefilecrypto_failed\b",
        "init_user0_failed": rb"\binit_user0_failed\b",
        "rescue_party": rb"\bRescueParty\b",
        "data_mounted": rb"target=/data,type=f2fs\)=0: Success",
        "metadata_formatted": rb"\bmetadata format success\b",
        "clear_bcb_requested": rb"\bclear BCB message\b",
        "linux_pid1": rb"\bCOMPACT_READY PID=1\b",
        "kernel_panic": rb"\bKernel panic - not syncing\b",
        "truncated": rb"\[TRUNCATED\]",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, data, re.I)]


def recovery_records(phone):
    result = {}
    for tag in ("SYSTEM_RECOVERY_LOG", "SYSTEM_RECOVERY_KMSG"):
        android_for_reading(adb("devices", "-l").decode(), expected=phone.serial, port=phone.port)
        record = adb("-s", phone.serial, "shell", "-T", "-n", "dumpsys", "dropbox", "--print", tag)
        entries = record.count(b" " + tag.encode() + b" (")
        result[tag] = ({"entries": entries, "markers": recovery_markers(record)}
                       if entries else "unavailable")
    return result


def inventory(*, properties_only=False, expected_serial=None, expected_port=None, recovery_evidence=False):
    if properties_only and recovery_evidence:
        raise ValueError("properties-only excludes recovery records")
    phone = android_for_reading(adb("devices", "-l").decode(), expected=expected_serial, port=expected_port)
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
        android_for_reading(adb("devices", "-l").decode(), expected=phone.serial, port=phone.port)
        return result
    data = {name: adb(*shell, "cat", path, optional=True) for name, path in FILES.items()}
    if recovery_evidence:
        result["recovery_evidence"] = recovery_records(phone)
    android_for_reading(adb("devices", "-l").decode(), expected=phone.serial, port=phone.port)
    result["stock_boot_ms"] = inspect_boot_stat(data["boot_stat"])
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
    detail = parser.add_mutually_exclusive_group()
    detail.add_argument("--properties-only", action="store_true", help="skip optional kernel files")
    detail.add_argument("--recovery-evidence", action="store_true",
                        help="summarize known markers from stock Android recovery records")
    args = parser.parse_args()
    if not args.read_only:
        print("Dry run. No ADB access. Use --read-only to inspect the current Android boot.")
    else:
        try:
            result = inventory(properties_only=args.properties_only, recovery_evidence=args.recovery_evidence)
            print(json.dumps(result, indent=2))
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            raise SystemExit("Cannot complete ADB reads. Stopped without retry.") from None
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
