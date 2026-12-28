#!/usr/bin/env bash
# Host-only emulator configuration. Uses a separate object tree, never packaged.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/out/tools/usr/bin:/usr/bin:$PATH"
export LD_LIBRARY_PATH="$PWD/out/tools/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export KBUILD_BUILD_USER=linux KBUILD_BUILD_HOST=xcoverpro KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='2026-01-01 00:00:00 UTC'
src="$PWD/out/virt-kernel"
obj="$PWD/out/virt-obj"
case "${1:-external}" in
    external) ;;
    builtin) obj="$PWD/out/virt-builtin-obj" ;;
    *) echo "Usage: kernel-virt.sh [external|builtin]" >&2; exit 2 ;;
esac
if [[ ! -d "$src" ]]; then
    # Start from the same patched source as the handset build. Keep VM changes separate.
    test -f out/obj/arch/arm64/boot/Image
    stage=$(mktemp -d "$PWD/out/virt-source.XXXXXX")
    trap 'if [[ -d "$stage" ]]; then rm -r -- "$stage"; fi' EXIT
    cp -a --reflink=auto out/kernel/. "$stage"
    git -C "$stage" apply "$PWD/patches/qemu-4.14.patch"
    mv -T "$stage" "$src"
fi
git -C "$src" apply --reverse --check "$PWD/patches/qemu-4.14.patch"
# Keep USB loopback build fixes confined to the disposable virt source tree.
if git -C "$src" apply --check "$PWD/patches/qemu-usb.patch" 2>/dev/null; then
    git -C "$src" apply "$PWD/patches/qemu-usb.patch"
fi
git -C "$src" apply --reverse --check "$PWD/patches/qemu-usb.patch"
for file in init/initramfs.c init/main.c drivers/of/fdt.c arch/arm64/mm/init.c; do
    cmp "out/kernel/$file" "$src/$file"
done
mkdir -p "$obj"
kmake() {
    make -C "$src" O="$obj" -j"${JOBS:-6}" ARCH=arm64 \
        CC=clang LD=ld.lld AR=llvm-ar NM=llvm-nm OBJCOPY=llvm-objcopy \
        OBJDUMP=llvm-objdump STRIP=llvm-strip CLANG_TRIPLE=aarch64-linux-gnu- \
        CROSS_COMPILE=aarch64-linux-gnu- "$@"
}
config="$PWD/configs/qemu-4.14.config"
if [[ "${1:-external}" == builtin ]]; then
    # Keep the archived handset image, VM baseline and their object trees intact.
    sha256sum --check out/compact.SHA256SUMS
    cmp out/checked-compact.cpio.gz out/compact.cpio.gz
    cp out/checked-compact.cpio.gz "$obj/compact.cpio.gz"
    cat "$config" > "$obj/builtin.config"
    cat >> "$obj/builtin.config" <<'EOF'
CONFIG_CMDLINE="panic=0"
CONFIG_CMDLINE_EXTEND=y
CONFIG_INITRAMFS_SOURCE="compact.cpio.gz"
CONFIG_INITRAMFS_FORCE=y
CONFIG_INITRAMFS_COMPRESSION_GZIP=y
EOF
    config="$obj/builtin.config"
fi
kmake KCONFIG_ALLCONFIG="$config" allnoconfig
kmake Image
if [[ "${1:-external}" == builtin ]]; then
    rg -qx 'CONFIG_INITRAMFS_FORCE=y' "$obj/.config"
    cmp "$obj/usr/initramfs_data.cpio.gz" out/checked-compact.cpio.gz
fi
