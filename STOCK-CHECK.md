# SM-G715FN stock firmware comparison

**The package identifiers match the installed build. Two CSC images differ from the signed filesystem data only within the first 256 bytes.** These offline comparisons did not access phone partitions. Both [physical trials and stock rollbacks](LINUX-BOOT-PLAN.md#second-physical-boot-trial) wrote only BOOT.

## Inputs and checks

The AP, BL and CP archives identify build `G715FNXXSDFXA1`. The CSC archive identifies `OJM_G715FNOJMDFXA1`. All four report Samsung build ID `76687873`. The OJM version agrees with the [XSG listing](https://samfw.com/firmware/SM-G715FN/XSG/G715FNXXSDFXA1). OJM alone does not establish the phone's active sales code. The earlier ADB reading supplied XSG.

- Firmware member CRC and Samsung TAR MD5 passed for all four packages. These detect file corruption. They cannot independently authenticate the source.
- The AP kernel is `4.14.113-27176471`. Its decompressed configuration hash matches the previous read-only inventory exactly.
- The CSC archive's offline PIT records agree with the recorded capacities for boot, recovery, DTBO, vbmeta, vbmeta_samsung and super. No PIT was requested from the phone.
- AP and BL contain identical vbmeta files. Stock boot, recovery and DTBO each passed `avbtool verify_image` with the embedded public key. The three direct hashes in BL vbmeta match the stock boot, bootloader and cm payloads.
- All four logical partitions passed verification. The top-level chain passed with temporary CSC comparisons, using embedded keys. Independent trust anchors, rollback counters and as-supplied CSC verification remain unresolved. HOME_CSC was absent during this run. It is optional for boot analysis.

## CSC integrity and handset checks

The downloaded OJM CSC contains `prism.img.lz4` and `optics.img.lz4`. Both original images passed embedded metadata signature checks. Their contents failed `avbtool verify_image` in both sparse and expanded forms. `veritysetup verify` also reported a data verification failure at position zero.

| Local image | Data blocks checked | Mismatching blocks | Byte differences from FEC reference | Full comparison with original AVB metadata |
| --- | ---: | --- | --- | --- |
| prism | 138,558 | Block 0 only | 256 within offsets 0–255 | Passed both verifiers |
| optics | 5,019 | Block 0 only | 254 within offsets 0–255 | Passed both verifiers |

The [diagnostic](scripts/csc_integrity.py) uses [dm-verity forward error correction](https://docs.kernel.org/admin-guide/device-mapper/verity.html#forward-error-correction) to reconstruct a reference for block zero in RAM using the parity included in each image. It requires a match outside the observed prefix. The original Samsung `SignerVer02` marker at offset 768, filesystem superblock, hash tree and AVB metadata remain identical. Both verifiers checked the entire protected data area with the reference block. Read-only `e2fsck -fn` also passed on both unmodified expanded files.

This pattern is consistent with a packaging difference in the reserved area before the filesystem. The exact origin of the prefix is unconfirmed. No image was repaired for flashing. The original package remains unchanged. Downloading the identical bytes again will give the same result. There is no evidence here of damage to the installed phone partitions. Keep the original firmware and exclude both regional images from a Linux boot experiment.

The [Android Verified Boot metadata digest](https://android.googlesource.com/platform/external/avb/+/master/README.md#the-vbmeta-digest) computed over the local top-level and chained metadata matched `ro.boot.vbmeta.digest` on the phone. This checks metadata only. It does not authenticate the Linux kernel or establish that the firmware package can restore the device.

Before the trial, on the authorized Android 13 handset, Toybox hashed the 37,535,744-byte compact boot image over standard input. The result matched the host SHA-256. Toybox also decompressed the 1,217,275-byte gzip archive. All 2,600,960 returned bytes matched the host expansion. This tested ADB transfer and Android userspace decompression. No Linux code from the image executed. The [second physical trial](LINUX-BOOT-PLAN.md#second-physical-boot-trial) used a different ramdisk and returned to recovery without a Linux USB indication.

To reproduce the offline CSC checks after `stock.py`, run `./scripts/check-csc.py` with `simg2img`, `avbtool` and `veritysetup` installed. It retains the sparse images privately for metadata comparison. Exit code 2 means the originals failed even though the temporary comparisons passed. The comparisons are sealed, exist only in RAM and are discarded. See `out/csc-diagnostics.log` for the results. Run `./scripts/test-csc-integrity.py` to check that the original stays unchanged and unrelated damage is still rejected. The independent [handset check](scripts/check_handset.py) defaults to a dry run. It requires the compact validator output and the local metadata chain. Its explicit `--read-only` mode uses ADB and cannot transition or flash the phone.

## Logical partitions and signed chain

The [host super check](scripts/check-super.py) read the AP TAR identified by the recorded SHA-256 and streamed its sparse super image. The partition layout came from the local LP metadata. All four original logical partitions passed `avbtool verify_image` against `vbmeta_samsung.img`.

| Logical partition | Protected data bytes | Verification |
| --- | ---: | --- |
| system | 4,464,447,488 | Passed |
| vendor | 546,893,824 | Passed |
| product | 1,237,614,592 | Passed |
| odm | 4,194,304 | Passed |

The separate top-level check used `avbtool verify_image --follow_chain_partitions` with the stock boot, bootloader, cm, recovery, DTBO and logical images. Only the two CSC images used the sealed comparison views described above. All signed descriptors passed in that comparison. This establishes internal consistency against the supplied metadata, without proving that every original image is accepted by the device. It does not check the phone's rollback counters, demonstrate a restoration or authorize a flash.

To reproduce, run `./scripts/check-super.py` after the CSC diagnostic has saved the original sparse inputs. Allow 7.2 GiB free space and use Linux with `lpdump`, GNU tar, LZ4, `simg2img` and `avbtool`. The script removes temporary partition copies on exit. Run `./scripts/test-super.py` for synthetic parser tests. The recorded logs are `out/super-check.log` and `out/stock-chain.log`.

## Boot layout

| Field | Samsung normal boot | Compact Linux | Full Ubuntu Base |
| --- | --- | --- | --- |
| Header and page | v2, 2,048 bytes | Same | Same |
| OS/patch and cmdline | `13.0.0` / `2024-02`, `androidboot.selinux=permissive ... loop.max_part=7` | `13.0.0` / `2024-02`, `loop.max_part=7` | Unset, empty |
| Kernel | ARM64, 30,029,836 bytes | ARM64, 36,175,904 bytes | Same as compact |
| Ramdisk | gzip, 1,476,303 bytes | gzip, 1,220,534 bytes | XZ, 17,560,268 bytes |
| Base DTB table | 135,256 bytes | Exact stock bytes | 135,168 bytes including padding |
| DTB custom fields | `0`, `0x000000ff` | Same as stock | `0`, `0xff000000` |
| Boot metadata | `SEANDROIDENFORCE` + `SignerVer02` + signed AVB (`SHA256_RSA4096`) | `SEANDROIDENFORCE` + unsigned AVB (`NONE`) | Unsigned |
| File length | 61,865,984 bytes including padding | 61,865,984 bytes (37,537,808 payload) | 53,876,736 bytes |

The [compact startup test](README.md#compact-startup-test) uses a small subset of Ubuntu Base. Its gzip archive is 17.3% smaller than stock and expands to 2,600,960 bytes versus 3,250,944 for stock. These are comparison budgets. The actual loader limits remain unknown. The [validator](scripts/check_compact.py) checks the recovered DTB bytes against the pinned normal boot image and checks the static ARM64 init. Both Linux validators compare the configuration embedded in the packaged kernel with the generated configuration.

The header load addresses agree. A literal interpretation would place the ramdisk inside the kernel address range even for stock. These fields alone cannot prove how the bootloader places either payload. The full Ubuntu ramdisk is about 11.9 times larger than the normal stock ramdisk. It is also larger than the stock recovery ramdisk of 14,003,395 bytes. Both stock ramdisks use gzip.

All four individual overlay payloads and revision ranges match. The third overlay covers board revision 4 and agrees with the reported index 2. Applying it to both base trees produces the same Exynos UFS binding and `root=/dev/ram0` hint. The decompiled community and stock base trees differ in Android vbmeta and fstab properties, including a disabled vendor mount. Only the full Ubuntu prototype uses the community base table with different custom fields. Neither the command line in the header nor the device tree proves the effective runtime arguments.

**The physical trial did not confirm Linux startup.** A direct check of the signed boot descriptor matched the stock boot payload and rejected both local Linux prototypes. This is expected for a different kernel and does not predict what the unlocked loader will do. The signed stock metadata describes the stock boot payload. It does not authenticate our Linux image. The device's handling of the changed ramdisk, DTB metadata and early failure paths remains unverified. The [one-time trial approvals](AGENTS.md#one-time-boot-trial) have expired. The owner verified the backup and reported a route back to Download Mode using volume buttons and USB. See the [physical preflight](LINUX-BOOT-PLAN.md#physical-boot-preflight).

## Samsung bootloader compatibility

**The compact prototype passes the offline layout comparison. Bootloader acceptance is unknown.** Run `./scripts/boot_compat.py` and `./scripts/test-boot-compat.py` after the compact package check. The local [XCover Pro community release](https://github.com/MrCloudy2/android_device_samsung_xcoverpro/releases/tag/lineage-24.0-20261102) reference must be present at `out/reference/boot.img`. The script checks its pinned digest and the stock digest. See `out/boot-compat.log`.

| Property | Samsung normal boot | Community normal boot | Compact Linux |
| --- | ---: | ---: | ---: |
| File length in bytes | 61,865,984 | 61,865,984 | 61,865,984 |
| ARM64 effective image size in bytes | 42,098,688 | 46,665,728 | 46,665,728 |
| Gzip ramdisk bytes | 1,476,303 | 1,607,940 | 1,220,534 |
| AVB footer algorithm | SHA256_RSA4096 | NONE | NONE |

All three normal boot containers have the same v2 header load fields and page size. Their ARM64 headers specify the same text offset and flags. The community and compact kernel binaries differ. Their embedded configurations differ only in panic timeout and the two debug snapshot reset settings. The [ARM64 boot protocol](https://docs.kernel.org/arch/arm64/booting.html) requires a 2 MiB aligned base and space for the effective image. Direct use of the header addresses fails the alignment and overlap checks for all three images, including Samsung's own image. This observation cannot identify the actual runtime placement.

The community release documents a different verified boot configuration. [PhoneKit's test](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/docs/verification/M0.md) used recovery. Neither establishes acceptance of the local normal boot image under the installed stock metadata. The mismatch with the signed stock boot descriptor is expected. The unlocked state alone cannot predict Samsung's response.

The [physical BOOT trial](LINUX-BOOT-PLAN.md#physical-boot-trial) reached the Samsung unofficial-software warning. The transfer succeeded but the warning does not establish that the bootloader started the kernel. The missing Linux status screen is also consistent with an unsupported framebuffer. The [revised compact image](README.md#compact-startup-test) adds a USB indicator independent of the display. The emulated host detected it. The handset returned to recovery without this signal.

### Stock BOOT coverage

`scripts/boot_compat.py` now verifies the pinned stock BOOT file against the independent BOOT hash descriptor in G715FNXXSDFXA1 vbmeta. The descriptor matches the first 31,648,288 bytes, including all page padding and the 544-byte trailer. The [v2 header](https://source.android.com/docs/core/architecture/bootloader/boot-image-header) yields these offsets in the file, with exclusive ends.

| Stock component | Start | End |
| --- | ---: | ---: |
| Header including command line | 0 | 1,660 |
| Kernel | 2,048 | 30,031,884 |
| Compressed ramdisk | 30,033,920 | 31,510,223 |
| Device tree | 31,510,528 | 31,645,784 |

A replacement ramdisk alone would change bytes covered by the [stock hash descriptor](https://android.googlesource.com/platform/external/avb/+/master/README.md#the-vbmeta-struct). The extracted stock kernel configuration enables none of `CONFIG_KEXEC`, `CONFIG_KEXEC_FILE`, `CONFIG_EFI` or `CONFIG_EFI_STUB`. These checks establish neither the Samsung loader's decision nor the cause of the recovery starts. No supported stock path to launch a replacement Linux kernel in RAM has been verified. The graphical QEMU initramfs is for host testing only.

### Reference boot metadata

The [LineageOS release](https://github.com/MrCloudy2/android_device_samsung_xcoverpro/releases/tag/lineage-24.0-20261102) supplied a separate 65,536-byte vbmeta file. Its SHA-256 matched the published digest `14689763b460e9d40a1be81c3a4d664b6dd7e6a7bce01d3d6b98dcc8fe0ff8fe`. A temporary offline inspection found algorithm NONE and flags 0, with a direct SHA-256 record covering 37,924,864 bytes of BOOT. The stock signed record covers 31,648,288 bytes. The comparison used each record's own salt and length.

| BOOT input | Samsung record | LineageOS record |
| --- | --- | --- |
| Original Samsung | Match | Mismatch |
| Pinned LineageOS | Mismatch | Match |
| Rebuilt compact Linux | Mismatch | Mismatch |

Both earlier Linux trial files also fail the Samsung record. The rebuilt image fixes their missing trailer and footer, but those changes cannot establish trust under the existing signed record. This is an offline comparison. It does not predict the unlocked loader's decision. The [LineageOS instructions](https://github.com/MrCloudy2/android_device_samsung_xcoverpro) use different verification metadata and recovery. [PhoneKit's hardware test](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/docs/verification/M0.md) used a recovery image on LineageOS. Neither demonstrates our BOOT-only path.

### Packaging and host restoration tests

The updated compact payload (`37,537,808` bytes including the 16-byte `SEANDROIDENFORCE` trailer) fits the partition with **24,258,544 bytes to spare** before standard AVB metadata. The [v2 header](https://source.android.com/docs/core/architecture/bootloader/boot-image-header), component boundaries, zero padding, legacy boot image ID and embedded `AVB0`/`AVBf` verification passed for all three images.

| Measured byte boundary | Samsung | Community | Compact Linux |
| --- | ---: | ---: | ---: |
| End of page-aligned components | 31,647,744 | 37,924,864 | 37,537,792 |
| Original size recorded by AVB | 31,648,288 | 37,924,864 | 37,537,808 |
| Bytes between those boundaries | 544 | 0 | 16 (`SEANDROIDENFORCE`) |

The 544 stock bytes begin with `SEANDROIDENFORCE` and `SignerVer02`. String inspection of the supplied `sboot.bin` confirmed both `lib/libavb/avb_footer.c` / `avb_slot_verify.c` checks and `[TIMA trusted boot]: SEAndroid MAGIC failure (boot.img)`. Earlier trials omitted `AVB0`/`AVBf` and `SEANDROIDENFORCE` (leaving the stale stock `AVBf` footer at `61,865,920` pointing into zeroed kernel bytes at `0x1e2f000`). The updated compact image now matches the stock OS/patch level (`13.0.0` / `2024-02`, `0x1a000182`), uses the reference `loop.max_part=7` command line (no permissive SELinux arguments), appends `SEANDROIDENFORCE`, and carries an unsigned `AVB0` (`Algorithm: NONE`, `VBMeta offset: 37,539,840`, `512` bytes, deterministic salt) + `AVBf` footer across the full `61,865,984`-byte partition. The product name remains empty. No `vbmeta` partition change was made.

The [package test](scripts/test-package.py) extracts the `37,537,808`-byte payload before the unsigned footer and uses OpenSSL and `avbtool` to sign a temporary copy with a disposable RSA-4096 key. The tool reported a maximum payload of 61,796,352 bytes. The signed copy filled the 61,865,984-byte partition size, retained the exact payload and passed verification against the test public key. The extracted kernel, ramdisk and DTB matched their inputs. Verification rejected one changed kernel byte and rejected the test key for Samsung's original image. The test removed its keys and copy. The retained compact image uses `Algorithm: NONE` (unsigned).

Under [Android Verified Boot](https://android.googlesource.com/platform/external/avb/+/master/README.md), verifying an image's own metadata with a local key does not update the separate direct hash in the stock top-level vbmeta. That hash still matches only stock among the three local images checked by `compare-stock.py` (stock, compact and full Ubuntu). No trust settings were changed.

The [restoration test](scripts/test-restore.py) simulated three writes to a temporary copy of the pinned AP boot image: `4,096` prefix bytes (stale hash), `37,537,808` payload prefix bytes (overwrote embedded stock metadata at `31,649,792` while leaving the stock footer intact), and the full `61,865,984`-byte compact image (replacing the footer too). Each altered copy failed the pinned stock BOOT descriptor check. Restoring the full stock file recovered its pinned SHA-256, matched that descriptor and passed AVB verification after each case. This tests file contents only. For the physical full stock restore on the handset, see [LINUX-BOOT-PLAN.md](LINUX-BOOT-PLAN.md#full-stock-firmware-restore-2026-12-28).

### Previously used restoration files

Run `./scripts/test-restore-inputs.py` for synthetic checks. With the original local staging directory present, `./scripts/check_restore_inputs.py` verifies the four cached TAR hashes and compares decompressed members against the 17 files used in the full restore. It streams the original sparse representations for SUPER, USERDATA, METADATA, CACHE and OMR. PIT, PRISM and OPTICS are outside this comparison. The tool neither creates a restore package nor contacts a device. All 17 matched, including an independent comparison between the two local stock BOOT copies. See the [rollback review](LINUX-BOOT-PLAN.md#post-restore-inventory-and-rollback-review) for the limits of this result.

Reconciling the archived Heimdall logs against `private/stock/live-device.pit` and `private/stock/offline-stock.pit` showed identical 40-entry parsed layouts (zero differences between the two PIT files). `heimdall-super-sparse.log` recorded 1/1 `upload successful` (`SUPER`, sparse v1.0 `6,321,522,012` bytes expanding to `6,644,826,112` bytes = PIT capacity). `heimdall-rest-16-fresh.log` recorded 16/16 `upload successful` (`USERDATA`, `DTBO`, `BOOT`, `RECOVERY`, `VBMETA`, `VBMETA_SAMSUNG`, `METADATA`, `CACHE`, `OMR`, `RADIO`, `CP_DEBUG`, `UP_PARAM`, `KEYSTORAGE`, `UH`, `CM`, `BOOTLOADER`), with 3 transient `libusb error -7` retries during `VBMETA_SAMSUNG`. Every fixed-size raw or expanded sparse image matched or fit within its PIT capacity (`USERDATA` uses PIT size `0`, and `userdata.sparse.img` is `1,756,656,276` bytes expanding to `4,194,304,000` bytes). This reconciles host logs and staged files only; it does not provide on-device readback.

## Ramdisk delivery

Both device trees merged with the revision 4 overlay give `linux,initrd-start=0x84000000` and `linux,initrd-end=0x841fffff` under `/chosen`. The candidate kernel [reads these properties](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/blob/839b4030bec84c4116850de36d4b5f7c20c85fda/drivers/of/fdt.c#L944-L964) and [uses end minus start](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/blob/839b4030bec84c4116850de36d4b5f7c20c85fda/init/initramfs.c#L636-L645), giving 2,097,151 bytes if unchanged. Stock and compact gzip archives fit. The full XZ archive exceeds that span. This comparison applies to the compressed archive loaded into memory.

The static range differs from the boot header's ramdisk address. The firmware may replace the device tree values before entering the kernel. Neither the header nor the merged device tree contains `skip_initramfs` or `rdinit=` in the inspected arguments. The actual range and arguments on this handset remain unknown.

To test initramfs delivery failure modes in isolation without touching the phone, `./scripts/kernel-virt.sh builtin` builds a separate QEMU-only 4.14 kernel (`out/virt-builtin-obj/arch/arm64/boot/Image`, `4,476,952` bytes) with `CONFIG_INITRAMFS_SOURCE="compact.cpio.gz"`, `CONFIG_INITRAMFS_FORCE=y`, `CONFIG_INITRAMFS_COMPRESSION_GZIP=y`, `CONFIG_CMDLINE="panic=0"` and `CONFIG_CMDLINE_EXTEND=y`. Its embedded `usr/initramfs_data.cpio.gz` matched `out/checked-compact.cpio.gz`. Running `python3 scripts/test-compact.py --delivery` passed all five delivery cases alongside the four existing `--vendor-virt` checks:

| QEMU 4.14 delivery case | Result |
| --- | --- |
| External kernel, no `-initrd` (`compact-4.14-missing.log`) | Panicked before PID 1 (`VFS: Unable to mount root fs on unknown-block(0,0)`) |
| External kernel, padded archive with trailing bytes (`compact-4.14-dirty.log`) | Logged `junk in compressed archive; looks like an initrd` and panicked before PID 1 |
| Built-in kernel, no `-initrd` (`compact-4.14-console-builtin.log`) | Reached `COMPACT_READY PID=1`, `COMPACT_RENDER_OK` and `COMPACT_CONSOLE_CLOSED` |
| Built-in kernel, dirty padded `-initrd` (`compact-4.14-console-builtin-dirty.log`) | Ignored the external ramdisk under `CONFIG_INITRAMFS_FORCE=y` and reached PID 1 |
| Built-in kernel, `skip_initramfs` in cmdline (`compact-4.14-builtin-skip.log`) | Freed initrd and panicked before PID 1 (`VFS: Unable to mount root fs on unknown-block(0,0)`) |

Inspection of `out/virt-kernel/init/initramfs.c` confirms that `do_skip_initramfs` returns `default_rootfs()` before unpacking `__initramfs_start`, while `CONFIG_INITRAMFS_FORCE=y` only suppresses unpacking the external `initrd`. These are QEMU-only results; they do not establish what Samsung's bootloader passes on hardware or whether the handset image would pass AVB.

## Stock recovery and ADB sideload

**The recovery check rejected both Linux images for sideload.** Run `./scripts/check-recovery.py` after the stock comparison and compact build. The script uses local files only. Exit status 2 records a blocked install. The results for this run are in `out/recovery-check.log`.

The phone reported `ro.hardware=exynos9611` and build `G715FNXXSDFXA1`. The matching AP recovery passed verification against its embedded key. The installed recovery partition was not read. The archive's `init.recovery.exynos9611.rc` requests USB ADB during late init. Its `prop.default` lists a production build with `ro.adb.secure=1` and `ro.debuggable=0`. The presence of ADB does not prove the PC will be authorized, that a shell will be available or that a button-free exit will work. An automatic reboot message exists in the recovery binary. Its presence alone cannot establish when that path runs.

The recovery contains two OTA certificate entries. [Android recovery verifies signatures for sideloaded packages](https://source.android.com/docs/core/ota/sign_builds#signatures-and-sideloading). Both local prototypes are raw boot images with no signed OTA package. Even a working recovery connection would leave this incompatibility unresolved. Heimdall uses Samsung Download Mode, separate from recovery. The owner confirmed both volume buttons work and the power button is broken. Returning to Download Mode from a frozen boot has worked for the owner. Regaining control from stock recovery and leaving Download Mode safely are separate checks.

## Stock startup and recovery reasons

The matching BOOT and recovery ramdisks, and the system and vendor images from the previously verified stock SUPER, were inspected on the host. Temporary logical images were removed after the read. No phone partition was opened.

- The stock BOOT and vendor fstab entries agree. Metadata is an early, formattable ext4 mount. Encrypted F2FS userdata is mounted later. The normal and recovery tables both list misc. The original PIT lists MISC, METADATA, CACHE and USERDATA separately from BOOT. Replacing BOOT alone does not restore the state of those partitions.
- The stock system startup script contains `installkey /data` and `init_user0`. The system init binary contains `--prompt_and_wipe_data`, `--reason=fs_mgr_mount_all` and `--reason=set_policy_failed:`. The volume daemon contains `enablefilecrypto_failed` and `init_user0_failed`. These are potential diagnostic markers, not proof that those branches ran. [Android Rescue Party](https://source.android.com/docs/core/tests/debug/rescue-party) can also lead to a recovery prompt.
- The [inventory's optional check](scripts/boot_inventory.py) reports markers across all available records for each tag. A prompt does not demonstrate a wipe, a request to clear the bootloader message does not prove the resulting state, and a completed format after a full restore does not establish its necessity. Do not infer a cause without a record attributable to the failed startup.

The stock kernel configuration has EFI and kexec disabled. Heimdall offers no supported RAM launch, and neither the [LineageOS device project](https://github.com/MrCloudy2/android_device_samsung_xcoverpro) nor the [PhoneKit hardware results](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/docs/verification/M0.md) demonstrate a BOOT-only Linux start with unchanged stock verification metadata. No change to verified boot was made.

## Repeat the offline comparison

Keep the original individual ZIPs in `stock fm/`. Run from the project root with the Linux prototype already built.

```sh
./scripts/stock.py
./scripts/compare-stock.py
```

The first command reads each firmware TAR from the original ZIP even when a cache exists. It compares the SHA-256 digest with the cached TAR or extracts a new copy, checks the Samsung trailer and inventories the contents. It decompresses only the boot-related images inside the TAR. Budget about 6 GiB for private TAR copies and analysis files. The second command checks the stock metadata and compares it with `out/xcoverpro.host-only.img` and `out/overlays.table`. Outputs include `private/stock/manifest.json`, `private/stock/comparison.json` and `private/stock/base.diff`. Both input and output directories are ignored by Git. No installer is included.
