"""Host-only XCover storage tests. The mount test uses an isolated user namespace."""

from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HELPER = Path(__file__).resolve().parents[1] / "halium/storage/xcover-storage.py"
storage = runpy.run_path(str(HELPER))


class Storage(unittest.TestCase):
    def test_only_known_device(self):
        identity = [
            "androidboot.em.model=SM-G715FN androidboot.bootloader=G715FNXXSDFXA1",
            "DEVNAME=sda32\nPARTN=32\nDEVTYPE=partition\nPARTNAME=userdata",
            "109371392", "15544320",
        ]
        storage["check_identity"](*identity)
        for index, value in enumerate(identity):
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                wrong = identity.copy()
                wrong[index] = value.replace("SM-G715FN", "other") if not index else value + "0"
                storage["check_identity"](*wrong)

    def test_unprovisioned_default(self):
        result = subprocess.run([sys.executable, HELPER], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"No action", result.stderr)

    def test_mounts(self):
        subprocess.run(["unshare", "--user", "--map-root-user", "--mount",
                        "--propagation", "private", sys.executable, __file__, "isolated"],
                       check=True)


def isolated():
    # Even if mistakenly invoked outside unshare, operate only in a new temp tree.
    with tempfile.TemporaryDirectory() as base:
        data = Path(base)
        volume = data / "volume"
        volume.mkdir()
        for tree in storage["TREES"]:
            path = data / tree
            path.mkdir(parents=True)
            (path / "original").touch()
        subprocess.run(["mount", "-t", "tmpfs", "tmpfs", volume], check=True)
        try:
            page = volume / "Storage.qml"
            page.write_text('property real userdata: backendInfo.getTotalSpace("/userdata")')
            storage["settings_overlay"](page, volume)
            try:
                unittest.TestCase().assertIn('getTotalSpace("/home")', page.read_text())
            finally:
                subprocess.run(["umount", page], check=True)
            for tree in storage["TREES"]:
                path = volume / tree
                path.mkdir(parents=True)
                (path / "copy").touch()
            (volume / "user-data/phablet").mkdir()
            marker = volume / ".xcover-ready"
            marker.write_text("wrong")
            bind = storage["bind_trees"]
            test = unittest.TestCase()
            with test.assertRaises(RuntimeError):
                bind(volume, data, "ok")
            marker.write_text("ok")
            real_run = subprocess.run

            def fail_second(args, **kwargs):
                if "--bind" in args and args[-1] == data / storage["TREES"][1]:
                    raise subprocess.CalledProcessError(1, args)
                return real_run(args, **kwargs)

            with patch.object(subprocess, "run", fail_second), test.assertRaises(subprocess.CalledProcessError):
                bind(volume, data, "ok")
            for tree in storage["TREES"]:
                test.assertTrue((data / tree / "original").exists())
            bind(volume, data, "ok")
            for tree in storage["TREES"]:
                test.assertTrue((data / tree / "copy").exists())
                test.assertFalse((data / tree / "original").exists())
        finally:
            for tree in storage["TREES"]:
                if (data / tree).stat().st_dev == volume.stat().st_dev:
                    subprocess.run(["umount", data / tree], check=True)
            subprocess.run(["umount", volume], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["isolated"]:
        isolated()
    else:
        unittest.main()
