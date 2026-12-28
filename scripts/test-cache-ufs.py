#!/usr/bin/env python3
"""Verify the 200 MiB (CACHE-sized) synthetic UFS rootfs in isolated ARM64 QEMU."""
import hashlib
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
CACHE_BYTES = 209715200
QEMU = shutil.which("qemu-system-aarch64", path=f"{OUT}/tools/usr/bin:{os.environ['PATH']}")


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def run_case(name, disk, expected):
    cmd = [QEMU, "-machine", "virt", "-cpu", "cortex-a72", "-m", "768", "-smp", "1",
           "-nodefaults", "-display", "none", "-monitor", "none", "-nic", "none",
           "-no-reboot", "-serial", "stdio",
           "-kernel", str(OUT / "debian/boot/vmlinuz-6.12.117+deb13-arm64"),
           "-initrd", str(OUT / "cache-vm.cpio.gz"),
           "-append", "console=ttyAMA0 panic=0 loglevel=5"]
    if disk is not None:
        cmd += ["-device", "ufs,id=ufs0,serial=linuxvm",
                "-drive", f"if=none,id=lu0,format=raw,snapshot=on,file={disk}",
                "-device", "ufs-lu,bus=ufs0,drive=lu0,lun=0"]
    output = b""
    sent = False
    deadline = time.monotonic() + 120
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as vm:
        try:
            while time.monotonic() < deadline:
                if not select.select([vm.stdout], [], [], 1)[0]:
                    continue
                chunk = os.read(vm.stdout.fileno(), 8192)
                if not chunk:
                    break
                output += chunk
                if b"Kernel panic" in output or b"Emergency Restart" in output:
                    break
                if name == "valid" and not sent and b"bash-5.1#" in output:
                    vm.stdin.write(b'test -x /usr/sbin/mobile-fbdev && test -x /usr/sbin/usb-diag && echo CACHE_ROOT_OK_$(uname -m)\n')
                    vm.stdin.flush()
                    sent = True
                if all(m in output for m in expected):
                    time.sleep(0.5)
                    if vm.poll() is None:
                        (OUT / f"test-cache-ufs-{name}.log").write_bytes(output)
                        print(f"PASS cache-ufs {name}", flush=True)
                        return
                    break
            raise RuntimeError(f"cache-ufs {name} failed:\n{output[-1200:]!r}")
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()


def main():
    raw_fs = OUT / "cache-root.ext4"
    disk = OUT / "cache-ufs.raw"
    assert raw_fs.is_file() and raw_fs.stat().st_size == CACHE_BYTES, "unexpected cache-root.ext4 size"
    assert disk.is_file() and (OUT / "cache-vm.cpio.gz").is_file(), "run cache-rootfs.sh first"
    assert QEMU, "missing qemu-system-aarch64"
    before = digest(disk)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        bad = Path(tmp) / "corrupt.raw"
        with bad.open("xb") as dst, disk.open("rb") as src:
            shutil.copyfileobj(src, dst)
            dst.seek(1024 * 1024)
            dst.write(b"bad")
        run_case("valid", disk, (b"UFS_ROOT", b"ROOT_VERIFIED read-only",
                                 b"UBUNTU_READY Ubuntu 22.04.5 LTS aarch64 PID=1",
                                 b"CACHE_ROOT_OK_aarch64"))
        run_case("corrupt", bad, (b"RAM_DIAGNOSTICS bad-digest",))
        run_case("missing", None, (b"RAM_DIAGNOSTICS missing-root",))
    assert digest(disk) == before, "base cache-ufs.raw image changed"
    print("PASS unchanged 200 MiB CACHE UFS base image", before)


if __name__ == "__main__":
    main()
