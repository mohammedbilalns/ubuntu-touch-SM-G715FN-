#!/usr/bin/env python3
"""Pure-RAM Unix socket daemon for button-free SM-G715FN Download Mode entry.

Listens on /run/xcover-dl.sock (tmpfs, never persisted across reboots, so a
reboot loop from a stale disk trigger file is impossible). Triggers warm
sec_reboot("download") via /usr/sbin/usb-diag only after verifying the device
model in /proc/cmdline and receiving the exact confirmation token.
"""

import os
import socket
import subprocess
import sys

SOCK_PATH = "/run/xcover-dl.sock"
FIFO_PATH = "/run/xcover-r"
EXPECTED_CMD = b"XCOVER_REBOOT_DOWNLOAD_CONFIRMED\n"
PHABLET_UID = 32011
PHABLET_GID = 32011


def is_sm_g715fn() -> bool:
    try:
        with open("/proc/cmdline", "r", encoding="utf-8") as f:
            return "androidboot.em.model=SM-G715FN" in f.read()
    except OSError:
        return False


def trigger_download_mode() -> None:
    subprocess.run(["sync"], check=False)
    try:
        os.unlink(FIFO_PATH)
    except FileNotFoundError:
        pass
    os.mkfifo(FIFO_PATH, 0o600)
    # Open FIFO in a child writer before exec'ing usb-diag on it.
    pid = os.fork()
    if pid == 0:
        with open(FIFO_PATH, "wb") as fifo:
            fifo.write(b"reboot-download\n")
            fifo.flush()
        os._exit(0)
    os.execv("/usr/sbin/usb-diag", ["/usr/sbin/usb-diag", FIFO_PATH])


def main() -> int:
    try:
        os.unlink(SOCK_PATH)
    except FileNotFoundError:
        pass

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.bind(SOCK_PATH)
        os.chown(SOCK_PATH, PHABLET_UID, PHABLET_GID)
        os.chmod(SOCK_PATH, 0o600)
        sock.listen(4)
        print(f"xcover-dl-daemon: listening on {SOCK_PATH}", flush=True)

        while True:
            conn, _ = sock.accept()
            with conn:
                conn.settimeout(2.0)
                try:
                    data = conn.recv(128)
                except OSError:
                    continue
                if data != EXPECTED_CMD:
                    conn.sendall(b"ERR bad-token\n")
                    continue
                if not is_sm_g715fn():
                    conn.sendall(b"ERR wrong-model\n")
                    continue
                conn.sendall(b"OK reboot-download\n")
            trigger_download_mode()
    finally:
        sock.close()
        try:
            os.unlink(SOCK_PATH)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
