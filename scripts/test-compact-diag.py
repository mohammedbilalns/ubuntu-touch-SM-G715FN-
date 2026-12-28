#!/usr/bin/env python3
"""Validate compact-diag.host-only.img layout and boot compact-diag.cpio.gz in 4.14 QEMU."""
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time

from check_compact import OUT, WORK, check

DIAG_IMAGE = WORK / "compact-diag.host-only.img"
DIAG_RAMDISK = OUT / "compact-diag.cpio.gz"
QEMU = shutil.which("qemu-system-aarch64", path=f"{OUT}/tools/usr/bin:{os.environ['PATH']}")
BASE = ["-cpu", "cortex-a72", "-m", "768", "-smp", "1", "-nodefaults",
        "-display", "none", "-monitor", "none", "-nic", "none", "-no-reboot"]


def main():
    assert DIAG_IMAGE.is_file() and DIAG_RAMDISK.is_file(), "run compact-diag.sh and package-compact-diag.sh first"
    assert QEMU, "missing qemu-system-aarch64"

    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        work = Path(temp)
        exported = OUT / "checked-compact-diag.cpio.gz"
        check(work, image=DIAG_IMAGE, export=exported, expected_ramdisk=DIAG_RAMDISK)
        # Ensure we exported the exact diag ramdisk (not the Trial 4 one).
        assert exported.read_bytes() == DIAG_RAMDISK.read_bytes(), "ramdisk mismatch"

    kernel = OUT / "virt-obj/arch/arm64/boot/Image"
    assert kernel.is_file(), f"missing {kernel}"
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        dtb = Path(temp) / "virt.dtb"
        subprocess.run([QEMU, "-machine", f"virt,dumpdtb={dtb}", *BASE], check=True)
        subprocess.run(["fdtput", "-t", "s", dtb, "/", "compatible", "test,headless"], check=True)
        cmd = [QEMU, "-machine", "virt", *BASE, "-serial", "stdio",
               "-kernel", kernel, "-initrd", DIAG_RAMDISK, "-dtb", dtb,
               "-append", "console=ttyAMA0 panic=0 loglevel=7"]
        output = b""
        deadline = time.monotonic() + 75
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as vm:
            try:
                while time.monotonic() < deadline:
                    if not select.select([vm.stdout], [], [], 1)[0]:
                        continue
                    chunk = os.read(vm.stdout.fileno(), 8192)
                    if not chunk:
                        break
                    output += chunk
                    if (b"Kernel panic" in output or b"COMPACT_FAILED" in output or
                            (b"COMPACT_DIAG_SERVING" in output and b"ttyACM0: USB ACM device" in output
                             and b"COMPACT_NO_DISPLAY" in output)):
                        break
                time.sleep(0.5)
                running = vm.poll() is None
            finally:
                vm.terminate()
                try:
                    vm.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    vm.kill()
                output += vm.stdout.read()
        (OUT / "compact-diag-4.14-headless.log").write_bytes(output)
        needed = [
            b"COMPACT_READY PID=1",
            b"COMPACT_USB_BOUND",
            b"COMPACT_DIAG_SERVING",
            b"product=XCover Pro Linux PID 1",
            b"ttyACM0: USB ACM device",
            b"COMPACT_NO_DISPLAY",
            b"UFS controller unseen",
        ]
        if not running or b"Kernel panic" in output or b"COMPACT_FAILED" in output or not all(m in output for m in needed):
            raise RuntimeError(f"compact-diag QEMU check failed:\n{output[-1500:]!r}")
    print("PASS compact-diag 4.14 headless QEMU (USB bound, /dev/ttyGS0 serving, RAM-only)")


if __name__ == "__main__":
    main()
