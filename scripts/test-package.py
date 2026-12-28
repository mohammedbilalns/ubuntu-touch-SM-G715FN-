#!/usr/bin/env python3
"""Exercise standard AVB packaging in a temporary host directory. No USB access."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

from boot_compat import CAPACITY, IMAGE, OUT, PAGE, STOCK_SHA, WORK, parse
from check_compact import unpack
from stock import require


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify(path, public, failure=None):
    result = subprocess.run(["avbtool", "verify_image", "--image", path, "--key", public],
                            capture_output=True, text=True)
    if failure is None:
        require(result.returncode == 0, result.stderr)
    else:
        require(result.returncode != 0 and failure in result.stderr, "unexpected verification result: " + result.stderr)


def check(work):
    original = WORK / "images/boot.img"
    require(digest(original) == STOCK_SHA, "unexpected stock build")
    full = IMAGE.read_bytes()
    before = parse(full)
    require(before["footer"] and before["magic"] and before["avb_input"] == before["payload_end"] + 16,
            "expected AVB-footered compact input with SEANDROIDENFORCE")
    payload = full[:before["avb_input"]]
    limit = int(subprocess.check_output(["avbtool", "add_hash_footer", "--partition_size",
                                         str(CAPACITY), "--calc_max_image_size"]))
    require(len(payload) <= limit, "insufficient AVB space")
    print("PASS payload", len(payload), "maximum", limit, "headroom", limit - len(payload), flush=True)

    # Never import device keys or write a persistent signing key or package.
    key = work / "temporary.pem"
    public = work / "test.pub"
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:4096",
                    "-out", key], check=True, stderr=subprocess.PIPE)
    subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", public], check=True)
    image = work / "boot.img"
    image.write_bytes(payload)
    subprocess.run(["avbtool", "add_hash_footer", "--image", image, "--partition_size", str(CAPACITY),
                    "--partition_name", "boot", "--algorithm", "SHA256_RSA4096",
                    "--hash_algorithm", "sha256", "--key", key], check=True)
    key.unlink()
    verify(image, public)
    data = image.read_bytes()
    after = parse(data)
    require(len(data) == CAPACITY and data.startswith(payload) and after["avb_input"] == len(payload),
            "AVB changed the input or recorded a different payload length")
    info = subprocess.check_output(["avbtool", "info_image", "--image", image], text=True)
    for field, value in (("Algorithm", "SHA256_RSA4096"), ("Partition Name", "boot"),
                         ("Image Size", f"{len(payload)} bytes"), ("Hash Algorithm", "sha256")):
        require(re.search(rf"^ *{field}: +{value}$", info, re.M), f"unexpected {field}")
    require(re.findall(r"^ *Flags: +(\d+)$", info, re.M) == ["0", "0"], "unexpected flags")
    dest = work / "components"
    unpack(image, dest)
    for name, expected in (("kernel", OUT / "obj/arch/arm64/boot/Image"),
                           ("ramdisk", OUT / "compact.cpio.gz"), ("dtb", WORK / "boot/dtb")):
        require(digest(dest / name) == digest(expected), f"{name} did not round-trip")
    print("PASS temporary local signature, partition size, descriptor and all extracted components")
    verify(original, public, "Embedded public key does not match")
    print("PASS stock boot and temporary signing key are distinct")
    with image.open("r+b") as stream:
        stream.seek(PAGE)
        stream.write(bytes([payload[PAGE] ^ 1]))
    verify(image, public, "does not match digest in descriptor")
    print("PASS rejected one changed kernel byte")
    require(IMAGE.read_bytes() == full and digest(original) == STOCK_SHA, "source changed")


if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=WORK, prefix="package-test-") as tmp:
        check(Path(tmp))
    print("Temporary files removed. No Samsung authorization or hardware boot was tested.")
