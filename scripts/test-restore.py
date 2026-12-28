#!/usr/bin/env python3
"""Rehearse byte recovery on a disposable regular host file. No device operations."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from boot_compat import CAPACITY, IMAGE, PAGE, STOCK_SHA, WORK, parse
from stock import matches_descriptor, require, stock_hashes


def verify(path):
    return subprocess.run(["avbtool", "verify_image", "--image", path],
                          capture_output=True, text=True)


def main():
    os.umask(0o077)
    stock = WORK / "images/boot.img"
    require(stock.is_file() and not stock.is_symlink(), "missing stock backup")
    boot = stock_hashes()["boot"]
    require(matches_descriptor(stock, boot), "backup disagrees with stock vbmeta")
    original = stock.read_bytes()
    require(len(original) == CAPACITY and
            hashlib.sha256(original).hexdigest() == STOCK_SHA, "stock backup mismatch")
    require(verify(stock).returncode == 0, "stock verification failed")
    offset, size = struct.unpack_from(">QQ", original, CAPACITY - 64 + 20)
    require(original[offset:offset + 4] == b"AVB0", "missing embedded stock metadata")
    compact = IMAGE.read_bytes()
    parsed = parse(compact)
    require(parsed["footer"] and parsed["avb_input"] < len(compact) == CAPACITY,
            "expected AVB-footered compact image")
    payload_len = parsed["avb_input"]
    with tempfile.TemporaryDirectory(dir=WORK, prefix="restore-test-") as tmp:
        # The only writable target is created here, has a fixed name and receives no user path.
        mock = Path(tmp) / "boot.img"
        with mock.open("xb") as dst, stock.open("rb") as src:
            shutil.copyfileobj(src, dst)
        require(PAGE * 2 < offset < offset + size <= payload_len, "unexpected metadata placement")
        for length, reason in ((PAGE * 2, "does not match digest in descriptor"),
                               (payload_len, "does not look like a vbmeta image")):
            with mock.open("r+b") as dst:
                dst.write(compact[:length])
            # A full compact payload prefix also overwrites the stock metadata the footer points to.
            with mock.open("rb") as before:
                before.seek(offset)
                require((before.read(4) == b"AVB0") == (length < offset), "unexpected vbmeta header")
                before.seek(-64, os.SEEK_END)
                require(before.read() == original[-64:], "expected stock tail in simulation")
            require(not matches_descriptor(mock, boot), "partial overwrite passed stock verification")
            failed = verify(mock)
            require(failed.returncode != 0 and reason in failed.stderr,
                    "unexpected synthetic verification result: " + failed.stderr)
            with stock.open("rb") as src, mock.open("r+b") as target:
                shutil.copyfileobj(src, target)
            require(hashlib.sha256(mock.read_bytes()).hexdigest() == STOCK_SHA and
                    matches_descriptor(mock, boot) and verify(mock).returncode == 0, "simulated recovery failed")
            print("PASS host-only restoration after writing", length, "prefix bytes")
        mock.write_bytes(compact)
        require(hashlib.sha256(mock.read_bytes()).hexdigest() != STOCK_SHA and
                verify(mock).returncode == 0, "full compact AVB footer invalid")
        require(not matches_descriptor(mock, boot), "Linux footer mistaken for stock authorization")
        mock.write_bytes(original)
        require(hashlib.sha256(mock.read_bytes()).hexdigest() == STOCK_SHA and
                matches_descriptor(mock, boot) and verify(mock).returncode == 0, "simulated recovery after full write failed")
        print("PASS host-only restoration after writing full", len(compact), "bytes")
    print("No test of Heimdall, handset storage, startup, recovery access or Knox.")


if __name__ == "__main__":
    main()
