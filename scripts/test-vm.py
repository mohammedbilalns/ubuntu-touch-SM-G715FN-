#!/usr/bin/env python3
"""Test QEMU serial output and verify the synthetic disk remains unchanged."""
import hashlib
import os
from pathlib import Path
import select
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def check(mode, expected):
    deadline = time.monotonic() + 150
    log = OUT / f"test-{mode}.log"
    with log.open("wb") as stream, subprocess.Popen(
        [ROOT / "scripts/vm.sh", mode], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    ) as vm:
        output = b""
        sent = False
        try:
            while time.monotonic() < deadline:
                if not select.select([vm.stdout], [], [], 1)[0]:
                    continue
                data = os.read(vm.stdout.fileno(), 8192)
                if not data:
                    break
                stream.write(data)
                stream.flush()
                output += data
                if b"Kernel panic" in output or b"Emergency Restart" in output:
                    break
                if mode in ("ubuntu", "embedded") and not sent and b"bash-5.1#" in output:
                    if mode == "embedded":
                        vm.stdin.write(b'boot-status --test && ')
                    vm.stdin.write(b'echo VM_OK_$(uname -m)_$(id -u)\n')
                    vm.stdin.flush()
                    sent = True
                if expected in output:
                    if mode == "embedded":
                        if b"EMBEDDED_READY Ubuntu 22.04.5 LTS aarch64 PID=1" not in output:
                            break
                    elif b"RAM_READY aarch64" not in output:
                        break
                    if mode == "ubuntu":
                        if not all(mark in output for mark in (
                            b"UFS_ROOT", b"ROOT_VERIFIED read-only",
                            b"UBUNTU_READY Ubuntu 22.04.5 LTS aarch64 PID=1",
                        )):
                            break
                    elif b"ROOT_VERIFIED" in output or b"UBUNTU_READY" in output:
                        break
                    time.sleep(1)
                    if vm.poll() is None:
                        print(f"PASS {mode}: {expected.decode()}", flush=True)
                        return
                    break
            raise RuntimeError(f"{mode} failed, see {log}\n{output[-1000:]!r}")
        finally:
            # Stop just this isolated QEMU host process. Never send a guest command.
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()


if __name__ == "__main__":
    image = OUT / "ufs.raw"
    if not image.is_file() or image.is_symlink():
        raise RuntimeError("build the virtual disk first")
    before = digest(image)
    bad = OUT / "corrupt.raw"
    with bad.open("xb") as target, image.open("rb") as source:
        shutil.copyfileobj(source, target)
        target.seek(1024 * 1024)
        target.write(b"bad")
    try:
        check("embedded", b"VM_OK_aarch64_0")
        check("ubuntu", b"VM_OK_aarch64_0")
        check("missing", b"RAM_DIAGNOSTICS missing-root")
        check("corrupt", b"RAM_DIAGNOSTICS bad-digest")
        check("ram", b"RAM_DIAGNOSTICS no-provisioned-root")
    finally:
        bad.unlink()
        if before != digest(image):
            raise RuntimeError("base disk changed")
    print("PASS unchanged UFS base image", before)
