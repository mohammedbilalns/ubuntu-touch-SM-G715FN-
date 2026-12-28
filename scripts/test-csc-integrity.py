#!/usr/bin/env python3
"""Offline regression checks for the pinned CSC. No phone access."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from csc_integrity import BLOCK, verification_view
from stock import WORK


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.temp.cleanup)
        self.image = Path(self.temp.name) / "optics.raw"
        subprocess.run(["simg2img", WORK / "images/optics.img", self.image], check=True)
        info = subprocess.check_output(["avbtool", "info_image", "--image", self.image], text=True)
        self.fields = dict(re.findall(r"^      ([a-zA-Z ]+): +([^\n]+)", info, re.M))

    def test_sealed_and_ephemeral(self):
        original = self.image.read_bytes()
        with verification_view(self.image, "optics", self.fields) as (path, fd):
            with path.open("rb") as source:
                self.assertEqual(source.read()[256:], original[256:])
            result = subprocess.run(["avbtool", "verify_image", "--image", path],
                                    pass_fds=(fd,), capture_output=True)
            self.assertEqual(result.returncode, 0)
        self.assertFalse(path.is_symlink())
        self.assertEqual(self.image.read_bytes(), original)

    def test_extra_error_rejected(self):
        # A changed byte in another block must still fail the signed tree check.
        with self.image.open("r+b") as data:
            data.seek(BLOCK)
            byte = data.read(1)[0]
            data.seek(BLOCK)
            data.write(bytes([byte ^ 1]))
        with verification_view(self.image, "optics", self.fields) as (path, fd):
            result = subprocess.run(["avbtool", "verify_image", "--image", path],
                                    pass_fds=(fd,), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"does not match descriptor", result.stderr)

    def test_unexpected_geometry(self):
        self.fields["FEC num roots"] = "4"
        with self.assertRaisesRegex(ValueError, "geometry"):
            with verification_view(self.image, "optics", self.fields):
                self.fail("unexpected layout accepted")


if __name__ == "__main__":
    unittest.main()
