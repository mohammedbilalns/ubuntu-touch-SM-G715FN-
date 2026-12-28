#!/usr/bin/env bash
# Pinned host inputs. Uses the system toolchain, or the optional Arch tool bundle.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p out/downloads
fetch() {
    local file="out/downloads/$1" url=$2
    if [[ ! -f "$file" ]]; then
        curl -fLsS --retry 3 --proto '=https' "$url" -o "$file.part"
        mv -fT "$file.part" "$file"
    fi
    awk -v f="$1" '$2==f {print}' inputs.sha256 | (cd out/downloads && sha256sum -c -)
}
deb=https://deb.debian.org/debian/pool/main
patches=https://raw.githubusercontent.com/MrCloudy2/phonekit-os/12b2c943d0d58c20327359bef90879306ddbc8ad/devices/samsung-xcoverpro/kernel-patches
case "${1:-}" in
    vm)
        fetch linux.deb "$deb/l/linux-signed-arm64/linux-image-6.12.117+deb13-arm64_6.12.117-1_arm64.deb"
        fetch busybox.deb "$deb/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_arm64.deb"
        fetch ubuntu-base.tar.gz https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/ubuntu-base-22.04.5-base-arm64.tar.gz
        mkdir -p out/debian
        bsdtar -xOf out/downloads/linux.deb data.tar.xz | bsdtar -xf - -C out/debian
        ;;
    kernel)
        rev=839b4030bec84c4116850de36d4b5f7c20c85fda
        fetch kernel.tar.gz "https://codeload.github.com/MrCloudy2/android_kernel_samsung_universal9611/tar.gz/$rev"
        for file in 0001-extract-cert-build-without-the-OpenSSL-ENGINE-API.patch 0002-mkcompile_h-use-only-the-first-compiler-version-line.patch; do
            fetch "$file" "$patches/$file"
        done
        if [[ ! -d out/kernel ]]; then
            work=$(mktemp -d "$PWD/out/source.XXXXXX")
            tar -xzf out/downloads/kernel.tar.gz --strip-components=1 -C "$work"
            mv -T "$work" out/kernel
        fi
        ;;
    arch-tools)
        mkdir -p out/tools
        for pkg in qemu-system-aarch64-11.2.0-1-x86_64.pkg.tar.zst lld-23.1.7-4-x86_64.pkg.tar.zst; do
            fetch "$pkg" "https://geo.mirror.pkgbuild.com/extra/os/x86_64/$pkg"
            bsdtar -xf "out/downloads/$pkg" -C out/tools usr/
        done
        ;;
    *) echo "Usage: $0 vm|kernel|arch-tools" >&2; exit 2 ;;
esac
