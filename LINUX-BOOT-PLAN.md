# Native Linux on the Galaxy XCover Pro SM-G715FN

**Goal — Linux is the only operating system.** The proposed normal boot image contains an ARM64 kernel and a self-contained Linux initramfs. Its `/init` starts automatically without a menu, buttons or Android services. Samsung's existing bootloader and device-specific firmware remain part of the hardware design.

**Status — host development only.** The [power and transition rules](AGENTS.md) still apply. No verified button-free path can start this image and retain control on an early boot failure. A Linux-only design requires no data wipe during development.

## Internal storage design

The [host build](README.md) has two separate startup paths. Neither needs microSD.

1. **Self-contained boot image.** The [compact variant](README.md#compact-startup-test) packages a static Linux PID 1, minimal Ubuntu commands, the Exynos kernel and the exact stock base DTB table. It uses gzip and fits within the size of the stock ramdisk. The larger prototype includes the full Ubuntu Base archive and community DTB table. Samsung firmware would read the normal image from internal UFS. Linux would unpack Ubuntu into RAM and start its own PID 1. It would display a status screen if the framebuffer matches and remain running. Changes disappear with RAM. No data partition is required.
2. **Persistent storage research, VM only.** Model an independent Linux volume with a GPT entry named `linux-root` on emulated UFS. Verify its size and contents, mount ext4 read-only and hand off to Ubuntu. Failed discovery or verification leaves diagnostics in RAM. The test image's partition number, size and PCI controller belong only to the VM. This profile is never included in the phone image.

There is no provisioned Linux data volume on the handset. The existing userdata is encrypted F2FS. An eventual conversion for persistence would destroy its contents and needs separate authorization, backups, matching restoration files and a verified way to regain control. No such conversion is part of the current build.

## Read-only inventory from 2026-12-28

Read-only checks used one authorized USB ADB device, selected by serial. The serial is omitted. Android reported a completed boot, an unprivileged shell, SELinux enforcing, USB power and 87% charge on the latest check. No transition, partition readout, write, unlock or flash was attempted.

| Evidence | Result and implication |
| --- | --- |
| Model and platform | SM-G715FN, `xcoverpro`, Exynos 9611, AArch64. Hardware revision 4, DTBO index 2. |
| Firmware | Samsung Android 13, SDK 33, first API 29, vendor SDK 33, sales code XSG, patch 2024-02-01. PDA and bootloader both `G715FNXXSDFXA1`. |
| Kernel | `4.14.113-27176471`, Clang 6.0.1. SHA-256 of decompressed `/proc/config.gz` is `3eb5500449fa855e0e4dd9f255393f3ac0f74f4fd2047512951760602859764c`. Exact Samsung source revision unconfirmed. |
| Boot state | `ro.boot.verifiedbootstate=orange`, `ro.boot.vbmeta.device_state=unlocked`, `ro.boot.flash.locked=0`, `ro.boot.veritymode=enforcing`, `ro.boot.warranty_bit=0`. No unlock step is indicated. |
| Storage | Single unsuffixed boot and recovery, no visible second slot. Dynamic partitions enabled. Vendor fstab lists logical system, vendor, product and ODM, plus encrypted F2FS userdata. |
| Internal UFS | Read-only sysfs shows `13520000.ufs/host0/target0:0:0/0:0:0:0/block/sda/sda32` for userdata. The controller agrees with `ro.boot.boot_devices`. The framebuffer is on `148b0000.decon_f`. |
| Kernel features | Built-in initrd, devtmpfs, MMC block, Exynos DW MMC, ext4, framebuffer, NT36672A touch, USB ConfigFS ACM/NCM. EFI, kexec, VT, DRM, AppArmor and user namespaces disabled. Panic timeout 5 seconds, watchdog enabled. |
| Unknowns | The [offline stock comparison](STOCK-CHECK.md) establishes the header, ramdisk, DTB and overlay layout. Effective boot arguments, stock loader relocation and device trust policy remain unverified. |

The latest read using ADB 37.0.1 confirmed the firmware fingerprint, boot completion, USB power, UFS controller, revision, overlay index, verified boot state and warranty property. The standard Android shell returned no usable data for `/proc/cmdline`, the live device tree's chosen properties, the panic timeout or watchdog states. The `ro.boot.force_normal_boot` and `ro.boot.mode` properties were empty. None of these gaps establishes a default value. No elevated privileges were requested.

Partition capacities below come from pairing `/dev/block/by-name` with `/proc/partitions` and multiplying KiB by 1024. These are size checks, never write targets.

| Partition | Bytes | Treatment |
| --- | ---: | --- |
| boot | 61,865,984 | Size limit for the proposed normal image. Archive the original privately. No spare slot. |
| recovery | 71,106,560 | Preserve Samsung recovery. |
| dtbo | 8,388,608 | Compare overlays offline. |
| vbmeta, vbmeta_samsung | 65,536 each | Inspect verification chains offline. |
| super | 6,644,826,112 | No Linux dependency. Leave untouched. |
| userdata | 55,998,152,704 | Encrypted. Exclude from Linux mounts, along with metadata, EFS and other internal partitions. |

**Data risk remains even with an unlocked bootloader.** [Android's boot flow](https://source.android.com/docs/security/features/verifiedboot/boot-flow) explains the orange state. It does not guarantee that Samsung will accept an altered image. [Samsung documents](https://docs.samsungknox.com/admin/fundamentals/whitepaper/samsung-knox-mobile-security/system-security/hw-backed-security/) that an unsigned kernel can permanently trip the Knox Warranty Bit and make device-bound data inaccessible. The reported zero is a property reading. Restoring stock software cannot reverse a tripped fuse.

## Evidence for the design

[PhoneKit's SM-G715FN test record](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/docs/verification/M0.md) reports native Linux PID 1, framebuffer output and touch on this model. Its [device record](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/devices/samsung-xcoverpro/device.yaml) describes a recovery image and different verification metadata. Use the hardware findings only. The recovery image exceeds the normal boot partition's capacity and the documented procedure violates the power rules.

Use the [pinned XCover Pro kernel](KERNEL-RESEARCH.md) to bring up Linux drivers. Treat the [other Exynos 9611 ports](KERNEL-RESEARCH.md#alternatives-and-limits) as references only. The [tablet's default root](https://github.com/Fabio-San/gta4xlwifi-mainline-pmos/blob/340ed6ddda4ae9b85b366b1f0cecd5b20ee45e7e/README.md) names the same block node as this phone's userdata.

No UEFI or kexec dependency is assumed. Download Mode is a transfer interface. It does not establish a way to start Linux.

Heimdall 2.2.2 help describes remaining in Download Mode after a transfer with automatic reboot suppressed. It lists no command to start an arbitrary kernel in RAM or enter UEFI. A [report covering this exact build](https://community.e.foundation/t/how-i-prepared-a-samsung-xcover-pro-for-flashing-e-os-gsi/69332) and the [XCover Pro maintainer's installation notes](https://github.com/MrCloudy2/android_device_samsung_xcoverpro) rely on modes or controls excluded here. Neither verifies button-free control after an early failure.

## Build and validation status

- The [kernel research](KERNEL-RESEARCH.md) identifies the Exynos UFS binding and a ramdisk delivery risk. Check for `skip_initramfs`, `rdinit=` and vendor-specific arguments in any verified stock boot path.
- The [SM-G715FN community release](https://github.com/MrCloudy2/android_device_samsung_xcoverpro/releases/tag/lineage-24.0-20261102) supplies a normal boot reference. The two ZIP members inspected were `boot.img` (SHA-256 `b1d6e2937e0589a343fa8b05806fb8804856e7fcfe2c92f00b307281ece29fb9`) and `dtbo.img` (SHA-256 `9dcfd9bff53fc6199a2b508a4cca96062146f4b895eaa1dc61a7467f87d32279`). These are community artifacts, distinct from the installed Samsung build.
- The reference normal boot header is v2 with 2048-byte pages, an uncompressed ARM64 Image, gzip ramdisk and DTB table. The full Ubuntu prototype uses XZ with CRC32 to fit Ubuntu. The kernel has built-in XZ decoding. Whether the loader passes this larger archive intact is unknown. The header addresses for the kernel and ramdisk overlap if interpreted as literal load ranges, even for the community image. Verify relocation before hardware use.
- The rebuilt base table and each of the four overlay payloads match the reference. The local table builder adds four alignment bytes before the second overlay. Revision 4 and index 2 correspond to overlay 03 in this layout. The stock comparison confirms those same four revision ranges and payloads. The stock base table differs.
- The host build intentionally omits AVB metadata and makes no changes to vbmeta. See the [stock comparison](STOCK-CHECK.md) for verified fields, AVB checks and outstanding questions. [Samsung's source portal](https://opensource.samsung.com/uploadSearch?searchValue=SM-G715FN) did not provide a verified match during research.

## Hardware safety and remaining work

**Physical boot remains blocked.** The owner reports that all data is backed up. The backup contents and ability to restore them have not been independently checked. The four original firmware ZIPs passed a fresh read and matched the recorded TAR hashes. Restoring the phone after an early boot failure is a separate unresolved issue.

Use the compact image for further host testing. Its compressed ramdisk fits the [static device tree range](STOCK-CHECK.md#ramdisk-delivery). The next evidence needed is the effective boot arguments and ramdisk bounds passed by this firmware, plus a verified button-free way to regain control if Linux never starts.

- Document an exact-model, exact-build Linux startup and recovery path compatible with [AGENTS.md](AGENTS.md), including failures before a screen, ADB or userspace exists. Neither Android nor Linux nor recovery is an allowed reboot target. No verified UEFI transition exists. Entering Download Mode without a verified way to retain or regain control would strand the experiment.
- Account for kernel panic, watchdog, installer defaults, timeouts and cleanup paths. Require safe button-free control throughout. RAM diagnostics cannot recover a failure before PID 1 starts.
- The [offline mode check](scripts/mode_gate.py) and [mock tests](scripts/test-mode-gate.py) reject invalid requests, wrong or multiple devices, offline or unauthorized ADB, unverified UEFI and implicit restarts. They also cover an already-correct mode and detection timeouts with no retries. There is no live transition transport. The separate [read-only inventory](scripts/boot_inventory.py) shares the USB target checks.
- Require verified off-device backups including protected data, matching restoration files, an independently demonstrated restoration plan compatible with the power rules, and explicit authorization for any storage or boot-chain change. A backup cannot reverse Knox damage.

Before considering hardware use, verify the remaining trust chain, loader behavior and a permitted control path. The host build disables two debug reset settings and uses a zero panic timeout. The [software watchdog](KERNEL-RESEARCH.md#early-linux-diagnostics-and-safety) can still request a restart if armed. Other watchdog and power management paths need review. Keep the physical device unchanged. USB diagnostics, charging and thermal protection, display, touch, modem, connectivity and persistent storage under native Linux all remain untested.

The last confirmed device state was Samsung Android 13, authorized ADB, USB power and 87% battery. No phone reboot, storage write or Linux boot was attempted.
