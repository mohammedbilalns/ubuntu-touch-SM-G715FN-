"""Read-only Ubuntu Touch checks. Exit nonzero for Wi-Fi issues or repeated SSIDs.

ssh root@10.15.19.82 python3 - < scripts/check-halium-network.py
"""

import json
import os
from pathlib import Path
import re
import subprocess

import dbus

PRIMARY = "wlan0"
AUXILIARY = {"wlan1", "wifi-aware0", "p2p-dev-wlan1", "p2p-dev-wifi-aware0"}


def run(*args):
    """Never echo raw command output or error messages from the phone."""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, errors="replace",
                              timeout=8, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def wifi_profiles(bus):
    # GetSettings excludes secrets. Group by actual SSID bytes, never by a
    # trailing number in a display name (two distinct APs can be named that).
    nm = "org.freedesktop.NetworkManager"
    root = "/org/freedesktop/NetworkManager"
    settings = dbus.Interface(bus.get_object(nm, root + "/Settings"), nm + ".Settings")
    active = run("nmcli", "-g", "GENERAL.CON-UUID", "device", "show", "wlan0")
    groups = {}
    for path in settings.ListConnections():
        obj = bus.get_object(nm, path)
        data = dbus.Interface(obj, nm + ".Settings.Connection").GetSettings()
        wifi = data.get("802-11-wireless", {})
        if wifi.get("ssid"):
            groups.setdefault(bytes(wifi["ssid"]), []).append(data)

    duplicates = 0
    for index, profiles in enumerate(groups.values(), 1):
        duplicates += len(profiles) > 1
        for data in profiles:
            con = data["connection"]
            wifi = data["802-11-wireless"]
            security = data.get("802-11-wireless-security", {})
            interface = con.get("interface-name", "auto")
            if interface not in AUXILIARY | {PRIMARY, "auto"}:
                interface = "other"
            print(f"wifi-group={index} active={con['uuid'] == active}",
                  f"numbered={bool(re.search(' [0-9]+$', con['id']))}",
                  f"bound={interface}", f"used={bool(con.get('timestamp'))}",
                  f"autoconnect={bool(con.get('autoconnect', True))}",
                  f"security={security.get('key-mgmt', 'open')}",
                  f"powersave={int(wifi.get('powersave', 0))}",
                  f"ipv4={data.get('ipv4', {}).get('method', 'unset')}")
    print("repeated-ssid-groups", duplicates)
    return duplicates


def wifi_status():
    directory = "/etc/NetworkManager/conf.d"
    print("conf.d mountpoint", run("mountpoint", "-q", directory) is not None)
    for base in ("/root", directory, "/run/NetworkManager/conf.d"):
        print(base, "has-xcover-config", Path(base, "99-xcover-wifi.conf").is_file())
    rows = run("nmcli", "-t", "-f", "DEVICE,STATE", "device", "status") or ""
    states = dict(row.split(":", 1) for row in rows.splitlines() if ":" in row)
    for name in sorted(AUXILIARY | {PRIMARY, "rndis0", "p2p-dev-wlan0"}):
        if name in states:
            print(name, states[name])
    power = run("iw", "dev", PRIMARY, "get", "power_save")
    print("wlan0 powersave", power)
    print("clock synchronized", run("timedatectl", "show", "-p", "NTPSynchronized", "--value"))
    addr = run("ip", "-4", "-o", "addr", "show", "dev", "wlan0", "scope", "global")
    routes = run("ip", "-4", "route", "show", "default") or ""
    selected = run("ip", "-4", "route", "get", "1.1.1.1") or ""
    print("wlan0 IPv4", bool(addr), "default devices", re.findall(r"\bdev (\S+)", routes))
    via_wifi = " dev wlan0 " in f" {selected} "
    print("route to 1.1.1.1 via wlan0", via_wifi)
    resolver = Path("/etc/resolv.conf")
    try:
        servers = re.findall(r"^nameserver\s+(\S+)", resolver.read_text(), re.M)
    except OSError:
        servers = []
    print("NM resolver", resolver.resolve() == Path("/run/NetworkManager/resolv.conf"),
          "nameservers", len(servers), "loopback", any(s.startswith("127.") for s in servers))
    if not via_wifi or not addr:
        print("Skipping external probes without a wlan0 address and route")
        return False
    ok = (states.get(PRIMARY) == "connected" and power == "Power save: off"
          and all(states[name] == "unmanaged" for name in AUXILIARY if name in states))
    for dest in ("1.1.1.1", "archive.ubuntu.com"):
        if dest != "1.1.1.1":
            resolved = bool(run("getent", "ahostsv4", dest))
            print("IPv4 lookup", resolved)
            ok &= resolved
            if not resolved:
                continue
        replied = run("ping", "-4", "-I", "wlan0", "-c", "2", "-W", "2", dest) is not None
        print("wlan0 ping", dest, replied)
        ok &= replied
    return ok


def settings_menu(bus):
    """Compare the Settings menu with named APs without printing network names."""
    nm = "org.freedesktop.NetworkManager"
    manager = dbus.Interface(bus.get_object(nm, "/org/freedesktop/NetworkManager"), nm)
    device = bus.get_object(nm, manager.GetDeviceByIpIface(PRIMARY))
    access_points = dbus.Interface(device, nm + ".Device.Wireless").GetAllAccessPoints()
    visible = set()
    for path in access_points:
        props = dbus.Interface(bus.get_object(nm, path), dbus.PROPERTIES_IFACE)
        raw = bytes(props.Get(nm + ".AccessPoint", "Ssid"))
        if raw:
            visible.add(raw.decode("utf-8", errors="replace"))

    # The GTK menu exports its root and Wi-Fi section together in group 0.
    raw_menu = run("runuser", "-u", "phablet", "--", "env",
                   "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/32011/bus",
                   "busctl", "--user", "--auto-start=no", "--json=short", "call",
                   "com.lomiri.indicator.network",
                   "/com/lomiri/indicator/network/phone_wifi_settings",
                   "org.gtk.Menus", "Start", "au", "1", "0")
    if not raw_menu:
        print("Lomiri Wi-Fi menu unavailable")
        return False
    labels = {
        item["label"]["data"]
        for _, _, items in json.loads(raw_menu)["data"][0]
        for item in items
        if item.get("x-ayatana-type", {}).get("data") ==
        "lomiri.widgets.systemsettings.tablet.accesspoint"
    }
    print("Wi-Fi networks", len(visible), "Settings entries", len(labels),
          "missing from Settings", len(visible - labels))
    return bool(visible) and visible <= labels


def main():
    bus = dbus.SystemBus()
    try:
        duplicates = wifi_profiles(bus)
        menu_ok = settings_menu(bus)
    except dbus.DBusException as exc:
        print("Wi-Fi D-Bus query failed", exc.get_dbus_name())
        duplicates = None
        menu_ok = False
    connected = wifi_status()
    logs = run("journalctl", "-b", "-u", "NetworkManager", "-u", "dnsmasq",
               "-n", "30", "--no-pager", "-o", "cat")
    if logs is not None:
        for tag in ("Read-only file system", "02default_route_workaround", "ssid-not-found",
                    "no-secrets", "ip-config-unavailable", "dnsmasq"):
            print("recent NM log matches", tag, logs.count(tag))
    return 0 if connected and menu_ok and duplicates == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
