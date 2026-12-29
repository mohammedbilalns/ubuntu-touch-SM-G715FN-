#!/usr/bin/python3
"""Mount an already provisioned SM-G715FN volume. Never provision at boot."""

import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from uuid import UUID

DEVICE = Path("/dev/sda32")
SYS = Path("/sys/class/block/sda32")
DATA = Path("/userdata")
VOLUME = DATA / "xcover-storage"
TREES = ("user-data", "system-data/opt/click.ubuntu.com")
STORAGE_PAGE = Path("/usr/share/lomiri-system-settings/qml-plugins/about/Storage.qml")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def field(path):
    return path.read_text().strip()


def check_identity(cmdline, uevent, sectors, start):
    require("androidboot.em.model=SM-G715FN" in cmdline.split(), "wrong handset")
    require("androidboot.bootloader=G715FNXXSDFXA1" in cmdline.split(), "wrong firmware")
    for item in ("DEVNAME=sda32", "DEVTYPE=partition", "PARTN=32", "PARTNAME=userdata"):
        require(item in uevent.splitlines(), "wrong partition")
    require((sectors, start) == ("109371392", "15544320"), "wrong partition layout")


def check_device():
    check_identity(field(Path("/proc/cmdline")), field(SYS / "uevent"),
                   field(SYS / "size"), field(SYS / "start"))
    require(SYS.resolve().as_posix().endswith("/block/sda/sda32") and
            "13520000.ufs" in SYS.resolve().parts, "wrong UFS controller")
    dev = DEVICE.stat()
    require(stat.S_ISBLK(dev.st_mode) and
            field(SYS / "dev") == f"{os.major(dev.st_rdev)}:{os.minor(dev.st_rdev)}",
            "device number mismatch")
    require(DATA.stat().st_dev == Path("/dev/mapper/xcover_data").stat().st_rdev,
            "missing original Ubuntu data")
    require(not list((SYS / "holders").iterdir()), "device is in use")
    device_number = field(SYS / "dev")
    require(all(line.split()[2] != device_number
                for line in field(Path("/proc/self/mountinfo")).splitlines()),
            "volume already mounted")
    expected = str(UUID(field(DATA / "system-data/root/xcover-storage.uuid")))
    probe = subprocess.check_output(
        ["/usr/sbin/blkid", "-p", "-o", "export", DEVICE], text=True)
    for item in ("TYPE=ext4", "LABEL=xcover-store", "UUID=" + expected):
        require(item in probe.splitlines(), "unrecognized storage volume")
    return expected


def settings_overlay(page=STORAGE_PAGE, runtime=Path("/run")):
    # This Lomiri version subtracts /home free space from /userdata capacity.
    # Keep both figures on the same filesystem, without editing the rootfs.
    original = page.read_text()
    old = 'property real userdata: backendInfo.getTotalSpace("/userdata")'
    if original.count(old) != 1:
        return
    updated = original.replace(old, old.replace("/userdata", "/home"))
    with tempfile.NamedTemporaryFile(mode="w", dir=runtime, suffix=".qml") as temp:
        temp.write(updated)
        temp.flush()
        os.fchmod(temp.fileno(), 0o644)
        subprocess.run(["/usr/bin/mount", "--bind", temp.name, page], check=True)


def directory(path):
    require(path.is_dir() and path.resolve() == path, "missing or redirected directory")


def bind_trees(volume, data, expected):
    # Halium's generated home.mount and opt-click.ubuntu.com.mount bind these
    # sources later. Leave the original small trees intact underneath.
    marker = volume / ".xcover-ready"
    require(not marker.is_symlink() and field(marker) == expected, "incomplete migration")
    for tree in TREES:
        source, target = volume / tree, data / tree
        directory(source)
        directory(target)
        require(source.stat().st_dev == volume.stat().st_dev and
                target.stat().st_dev == data.stat().st_dev, "unexpected nested mount")
    directory(volume / "user-data/phablet")
    mounted = []
    try:
        for tree in TREES:
            source, target = volume / tree, data / tree
            subprocess.run(["/usr/bin/mount", "--bind", source, target], check=True)
            mounted.append(target)
            require(source.samefile(target), "bind mount mismatch")
    except Exception:
        for target in reversed(mounted):
            subprocess.run(["/usr/bin/umount", target], check=True)
        raise


def activate():
    expected = check_device()
    directory(VOLUME)
    require(not os.path.ismount(VOLUME) and not any(VOLUME.iterdir()), "occupied mount point")
    subprocess.run(["/usr/bin/mount", "-t", "ext4", "-o", "rw,nosuid,nodev,noatime",
                    DEVICE, VOLUME], check=True)
    try:
        require(VOLUME.stat().st_dev == DEVICE.stat().st_rdev, "wrong mounted device")
        bind_trees(VOLUME, DATA, expected)
    except Exception:
        subprocess.run(["/usr/bin/umount", VOLUME], check=True)
        raise
    try:
        settings_overlay()
    except (OSError, subprocess.CalledProcessError) as exc:
        # A different Settings build must not prevent the storage handoff.
        print(f"Storage page overlay skipped: {exc}", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1:] != ["--activate"]:
        sys.exit("No action. This helper is for the opt-in xcover-storage.service.")
    activate()
