#!/usr/bin/env python3
"""Regression tests for the local boot comparison. No transport or image writes."""
import struct
import unittest

from boot_compat import IMAGE, PAGE, REFERENCE, WORK, audit_stock_boot, compare, parse
from stock import stock_hashes


class BootComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = IMAGE.read_bytes()
        cls.candidate = parse(cls.data)
        cls.community = parse(REFERENCE.read_bytes())
        cls.stock = parse((WORK / "images/boot.img").read_bytes())

    def test_stock_coverage(self):
        path = WORK / "images/boot.img"
        desc = stock_hashes()["boot"]
        audit_stock_boot(path, self.stock, desc)
        self.assertEqual(set(self.stock["spans"]), {"header", "kernel", "ramdisk", "dtb"})
        with self.assertRaisesRegex(ValueError, "coverage drift"):
            audit_stock_boot(path, self.stock, {**desc, "Image Size": "1660 bytes"})
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            audit_stock_boot(IMAGE, self.stock, desc)
        with self.assertRaisesRegex(ValueError, "outside stock BOOT"):
            audit_stock_boot(path, {**self.stock, "spans": {"dtb": (1, 31648289)}}, desc)

    def test_header_is_not_a_runtime_map(self):
        for case in (self.stock, self.community, self.candidate):
            self.assertTrue(case["literal_overlap"])
            self.assertFalse(case["literal_base_aligned"])
            self.assertTrue(case["footer"])
        self.assertTrue(self.stock["magic"] and self.candidate["magic"])
        self.assertFalse(self.community["magic"])

    def test_local_footer_does_not_establish_stock_trust(self):
        from stock import stock_hashes, matches_descriptor
        from check_compact import verify_avb
        verify_avb(IMAGE)
        fields = stock_hashes()["boot"]
        self.assertTrue(matches_descriptor(WORK / "images/boot.img", fields))
        self.assertFalse(matches_descriptor(IMAGE, fields))

    def test_invalid_sizes(self):
        with self.assertRaisesRegex(ValueError, "component bounds"):
            parse(self.data[:PAGE * 2])
        with self.assertRaisesRegex(ValueError, "ARM64 size"):
            parse(self.data[:PAGE + 16] + struct.pack("<Q", 1024) + self.data[PAGE + 24:])

    def test_legacy_identifier_and_padding(self):
        altered = bytearray(self.data)
        pad_pos = self.candidate["payload_end"] - 1
        for position, reason in ((576, "ID mismatch"), (1660, "header padding"),
                                 (PAGE + 128, "ID mismatch"), (pad_pos, "component padding")):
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
            parse(self.data[:self.candidate["avb_input"]] + b"unrecognized")

    def test_missing_stock_footer(self):
        with self.assertRaisesRegex(ValueError, "stock trailer drift"):
            compare({**self.stock, "avb_input": None}, self.community, self.candidate)

    def test_metadata_outside_legacy_id(self):
        altered = bytearray(self.data)
        for pos in (44, 48, 64, 608):
            with self.subTest(offset=pos), self.assertRaisesRegex(ValueError, "header metadata"):
                orig = altered[pos]
                altered[pos] = orig ^ 1
                compare(self.stock, self.community, parse(altered))
            altered[pos] = orig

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
