#!/usr/bin/env python3
"""Simulate controls with synthetic identifiers and no USB access."""
import unittest
from dataclasses import replace
from unittest.mock import Mock, call

from mode_gate import BootTrial, Target, android_for_reading, assess, recovery_for_inventory


class ModeTests(unittest.TestCase):
    def test_recovery_inventory_is_separate_from_android(self):
        row = "TEST recovery usb:1-2 product:xcoverproxx model:SM_G715FN device:xcoverpro\n"
        listing = "List of devices attached\n" + row
        self.assertEqual(recovery_for_inventory(listing, "TEST", "1-2"), Target("TEST", "recovery"))
        with self.assertRaises(ValueError):
            android_for_reading(listing)
        for invalid in [listing + row, listing.replace("TEST", "OTHER"),
                        listing.replace("1-2", "1-3"), listing.replace("SM_G715FN", "OTHER"),
                        *(listing.replace("recovery", s) for s in ("device", "unauthorized", "offline", "sideload"))]:
            with self.assertRaises(ValueError):
                recovery_for_inventory(invalid, "TEST", "1-2")

    def test_rejections_and_already_correct(self):
        phone = Target("test", "android", authorized=True)
        cases = [
            ([phone], "", False, "invalid request"),
            ([phone], "linux", False, "no confirmed BOOT transfer"),
            ([Target("test", "download")], "linux", False, "no confirmed BOOT transfer"),
            ([Target("test", "android")], "linux", False, "unauthorized"),
            ([phone], "linux", True, "implicit reboot"),
            ([phone], "other", False, "invalid request"),
            ([phone], "recovery", False, "invalid request"),
            ([phone], "download", True, "implicit reboot"),
            ([], "download", False, "ambiguous target"),
            ([Target("other", "android", True)], "download", False, "ambiguous target"),
            ([phone, phone], "download", False, "ambiguous target"),
            ([Target("test", "android")], "download", False, "unauthorized"),
            ([Target("test", "offline")], "download", False, "unknown mode"),
            ([phone], "uefi", False, "no verified UEFI entry"),
            ([phone], "download", False, "no verified exit path"),
            ([Target("test", "uefi", verified_uefi=True)], "uefi", False, "stay"),
        ]
        for devices, destination, implicit, expected in cases:
            with self.subTest(expected=expected, destination=destination):
                tools = Mock()
                tools.targets.return_value = devices
                result = assess(tools, "test", destination, implicit_reboot=implicit)
                self.assertEqual(result, expected)
                self.assertEqual(tools.mock_calls, [] if implicit or expected == "invalid request"
                                 else [call.targets()])

    def test_single_trial_requires_matching_evidence(self):
        tools = Mock()
        tools.targets.return_value = [Target("test", "android", True)]
        trial = BootTrial("test", True, True, True, True, True)
        self.assertEqual(assess(tools, "test", "download", trial=trial), "request download")
        for key in ("authorized", "backup_verified", "stock_verified", "recovery_available", "compact_verified"):
            incomplete = replace(trial, **{key: False})
            self.assertEqual(assess(tools, "test", "download", trial=incomplete), "no verified exit path")
        tools.targets.return_value = [Target("test", "download")]
        for destination in ("linux", "stock-rollback"):
            for wrong in (trial, replace(trial, serial="other", uploaded=destination),
                          replace(trial, uploaded="linux" if destination == "stock-rollback" else "stock-rollback")):
                self.assertEqual(assess(tools, "test", destination, trial=wrong), "no confirmed BOOT transfer")
        tools.detect_download.assert_not_called()
        for destination in ("linux", "stock-rollback"):
            complete = replace(trial, uploaded=destination)
            tools.detect_download.return_value = True
            self.assertEqual(assess(tools, "test", destination, trial=complete), "planned start")
            tools.detect_download.return_value = False
            self.assertEqual(assess(tools, "test", destination, trial=complete), "detection failed")

    def test_download_probe_is_never_retried(self):
        for outcome, expected in [(True, "stay"), (False, "detection failed"),
                                  (TimeoutError(), "detection timeout"),
                                  (OSError(), "transport error")]:
            with self.subTest(expected=expected):
                tools = Mock()
                tools.targets.return_value = [Target("test", "download")]
                tools.detect_download.side_effect = [outcome]
                self.assertEqual(assess(tools, "test", "download"), expected)
                self.assertEqual(tools.mock_calls, [call.targets(), call.detect_download()])


if __name__ == "__main__":
    unittest.main()
