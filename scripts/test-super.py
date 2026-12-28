#!/usr/bin/env python3
"""Use tiny synthetic inputs for the host-only logical image reader."""
import io
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
from unittest.mock import patch

reader = runpy.run_path(str(Path(__file__).with_name("check-super.py")))
chunks = reader["chunks"]
extents = reader["extents"]
BLOCK = reader["BLOCK"]


def sparse(total, parts):
    header = struct.pack("<I4H4I", 0xed26ff3a, 1, 0, 28, 12, BLOCK, total, len(parts), 0)
    return header + b"".join(struct.pack("<2H2I", kind, 0, size, len(data) + 12) + data
                             for kind, size, data in parts)


class Tests(unittest.TestCase):
    def read(self, data, blocks):
        with patch.dict(chunks.__globals__, {"SIZE": blocks * BLOCK}):
            return list(chunks(io.BytesIO(data)))

    def test_raw_fill_and_hole(self):
        data = sparse(4, [(0xcac1, 1, b"A" * BLOCK), (0xcac2, 1, b"ABCD"), (0xcac3, 2, b"")])
        self.assertEqual(self.read(data, 4), [(0, b"A" * BLOCK), (BLOCK, b"ABCD" * 1024),
                                              (2 * BLOCK, bytes(2 * BLOCK))])

    def test_bad_streams(self):
        valid = sparse(1, [(0xcac1, 1, b"x" * BLOCK)])
        for data in (valid[:-1], valid + b"x", sparse(1, [(0xcac3, 2, b"")]),
                     sparse(1, [(0xcac1, 1, b"x")]), sparse(1, [(0xffff, 1, b"")])):
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                self.read(data, 1)

    def test_extents(self):
        output = f"Size: {reader['SIZE']} bytes\n" + "".join(
            f"super: {i * 8} .. {i * 8 + 8}: {name} (8 sectors)\n"
            for i, name in enumerate(["system", "vendor", "product", "odm"], 1))
        for text in (output, output.replace("16 .. 24", "8 .. 16"), output.replace("odm", "userdata")):
            with tempfile.TemporaryDirectory() as tmp, patch("subprocess.check_output", return_value=text):
                if text == output:
                    self.assertEqual(len(extents(Path(tmp), bytes(BLOCK))), 4)
                else:
                    with self.assertRaises(ValueError):
                        extents(Path(tmp), bytes(BLOCK))


if __name__ == "__main__":
    unittest.main()
