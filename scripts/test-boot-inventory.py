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
        summary = subprocess.check_output([sys.executable, script, "--recovery-evidence"],
                                          env={"PATH": ""}, text=True)
        self.assertIn("Dry run", summary)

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

    def test_boot_timer_keeps_only_named_numeric_milestones(self):
        data = (b"start kernel timer        15830 0 15830\n"
                b"early     15835 5 5 0 0 L0000 B0000\n"
                b"!@Boot: start init process       18491 2661 31 extra\n"
                b"!@Boot: bootcomplete             156012 140182 1003 extra\n"
                b"SystemServer services that took long time\nprivate text 90 80 70\n")
        self.assertEqual(probe.inspect_boot_stat(data),
                         {"timer_start": 15830, "init": 18491, "boot_complete": 156012})
        for invalid in (None, b"", data + data, data.replace(b"18491", b"18490"),
                        data.replace(b"15830 0", b"15830 1"), b"random 1 2 3"):
            self.assertEqual(probe.inspect_boot_stat(invalid), "unavailable")

    def test_recovery_markers_are_not_raw_log_lines(self):
        data = (b"Command: --prompt_and_wipe_data --reason=set_policy_failed:/data/private-123\n"
                b"--reason=fs_mgr_mount_all:/secret --reason=init_user0_failed\n"
                b"--reason=enablefilecrypto_failed --reason=fs_mgr_mount_all_unrelated")
        self.assertEqual(probe.recovery_markers(data), [
            "prompt_and_wipe_data", "fs_mgr_mount_all", "set_policy_failed",
            "enablefilecrypto_failed", "init_user0_failed"])
        self.assertEqual(probe.recovery_markers(b"--reason=fs_mgr_mount_all_extra"), [])
        self.assertEqual(probe.recovery_markers(b"watchdog is still alive"), [])

    def test_only_requested_recovery_records_and_serial(self):
        records = []
        def with_logs(args, **kwargs):
            if args[6:9] == ["dumpsys", "dropbox", "--print"]:
                self.assertEqual(args[:6], ["adb", "-s", "TEST123", "shell", "-T", "-n"])
                records.append(args[-1])
                body = (b"2026-12-28 00:00:00 SYSTEM_RECOVERY_LOG (text, 80 bytes)\n"
                        b"hidden [TRUNCATED] metadata format success\nI:## clear BCB message\n"
                        if len(records) == 1 else b"No entries found.")
                return subprocess.CompletedProcess(args, 0, body)
            return response(args, **kwargs)
        with patch("boot_inventory.subprocess.run", side_effect=with_logs):
            result = probe.inventory(recovery_evidence=True)
        self.assertEqual(records, ["SYSTEM_RECOVERY_LOG", "SYSTEM_RECOVERY_KMSG"])
        summary = result["recovery_evidence"]
        self.assertEqual(summary["SYSTEM_RECOVERY_LOG"],
                         {"entries": 1, "markers": ["metadata_formatted", "clear_bcb_requested", "truncated"]})
        self.assertEqual(summary["SYSTEM_RECOVERY_KMSG"], "unavailable")
        self.assertNotIn("hidden", json.dumps(result))

    def test_recovery_evidence_stops_on_usb_change(self):
        count = 0
        def moved(args, **kwargs):
            nonlocal count
            if args == ["adb", "devices", "-l"]:
                count += 1
                if count == 2:
                    return subprocess.CompletedProcess(args, 0, (HEADER + ROW.replace("1-1", "1-3")).encode())
            return response(args, **kwargs)
        with patch("boot_inventory.subprocess.run", side_effect=moved):
            with self.assertRaisesRegex(ValueError, "USB"):
                probe.inventory(recovery_evidence=True)

    def test_recovery_timeout_never_reads_a_second_tag(self):
        tags = []
        def timed_out(args, **kwargs):
            if args[6:9] == ["dumpsys", "dropbox", "--print"]:
                tags.append(args[-1])
                raise subprocess.TimeoutExpired("adb", 10)
            return response(args, **kwargs)
        with patch("boot_inventory.subprocess.run", side_effect=timed_out):
            with self.assertRaises(subprocess.TimeoutExpired):
                probe.inventory(recovery_evidence=True)
        self.assertEqual(tags, ["SYSTEM_RECOVERY_LOG"])

    def test_current_boot_evidence(self):
        def boot_response(args, **kwargs):
            if args[-1] == "ro.boot.bootreason":
                return subprocess.CompletedProcess(args, 0, b"watchdog")
            if args[-1] == "sys.boot.reason":
                return subprocess.CompletedProcess(args, 0, b"private-boot-detail")
            return response(args, **kwargs)
        with patch("boot_inventory.subprocess.run", side_effect=boot_response):
            result = probe.inventory(properties_only=True)
        self.assertEqual(result["ro.boot.bootreason"], "watchdog")
        self.assertEqual(result["sys.boot.reason"], "other")
        self.assertNotIn("private-boot-detail", json.dumps(result))

    def test_restored_boot_reasons_are_exact_and_redacted(self):
        def restored(args, **kwargs):
            observed = {"ro.boot.bootreason": b"reboot,factory_reset",
                        "sys.boot.reason": b"reboot,factory_reset,hidden",
                        "sys.boot.reason.last": b"reboot,userrequested,recovery",
                        "ro.boot.flash.locked": b"0",
                        "ro.boot.warranty_bit": b"1"}
            if args[-1] in observed:
                return subprocess.CompletedProcess(args, 0, observed[args[-1]])
            return response(args, **kwargs)
        with patch("boot_inventory.subprocess.run", side_effect=restored):
            result = probe.inventory(properties_only=True)
        self.assertEqual(result["ro.boot.bootreason"], "reboot,factory_reset")
        self.assertEqual(result["sys.boot.reason.last"], "reboot,userrequested,recovery")
        self.assertEqual(result["ro.boot.flash.locked"], "0")
        self.assertEqual(result["ro.boot.warranty_bit"], "1")
        self.assertEqual(result["sys.boot.reason"], "other")
        self.assertNotIn("hidden", json.dumps(result))

    def test_recovery_or_incomplete_android_is_not_a_rollback_success(self):
        with patch("boot_inventory.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                [], 0, (HEADER + ROW.replace(" device ", " recovery ")).encode())
            with self.assertRaisesRegex(ValueError, "unexpected mode"):
                probe.inventory()
            self.assertEqual(run.call_count, 1)
        def unfinished(args, **kwargs):
            if args[-1] == "sys.boot_completed":
                return subprocess.CompletedProcess(args, 0, b"0")
            return response(args, **kwargs)
        with patch("boot_inventory.subprocess.run", side_effect=unfinished):
            with self.assertRaisesRegex(ValueError, "sys.boot_completed"):
                probe.inventory()

    def test_same_serial_switching_ports_is_rejected(self):
        with patch("boot_inventory.subprocess.run", side_effect=response):
            with self.assertRaisesRegex(ValueError, "USB"):
                probe.inventory(expected_serial="TEST123", expected_port="1-2")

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
