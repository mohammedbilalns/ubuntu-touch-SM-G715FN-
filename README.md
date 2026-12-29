# Ubuntu Touch for Samsung Galaxy XCover Pro (SM-G715FN)

A port of **Ubuntu Touch (Lomiri) `24.04-1.x`** for the **Samsung Galaxy XCover Pro (`SM-G715FN`, `xcoverpro`)**, built on **Halium 13** and the **Linux `4.14.357-Everline-AOSP`** kernel matched to stock Android 13 firmware (`G715FNXXSDFXA1`, API 33).

> [!CAUTION]
> **Experimental device port.** Flashing custom images voids Samsung Knox permanently and carries a risk of bricking your phone. Always keep a verified stock firmware backup before making changes to your device.
>
> **Do not write `PIT`, `vbmeta`, `EFS`, or `CACHE` (`sda28`).** Flashing `CACHE` triggers Samsung post-flash Recovery. On devices already provisioned with this port, `sda32` holds Ubuntu Touch user files and installed Click apps—do not format or overwrite it.

---

## Hardware & Feature Status

| Feature | Status | Details |
| --- | --- | --- |
| **Display & Lomiri UI** | Working | `1080 × 2340` display with rounded-corner cutout tuning and Lomiri desktop |
| **Touchscreen** | Working | NT36672A touch input (driver patched to preserve stock firmware) |
| **Wi-Fi** | Working | Managed on `wlan0` with power saving disabled and automatic indicator refresh |
| **USB Networking & SSH** | Working | Composite USB ACM + RNDIS (`0525:a4aa`, `qmult=2`) at `10.15.19.82` with key-only SSH |
| **Internal Storage** | Working | `/home` and `/opt/click.ubuntu.com` bind-mounted from `sda32` ext4 (~50.65 GiB free, unencrypted) |
| **Power Key & Recovery** | Working | `xcover-power-key.service` and pure-RAM Download Mode socket (`xcover-dl-daemon.py`) for devices without a working power button |
| **AppArmor & Media** | Configured | `apparmor-peersec.patch` and `CONFIG_LSM` enabled for `media-hub` and D-Bus |
| **Bluetooth** | Partial | Stereo A2DP audio, BLE scanning, and reconnect work; headset buttons (`uinput`) and hands-free (`hfp_ag`) still need fixes |
| **GPS / GNSS** | Partial | Startup fix (`xcover-gnss-ready.service`) unblocks Samsung `gpsd` and enables NMEA/satellite updates; reliable location fix is still being tested |

---

## Prerequisites

- A **Samsung Galaxy XCover Pro (`SM-G715FN`)** on Android 13 firmware **`G715FNXXSDFXA1`** (other Exynos 9611 models should only be used as references—never flash another model's images).
- A Linux x86-64 host machine with standard build tools (`bash`, `python3`, `git`, `curl`, `llvm`/`clang`/`lld`, AArch64 cross-compiler, `flex`, `bison`, `bc`, OpenSSL headers, `libelf`, `dtc`, Android image tools, `cpio`, `gzip`, `xz`, `fakeroot`, `e2fsprogs`, `util-linux`, and `qemu` for VM tests).
- Local stock firmware files and downloaded Halium 13 / Ubuntu Touch `24.04-1.x` artifacts placed in `private/` (git-ignored). See [UBUNTU-TOUCH-HALIUM-PLAN.md](UBUNTU-TOUCH-HALIUM-PLAN.md) and [resources.md](resources.md) for upstream links and pinned checksums.

---

## Building Offline

All build scripts run purely offline on your computer—they never flash or reboot a connected phone.

```sh
# 1. Build the Halium 13 ARM64 kernel into out/halium-obj/
./scripts/kernel-halium.sh

# 2. Package the boot image (keeps stock vbmeta untouched)
./scripts/build-halium-boot.sh

# 3. Package the SUPER partition image (leaves sda28 and sda32 untouched)
./scripts/build-halium-super.sh
```

Generated images stay in `private/halium/` and `out/`, which are excluded from Git so firmware blobs and keys are never committed.

---

## Connecting & Checking a Running Device

When connected over USB RNDIS (`10.15.19.82`):

```sh
# Check internal storage mounts and available space
ssh root@10.15.19.82 'systemctl is-active xcover-storage && df -h /home/phablet /opt/click.ubuntu.com /userdata'

# Verify Wi-Fi status and Lomiri network list
ssh root@10.15.19.82 python3 - < scripts/check-halium-network.py
```

For read-only inspection of a stock Android 13 SM-G715FN over USB ADB (defaults to a dry run):

```sh
./scripts/boot_inventory.py
./scripts/boot_inventory.py --read-only
```

---

## Storage Layout

| Mount Path | Backing Volume | Purpose |
| --- | --- | --- |
| `/` | `ubuntu` inside `SUPER` (`sda25`, read-only) | Ubuntu Touch system image |
| `/userdata` | `xcover_data` inside `SUPER` (`sda25`, 1900 MiB) | System settings, Android container data, SSH keys, and fallback copies |
| `/home` | `sda32` → `user-data` | Personal files, downloads, media, and app data |
| `/opt/click.ubuntu.com` | `sda32` → `system-data/opt/click.ubuntu.com` | Installed Click apps |

> [!NOTE]
> The `sda32` volume is formatted as unencrypted ext4 (Android's file-based encryption is not active on Ubuntu Touch). Keep backups of important files, and note that reflashing `SUPER` replaces the local storage mount config, UUID pin, and fallback snapshots.

---

## Key SM-G715FN Quirks

- **Broken power button support:** The port includes a pure-RAM Download Mode socket (`xcover-dl-daemon.py`) so you can re-enter Samsung Download Mode over software without relying on the power key.
- **USB RNDIS fix:** Stock Samsung `gether_alloc_request()` deadlocks with the default queue multiplier; this port keeps `rndis.usb0/qmult=2` and applies `patches/usb-uether-qlen.patch`.
- **Header v2 `BOOT` format:** Boot images preserve the exact `61,865,984`-byte size, Samsung base DTB, `SEANDROIDENFORCE` trailer, and an unsigned `AVB0`/`AVBf` footer (`Algorithm: NONE`) so stock `vbmeta` stays untouched.
- **Heimdall transfers:** On this handset, `--resume` data transfers can stall over libusb; use fresh Download Mode sessions with `--no-reboot` for data transfers, and keep `--resume` only for `close-pc-screen`.
- **Samsung VaultKeeper / OEM unlocking:** After a full stock firmware restore, Samsung requires an internet check-in before *OEM unlocking* reappears and Download Mode accepts custom `BOOT` images.

---

## Running Tests & QEMU Prototypes

Run the host-side unit tests offline (no phone required):

```sh
python3 scripts/test-halium-gnss.py
python3 scripts/test-halium-storage.py
python3 scripts/test-halium-wifi.py
./scripts/test-mode-gate.py
./scripts/test-boot-inventory.py
```

The repository also keeps earlier isolated QEMU prototypes from initial bring-up:

```sh
./scripts/vm.sh mobile     # Interactive Notes/Settings/System UI (RAM only)
./scripts/vm.sh embedded   # Ubuntu Base initramfs
./scripts/vm.sh ubuntu     # Ubuntu Base from a virtual UFS disk
./scripts/vm.sh compact    # Minimal diagnostic init
```

---

## Repository Structure

| Directory | Contents |
| --- | --- |
| `halium/` | Device configuration, systemd services, udev rules, NetworkManager config, storage helper, and ramdisk overlay |
| `patches/` | Kernel patches (touch firmware preservation, watchdog safety, USB RNDIS fix, Bluetooth `hci_sock`, AppArmor `SO_PEERSEC`) |
| `scripts/` | Offline kernel/image builders, read-only diagnostics, and host-side tests |
| `configs/` | Kernel config fragments for Halium and QEMU builds |
| `linux/` | Early native-Linux bring-up utilities (`mobile-fbdev`, `usb-diag`, `x11-fbdev`, `bt-probe`) |
| `private/` *(ignored)* | Local stock firmware backups, downloaded artifacts, and built handset images |
| `out/` *(ignored)* | Kernel sources, build objects, test logs, and checksums |

---

## Documentation

- **[UBUNTU-TOUCH-HALIUM-PLAN.md](UBUNTU-TOUCH-HALIUM-PLAN.md)** — Halium 13 architecture, storage layout details, and build phases
- **[LINUX-BOOT-PLAN.md](LINUX-BOOT-PLAN.md)** — Hardware bring-up log from earlier native-Linux trials (Trials 1–26) and stock recovery notes
- **[STOCK-CHECK.md](STOCK-CHECK.md)** — Stock firmware verification, boot header layout, and bootloader compatibility analysis
- **[KERNEL-RESEARCH.md](KERNEL-RESEARCH.md)** — Kernel source selection and config research
- **[CONNECTIVITY-PLAN.md](CONNECTIVITY-PLAN.md)** & **[UFS-ROOTFS-PLAN.md](UFS-ROOTFS-PLAN.md)** — Networking and storage bring-up notes
- **[resources.md](resources.md)** — Upstream references and downloads
- **[AGENTS.md](AGENTS.md)** — Safety rules and mode-selection guidelines for automated contributors
