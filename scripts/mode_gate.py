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


def android_for_reading(listing: str, expected: str | None = None) -> Target:
    """Accept one authorized USB XCover Pro. No network, emulator or second device."""
    lines = [line.strip() for line in listing.splitlines() if line.strip()]
    if len(lines) != 2 or lines[0] != "List of devices attached":
        raise ValueError("missing or ambiguous ADB target")
    items = lines[1].split()
    if len(items) < 2 or items[1] != "device":
        raise ValueError("ADB target unavailable or unauthorized")
    serial = items[0]
    if not re.fullmatch(r"[A-Za-z0-9]+", serial) or (expected is not None and serial != expected):
        raise ValueError("unexpected ADB target")
    if not ({"model:SM_G715FN", "device:xcoverpro", "product:xcoverproxx"} <= set(items[2:])
            and any(item.startswith("usb:") and len(item) > 4 for item in items[2:])):
        raise ValueError("expected an SM-G715FN over USB")
    return Target(serial, "android", authorized=True)


def assess(tools: Inventory, serial: str, destination: str, *, implicit_reboot: bool = False) -> str:
    """Return a dry-run decision only. Never initiate or retry a transition."""
    if destination not in ("download", "uefi") or not serial:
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
        if destination == "uefi":
            if target.mode == "uefi" and target.verified_uefi:
                return "stay"
            return "no verified UEFI entry"
        if target.mode == "download":
            return "stay" if tools.detect_download() else "detection failed"
        return "no verified exit path"
    except TimeoutError:
        return "detection timeout"
    except OSError:
        return "transport error"
