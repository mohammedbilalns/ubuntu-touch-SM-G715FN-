#!/usr/bin/env python3
"""Verify the previous SM-G715FN restore inputs on disk. No extraction or USB access."""
import hashlib
import shutil
import subprocess
import tarfile

from stock import BUILDS, WORK, require

# Only files used in the completed restore. Never take paths from the staging manifest.
SOURCES = {
    "AP": ("03ca31c3281c6a1926fb0557c2d685cbe4ccd30e9d1ded2fe536089745724042",
           ("boot.img", "recovery.img", "dtbo.img", "vbmeta.img", "vbmeta_samsung.img",
            "metadata.img", "super.img", "userdata.img")),
    "BL": ("a01d587014d2440724b7d16b59e095c58fab3b1ca5f70ce2d057aa3a72f3e30d",
           ("sboot.bin", "up_param.bin", "keystorage.bin", "uh.bin", "cm.bin")),
    "CP": ("424eae308a671bc76999b7a0f5352f5eaaf75138bb806cd3f9ff13d5f6706c47",
           ("modem.bin", "modem_debug.bin")),
    "CSC": ("32893c241aa4f6c6f06a55727cc837b04f516c11f9a75b354dd638aeee0838d1",
            ("cache.img", "omr.img")),
}
SPARSE = {"super.img", "userdata.img", "cache.img", "omr.img", "metadata.img"}


def digest(path):
    require(path.is_file() and not path.is_symlink(), "missing or unsafe " + path.name)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def compare_member(archive, name, staging):
    # Pass the bounded TAR member through two pipes. No multi-GiB temporary file.
    entry = archive.getmember(name + ".lz4")
    require(entry.isfile(), "unexpected archive entry")
    staged = staging / (name.replace(".img", ".sparse.img") if name in SPARSE else name)
    with archive.extractfile(entry) as source, subprocess.Popen(
        ["lz4", "-dq"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as decoder, subprocess.Popen(
        ["sha256sum"], stdin=decoder.stdout, stdout=subprocess.PIPE
    ) as checksum:
        decoder.stdout.close()
        with decoder.stdin:
            shutil.copyfileobj(source, decoder.stdin, length=1 << 20)
        output, _ = checksum.communicate()
        require(decoder.wait() == 0 and checksum.returncode == 0, "archive decode failed")
    require(output.split()[0].decode() == digest(staged), "staging mismatch for " + name)


def main():
    staging = WORK / "flash-staging"
    require(staging.is_dir() and not staging.is_symlink(), "missing original staging directory")
    for kind, (expected, names) in SOURCES.items():
        suffix = "CP25862050_" if kind == "CP" else ""
        matches = list(WORK.glob(f"{kind}_{BUILDS[kind]}_{suffix}QB76687873_*.tar.md5"))
        require(len(matches) == 1 and digest(matches[0]) == expected, kind + " firmware mismatch")
        with tarfile.open(matches[0], "r:") as archive:
            for name in names:
                compare_member(archive, name, staging)
        print("PASS", kind, "archive and", len(names), "staged files", flush=True)
    require(digest(staging / "boot.img") == digest(WORK / "images/boot.img"),
            "previous BOOT-only backup differs from full restore")
    print("PASS identical stock BOOT in both backup sets")
    print("Host files only. The full set includes USERDATA and METADATA. No safe rollback established.")


if __name__ == "__main__":
    main()
