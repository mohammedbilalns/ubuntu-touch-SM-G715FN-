#!/usr/bin/env python3
"""Exercise offline archive checks with tiny synthetic files only."""
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from check_restore_inputs import compare_member, SOURCES


class RestoreInputs(unittest.TestCase):
    def test_historical_scope(self):
        names = [name for _, files in SOURCES.values() for name in files]
        self.assertEqual(len(set(names)), 17)
        self.assertEqual(len(names), 17)
        self.assertTrue({"boot.img", "metadata.img", "userdata.img"} <= set(names))
        self.assertFalse({"prism.img", "optics.img"} & set(names))
        self.assertFalse(any(name.endswith(".pit") for name in names))

    def test_stream_and_reject_changed_or_unsafe_staging(self):
        payload = b"test data" * 4096
        compressed = subprocess.check_output(["lz4", "-q", "-c"], input=payload)
        archive = BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tar:
            for name in ("boot.img", "super.img"):
                item = tarfile.TarInfo(name + ".lz4")
                item.size = len(compressed)
                tar.addfile(item, BytesIO(compressed))
        archive.seek(0)
        with tempfile.TemporaryDirectory() as tmp, tarfile.open(fileobj=archive) as tar:
            path = Path(tmp)
            raw = path / "boot.img"
            raw.write_bytes(payload)
            compare_member(tar, "boot.img", path)
            (path / "super.img").write_bytes(payload)
            sparse = path / "super.sparse.img"
            sparse.write_bytes(payload[:-1])
            with self.assertRaisesRegex(ValueError, "staging mismatch"):
                compare_member(tar, "super.img", path)
            sparse.write_bytes(payload)
            compare_member(tar, "super.img", path)
            raw.unlink()
            raw.symlink_to(sparse)
            with self.assertRaisesRegex(ValueError, "unsafe"):
                compare_member(tar, "boot.img", path)


if __name__ == "__main__":
    unittest.main()
