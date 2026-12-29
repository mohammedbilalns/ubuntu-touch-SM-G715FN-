#!/usr/bin/env python3
"""Map SM-G715FN gpio_keys XCover button(s) to virtual KEY_POWER via uinput.

Both KEY_HOT (252, side XCover button) and KEY_EMERGENCY (672, top button) are
marked gpio-key,wakeup=<1> in exynos9611-xcoverpro_eur_open_05.dts. Since the
physical power button is broken, forwarding KEY_HOT (and optionally 672) to a
virtual KEY_POWER (116) device lets repowerd/Lomiri wake, sleep, and open the
power menu normally without grabbing gpio_keys (volume keys stay untouched).
"""

import argparse
import fcntl
import glob
import os
import struct
import sys
import time

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

EV_SYN = 0
EV_KEY = 1
SYN_REPORT = 0
KEY_POWER = 116
BUS_VIRTUAL = 0x06

EVENT_FMT = "<QQHHi"
EVENT_SIZE = struct.calcsize(EVENT_FMT)


def find_gpio_keys_event(target_name: str = "gpio_keys") -> str:
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                name = f.read().strip()
        except OSError:
            continue
        if name == target_name:
            event_name = path.split("/")[4]
            return f"/dev/input/{event_name}"
    raise FileNotFoundError(f"Input device {target_name!r} not found")


def create_uinput_power() -> int:
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_SYN)
        fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_POWER)
        dev = struct.pack(
            "<80sHHHHI" + "i" * 256,
            b"xcover-power-key",
            BUS_VIRTUAL,
            0x04E8,
            0x715F,
            1,
            0,
            *([0] * 256),
        )
        os.write(fd, dev)
        fcntl.ioctl(fd, UI_DEV_CREATE)
        time.sleep(0.2)
        return fd
    except Exception:
        os.close(fd)
        raise


def emit_key(uinput_fd: int, code: int, value: int) -> None:
    now = time.time()
    sec = int(now)
    usec = int((now - sec) * 1_000_000)
    os.write(uinput_fd, struct.pack(EVENT_FMT, sec, usec, EV_KEY, code, value))
    os.write(uinput_fd, struct.pack(EVENT_FMT, sec, usec, EV_SYN, SYN_REPORT, 0))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--codes",
        default="252",
        help="Comma-separated EV_KEY codes to forward as KEY_POWER (default: 252)",
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help="Print gpio_keys EV_KEY events instead of forwarding to uinput",
    )
    parser.add_argument(
        "--device",
        default="",
        help="Explicit /dev/input/eventN path (default: auto-detect gpio_keys)",
    )
    args = parser.parse_args()

    codes = {int(x.strip()) for x in args.codes.split(",") if x.strip()}
    dev_path = args.device or find_gpio_keys_event()
    print(f"xcover-power-key: reading {dev_path}, codes={sorted(codes)}", flush=True)

    uinput_fd = -1
    if not args.probe:
        uinput_fd = create_uinput_power()

    try:
        with open(dev_path, "rb", buffering=0) as f:
            while True:
                data = f.read(EVENT_SIZE)
                if len(data) < EVENT_SIZE:
                    time.sleep(0.05)
                    continue
                _, _, ev_type, code, value = struct.unpack(EVENT_FMT, data)
                if ev_type != EV_KEY:
                    continue
                if args.probe:
                    print(f"EV_KEY code={code} value={value}", flush=True)
                elif code in codes and value in (0, 1, 2):
                    emit_key(uinput_fd, KEY_POWER, value)
    finally:
        if uinput_fd >= 0:
            try:
                fcntl.ioctl(uinput_fd, UI_DEV_DESTROY)
            except OSError:
                pass
            os.close(uinput_fd)


if __name__ == "__main__":
    sys.exit(main())
