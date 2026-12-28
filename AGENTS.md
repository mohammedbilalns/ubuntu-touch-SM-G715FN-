# Galaxy XCover Pro SM-G715FN — Ubuntu Touch (Lomiri) via Halium

**Target updated by owner (2026-12-29):** Pivot from native-Linux-only to **real Ubuntu Touch (Lomiri) via Halium** (matching stock Android 13 `G715FNXXSDFXA1`, `halium-13` / `ubuntu-touch` rootfs + Samsung `vendor` container + `libhybris` + Mali-G72 GPU acceleration). Prior native-Linux milestones (Trials 4–26) remain preserved in [LINUX-BOOT-PLAN.md](LINUX-BOOT-PLAN.md) as verified hardware bring-up evidence. See [UBUNTU-TOUCH-HALIUM-PLAN.md](UBUNTU-TOUCH-HALIUM-PLAN.md) for the active Halium port plan.

All power, backup, USB verification, and rollback safety rules below remain **strictly in force** (broken power button; never power off; never write `PIT`, `vbmeta`, `EFS`, `CACHE`, or `USERDATA` without explicit authorization; keep `rndis.usb0/qmult=2` / `usb-uether-qlen.patch` and button-free Download Mode re-entry preserved in Halium initramfs).

The owner requested a physical Linux boot on the SM-G715FN. Allow one controlled normal start of the selected Linux image after the checks below. The request does not authorize unrelated partition writes, changes to verified boot or an uncontrolled reboot.

## Never power off the phone

**Keep the phone powered on. Use ADB or Heimdall for software transitions.** Permitted destinations are Samsung Download Mode, verified UEFI, the single planned Linux startup and its explicitly authorized stock rollback.

The power button is broken. Both volume buttons work. The owner has used them with USB to regain Download Mode from a frozen boot. Count this as an owner-operated recovery option. It does not demonstrate the ability to leave Download Mode or recover a written partition.

- Never shut down, halt, power-cycle, pull the battery or drain the battery. Keep stable power and a reliable USB data connection. Never require the power button.
- Allow a normal boot only as the deliberate handoff to the selected Linux image after the device and restoration checks pass, or to return to verified stock after an aborted or failed trial. A normal restart of the current Android installation cannot launch a host file. Do not target recovery, bootloader or fastboot. Do not use a shell reboot, Fastboot, Odin, a GUI or a hardware reset as a fallback.
- Check for implicit reboots in installers, tool defaults, cleanup handlers and failure paths. Reject unexpected reboots and operations with an unknown destination.
- If neither approved tool can reach the requested mode safely, **leave the phone in its current state**. Report the current mode, the failed check and what remains unverified. Continue host-only work where possible.

### One-time BOOT trial

**The [fourth `BOOT`-only trial](LINUX-BOOT-PLAN.md#fourth-physical-boot-trial--linux-booted-on-hardware-2026-12-28) (`b7f9a212…`, unsigned `AVB0`/`AVBf` + `SEANDROIDENFORCE`, stock `vbmeta` untouched) booted native ARM64 Linux `4.14.357-Everline-AOSP` on the physical SM-G715FN on 2026-12-28** after Wi-Fi check-in cleared the VaultKeeper/KnoxGuard rejection seen in Trial 3; USB CDC ACM (`0525:a4a7`, `XCover Pro Linux PID 1`), 1080 × 2340 framebuffer rendering, and NT36672A touch input (`Touch test`) were confirmed on hardware with no partitions mounted. Trials 5–10 added live read-only USB `diag` telemetry (`INITRD=0x89000000..0x8912b000`, `UFS_CTRL=present`, **exact live GPT layout `sda10:dtbo`, `sda12:boot`, `sda13:recovery`, `sda24:metadata`, `sda25:super`, `sda28:cache:209715200`, `sda32:userdata:55998152704`**, `3.47 GiB` RAM, double-buffered `fb0` with `rgb=16/8,8/8,0/8` quirk, `battery`, `wlan0`, `rmnet0`–`rmnet7`), **button-free `reboot-download` (`sec_reboot("download")`)**, ABGR color-accurate Notes/Settings/System touch UI with punch-hole-safe clock, live `89%+` battery indicator, and live `--sync-time` RAM clock sync (`15:45 / Monday, December 28 / UTC`). Trial 11 confirmed flashing `CACHE` (`sda28`) triggers Samsung post-flash Recovery (restored cleanly). [Trials 12–16](LINUX-BOOT-PLAN.md#twelfth-to-sixteenth-physical-trials--verified-persistent-619-gib-super-sda25-rootfs-mounted-on-hardware-2026-12-28) **verified and mounted a persistent `6.19 GiB` `SUPER` (`sda25`) Linux-only `ext4` rootfs read-only at `/mnt/super`** (`711b0891…`, Samsung-native `RAW`+`DONT_CARE`, shifted to `1 MiB` offset via `/dev/loop0` to bypass `0x400..0x7ff` header corruption, `SUPER_STATUS=verified-ro(sda25)`), and [Trial 17](LINUX-BOOT-PLAN.md#seventeenth-physical-boot-trial--pid-1-executing-directly-from-super-sda25-2026-12-28) (`244b6f39…`) **executed PID 1 directly from `/mnt/super/usr/sbin/mobile-fbdev`** (`Ubuntu 22.04.5 LTS (SUPER)`) while keeping the RAM `usb-diag` child (`diag` + `reboot-download`) alive. [Trials 20–23](LINUX-BOOT-PLAN.md#twentieth-to-twenty-third-physical-boot-trials--working-usb-rndis-ipv4-networking-via-qmult2-2026-12-28) (`a332ba52…`) diagnosed Samsung's `gether_alloc_request()` / `QMULT_DEFAULT=10` 2-TX-request deadlock and **verified working composite USB ACM + RNDIS IPv4 networking** (`0525:a4aa`, `rndis.usb0/qmult=2`, `10.15.19.82/24`, `0%` packet loss, `0.642 ms` avg RTT). [Trial 24](LINUX-BOOT-PLAN.md#twenty-fourth-physical-bootsuper-trial--key-only-ssh-shell-and-native-wlan0-wi-fi-up-2026-12-28) (`SUPER` `068a6325…` + `BOOT` `cc5aa873…`) added `devpts`, key-only `dropbear` SSH (`root@10.15.19.82:22`), `wpasupplicant`/`iw`/`iproute2`/`busybox-static`, and stock `/vendor/etc/wifi/` firmware — bringing up **native dual-band `wlan0` with live Wi-Fi internet** (`mx140.bin`, 2.4/5 GHz HT/VHT, `252` countries, `wpa_supplicant` + `udhcpc`, `ping 1.1.1.1` `0%` loss / `20.814 ms` avg RTT, `EFS` untouched). [Trial 25](LINUX-BOOT-PLAN.md#twenty-fifth-physical-boot-trial--writable-1-gib-ram-overlayfs--auto-path--live-apt-2026-12-28) (`BOOT` `226e6955…`) added a writable **`1 GiB` RAM `overlayfs`** over read-only `SUPER` and automatic `/usr/sbin:/sbin` `PATH` for live `apt` over Wi-Fi. [Trial 26](LINUX-BOOT-PLAN.md#twenty-sixth-physical-boot-trial--persistent-writable-56-gib-super-full-x11-desktop-and-thermal-telemetry-2026-12-29) (`BOOT` `ac6c4550…`) mounted `SUPER` (`sda25`, `1 MiB` offset, label `linux-root`) **persistently `rw`** (`5.6 GiB` free), added `/run/fb.pause` handoff and `256m /tmp`, installed 227 Ubuntu 22.04 desktop packages (`xvfb`, `openbox`, `lxterminal`, `pcmanfm`, `gcc`, `libllvm15`) persistently onto internal UFS (`3.38 MB/s`), and launched the 2× HiDPI ABGR X11 desktop (`linux/x11-fbdev.c`). Prior trials: [second trial and stock rollback](LINUX-BOOT-PLAN.md#second-physical-boot-trial) reached Android Recovery; [full 17-partition stock restore](LINUX-BOOT-PLAN.md#full-stock-firmware-restore-2026-12-28) (skipping `PRISM`/`OPTICS` and PIT) restored stock Android cleanly; [third trial](LINUX-BOOT-PLAN.md#third-physical-boot-trial-and-stock-rollback-2026-12-28) hit `Only official released binaries are allowed to be flashed` before internet check-in and rolled back cleanly to stock Android 13. All prior trial and restore authorizations are spent. Do not repeat any transfer or restart under these authorizations.

The owner verified the backup and accepted the permanent Knox and non-boot risks for one experimental compact Linux BOOT write and a stock BOOT restoration and restart on failure. Scope this to the verified SM-G715FN with G715FNXXSDFXA1. Do not treat this or the stock restore as standing authorization for future trials.

- Verify the exact image and stock backup hashes, the same USB port and unique Samsung target. Stop for an identity mismatch, a lock blocking custom images or ambiguous transfer status.
- Restrict any transfer to BOOT by name. Keep Heimdall size checks enabled. Do not write PIT, vbmeta, recovery, DTBO, userdata or any other partition. Never bypass a device refusal.
- Use `--no-reboot` during a transfer. Separate the intended restart from the write and require confirmed transfer success before starting the uploaded image. Account for Heimdall session state (note: on this handset, Heimdall `--resume` data transfers stalled at ~117–150 MiB with `libusb error -7`; prefer fresh Download Mode sessions for data transfers and use `--resume` only for `close-pc-screen`). Never restart an incompletely written partition or trigger a restart for cleanup.
- A failed Linux start may require the owner to regain Download Mode. Verify the target again before restoring the original BOOT. Verify stock startup over authorized ADB if available.

## Mode selection

Samsung Download Mode and UEFI are distinct. Being allowed to enter a mode does not establish that the phone supports it.

| Current state | Permitted action |
| --- | --- |
| Android with authorized USB ADB | After the checks below, use the serial-specific ADB command to request Download Mode. |
| Already in Download Mode | Use `heimdall detect` to check connectivity. Skip the reboot if this is the requested mode. |
| Linux startup requested | Verify how the selected image will be loaded and started, what indicates success and how to regain Download Mode if the loader rejects it or Linux hangs. Do not rely on Android ADB surviving the handoff. |
| Verified custom UEFI | If UEFI is the goal, stay there. Follow only a documented ADB or Heimdall transition verified for this build. |
| Unauthorized USB ADB | When requested, allow one host reconnect for a single identified Samsung USB target. Wait for the owner to approve the Android prompt. Do not delete keys, revoke trust, or issue device commands before authorization. |
| Unknown mode, ambiguous device or offline ADB | Stop device operations. Do not guess a command or retry blindly. |

### Before any transition

1. Confirm that the task calls for a mode change. Building, inspecting sources and running tests never require rebooting the phone.
2. Identify the exact model, firmware build, current mode and intended USB device. Check battery charge and USB stability.
3. Verify a way to retain or regain control in the destination mode without the power button. Include the owner's volume-button recovery option when applicable. Check the exit path separately. If it remains unknown, stay in the current mode.
4. Check installed tool versions and command help. Confirm the destination and all side effects before execution.

### Android to Samsung Download Mode

Inspect the target first. Set `SERIAL` to the verified USB device from `adb devices -l`. Keep it out of committed files and shared logs.

```sh
adb devices -l
adb -s "${SERIAL:?Set the verified USB serial}" shell getprop ro.product.model
adb -s "${SERIAL:?}" shell getprop ro.product.device
adb -s "${SERIAL:?}" shell getprop ro.build.fingerprint
adb -s "${SERIAL:?}" shell dumpsys battery
```

Only after the checks pass and Download Mode is requested, run this single transition.

```sh
adb -s "${SERIAL:?}" reboot download
```

Wait for USB re-enumeration. Confirm that the intended phone is the only compatible target visible to Heimdall, then run `heimdall detect`. ADB disconnecting alone does not prove success. If detection fails, stop and report the result.

### UEFI and Heimdall limits

- No UEFI entry command is verified for this project yet. Require evidence for the exact handset, installed boot chain, supported command and expected USB or screen indicator before enabling this path.
- Do not invent a UEFI reboot argument or assume that Download Mode, recovery or a bootloader prompt leads to UEFI.
- Heimdall communicates with a device already in Download Mode. Detection does not reboot the device. Never use a PIT transfer or flash as a reboot shortcut.
- For any separately authorized Heimdall operation, check whether it reboots automatically. Suppress automatic reboot with `--no-reboot` where supported and appropriate to remain in Download Mode. This flag does not select UEFI. If the resulting state is uncertain, do not run the operation.

## Linux-only development

Consult [resources.md](resources.md) and [the pinned kernel research](KERNEL-RESEARCH.md) before choosing sources. Start with a self-contained Linux initramfs. Target internal UFS only. Prototype a verified Linux root filesystem with a synthetic UFS disk on the host. Never treat encrypted userdata as available space. If the root is unavailable, keep Linux diagnostics running in RAM. Do not automatically restart, format storage or search internal partitions for a substitute.

- Treat the existing OS as a source of read-only hardware evidence. Protect user data and restoration options. Removing Android from the design does not require erasing any partitions.
- Start with read-only inventory and host-side builds. Record model, firmware, kernel source revision, boot image format and storage layout before choosing a port.
- Treat other Exynos 9611 devices as references only. Never flash another model's images or reuse its partition addresses.
- Keep build, image packaging, validation and device operations separate. Default to a dry run. Never make a build, test or cleanup command change the phone's state.
- A mode change does not authorize unlocking, wiping, flashing, repartitioning, changing verified boot or writing storage. Before destructive work, require explicit authorization, verified backups, matching stock firmware and a restoration plan compatible with the power rules. Account for the irreversible Samsung Knox warranty bit risk independently of backups.
- Keep code modular. Isolate ADB and Heimdall calls behind a shared mode check. Accept only explicit destinations and reject missing or unknown values. Keep firmware, private keys, device identifiers and raw dumps out of version control.

## Verification and handoff

Test mode selection with mocked tools. Cover a wrong serial, multiple devices, unauthorized ADB, missing UEFI support, an implicit reboot, a detection timeout and an already-correct mode. Verify that failures never trigger a second transition, shutdown or write.

Report what changed, which checks ran, what remains untested and the last confirmed device state. Distinguish a host build or emulator result from a successful boot on this phone. Never reboot for cleanup.
