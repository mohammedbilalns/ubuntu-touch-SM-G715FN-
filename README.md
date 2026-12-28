# Native Ubuntu on the Galaxy XCover Pro

**Native ARM64 Linux 4.14.357 executes PID 1 directly from a verified `6.19 GiB` persistent `ext4` rootfs on internal UFS with a full `1080 × 2340` touch UI on the physical Galaxy XCover Pro SM-G715FN (2026-12-28).** Trials 4–17 (`AVB0`/`AVBf` `Algorithm: NONE` + `SEANDROIDENFORCE`, stock `vbmeta` untouched) confirmed USB CDC ACM (`0525:a4a7`, `/dev/ttyACM0`), live read-only `diag` telemetry (`INITRD` relocated to `0x89000000`, `UFS_CTRL=present`, `3.47 GiB` RAM, double-buffered `fb0`, `battery`, `wlan0`, `rmnet0`–`rmnet7`), button-free `reboot-download` (`sec_reboot("download")`), ABGR color-accurate Notes/Settings/System touch UI with punch-hole-safe clock and live battery/`--sync-time`, working NT36672A touch input, verified read-only `1 MiB`-shifted `SUPER` (`sda25`) mount (`/dev/loop0`, `SUPER_STATUS=verified-ro(sda25)`), and live `chroot`/`execv` handoff of PID 1 into `/mnt/super/usr/sbin/mobile-fbdev` (`Ubuntu 22.04.5 LTS (SUPER)`).

**Experimental image.** All prior trial and restore authorizations have been used. See [device operation limits](AGENTS.md) and [Trial 26](LINUX-BOOT-PLAN.md#twenty-sixth-physical-boot-trial--persistent-writable-56-gib-super-full-x11-desktop-and-thermal-telemetry-2026-12-29) before any device operation. The phone is running native Linux from **persistent writable `SUPER`** (`sda25`, `1 MiB` offset, `6.1G` total / `5.6G` free before desktop install, `BOOT` `ac6c4550…`) with working composite USB serial (`0525:a4aa`, `/dev/ttyACM0`), **USB RNDIS IPv4** (`10.15.19.82/24`, `0.505 ms` RTT), **key-only `dropbear` SSH** (`root@10.15.19.82:22`, auto `PATH`), **native dual-band `wlan0` Wi-Fi with live internet and `apt`** (`3.38 MB/s`), and a **2× HiDPI X11 desktop** (`Xvfb` + `openbox` + `lxterminal` + `pcmanfm` + `onboard` via `linux/x11-fbdev.c`), plus verified **native SCSC Bluetooth HCI** (`mx140_bt.hcf`, `HCI_Reset` status `0x00` via `linux/bt-probe.c`). After a full stock restore, Samsung requires an internet check-in before *OEM unlocking* reappears and Download Mode accepts custom `BOOT` images.

**PID 1 executing from read-only `SUPER`.** `/mnt/super` (`6,643,777,536` B `ext4`, `Ubuntu 22.04.5 LTS`, `/usr/sbin/mobile-fbdev`, `/usr/sbin/usb-diag`) runs PID 1 via `/dev/loop0` (`lo_offset=1048576`) while the RAM `usb-diag` child keeps `diag` and button-free `reboot-download` alive. `CACHE`, `USERDATA`, `METADATA`, `DTBO`, `RECOVERY`, `VBMETA`, and `PIT` remain untouched. See [CONNECTIVITY-PLAN.md](CONNECTIVITY-PLAN.md) for the next USB NCM and Wi-Fi bring-up steps.

## Stock firmware

The [stock comparison](STOCK-CHECK.md) confirms the installed kernel configuration, header geometry, overlay payloads and six partition capacities. The compact build retains the exact Samsung base device tree table and fits within the measured stock ramdisk size. Both Linux images are unsigned. The [CSC checks](STOCK-CHECK.md#csc-integrity-and-handset-checks) isolated both mismatches to the first 256 bytes. Both in-memory comparisons passed using the original signed metadata. The [four original logical partitions](STOCK-CHECK.md#logical-partitions-and-signed-chain) also passed. The original trial image passed a separate read-only USB checksum and decompression test under Android. The Linux screen did not appear during the [physical trial](LINUX-BOOT-PLAN.md#physical-boot-trial).

See the [three-way bootloader comparison](STOCK-CHECK.md#samsung-bootloader-compatibility) for the stock, community and compact Linux images. The offline check measures compatibility of the image layout only.

## Read-only boot inventory

`./scripts/boot_inventory.py` defaults to a dry run. The explicit `--read-only` mode accepts one authorized SM-G715FN over USB, checks the Android 13 build and USB power, and prints selected properties and redacted startup details. Add `--properties-only` to skip kernel files. Missing or inaccessible values remain unknown. The inventory checks the same USB port and serial at both ends of the read. It reports allowlisted boot reason categories only. No raw kernel arguments or serial numbers are printed. Builds and tests never call live ADB.

The standard read includes selected Samsung boot timings in milliseconds. With explicit authorization for a read-only inspection, `./scripts/boot_inventory.py --read-only --recovery-evidence` also checks only the Android diagnostic tags `SYSTEM_RECOVERY_LOG` and `SYSTEM_RECOVERY_KMSG`. The result includes entry counts and fixed marker names. It does not print or save log text. A missing marker does not exclude a failure, especially if newer records replaced the original. See the [stock startup investigation](LINUX-BOOT-PLAN.md#stock-startup-timing-and-recovery-records).

The [post-restore inventory](LINUX-BOOT-PLAN.md#post-restore-inventory-and-rollback-review) confirmed Android startup over authorized USB ADB. The phone now reports a Knox warranty bit of 1, up from 0 in the [pre-trial baseline](LINUX-BOOT-PLAN.md#read-only-inventory-from-2026-12-28). The surviving recovery records cover the restore and do not explain the failed BOOT-only rollbacks.

## Write a note in QEMU

Run `./scripts/vm.sh mobile` with the built image. Select **Notes**, type with the on-screen or desktop keyboard, and tap **Done**. Tap a list item to reopen it and tap text to position the cursor. The bottom bar returns home. **Settings** changes note size and the UTC clock format. **System** shows guest information.

**Closing the window clears all notes and settings.** There are six slots of 1,024 ASCII characters each. The guest keeps edits in RAM immediately. Leaving a blank page discards it. Use the arrows above the keyboard to move through long notes.

To build from scratch, use the host tools below plus AArch64 GCC with static libc, Python 3 with Pillow and Tk, and Noto Sans Regular and Bold under `/usr/share/fonts/noto/`. Use a QEMU build with virtio serial support. The interactive window needs a graphical desktop. The test runs headless.

```sh
./scripts/fetch.sh vm
./scripts/mobile.sh
./scripts/test-mobile.py
./scripts/vm.sh mobile
```

Run `./scripts/test-mobile-bounds.sh` separately with a host C compiler and AddressSanitizer and UndefinedBehaviorSanitizer to test maximum-length edits and pagination.

The [ARM64 program](linux/mobile.c) draws the 540 × 1170 RGB surface, handles input and manages notes inside Ubuntu Base. The [desktop viewer](scripts/mobile.py) scales frames and sends events over a private QEMU virtio serial port. There is no guest disk, network, phone connection or shell. Running the test with `--screenshots` captures only its synthetic guest session in `out/mobile-preview/`. The VM-only `out/mobile.cpio.gz` is separate from both handset prototypes. This test cannot validate Samsung display, touch or boot support.

## Run the full Ubuntu build

From this workspace, run one command at a time. The first starts Ubuntu directly from the same compressed initramfs used in the handset prototype. The second starts it from a virtual UFS disk.

```sh
./scripts/vm.sh embedded
./scripts/vm.sh ubuntu
```

Both use an isolated QEMU ARM64 virt machine with a Debian 6.12.117 kernel, no network and no phone access. At the Bash prompt try `uname -m`, `cat /etc/os-release` and `cat /proc/mounts`. The console is root inside the VM only. End the host emulator process from a separate terminal when done. For an automated test that closes its own emulator, use `./scripts/test-vm.py`.

## Compact startup test

Run `./scripts/vm.sh compact` to try the smaller image in QEMU. It contains a static [Linux PID 1](linux/compact-init.c) and just enough of Ubuntu Base for Dash, `uname` and `cat`. The shell is available only on the QEMU virt device tree. With any other identification, PID 1 looks for the expected UFS controller in sysfs, attempts a framebuffer status display and stays in RAM. It opens no disks.

The updated compact init unblanks the display, reapplies the validated framebuffer mode before presentation, preserves `errno`, and returns distinct failure codes (`1`–`7`) logged as `COMPACT_NO_DISPLAY rc=… errno=…`. Run `./scripts/test-boot-status.sh` to exercise the skipped-frame case with a simulated display. On the model string from the stock revision 4 tree, a child process also sets `MaxPower=500`, logs exact failing step/`errno` (and available `/sys/class/udc` entries if `13200000.dwc3` is missing after 10 s), and attempts to advertise a Linux USB serial device named `XCover Pro Linux PID 1` before waiting for the display. It exposes no shell, ADB, storage or command handler. Physical `13200000.dwc3` dual-role behavior remains unverified.

When the model string matches the stock revision 4 tree, the compact image attempts to show status as soon as the framebuffer is available, independently of UFS. It then looks for the I²C `sec_touchscreen` device for up to ten seconds. Tap **Touch test** to place a marker and see pixel coordinates, then **Back to status** to return. If input is unavailable or loses synchronization, the screen stays on static diagnostics. The [driver patch](patches/touch-preserve-firmware.patch) removes the automatic firmware update from touchscreen probe. Hardware input and display are unverified.

The packager (`scripts/package-compact.sh`) now sets `--os_version 13.0.0 --os_patch_level 2024-02 --cmdline loop.max_part=7`, appends `SEANDROIDENFORCE`, and pads to `61,865,984` bytes with a deterministic unsigned `AVB0` (`Algorithm: NONE`) + `AVBf` footer so no stale stock footer remains pointing into the kernel. `vbmeta` is untouched.

To reproduce the packaging and tests, complete the host build below and the [offline stock comparison](STOCK-CHECK.md#repeat-the-offline-comparison) first. Keep the package private because it includes Samsung firmware data.

```sh
set -e
./scripts/test-boot-status.sh
./scripts/compact.sh
./scripts/package-compact.sh
./scripts/test-compact.py
```

Run `./scripts/check_compact.py` separately to check against the pinned Samsung metadata. **Exit 2** means the candidate passed the local checks but failed the stock BOOT descriptor. The emulator tests report this mismatch and can still exercise the ramdisk. No exit code authorizes a transfer.

The test unpacks the package, checks its contents against the local kernel, ramdisk and Samsung image, and rejects a temporary copy with a changed device tree. It boots the extracted ramdisk twice with the Debian emulator kernel. One guest checks the shell, virtual mounts, in-memory rendering and PID 1 after shell exit. The second uses a test device tree and checks that missing storage and display leave diagnostics running without a shell. Neither guest runs the Exynos kernel or the Samsung bootloader.

### Check packaging and simulate stock restoration

After the compact build, use the pinned [community reference](STOCK-CHECK.md#samsung-bootloader-compatibility) at `out/reference/boot.img` for the first two checks. The last two tests only need the local stock and compact build inputs. Install OpenSSL, `avbtool` and `unpack_bootimg` on the host.

```sh
set -e
./scripts/boot_compat.py >out/boot-compat.log
./scripts/test-boot-compat.py
./scripts/test-package.py >out/package-test.log
./scripts/test-restore.py >out/restore-test.log
```

The [packaging and restoration tests](STOCK-CHECK.md#packaging-and-host-restoration-tests) use disposable host files. No signing key or signed Linux image is retained. These checks leave the phone untouched.

### Test the compact ramdisk with the 4.14 kernel source

After the compact test, build a separate QEMU kernel from the same pinned source tree as the phone kernel. Allow roughly 2 GiB of extra disk space for sources and build objects.

```sh
set -e
./scripts/kernel-virt.sh
./scripts/test-compact.py --vendor-virt
```

The [VM configuration](configs/qemu-4.14.config) uses the ARM PL011 console and excludes Exynos hardware. The [VM-only patch](patches/qemu-4.14.patch) deals with missing vendor dependencies when those features are absent. The build compares the initramfs loader, kernel init, early device tree parser and ARM64 memory setup source files with the handset tree. The test checks shared kernel settings and runs the compact archive both as packaged and padded with zeros to the [static initrd span](STOCK-CHECK.md#ramdisk-delivery). QEMU assigns its own memory addresses. The padded input exists only for the duration of the test.

The [USB build fixes](patches/qemu-usb.patch) apply only to the virtual kernel. The headless test uses `dummy_udc.0` and the in-guest dummy host controller. It requires the product name and the host driver’s `ttyACM0` probe as well as the gadget bind. The Debian guest tests the unavailable-USB path. A separate guest with the stock model string and no Exynos controller must leave the dummy controller alone, report unavailable USB and display, and stay in RAM. None of these cases uses host USB passthrough.

The VM log reports missing CPU topology and cache information and a disabled Spectre v2 mitigation in this minimal test configuration. Use it only for isolated offline tests of trusted local inputs. Results are in `out/virt-tests.log` and `out/compact-4.14-*.log`.

The virtual kernel stays in `out/virt-obj/`. The phone packaging scripts use `out/obj/`. This test cannot verify the Samsung bootloader, the handset kernel binary, the Exynos drivers or physical boot safety.

## What was built and tested

| Output | Result on 2026-12-28 |
| --- | --- |
| `out/obj/arch/arm64/boot/Image` | Compiled 4.14.357 ARM64 Exynos kernel with built-in UFS and ext4. 36,175,904 bytes. |
| `out/compact.cpio.gz` | Minimal Ubuntu tools and static init with USB/display failure diagnostics. 1,220,534 bytes. Both Debian QEMU cases passed. |
| `out/virt-obj/arch/arm64/boot/Image` | QEMU-only 4.14.357 kernel, 3,231,768 bytes. The original and padded archives reached the Ubuntu shell. The missing-device test enumerated `ttyACM0` and stayed in RAM without a shell (`COMPACT_NO_DISPLAY rc=1 errno=2`). |
| `private/stock/compact.host-only.img` | v2 layout with stock base DTB, `13.0.0`/`2024-02`, `loop.max_part=7`, `SEANDROIDENFORCE` and unsigned `AVB0`/`AVBf` footer. 61,865,984 bytes (37,537,808 payload). Repeated builds produced identical SHA-256 (`b7f9a212c9a81456dd1aabffae876be2fc4f264a4fb7816736efbcb2d3cd4a69`). |
| `out/embedded.cpio.xz` | Ubuntu Base with Linux PID 1 and a framebuffer status program. 17,560,268 bytes. Guest shell and in-memory rendering passed in QEMU. |
| `out/xcoverpro.host-only.img` | Unsigned header v2 layout prototype, 53,876,736 of 61,865,984 bytes. Repackaging produced the same digest. Unpacking recovered the exact kernel, ramdisk and DTB. |
| `out/overlays.table` | Four board-specific overlays for offline comparison. Each merged with the base tree and matched its reference payload. |
| `out/ufs.raw` and `out/vm.cpio.gz` | VM-only GPT disk and initramfs. Ubuntu reached an interactive shell from read-only ext4. Absent disk and bad digest both stayed in RAM. The disk hash stayed unchanged. |
| `out/ram.cpio.gz` | Minimal diagnostic image. With no root profile it stayed in RAM. |

Both handset prototypes would run in RAM and attempt to display status on the known 1080 × 2340 framebuffer. Only the compact prototype includes the interactive touch test. Neither has a persistent filesystem, phone shell or Ubuntu Touch mobile desktop. A physical framebuffer and early USB control need separate verification. QEMU's PCI UFS emulation exercises storage discovery and handoff. It cannot test the Exynos controller or Samsung bootloader.

The [watchdog patch](patches/watchdog-disabled.patch) resolves two vendor calls left undefined when debug watchdog reset is disabled. Those calls return an unsupported-operation error. This host build disables the two debug reset settings and sets panic timeout to zero. This does not establish safe behavior on hardware. The vendor build also reported that it skipped bpfilter.

## Rebuild on the host

Use an unprivileged Linux shell. The tested x86-64 Arch environment has Bash, Python 3.11+, Git, curl, GNU build tools, LLVM/Clang/LLD 23.1.7, AArch64 GCC with static libc, flex, bison, bc, OpenSSL development files, libelf, dtc, Android image tools, fd, tar, bsdtar, cpio, gzip, xz, fakeroot, e2fsprogs, util-linux with `sfdisk --sector-size` and QEMU 11.2 with UFS. On matching Arch systems, `./scripts/fetch.sh arch-tools` extracts the pinned LLD and QEMU packages locally if needed. Their shared library dependencies must be present. No sudo is used.

```sh
set -e
./scripts/fetch.sh vm
./scripts/fetch.sh kernel
./scripts/rootfs.sh
./scripts/ramdisks.sh
./scripts/embedded.sh
./scripts/test-vm.py
./scripts/test-mode-gate.py
./scripts/test-boot-inventory.py
./scripts/kernel.sh
./scripts/package.sh
./scripts/validate.py
```

The [input pins](inputs.sha256) check downloaded files. The kernel source is extracted under `out/kernel` and patched in place. Build objects stay in `out/obj`. Set `JOBS` to change the default six compile jobs. Regenerate the VM ramdisk whenever the filesystem changes because it embeds that filesystem's digest. The ext4 and GPT builders allocate fresh identifiers. The recorded disk hash is specific to this build.

Generated files are ignored by Git. Inspect `out/test-*.log`, `out/all-tests.log`, `out/validation.log`, `out/compact-tests.log`, `out/SHA256SUMS` and `out/compact.SHA256SUMS` for this run. The [kernel research](KERNEL-RESEARCH.md) and [resource list](resources.md) explain the source choices.
