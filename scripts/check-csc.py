#!/usr/bin/env python3
"""Verify CSC partition data independently of ZIP/TAR and metadata checks. Host only."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

from stock import WORK, require
from csc_integrity import verification_view

CSC = WORK / "CSC_OJM_G715FNOJMDFXA1_QB76687873_REV00_user_low_ship.tar.md5"
CSC_SHA = "32893c241aa4f6c6f06a55727cc837b04f516c11f9a75b354dd638aeee0838d1"


def verified(command, pass_fds=()):
    result = subprocess.run(command, capture_output=True, text=True, pass_fds=pass_fds)
    print(result.stdout.strip(), flush=True)
    if result.returncode:
        print(result.stderr.strip(), flush=True)
    return result.returncode == 0


def check(tar, directory, name):
    sparse = directory / (name + ".img")
    raw = directory / (name + ".raw")
    with tar.extractfile(name + ".img.lz4") as member, sparse.open("xb") as target:
        subprocess.run(["lz4", "-dq"], input=member.read(), stdout=target, check=True)
    # Keep the original sparse representation for offline vbmeta digest calculation.
    cached = WORK / "images" / sparse.name
    if cached.exists():
        require(cached.is_file() and not cached.is_symlink(), "unexpected CSC cache path")
        with cached.open("rb") as existing, sparse.open("rb") as fresh:
            require(hashlib.file_digest(existing, "sha256").digest() ==
                    hashlib.file_digest(fresh, "sha256").digest(), "cached CSC differs from archive")
    else:
        sparse.replace(cached)
    sparse = cached
    subprocess.run(["simg2img", sparse, raw], check=True)
    info = subprocess.check_output(["avbtool", "info_image", "--image", raw], text=True)
    fields = dict(re.findall(r"^      ([a-zA-Z ]+): +([^\n]+)", info, re.M))
    require(fields["Partition Name"] == name and fields["Hash Algorithm"] == "sha256",
            "unexpected CSC descriptor")
    require(fields["Data Block Size"] == fields["Hash Block Size"] == "4096 bytes",
            "unexpected verity block size")
    length = int(fields["Image Size"].split()[0])
    offset = int(fields["Tree Offset"].split()[0])
    require(length == offset and length % 4096 == 0 and length < raw.stat().st_size,
            "unexpected tree bounds")

    def verify_tree(path, pass_fds=()):
        return verified(["veritysetup", "verify", "--no-superblock", "--format=1",
                         "--hash=sha256", "--data-block-size=4096", "--hash-block-size=4096",
                         f"--data-blocks={length // 4096}", f"--hash-offset={offset}",
                         "--salt=" + fields["Salt"], path, path, fields["Root Digest"]], pass_fds)

    checks = [verified(["avbtool", "verify_image", "--image", path]) for path in (sparse, raw)]
    checks.append(verify_tree(raw))
    print("PASS" if all(checks) else "FAIL", name, "as supplied", flush=True)
    if not all(checks):
        # A passing diagnosis cannot turn a failed original into a passing original.
        with verification_view(raw, name, fields) as (view, fd):
            avb = verified(["avbtool", "verify_image", "--image", view], (fd,))
            verity = verify_tree(view, (fd,))
            print("PASS" if avb and verity else "FAIL", name, "FEC comparison only", flush=True)
            require(avb and verity, "FEC comparison failed verification")
    return all(checks)


def main():
    os.umask(0o077)
    with CSC.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == CSC_SHA, "CSC archive changed")
    with tempfile.TemporaryDirectory(dir=WORK) as temp, tarfile.open(CSC, "r:") as tar:
        results = [check(tar, Path(temp), name) for name in ("prism", "optics")]
    return 0 if all(results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
