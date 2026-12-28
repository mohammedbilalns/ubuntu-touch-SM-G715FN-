#!/usr/bin/env python3
"""Inspect the local Samsung recovery and proposed sideload inputs. No device transport."""
import hashlib
import io
import subprocess
import tempfile
import zipfile
from pathlib import Path

from stock import ROOT, WORK, require

RECOVERY_SHA = "d022945eab61e98cca69f8fe79f20fa4d234a8ae6669a391e92cf330f6eb9d2e"


def inspect_recovery(directory):
    image = WORK / "images/recovery.img"
    with image.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == RECOVERY_SHA,
                "unexpected local recovery image")
    subprocess.run(["avbtool", "verify_image", "--image", image], check=True)
    subprocess.run(["unpack_bootimg", "--boot_img", image, "--out", directory],
                   check=True, stdout=subprocess.DEVNULL)
    ramdisk = directory / "ramdisk"

    def read(member):
        return subprocess.check_output(["bsdtar", "-xOf", ramdisk, member])

    props = dict(line.split("=", 1) for line in read("prop.default").decode().splitlines()
                 if "=" in line and not line.startswith("#"))
    require(props.get("ro.build.version.incremental") == "G715FNXXSDFXA1", "wrong recovery build")
    print("Samsung recovery defaults:", *(f"{key}={props[key]}" for key in
          ("ro.build.type", "ro.secure", "ro.adb.secure", "ro.debuggable")))
    main = read("system/etc/init/hw/init.rc").decode()
    hardware = read("init.recovery.exynos9611.rc").decode()
    require("import /init.recovery.${ro.hardware}.rc" in main and
            "setprop sys.usb.config adb" in hardware and "start adbd" in main,
            "unexpected recovery USB configuration")
    print("Exynos init requests ADB. Authorization, continuous access and exit remain unverified.")
    with zipfile.ZipFile(io.BytesIO(read("system/etc/security/otacerts.zip"))) as certs:
        print("Recovery OTA certificate entries:", sum(n.endswith(".pem") for n in certs.namelist()))
    print("Recovery contains automatic reboot message:", b"Rebooting automatically." in read("system/bin/recovery"))


def main():
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        inspect_recovery(Path(temp))
    for path in (WORK / "compact.host-only.img", ROOT / "out/xcoverpro.host-only.img"):
        with path.open("rb") as stream:
            require(stream.read(8) == b"ANDROID!" and not zipfile.is_zipfile(stream),
                    f"unexpected input type for {path.name}, requires review")
        print(f"REJECT {path.name}: raw boot image, not an OTA ZIP")
    print("BLOCKED: no compatible stock recovery update or verified button-free control path.")
    # An audit that rejects installation must not look like approval to a caller.
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
