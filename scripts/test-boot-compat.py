#!/usr/bin/env python3
"""Regression tests for the local boot comparison. No transport or image writes."""
import struct
import unittest

from boot_compat import IMAGE, PAGE, REFERENCE, WORK, compare, parse


class BootComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = IMAGE.read_bytes()
        cls.candidate = parse(cls.data)
        cls.community = parse(REFERENCE.read_bytes())
        cls.stock = parse((WORK / "images/boot.img").read_bytes())

    def test_header_is_not_a_runtime_map(self):
        for case in (self.stock, self.community, self.candidate):
            self.assertTrue(case["literal_overlap"])
            self.assertFalse(case["literal_base_aligned"])
        self.assertTrue(self.stock["footer"] and self.community["footer"])
        self.assertFalse(self.candidate["footer"])

    def test_invalid_sizes(self):
        with self.assertRaisesRegex(ValueError, "component bounds"):
            parse(self.data[:-PAGE])
        with self.assertRaisesRegex(ValueError, "ARM64 size"):
            parse(self.data[:PAGE + 16] + struct.pack("<Q", 1024) + self.data[PAGE + 24:])

    def test_legacy_identifier_and_padding(self):
        altered = bytearray(self.data)
        for position, reason in ((576, "ID mismatch"), (1660, "header padding"),
                                 (PAGE + 128, "ID mismatch"), (-1, "component padding")):
            with self.subTest(position=position):
                altered[position] ^= 1
                with self.assertRaisesRegex(ValueError, reason):
                    parse(altered)
                altered[position] ^= 1

    def test_footer_bounds(self):
        data = bytearray(REFERENCE.read_bytes())
        for pos, value in ((12, self.community["payload_end"] - 1),
                           (20, len(data)), (28, len(data))):
            with self.subTest(field=pos):
                old = data[-64:].copy()
                struct.pack_into(">Q", data, len(data) - 64 + pos, value)
                with self.assertRaisesRegex(ValueError, "metadata bounds"):
                    parse(data)
                data[-64:] = old

    def test_unknown_trailer(self):
        with self.assertRaisesRegex(ValueError, "unexpected trailer"):
            parse(self.data + b"unrecognized")

    def test_missing_stock_footer(self):
        with self.assertRaisesRegex(ValueError, "stock trailer drift"):
            compare({**self.stock, "avb_input": None}, self.community, self.candidate)

    def test_metadata_outside_legacy_id(self):
        altered = bytearray(self.data)
        for pos in (44, 48, 64, 608):
            with self.subTest(offset=pos), self.assertRaisesRegex(ValueError, "header metadata"):
                altered[pos] = 1
                compare(self.stock, self.community, parse(altered))
            altered[pos] = 0

    def test_changed_requirements(self):
        for field, value in (("addresses", (0, 0, 0, 0)), ("arm64", (0, 0, 0)), ("dtb", b"changed")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "drift"):
                compare(self.stock, self.community, {**self.candidate, field: value})

    def test_unexpected_config(self):
        altered = dict(self.candidate["config"], CONFIG_PANIC_TIMEOUT="1")
        with self.assertRaisesRegex(ValueError, "config delta"):
            compare(self.stock, self.community, {**self.candidate, "config": altered})


if __name__ == "__main__":
    unittest.main()
