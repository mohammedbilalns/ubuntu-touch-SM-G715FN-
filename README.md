# Native Ubuntu on the Galaxy XCover Pro

**Ubuntu 22.04.5 ARM64 boots in QEMU. Handset boot remains unverified.** This workspace builds an experimental SM-G715FN Linux image for internal storage. No SD card, Android userspace or external disk is needed for the self-contained variant.

**Do not flash the output.** The last confirmed device state was Samsung Android 13. The [project rules](AGENTS.md) prohibit a normal reboot. There is no verified button-free path to start Linux or recover from an early failure. The image has no stock signature or AVB footer. [Boot research](LINUX-BOOT-PLAN.md) covers the unresolved loader addresses, ramdisk delivery, firmware, Knox and data risks.

## Stock firmware

The [stock comparison](STOCK-CHECK.md) confirms the installed kernel configuration, header geometry, overlay payloads and six partition capacities. The compact build retains the exact Samsung base device tree table and fits within the measured stock ramdisk size. Both Linux images are unsigned. The comparison scripts work entirely offline.

## Read-only boot inventory

`./scripts/boot_inventory.py` defaults to a dry run. The explicit `--read-only` mode accepts one authorized SM-G715FN over USB, checks the Android 13 build and USB power, and prints selected properties and redacted startup details. Add `--properties-only` to skip kernel files. Missing or inaccessible values remain unknown. No raw kernel arguments or serial numbers are printed. Builds and tests never call live ADB.

See the [last handset inventory](LINUX-BOOT-PLAN.md#read-only-inventory-from-2026-12-28) for results and limits.

## Run the full Ubuntu build

From this workspace, run one command at a time. The first starts Ubuntu directly from the same compressed initramfs used in the handset prototype. The second starts it from a virtual UFS disk.

```sh
./scripts/vm.sh embedded
./scripts/vm.sh ubuntu
```

Both use an isolated QEMU ARM64 virt machine with a Debian 6.12.117 kernel, no network and no phone access. At the Bash prompt try `uname -m`, `cat /etc/os-release` and `cat /proc/mounts`. The console is root inside the VM only. End the host emulator process from a separate terminal when done. For an automated test that closes its own emulator, use `./scripts/test-vm.py`.

## Compact startup test

Run `./scripts/vm.sh compact` to try the smaller image in QEMU. It contains a static [Linux PID 1](linux/compact-init.c) and just enough of Ubuntu Base for Dash, `uname` and `cat`. The shell is available only on the QEMU virt device tree. With any other identification, PID 1 looks for the expected UFS controller in sysfs, attempts a framebuffer status display and stays in RAM. It opens no disks and starts no USB service.

To reproduce the packaging and tests, complete the host build below and the [offline stock comparison](STOCK-CHECK.md#repeat-the-offline-comparison) first. Keep the package private because it includes Samsung firmware data.

```sh
set -e
./scripts/compact.sh
./scripts/package-compact.sh
./scripts/test-compact.py
```

The test unpacks the package, checks its contents against the local kernel, ramdisk and Samsung image, and rejects a temporary copy with a changed device tree. It boots the extracted ramdisk twice with the Debian emulator kernel. One guest checks the shell, virtual mounts, in-memory rendering and PID 1 after shell exit. The second uses a test device tree and checks that missing storage and display leave diagnostics running without a shell. Neither guest runs the Exynos kernel or the Samsung bootloader.

## What was built and tested

| Output | Result on 2026-12-28 |
| --- | --- |
| `out/obj/arch/arm64/boot/Image` | Compiled 4.14.357 ARM64 Exynos kernel with built-in UFS and ext4. 36,175,904 bytes. |
| `out/compact.cpio.gz` | Minimal Ubuntu tools and static init. 1,217,275 bytes. Both QEMU cases passed. |
| `private/stock/compact.host-only.img` | Unsigned v2 layout with stock base DTB. 37,535,744 bytes. Repeated builds produced identical SHA-256 hashes. |
| `out/embedded.cpio.xz` | Ubuntu Base with Linux PID 1 and a framebuffer status program. 17,560,576 bytes. Guest shell and in-memory rendering passed in QEMU. |
| `out/xcoverpro.host-only.img` | Unsigned header v2 layout prototype, 53,876,736 of 61,865,984 bytes. Repackaging produced the same digest. Unpacking recovered the exact kernel, ramdisk and DTB. |
| `out/overlays.table` | Four board-specific overlays for offline comparison. Each merged with the base tree and matched its reference payload. |
| `out/ufs.raw` and `out/vm.cpio.gz` | VM-only GPT disk and initramfs. Ubuntu reached an interactive shell from read-only ext4. Absent disk and bad digest both stayed in RAM. The disk hash stayed unchanged. |
| `out/ram.cpio.gz` | Minimal diagnostic image. With no root profile it stayed in RAM. |

Both handset prototypes would run in RAM and attempt to display status on the known 1080 × 2340 framebuffer. No persistent filesystem, phone shell, touchscreen UI or mobile desktop is enabled. A physical framebuffer and early USB control need separate verification. QEMU's PCI UFS emulation exercises storage discovery and handoff. It cannot test the Exynos controller or Samsung bootloader.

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
