"""Offline transition assessment and USB inventory checks. No transition transport."""
from dataclasses import dataclass
import re
from typing import Protocol


@dataclass(frozen=True)
class Target:
    serial: str
    mode: str
    authorized: bool = False
    verified_uefi: bool = False


class Inventory(Protocol):
    def targets(self) -> list[Target]: ...
    def detect_download(self) -> bool: ...


@dataclass(frozen=True)
class BootTrial:
    """Transient facts for a single operator-supervised BOOT trial. No transport."""
    serial: str
    authorized: bool
    backup_verified: bool
    stock_verified: bool
    recovery_available: bool
    compact_verified: bool
    uploaded: str | None = None

    def ready(self, serial: str) -> bool:
        return (self.serial == serial and self.authorized and self.backup_verified
                and self.stock_verified and self.recovery_available and self.compact_verified)


def android_for_reading(listing: str, expected: str | None = None) -> Target:
    """Accept one authorized USB XCover Pro. No network, emulator or second device."""
    serial = _usb_phone(listing, "device", expected)
    return Target(serial, "android", authorized=True)


def recovery_for_inventory(listing: str, expected: str, port: str) -> Target:
    """Match stock recovery to USB inventory. This does not grant shell access."""
    if not expected or not re.fullmatch(r"[0-9]+-[0-9]+(?:\.[0-9]+)*", port):
        raise ValueError("missing recovery identity")
    serial = _usb_phone(listing, "recovery", expected, port)
    return Target(serial, "recovery")


def _usb_phone(listing: str, state: str, expected: str | None, port: str | None = None) -> str:
    lines = [line.strip() for line in listing.splitlines() if line.strip()]
    if len(lines) != 2 or lines[0] != "List of devices attached":
        raise ValueError("missing or ambiguous ADB target")
    items = lines[1].split()
    # Never echo a device row, even when ADB returns an unfamiliar state.
    if len(items) >= 2 and items[1] in ("offline", "unauthorized"):
        raise ValueError(f"ADB target {items[1]}")
    if items[1:3] == ["no", "permissions"]:
        raise ValueError("ADB host lacks USB permissions")
    if len(items) < 2 or items[1] != state:
        raise ValueError("ADB target unavailable or in an unexpected mode")
    serial = items[0]
    if not re.fullmatch(r"[A-Za-z0-9]+", serial) or (expected is not None and serial != expected):
        raise ValueError("unexpected ADB target")
    usb = [item[4:] for item in items[2:] if item.startswith("usb:")]
    if not ({"model:SM_G715FN", "device:xcoverpro", "product:xcoverproxx"} <= set(items[2:])
            and len(usb) == 1 and usb[0] and (port is None or usb[0] == port)):
        raise ValueError("expected an SM-G715FN over USB")
    return serial


def assess(tools: Inventory, serial: str, destination: str, *, implicit_reboot: bool = False,
           trial: BootTrial | None = None) -> str:
    """Return a dry-run decision only. Never initiate or retry a transition."""
    if destination not in ("download", "uefi", "linux", "stock-rollback") or not serial:
        return "invalid request"
    if implicit_reboot:
        return "implicit reboot"
    try:
        devices = tools.targets()
        if len(devices) != 1 or devices[0].serial != serial:
            return "ambiguous target"
        target = devices[0]
        if target.mode == "android" and not target.authorized:
            return "unauthorized"
        if target.mode not in ("android", "download", "uefi"):
            return "unknown mode"
        ready = trial is not None and trial.ready(serial)
        if destination in ("linux", "stock-rollback"):
            if target.mode != "download" or not ready or trial.uploaded != destination:
                return "no confirmed BOOT transfer"
            return "planned start" if tools.detect_download() else "detection failed"
        if destination == "uefi":
            if target.mode == "uefi" and target.verified_uefi:
                return "stay"
            return "no verified UEFI entry"
        if target.mode == "download":
            return "stay" if tools.detect_download() else "detection failed"
        if target.mode == "android" and ready and trial.uploaded is None:
            return "request download"
        return "no verified exit path"
    except TimeoutError:
        return "detection timeout"
    except OSError:
        return "transport error"
