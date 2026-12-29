# Ubuntu Touch for Galaxy XCover Pro (SM-G715FN)

This repository holds the **Ubuntu Touch (Lomiri) `24.04-1.x`** port for the **Samsung Galaxy XCover Pro (`SM-G715FN`, `xcoverpro`)**, built on **Halium 13** and the **Linux `4.14.357-Everline-AOSP`** kernel matched to stock Android 13 firmware (`G715FNXXSDFXA1`, API 33).

> [!CAUTION]
> **Read [AGENTS.md](AGENTS.md) before touching the phone.**
> The physical power button on the target handset is broken. **Never power off, shut down, or drain the battery.**
> Do not write `PIT`, `vbmeta`, `EFS`, `CACHE` (`sda28`), or `sda32` (which now holds Ubuntu Touch user files and Click apps) without explicit authorization and verified backups.

---

## Current Status

| Component | Status | Notes |
| --- | --- | --- |
| **Desktop & Display** | Working | Ubuntu Touch (Lomiri) with `1080 × 2340` display, rounded-corner cutout tuning, and NT36672A touch input |
| **USB & SSH** | Working | Composite USB ACM + RNDIS (`0525:a4aa`, `rndis.usb0/qmult=2`) at `10.15.19.82/24` with key-only SSH |
| **Wi-Fi** | Working | Managed on `wlan0` with powersave disabled and Lomiri indicator auto-refresh after NetworkManager restarts |
| **Internal Storage** | Working | `/home` and `/opt/click.ubuntu.com` bind-mounted from `sda32` ext4 (**50.65 GiB free**; unencrypted) |
| **Hardware Buttons & Safety** | Working | `xcover-power-key.service` and pure-RAM Download Mode socket (`xcover-dl-daemon.py`) |
| **Bluetooth & GPS** | In progress | `bluebinder`/HCI patches applied; headset button (`uinput`) and live GPS fix testing remain in progress |
| **AppArmor / Media** | Configured | `apparmor-peersec.patch` and `CONFIG_LSM` enabled for `media-hub` and D-Bus |

---

## Storage Layout

Ubuntu Touch runs from `SUPER` (`sda25`) and uses the provisioned `sda32` ext4 partition for personal files and apps:

| Path | Backing Volume | Purpose |
| --- | --- | --- |
| `/` | `ubuntu` inside `SUPER` (read-only) | Ubuntu Touch system image |
| `/userdata` | `xcover_data` inside `SUPER` (1900 MiB) | System settings, Android container data, SSH, and fallback copies |
| `/home` | `sda32` → `user-data` | User files, downloads, media, and app data |
| `/opt/click.ubuntu.com` | `sda32` → `system-data/opt/click.ubuntu.com` | Installed Click apps |

> [!WARNING]
> **Do not format or flash `sda32`.** Replacing `SUPER` would also remove the local storage service config, UUID pin, and fallback snapshots. See [UBUNTU-TOUCH-HALIUM-PLAN.md](UBUNTU-TOUCH-HALIUM-PLAN.md#internal-storage-on-the-provisioned-sm-g715fn-2026-12-29) for details.

---

## Quick Start

### Connect to the Running Phone (Read-Only Checks)

Connect over USB RNDIS (`10.15.19.82`):

```sh
# Check internal storage mounts and free space
ssh root@10.15.19.82 'systemctl is-active xcover-storage && df -h /home/phablet /opt/click.ubuntu.com /userdata'

# Verify Wi-Fi state and Lomiri network list
ssh root@10.15.19.82 python3 - < scripts/check-halium-network.py
```

### Run Host-Side Tests

All tests run offline on the host and never touch the phone:

```sh
python3 scripts/test-halium-gnss.py
python3 scripts/test-halium-storage.py
python3 scripts/test-halium-wifi.py
./scripts/test-mode-gate.py
./scripts/test-boot-inventory.py
```

### Build Halium Images (Offline Only)

All build scripts are host-only and never flash or reboot a device. Firmware archives, keys, and generated images stay in git-ignored `private/` and `out/` directories.

```sh
./scripts/kernel-halium.sh        # Build Halium 13 ARM64 kernel into out/halium-obj/
./scripts/build-halium-boot.sh    # Build private/halium/halium-boot.host-only.img (keeps stock vbmeta)
./scripts/build-halium-super.sh   # Build SUPER partition image (leaves sda28 and sda32 untouched)
```

For read-only Android inventory (defaults to a dry run):

```sh
./scripts/boot_inventory.py
./scripts/boot_inventory.py --read-only
```

---

## Repository Layout

| Path | Description |
| --- | --- |
| `halium/` | Device info, systemd units, udev rules, NetworkManager config, storage service, and ramdisk overlay |
| `patches/` | Kernel patches (touch firmware preservation, watchdog safety, USB `qmult` TX fix, Bluetooth `hci_sock`, AppArmor `SO_PEERSEC`) |
| `scripts/` | Offline kernel/image builders, read-only diagnostics, and host-side unit tests |
| `configs/` | Kernel config fragments (including VM and Halium configs) |
| `linux/` | Native-Linux bring-up tools preserved from earlier hardware trials (`mobile-fbdev`, `usb-diag`, `x11-fbdev`, `bt-probe`) |
| `private/` *(ignored)* | Local stock firmware backups, downloaded Halium/Ubuntu Touch artifacts, and built handset images |
| `out/` *(ignored)* | Kernel sources, build objects, test logs, and checksums |

---

## Documentation

- **[UBUNTU-TOUCH-HALIUM-PLAN.md](UBUNTU-TOUCH-HALIUM-PLAN.md)** — Active Halium 13 port plan, storage migration details, and SM-G715FN constraints
- **[AGENTS.md](AGENTS.md)** — Mandatory safety rules, power-button restrictions, and mode-selection limits
- **[LINUX-BOOT-PLAN.md](LINUX-BOOT-PLAN.md)** — Historical log of native-Linux bring-up trials (Trials 1–26) and stock recovery records
- **[STOCK-CHECK.md](STOCK-CHECK.md)** — Stock firmware comparison, boot header geometry, and bootloader compatibility checks
- **[KERNEL-RESEARCH.md](KERNEL-RESEARCH.md)** — Kernel source selection and configuration research
- **[CONNECTIVITY-PLAN.md](CONNECTIVITY-PLAN.md)** & **[UFS-ROOTFS-PLAN.md](UFS-ROOTFS-PLAN.md)** — Networking and storage bring-up notes
- **[resources.md](resources.md)** — Upstream references and pinned downloads

---

## Earlier QEMU & Native-Linux Prototypes

The original native-Linux bring-up prototypes and QEMU test targets remain available in `scripts/` for offline experimentation:

```sh
./scripts/vm.sh mobile     # Interactive Notes/Settings/System UI in QEMU (RAM only)
./scripts/vm.sh embedded   # Ubuntu Base initramfs in QEMU
./scripts/vm.sh ubuntu     # Ubuntu Base from a virtual UFS disk in QEMU
./scripts/vm.sh compact    # Minimal diagnostic init in QEMU
```

These VMs run isolated on the host with no network or phone access. See [LINUX-BOOT-PLAN.md](LINUX-BOOT-PLAN.md) for the full history of Trials 1–26 and [inputs.sha256](inputs.sha256) for pinned downloads.
