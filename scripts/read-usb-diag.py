#!/usr/bin/env python3
"""Read one bounded diagnostic report from an XCover Pro CDC ACM device. Dry-run by default."""
import argparse
import os
from pathlib import Path
import select
import sys
import termios
import time


def send_command(device_path, command, end_marker, timeout=5.0):
    fd = os.open(device_path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        attrs = termios.tcgetattr(fd)
        attrs[0] &= ~(termios.ICRNL | termios.INLCR | termios.IXON | termios.IXOFF)
        attrs[1] &= ~termios.OPOST
        attrs[3] &= ~(termios.ECHO | termios.ICANON | termios.ISIG | termios.IEXTEN)
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        os.write(fd, (command + "\n").encode("ascii"))
        data = b""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and end_marker not in data and len(data) < 65536:
            ready, _, _ = select.select([fd], [], [], 0.25)
            if not ready:
                continue
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            data += chunk
        return data.decode("utf-8", "replace")
    finally:
        os.close(fd)


def query_diag(device_path, timeout=5.0):
    return send_command(device_path, "diag", b"END_DIAG\n", timeout=timeout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="explicit /dev/ttyACM* path (omit for dry run)")
    parser.add_argument("--reboot-download", action="store_true",
                        help="explicitly request warm reboot to Samsung Download Mode (SM-G715FN only)")
    parser.add_argument("--sync-time", action="store_true",
                        help="set the phone's RAM clock to the host's current UTC epoch (SM-G715FN only)")
    parser.add_argument("--ncm-tx-test", action="store_true",
                        help="send 6 UDP broadcast probe packets over ncm0 (SM-G715FN only)")
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()
    if not args.device:
        print("DRY RUN: pass --device /dev/ttyACM0 to send the read-only 'diag' query.")
        return 0
    path = Path(args.device)
    if not path.exists() or path.is_symlink():
        print(f"ERROR: invalid device path: {args.device}", file=sys.stderr)
        return 2
    if args.sync_time:
        epoch = int(time.time())
        reply = send_command(str(path), f"set-time {epoch}", b"\n", timeout=args.timeout)
        print(reply, end="")
        return 0 if "OK time-set" in reply else 1
    if args.ncm_tx_test:
        reply = send_command(str(path), "ncm-tx-test", b"\n", timeout=args.timeout)
        print(reply, end="")
        return 0 if "OK ncm-tx-test" in reply else 1
    if args.reboot_download:
        reply = send_command(str(path), "reboot-download", b"\n", timeout=args.timeout)
        print(reply, end="")
        return 0 if "OK rebooting-to-download" in reply else 1
    report = query_diag(str(path), args.timeout)
    print(report, end="")
    return 0 if "BEGIN_DIAG v1\n" in report and "END_DIAG\n" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
