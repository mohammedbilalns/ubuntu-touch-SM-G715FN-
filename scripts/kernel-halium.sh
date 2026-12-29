#!/usr/bin/env bash
# Host only. Build Halium 13 / Ubuntu Touch ARM64 kernel into out/halium-obj/.
# Leaves out/obj/ (proven Trial 4-26 Linux kernel) untouched.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/out/tools/usr/bin:/usr/bin:$PATH"
export LD_LIBRARY_PATH="$PWD/out/tools/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export KBUILD_BUILD_USER=linux KBUILD_BUILD_HOST=xcoverpro KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='2026-01-01 00:00:00 UTC'
src="$PWD/out/kernel"
obj="$PWD/out/halium-obj"
mkdir -p "$obj"
for patch in "$PWD"/out/downloads/000[12]-*.patch "$PWD/patches/watchdog-disabled.patch" \
             "$PWD/patches/touch-preserve-firmware.patch" "$PWD/patches/usb-uether-qlen.patch" \
             "$PWD/patches/bt-hci-sock-restore.patch" "$PWD/patches/apparmor-peersec.patch"; do
    if git -C "$src" apply --check -R "$patch" 2>/dev/null; then continue; fi
    if patch -R --dry-run -p1 -d "$src" < "$patch" >/dev/null 2>&1; then continue; fi
    patch -p1 -d "$src" < "$patch"
done
kmake() {
    make -C "$src" O="$obj" -j"${JOBS:-6}" ARCH=arm64 \
        CC=clang LD=ld.lld AR=llvm-ar NM=llvm-nm OBJCOPY=llvm-objcopy \
        OBJDUMP=llvm-objdump STRIP=llvm-strip CLANG_TRIPLE=aarch64-linux-gnu- \
        CROSS_COMPILE=aarch64-linux-gnu- "$@"
}
kmake exynos9611-xcoverpro_defconfig
"$src/scripts/kconfig/merge_config.sh" -m -O "$obj" "$obj/.config" "$PWD/configs/halium13.fragment"
"$src/scripts/config" --file "$obj/.config" --set-val PANIC_TIMEOUT 0 \
    -d DEBUG_SNAPSHOT_PANIC_REBOOT -d DEBUG_SNAPSHOT_WATCHDOG_RESET
kmake olddefconfig
kmake Image dtbs
touch_obj="$obj/drivers/input/touchscreen/novatek/nt36672a/nt36xxx.o"
references=$(llvm-nm --undefined-only "$touch_obj")
if [[ "$references" == *nvt_ts_firmware_update_on_probe* ]]; then
    echo "Touch probe still references the automatic firmware updater" >&2
    exit 1
fi
ls -lh "$obj/arch/arm64/boot/Image"
sha256sum "$obj/arch/arm64/boot/Image"
