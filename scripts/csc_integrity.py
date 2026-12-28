"""Read-only CSC diagnosis for the observed Samsung AVB / dm-verity layout.

Use the existing FEC parity as an independent reference for a single damaged
data block. No file is repaired, signed or prepared for deployment.
"""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import shutil
import tempfile

from stock import require

BLOCK = 4096
ROOTS = 2
SYMBOLS = 255 - ROOTS


def first_block_reference(source, fec_offset, fec_size):
    """Recover one known erasure using dm-verity's interleaved RS(255,253).

    With first root zero, each codeword has zero XOR including both parity
    symbols. Block zero uses alternating parity bytes of the first round.
    The reference is diagnostic only and needs full independent AVB validation.
    """
    require(fec_offset > 0 and fec_offset % BLOCK == 0, "invalid FEC offset")
    rounds = (fec_offset // BLOCK + SYMBOLS - 1) // SYMBOLS
    require(fec_size == rounds * BLOCK * ROOTS, "unexpected FEC span")
    source.seek(fec_offset)
    parity = source.read(ROOTS * BLOCK)
    require(len(parity) == ROOTS * BLOCK, "truncated FEC parity")
    reference = int.from_bytes(parity[::2], "little") ^ int.from_bytes(parity[1::2], "little")
    for offset in range(rounds * BLOCK, fec_offset, rounds * BLOCK):
        source.seek(offset)
        data = source.read(BLOCK)
        require(len(data) == BLOCK, "truncated FEC input")
        reference ^= int.from_bytes(data, "little")
    return reference.to_bytes(BLOCK, "little")


@contextmanager
def verification_view(raw, name, fields):
    """Supply an anonymous, sealed comparison image to the host verifiers only."""
    require(name in ("prism", "optics"), "unexpected partition")
    require(fields["FEC num roots"] == str(ROOTS), "unexpected parity geometry")
    offset = int(fields["FEC offset"].split()[0])
    size = int(fields["FEC size"].split()[0])
    tree_end = int(fields["Tree Offset"].split()[0]) + int(fields["Tree Size"].split()[0])
    require(offset == tree_end and offset + size <= raw.stat().st_size, "FEC outside image")
    with raw.open("rb") as source:
        original = source.read(BLOCK)
        require(original[768:779] == b"SignerVer02", "unexpected CSC layout")
        reference = first_block_reference(source, offset, size)
        changes = [i for i, (a, b) in enumerate(zip(original, reference)) if a != b]
        require(changes and changes[-1] < 256, "not confined to the observed prefix")
        print(f"{name}: {len(changes)} bytes differ in offsets {changes[0]}..{changes[-1]}", flush=True)
        fd = os.memfd_create("csc-audit", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        with os.fdopen(fd, "w+b") as view, tempfile.TemporaryDirectory(dir=raw.parent) as tmp:
            view.write(reference)
            source.seek(BLOCK)
            shutil.copyfileobj(source, view, length=1024 * 1024)
            view.flush()
            fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW |
                        fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
            path = Path(tmp) / (name + ".img")
            path.symlink_to(f"/proc/self/fd/{fd}")
            yield path, fd
