#!/usr/bin/env python3
"""Use synthetic devices and fake subprocesses only."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import boot_inventory as probe
import check_handset as handset

ROW = "TEST123 device usb:1-1 product:xcoverproxx model:SM_G715FN device:xcoverpro transport_id:1\n"
HEADER = "List of devices attached\n"
BUILD = f"samsung/xcoverproxx/xcoverpro:13/TEST/{probe.BUILD}:user/release-keys"


def response(args, **kwargs):
    if args == ["adb", "devices", "-l"]:
        return subprocess.CompletedProcess(args, 0, (HEADER + ROW).encode())
    if args[:6] != ["adb", "-s", "TEST123", "shell", "-T", "-n"]:
        raise AssertionError("unexpected transport")
    reads = {("getprop", k): v.encode() for k, v in probe.IDENTITY.items()}
    reads.update({("getprop", k): b"" for k in probe.BOOT_PROPERTIES})
    reads["getprop", "ro.build.fingerprint"] = BUILD.encode()
    reads["dumpsys", "battery"] = b"  USB powered: true\n  level: 93\n"
    reads["cat", "/proc/cmdline"] = b"androidboot.serialno=hidden rdinit=/init root=/dev/ram0 skip_initramfs"
    reads["cat", probe.CHOSEN + "linux,initrd-start"] = bytes.fromhex("84000000")
    reads["cat", probe.CHOSEN + "linux,initrd-end"] = bytes.fromhex("841fffff")
    key = tuple(args[6:])
    if key in reads:
        return subprocess.CompletedProcess(args, 0, reads[key])
    if len(key) == 2 and key[0] == "cat" and key[1] in probe.FILES.values():
        return subprocess.CompletedProcess(args, 1, b"", b"cat: file: Permission denied")
    raise AssertionError("unexpected operation")


class Tests(unittest.TestCase):
    def test_default_is_dry_run(self):
        script = Path(__file__).with_name("boot_inventory.py")
        text = subprocess.check_output([sys.executable, script], env={"PATH": ""}, text=True)
        self.assertIn("Dry run", text)

    @patch("boot_inventory.subprocess.run", side_effect=response)
    def test_properties_only(self, run):
        result = probe.inventory(properties_only=True)
        self.assertEqual(result["charge"], 93)
        self.assertNotIn("cmdline", result)
        for request in run.call_args_list:
            self.assertNotIn("cat", request.args[0])

    @patch("boot_inventory.subprocess.run", side_effect=response)
    def test_redacted(self, run):
        result = probe.inventory()
        self.assertEqual(result["initrd_bytes"], 2097151)
        self.assertEqual(result["panic"], "unavailable")
        self.assertTrue(result["cmdline"]["skip_initramfs"])
        self.assertEqual(result["cmdline"]["rdinit"], ["/init"])
        self.assertNotIn("hidden", json.dumps(result))
        self.assertNotIn("TEST123", json.dumps(result))

    @patch("boot_inventory.subprocess.run")
    def test_invalid_listing(self, run):
        for row in ["", ROW * 2, ROW.replace(" device ", " unauthorized "),
                    ROW.replace(" device ", " offline "), ROW.replace("usb:1-1", ""),
                    ROW.replace("SM_G715FN", "other")]:
            with self.subTest(row=row):
                run.reset_mock()
                run.return_value = subprocess.CompletedProcess([], 0, (HEADER + row).encode())
                with self.assertRaises(ValueError):
                    probe.inventory()
                run.assert_called_once_with(["adb", "devices", "-l"], capture_output=True, timeout=10)

    @patch("boot_inventory.subprocess.run")
    def test_usb_failures_stop_with_redacted_reason(self, run):
        for state, reason in [("unauthorized", "unauthorized"), ("offline", "offline"),
                              ("no permissions", "USB permissions"), ("unknown", "unexpected mode")]:
            with self.subTest(state=state):
                run.reset_mock()
                row = ROW.replace(" device ", f" {state} ")
                run.return_value = subprocess.CompletedProcess([], 0, (HEADER + row).encode())
                with self.assertRaisesRegex(ValueError, reason) as failure:
                    probe.inventory()
                self.assertNotIn("TEST123", str(failure.exception))
                run.assert_called_once_with(["adb", "devices", "-l"], capture_output=True, timeout=10)

    @patch("boot_inventory.subprocess.run")
    def test_wrong_build_and_timeout(self, run):
        run.side_effect = [response(["adb", "devices", "-l"]),
                           *(subprocess.CompletedProcess([], 0, v.encode()) for v in probe.IDENTITY.values()),
                           subprocess.CompletedProcess([], 0, b"wrong")]
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            probe.inventory()
        self.assertEqual(run.call_count, len(probe.IDENTITY) + 2)
        run.reset_mock()
        run.side_effect = subprocess.TimeoutExpired("adb", 10)
        with self.assertRaises(subprocess.TimeoutExpired):
            probe.inventory()
        self.assertEqual(run.call_count, 1)

    def test_changed_target(self):
        with self.assertRaises(ValueError):
            probe.android_for_reading(HEADER + ROW, expected="OTHER")


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.image = b"test image"
        self.plain = b"test archive"
        self.archive = gzip.compress(self.plain)
        self.digest = b"1" * 64
        self.listing = (HEADER + ROW).encode()
        self.state = {"build": probe.BUILD, "charge": 80, "ro.hardware": "exynos9611",
                      "ro.boot.boot_devices": "13520000.ufs", "ro.boot.revision": "4",
                      "ro.boot.dtbo_idx": "2"}
        self.commands = ["adb", "-s", "TEST123", "shell", "-T", "-e", "none", "/system/bin/toybox"]

    def check(self):
        with patch.object(handset, "inventory", return_value=self.state), patch("builtins.print"):
            handset.stream_checks(self.image, self.archive, self.digest)

    @patch("check_handset.adb")
    @patch("check_handset.subprocess.run")
    def test_stdin_only(self, run, adb):
        adb.side_effect = [self.listing, self.digest, self.listing, self.listing, self.listing]
        run.side_effect = [
            subprocess.CompletedProcess([], 0, hashlib.sha256(self.image).hexdigest().encode(), b""),
            subprocess.CompletedProcess([], 0, self.plain, b""),
        ]
        self.check()
        self.assertEqual([request.args[0] for request in run.call_args_list],
                         [self.commands + ["sha256sum"], self.commands + ["gunzip", "-c"]])
        self.assertEqual([request.kwargs["input"] for request in run.call_args_list],
                         [self.image, self.archive])

    @patch("check_handset.adb")
    @patch("check_handset.subprocess.run")
    def test_target_change_prevents_stream(self, run, adb):
        adb.side_effect = [self.listing, self.digest, self.listing.replace(b"TEST123", b"OTHER")]
        with self.assertRaises(ValueError):
            self.check()
        run.assert_not_called()

    @patch("check_handset.adb")
    @patch("check_handset.subprocess.run")
    def test_corruption_stops_before_second_stream(self, run, adb):
        adb.side_effect = [self.listing, self.digest, self.listing]
        run.return_value = subprocess.CompletedProcess([], 0, b"wrong", b"")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.check()
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
