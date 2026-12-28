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


ARCHIVE = OUT / "checked-compact.cpio.gz"
SPAN = 0x841fffff - 0x84000000


def verify_vm_kernel(kernel, *, builtin=False):
    data = kernel.read_bytes()
    start = data.index(b"IKCFG_ST") + 8
    config = zlib.decompress(data[start:], 31)
    obj = OUT / ("virt-builtin-obj" if builtin else "virt-obj")
    if config != (obj / ".config").read_bytes():
        raise ValueError("VM kernel differs from its generated configuration")
    shared = set(config.decode().splitlines()) & set((OUT / "obj/.config").read_text().splitlines())
    needed = {"CONFIG_ARM64=y", "CONFIG_ARM64_4K_PAGES=y", "CONFIG_ARM64_VA_BITS=39",
              "CONFIG_BLK_DEV_INITRD=y", "CONFIG_BLK_DEV_RAM=y", "CONFIG_BLK_DEV_RAM_SIZE=8192",
              "CONFIG_RD_GZIP=y", "CONFIG_DEVTMPFS=y",
              "CONFIG_BINFMT_ELF=y", "CONFIG_PANIC_TIMEOUT=0", "CONFIG_USB_CONFIGFS_ACM=y",
              "CONFIG_USB_ACM=y", "CONFIG_CONFIGFS_FS=y"}
    if builtin:
        expected = {b'CONFIG_INITRAMFS_SOURCE="compact.cpio.gz"', b'CONFIG_INITRAMFS_FORCE=y',
                    b'CONFIG_CMDLINE_EXTEND=y', b'CONFIG_INITRAMFS_COMPRESSION_GZIP=y'}
        if not expected.issubset(config.splitlines()) or data.count(ARCHIVE.read_bytes()) != 1:
            raise ValueError("missing or stale built-in compact archive")
    else:
        needed.add('CONFIG_INITRAMFS_SOURCE=""')
    if needed - shared:
        raise ValueError(f"kernel options differ: {sorted(needed - shared)}")
    if (b"CONFIG_ARCH_EXYNOS=y" in config or b"CONFIG_SERIAL_AMBA_PL011_CONSOLE=y" not in config
            or b"CONFIG_USB_DUMMY_HCD=y" not in config):
        raise ValueError("expected a virtual platform kernel")
    print("PASS shared ARM64 page, initrd and executable settings", flush=True)


def run_guest(kernel, dtb=None, *, vendor=False, ramdisk=ARCHIVE, handset=False, variant=""):
    profile = "fallback" if dtb else "console"
    if handset:
        profile = "handset-model"
    profile += variant
    if vendor:
        profile = "4.14-" + profile
    level = 7 if vendor and dtb else 5  # Include the virtual host's cdc_acm probe.
    command = [QEMU, "-machine", "virt", *BASE, "-serial", "stdio",
               "-kernel", kernel, "-append", f"console=ttyAMA0 panic=0 loglevel={level}"]
    if ramdisk is not None:
        command += ["-initrd", ramdisk]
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
        if handset:
            # No Exynos controller in virt. The model must select the real controller
            # name, refuse dummy_udc.0, and stay in RAM without a screen or shell.
            success &= all(marker in output for marker in (
                b"USB_UDCS: dummy_udc.0", b"COMPACT_USB_UNAVAILABLE",
                b"COMPACT_NO_DISPLAY rc=1 errno=2",
            ))
            success &= b"COMPACT_USB_BOUND" not in output and b"COMPACT_TOUCH_READY" not in output
        elif vendor:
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


def expect_missing_root(kernel, profile, ramdisk=None, skip=False):
    """Negative control in a diskless VM. A specific VFS failure is required."""
    args = "console=ttyAMA0 panic=0 loglevel=7" + (" skip_initramfs" if skip else "")
    command = [QEMU, "-machine", "virt", *BASE, "-serial", "stdio", "-kernel", kernel,
               "-append", args]
    if ramdisk:
        command += ["-initrd", ramdisk]
    marker = b"VFS: Unable to mount root fs"
    output = b""
    deadline = time.monotonic() + 30
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as vm:
        try:
            while time.monotonic() < deadline and marker not in output:
                if not select.select([vm.stdout], [], [], 1)[0]:
                    continue
                chunk = os.read(vm.stdout.fileno(), 8192)
                if not chunk or b"COMPACT_READY" in output:
                    break
                output += chunk
            running = vm.poll() is None
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
            output += vm.stdout.read()
    (OUT / f"compact-4.14-{profile}.log").write_bytes(output)
    expected = [b"Kernel panic", marker]
    if skip:
        expected.append(b" skip_initramfs")
    elif ramdisk:
        expected.append(b"junk in compressed archive")
    if not running or b"COMPACT_" in output or not all(x in output for x in expected):
        raise RuntimeError(f"Unexpected {profile} control: {output[-900:]!r}")
    print("PASS expected diskless root failure before PID 1:", profile, flush=True)


def delivery_tests(external):
    builtin = OUT / "virt-builtin-obj/arch/arm64/boot/Image"
    verify_vm_kernel(builtin, builtin=True)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        # Synthetic trailing bytes stand in for unknown RAM, never a Samsung blob.
        data = ARCHIVE.read_bytes()
        tail = data.ljust((len(data)+2047)//2048*2048, b"\0") + b"invalid tail"
        if len(tail) > SPAN:
            raise ValueError("no room for delivery test")
        dirty = Path(temp) / "dirty.cpio.gz"
        dirty.write_bytes(tail.ljust(SPAN, b"\0"))
        expect_missing_root(external, "missing")
        expect_missing_root(external, "dirty", dirty)
        run_guest(builtin, vendor=True, ramdisk=None, variant="-builtin")
        run_guest(builtin, vendor=True, ramdisk=dirty, variant="-builtin-dirty")
        expect_missing_root(builtin, "builtin-skip", ARCHIVE, skip=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vendor-virt", action="store_true", help="use the VM build of the vendor source")
    parser.add_argument("--delivery", action="store_true", help="compare both 4.14 VM initramfs paths")
    args = parser.parse_args()
    vendor = args.vendor_virt or args.delivery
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
        offset = 2048
        for blob in (work / "test/kernel", OUT / "checked-compact.cpio.gz"):
            offset += (blob.stat().st_size + 2047) // 2048 * 2048
        with damaged.open("r+b") as f:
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
    if args.delivery:
        delivery_tests(kernel)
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
            data = ARCHIVE.read_bytes()
            if len(data) > SPAN:
                raise ValueError("ramdisk exceeds the recorded span")
            padded.write_bytes(data.ljust(SPAN, b"\0"))
            run_guest(kernel, vendor=True, ramdisk=padded, variant="-padded")
        run_guest(kernel, dtb, vendor=vendor)
        if vendor:
            # Copy only the public model string, never the handset DT or USB devices.
            model = subprocess.check_output(["fdtget", "-t", "s", WORK / "boot-merged.dtb",
                                             "/", "model"], text=True).strip()
            subprocess.run(["fdtput", "-t", "s", dtb, "/", "compatible", "test,model"], check=True)
            subprocess.run(["fdtput", "-t", "s", dtb, "/", "model", model], check=True)
            run_guest(kernel, dtb, vendor=True, handset=True)
