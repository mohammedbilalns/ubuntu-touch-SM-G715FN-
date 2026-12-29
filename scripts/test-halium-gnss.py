"""Exercise the actual GPS readiness command with simulated Android properties."""

import os
from pathlib import Path
import shlex
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "halium/overlay/system/etc/systemd/system/xcover-gnss-ready.service"
MOCK = """
getprop() {
    case "$1" in
        sys.boot_completed) echo "$BOOT" ;;
        init.svc.bootanim) echo "$ANIMATION" ;;
        service.bootanim.exit) echo "$EXIT_FLAG" ;;
        *) exit 5 ;;
    esac
}
setprop() {
    test "$*" = "service.bootanim.exit 1" || exit 6
    echo set
    if [ "$ACCEPT" = yes ]; then EXIT_FLAG=1; fi
}
sleep() {
    if [ "$ANIMATION" = delayed ]; then ANIMATION=stopped; fi
}
"""


class GnssReady(unittest.TestCase):
    def simulate(self, boot="1", animation="stopped", flag="", accept="yes"):
        unit = UNIT.read_text().replace("\\\n", " ")
        command = unit.split("ExecStart=:", 1)[1].splitlines()[0]
        shell, args, body = shlex.split(command)
        self.assertEqual((shell, args), ("/bin/sh", "-ec"))
        return subprocess.run([shell, args, MOCK + body], text=True, capture_output=True,
                              timeout=3, env={"PATH": os.defpath, "BOOT": boot,
                                             "ANIMATION": animation, "EXIT_FLAG": flag,
                                             "ACCEPT": accept})

    def test_ready_and_delayed(self):
        for animation in ("stopped", "delayed"):
            result = self.simulate(animation=animation)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "set\n")

    def test_already_ready(self):
        result = self.simulate(flag="1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_not_ready(self):
        for boot, animation in (("", "stopped"), ("0", "stopped"), ("1", "running"), ("1", "")):
            result = self.simulate(boot, animation)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")

    def test_property_write_did_not_stick(self):
        self.assertNotEqual(self.simulate(accept="no").returncode, 0)


if __name__ == "__main__":
    unittest.main()
