#!/usr/bin/env python3
"""Simulate controls with synthetic identifiers and no USB access."""
import unittest
from unittest.mock import Mock, call

from mode_gate import Target, assess


class ModeTests(unittest.TestCase):
    def test_rejections_and_already_correct(self):
        phone = Target("test", "android", authorized=True)
        cases = [
            ([phone], "", False, "invalid request"),
            ([phone], "linux", False, "invalid request"),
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
