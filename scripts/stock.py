#!/usr/bin/env python3
"""Check SM-G715FN SamFW component ZIPs locally. No USB access or flashing."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "stock fm"
WORK = ROOT / "private/stock"
# Only these boot-related payloads are decompressed. Never unpack the entire tar.
WANTED = {
    "AP": ("boot.img", "recovery.img", "dtbo.img", "vbmeta.img", "vbmeta_samsung.img"),
    "BL": ("vbmeta.img", "sboot.bin", "cm.bin"),
}
BUILDS = {
    "AP": "G715FNXXSDFXA1", "BL": "G715FNXXSDFXA1", "CP": "G715FNXXSDFXA1",
    "CSC": "OJM_G715FNOJMDFXA1", "HOME_CSC": "OJM_G715FNOJMDFXA1",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


# G715FNXXSDFXA1. Pin top-level metadata independently of either boot image.
VBMETA_SHA = "593a8798fe214e0b598c6777fa1188d711847a6a5deccea5918f1bd0b1a966f8"


def stock_hashes():
    image = WORK / "images/vbmeta.img"
    require(image.is_file() and not image.is_symlink() and
            hashlib.sha256(image.read_bytes()).hexdigest() == VBMETA_SHA, "stock vbmeta mismatch")
    info = subprocess.check_output(["avbtool", "info_image", "--image", image], text=True)
    hashes = {}
    for block in re.findall(r"^    Hash descriptor:\n((?:      [^\n]+\n)+)", info, re.M):
        fields = dict(re.findall(r"^      ([A-Za-z ]+): +([^\n]+)", block, re.M))
        part = fields["Partition Name"]
        require(part not in hashes and fields["Flags"] == "0", "unexpected stock descriptor")
        hashes[part] = fields
    require(set(hashes) == {"boot", "bootloader", "cm"}, "incomplete descriptors")
    return hashes


def matches_descriptor(image, fields):
    length = int(fields["Image Size"].removesuffix(" bytes"))
    require(length > 0 and fields["Hash Algorithm"] == "sha256", "hash layout")
    if image.stat().st_size < length:
        return False
    digest = hashlib.sha256(bytes.fromhex(fields["Salt"]))
    with image.open("rb") as stream:
        while length:
            chunk = stream.read(min(length, 1 << 20))
            require(chunk, "truncated image")
            digest.update(chunk)
            length -= len(chunk)
    return digest.hexdigest() == fields["Digest"]


def verify_tar(path, member):
    """Samsung hashes the TAR and the build lines preceding the final MD5 line."""
    require(path.is_file() and not path.is_symlink(), "expected a regular archive")
    length = path.stat().st_size
    require(length == member.file_size and length > 512, "incomplete download or cached tar")
    with path.open("rb") as src:
        src.seek(-512, 2)
        tail = src.read()
        match = re.search(rb'Show the build information\nRBS BUILD_ID:76687873\n'
                          rb'original_tar_file_size:(\d+)\n([a-f0-9]{32})  ([^/\n]+)\n\Z', tail)
        require(match and match[3].decode() == member.filename[:-4], "unexpected Samsung trailer")
        require(int(match[1]) == length - 512 + match.start() and int(match[1]) % 512 == 0,
                "TAR size mismatch")
        remaining = length - 512 + match.start(2)
        src.seek(0)
        md5 = hashlib.md5(usedforsecurity=False)
        sha = hashlib.sha256()
        crc = 0
        while chunk := src.read(4 << 20):
            sha.update(chunk)
            crc = zlib.crc32(chunk, crc)
            md5.update(chunk[:remaining])
            remaining = max(0, remaining - len(chunk))
        require(crc == member.CRC, "ZIP CRC failed")
        require(md5.hexdigest() == match[2].decode(), "Samsung MD5 failed")
        return sha.hexdigest()


def inventory(kind, filename):
    require(filename.is_file() and not filename.is_symlink(), "expected a regular ZIP")
    with zipfile.ZipFile(filename) as archive:
        members = [m for m in archive.infolist() if m.filename.endswith(".tar.md5")]
        require(len(members) == 1, "expected a single firmware TAR")
        member = members[0]
        require(member.filename + ".zip" == filename.name and "_QB76687873_" in member.filename,
                "unexpected archive name or build")
        require(member.file_size < 7 * 1024**3, "unexpected archive size")
        path = WORK / member.filename
        if not path.exists():
            with tempfile.TemporaryDirectory(dir=WORK) as staging:
                temp = Path(staging) / "package"
                with archive.open(member) as source, temp.open("xb") as target:
                    shutil.copyfileobj(source, target, 1 << 20)
                checksum = verify_tar(temp, member)
                temp.rename(path)
        else:
            checksum = verify_tar(path, member)
            # Reading only the ZIP directory cannot catch damaged compressed data.
            with archive.open(member) as source:
                require(hashlib.file_digest(source, "sha256").hexdigest() == checksum,
                        f"{kind} archive and cached TAR disagree")
    print(kind, "ZIP member CRC and TAR MD5 passed", flush=True)
    files = {}
    with tarfile.open(path, "r:") as tar:
        for item in tar:
            require(item.name not in files, "duplicate TAR entry")
            files[item.name] = item.size
        for name in WANTED.get(kind, ()):
            entry = tar.getmember(name + ".lz4")
            require(entry.isfile() and entry.size < 80 << 20, "unexpected boot component")
            with tar.extractfile(entry) as compressed:
                data = subprocess.check_output(["lz4", "-dq"], input=compressed.read())
            output = {"sboot.bin": "bootloader.img", "cm.bin": "cm.img"}.get(name, name)
            target = WORK / "images" / output
            if kind == "BL" and name == "vbmeta.img":
                require(data == target.read_bytes(), "AP and BL vbmeta disagree")
            else:
                target.write_bytes(data)
        if kind == "CSC":
            pit = tar.extractfile("XCOVERPRO_EUR_OPEN.pit").read(8192)
            require(struct.unpack_from("<2I", pit) == (0x12349876, 40), "unexpected PIT format")
            capacities = {}
            for row in struct.iter_unpack("<9I32s32s32s", pit[28:28+132*40]):
                capacities[row[9].rstrip(b"\0").decode()] = row[6] * 4096
            for part, size in {"BOOT": 61865984, "RECOVERY": 71106560, "DTBO": 8388608,
                               "VBMETA": 65536, "VBMETA_SAMSUNG": 65536, "SUPER": 6644826112}.items():
                require(capacities.get(part) == size, f"unexpected {part} capacity")
            print("CSC PIT matches six observed partition sizes")
    return {"file": path.name, "sha256": checksum, "members": files}


def main():
    os.umask(0o077)
    (WORK / "images").mkdir(parents=True, exist_ok=True)
    manifest = {}
    for kind, build in BUILDS.items():
        matches = list(SOURCE.glob(f"{kind}_*.tar.md5.zip"))
        if not matches and kind not in WANTED:
            print(kind, "absent")
            continue
        require(len(matches) == 1 and matches[0].name.startswith(f"{kind}_{build}_"),
                f"expected one matching {kind} for {build}")
        manifest[kind] = inventory(kind, matches[0])
    (WORK / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("Package checks establish file consistency only. No device operations.")


if __name__ == "__main__":
    main()
