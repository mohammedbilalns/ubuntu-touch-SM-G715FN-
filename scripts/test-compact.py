#!/usr/bin/env python3
"""Run the exact recovered compact ramdisk in isolated ARM64 QEMU guests."""
import argparse
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time
import zlib

from check_compact import IMAGE, OUT, WORK, check

QEMU = shutil.which("qemu-system-aarch64", path=f"{OUT}/tools/usr/bin:{os.environ['PATH']}")
BASE = ["-cpu", "cortex-a72", "-m", "768", "-smp", "1", "-nodefaults",
        "-display", "none", "-monitor", "none", "-nic", "none", "-no-reboot"]


def verify_vm_kernel(kernel):
    data = kernel.read_bytes()
    start = data.index(b"IKCFG_ST") + 8
    config = zlib.decompress(data[start:], 31)
    if config != (OUT / "virt-obj/.config").read_bytes():
        raise ValueError("VM kernel differs from its generated configuration")
    shared = set(config.decode().splitlines()) & set((OUT / "obj/.config").read_text().splitlines())
    needed = {"CONFIG_ARM64=y", "CONFIG_ARM64_4K_PAGES=y", "CONFIG_ARM64_VA_BITS=39",
              "CONFIG_BLK_DEV_INITRD=y", "CONFIG_BLK_DEV_RAM=y", "CONFIG_BLK_DEV_RAM_SIZE=8192",
              'CONFIG_INITRAMFS_SOURCE=""', "CONFIG_RD_GZIP=y", "CONFIG_DEVTMPFS=y",
              "CONFIG_BINFMT_ELF=y", "CONFIG_PANIC_TIMEOUT=0", "CONFIG_USB_CONFIGFS_ACM=y",
              "CONFIG_USB_ACM=y", "CONFIG_CONFIGFS_FS=y"}
    if needed - shared:
        raise ValueError(f"kernel options differ: {sorted(needed - shared)}")
    if (b"CONFIG_ARCH_EXYNOS=y" in config or b"CONFIG_SERIAL_AMBA_PL011_CONSOLE=y" not in config
            or b"CONFIG_USB_DUMMY_HCD=y" not in config):
        raise ValueError("expected a virtual platform kernel")
    print("PASS shared ARM64 page, initrd and executable settings", flush=True)


def run_guest(kernel, dtb=None, *, vendor=False, padded=None):
    ramdisk = padded or OUT / "checked-compact.cpio.gz"
    profile = "fallback" if dtb else "console"
    if padded:
        profile += "-padded"
    if vendor:
        profile = "4.14-" + profile
    level = 7 if vendor and dtb else 5  # Include the virtual host's cdc_acm probe.
    command = [QEMU, "-machine", "virt", *BASE, "-serial", "stdio",
               "-kernel", kernel,
               "-initrd", ramdisk, "-append", f"console=ttyAMA0 panic=0 loglevel={level}"]
    if dtb:
        command += ["-dtb", dtb]
    output = b""
    sent = False
    deadline = time.monotonic() + 75
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as vm:
        try:
            while time.monotonic() < deadline:
                if not select.select([vm.stdout], [], [], 1)[0]:
                    continue
                data = os.read(vm.stdout.fileno(), 8192)
                if not data:
                    break
                output += data
                if b"Kernel panic" in output or b"COMPACT_FAILED" in output:
                    break
                if dtb:
                    if b"xcover-vm#" in output or b"COMPACT_RENDER_OK" in output:
                        break
                    if b"COMPACT_NO_DISPLAY" in output and b"UFS controller unseen" in output:
                        break
                elif b"xcover-vm#" in output and not sent:
                    # Closing this child shell must leave PID 1 alive.
                    vm.stdin.write(b'. /etc/os-release; echo "GUEST=$ID-$VERSION_ID-$(uname -m) KERNEL=$(uname -r)"; cat /proc/mounts; exit\n')
                    vm.stdin.flush()
                    sent = True
                elif b"COMPACT_CONSOLE_CLOSED" in output:
                    break
            time.sleep(1)
            success = vm.poll() is None and b"COMPACT_READY PID=1" in output
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
            output += vm.stdout.read()
            (OUT / f"compact-{profile}.log").write_bytes(output)
    if dtb:
        success &= b"COMPACT_NO_DISPLAY" in output and b"UFS controller unseen" in output
        success &= b"xcover-vm#" not in output and b"COMPACT_RENDER_OK" not in output
        if vendor:
            # This is the dummy host's enumeration result, not just the gadget
            # reporting a successful bind. It must survive an absent framebuffer.
            success &= all(marker in output for marker in (
                b"COMPACT_USB_BOUND", b"product=XCover Pro Linux PID 1", b"ttyACM0: USB ACM device",
            ))
            success &= b"COMPACT_USB_UNAVAILABLE" not in output
        else:
            success &= b"COMPACT_USB_UNAVAILABLE" in output and b"COMPACT_USB_BOUND" not in output
    else:
        success &= b"COMPACT_USB_" not in output
        success &= all(mark in output for mark in (
            b"GUEST=ubuntu-22.04-aarch64", b"COMPACT_RENDER_OK", b"COMPACT_CONSOLE_CLOSED",
            b"sysfs /sys sysfs ro,", b"proc /proc proc", b"devtmpfs /dev devtmpfs",
        ))
        if vendor:
            success &= b"KERNEL=4.14.357-xcover-virt" in output
        success &= b"/dev/sd" not in output and b"/dev/vd" not in output
    if not success or b"Kernel panic" in output or b"COMPACT_FAILED" in output:
        raise RuntimeError(f"Failed {profile} test: {output[-1200:]!r}")
    print(f"PASS compact {profile}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vendor-virt", action="store_true", help="use the VM build of the vendor source")
    vendor = parser.parse_args().vendor_virt
    kernel = (OUT / "virt-obj/arch/arm64/boot/Image" if vendor else
              OUT / "debian/boot/vmlinuz-6.12.117+deb13-arm64")
    if not kernel.is_file():
        raise SystemExit(f"Missing VM kernel: {kernel}")
    if not QEMU:
        raise SystemExit("ARM64 QEMU missing")
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        work = Path(temp)
        check(work)
        # Change only a temporary copy of the unsigned local prototype.
        damaged = work / "damaged.img"
        shutil.copyfile(IMAGE, damaged)
        dtb_size = (work / "test/dtb").stat().st_size
        with damaged.open("r+b") as f:
            offset = damaged.stat().st_size - ((dtb_size + 2047) // 2048 * 2048)
            f.seek(offset)
            byte = f.read(1)[0]
            f.seek(offset)
            f.write(bytes([byte ^ 1]))
        probe = work / "probe"
        probe.mkdir()
        try:
            check(probe, damaged)
        except ValueError as exc:
            if str(exc) != "stock DTB table":
                raise
            print("PASS rejected modified DTB", flush=True)
        else:
            raise RuntimeError("Accepted modified DTB")
    if vendor:
        verify_vm_kernel(kernel)
    run_guest(kernel, vendor=vendor)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        # Change the emulator's own identification only. No Samsung DTB is used in QEMU.
        dtb = Path(temp) / "virt-test.dtb"
        subprocess.run([QEMU, "-machine", f"virt,dumpdtb={dtb}", *BASE, "-serial", "stdio"], check=True)
        subprocess.run(["fdtput", "-t", "s", dtb, "/", "compatible", "test,headless"], check=True)
        if vendor:
            # Simulate the length observed in the revision 4 DT with zero padding.
            # QEMU chooses its own load address. No stock firmware is passed to it.
            padded = Path(temp) / "padded.cpio.gz"
            span = 0x841fffff - 0x84000000
            data = (OUT / "checked-compact.cpio.gz").read_bytes()
            if len(data) > span:
                raise ValueError("ramdisk exceeds the recorded span")
            padded.write_bytes(data.ljust(span, b"\0"))
            run_guest(kernel, vendor=True, padded=padded)
        run_guest(kernel, dtb, vendor=vendor)
