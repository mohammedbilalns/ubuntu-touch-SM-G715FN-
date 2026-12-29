"""Exercise NetworkManager config merging without a running daemon or phone."""

import configparser
from itertools import product
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
WIFI = ROOT / "halium/overlay/system/etc/NetworkManager/conf.d/99-xcover-wifi.conf"
SEED = ROOT / "halium/ramdisk-overlay/scripts/xcover-seed-helpers.sh"


class HaliumWifi(unittest.TestCase):
    @unittest.skipUnless(shutil.which("NetworkManager"), "requires NetworkManager --print-config")
    def test_ubuntu_touch_defaults(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            early = base / "early"
            conf = base / "conf.d"
            early.mkdir()
            conf.mkdir()
            main = base / "NetworkManager.conf"
            main.write_text("[main]\nplugins=ifupdown,keyfile\n")
            # Model the runtime snippet before /etc, and the baked SUPER
            # overlay alongside the alphabetically later distro default.
            policy = "*,except:type:wifi,except:type:gsm,except:type:cdma"
            global_policy = early / "10-globally-managed-devices.conf"
            (conf / "default-wifi-powersave-on.conf").write_text(
                "[connection]\nwifi.powersave = 3\n")
            for folder, masked in product((early, conf), (False, True)):
                with self.subTest(folder=folder.name, masked=masked):
                    # The live phone has a zero-length netplan mask in /run.
                    global_policy.write_text(
                        "" if masked else f"[keyfile]\nunmanaged-devices={policy}\n")
                    snippet = folder / WIFI.name
                    shutil.copyfile(WIFI, snippet)
                    merged = subprocess.check_output([
                        "NetworkManager", "--print-config", f"--config={main}",
                        f"--system-config-dir={early}", f"--config-dir={conf}",
                        f"--intern-config={base / 'internal'}",
                    ], text=True)
                    snippet.unlink()
                    config = configparser.ConfigParser(interpolation=None)
                    config.read_string(merged)
                    rules = set(config["keyfile"]["unmanaged-devices"].split(","))
                    existing = set() if masked else set(policy.split(","))
                    aux = config["device-xcover-aux"]
                    self.assertFalse(aux.getboolean("managed"))
                    self.assertEqual(rules, existing | set(aux["match-device"].split(";")))
                    self.assertEqual(set(aux["match-device"].split(";")), {
                        "interface-name:" + n for n in
                        ("wifi-aware0", "wlan1", "p2p-dev-wifi-aware0", "p2p-dev-wlan1")
                    })
                    primary = config["connection-xcover-wlan0"]
                    self.assertEqual(primary["match-device"], "interface-name:wlan0")
                    self.assertEqual(primary["wifi.powersave"], "2")

    def test_startup_hooks(self):
        service = SEED.read_text().split("20-xcover-wifi.conf\" <<'UNIT'\n")[1].split("\nUNIT")[0]
        config = configparser.ConfigParser()
        config.read_string(service)
        hooks = config["Service"]
        self.assertEqual(shlex.split(hooks["ExecStartPre"]), [
            "/usr/bin/install", "-D", "-m", "0644",
            f"/root/{WIFI.name}", f"/run/NetworkManager/conf.d/{WIFI.name}",
        ])
        shell, flag, script = shlex.split(hooks["ExecStartPost"])
        self.assertEqual((shell, flag), ("-/bin/sh", "-c"))
        subprocess.run(["sh", "-n", "-c", script], check=True)
        self.assertIn("[ -S /run/user/32011/bus ]", script)
        self.assertIn("--no-block try-restart lomiri-indicator-network.service", script)


if __name__ == "__main__":
    unittest.main()
