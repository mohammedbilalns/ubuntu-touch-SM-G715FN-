#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/out/tools/usr/bin:$PATH"
ram=vm.cpio.gz
drives=()
case "${1:-ubuntu}" in
    ubuntu) disk=ufs ;;
    missing) disk= ;;
    corrupt) disk=corrupt ;;
    ram) disk=; ram=ram.cpio.gz ;;
    embedded) disk=; ram=embedded.cpio.xz ;;
    compact) disk=; ram=compact.cpio.gz ;;
    mobile) exec python3 scripts/mobile.py ;;
    *) echo 'Usage: vm.sh [ubuntu|missing|corrupt|ram|embedded|compact|mobile]' >&2; exit 2 ;;
esac
if [[ -n "$disk" ]]; then
    test -f "out/$disk.raw" && ! test -L "out/$disk.raw" || exit 1
    drives=(-device ufs,id=ufs0,serial=linuxvm -drive "if=none,id=lu0,format=raw,snapshot=on,file=out/$disk.raw" -device ufs-lu,bus=ufs0,drive=lu0,lun=0)
fi
exec qemu-system-aarch64 -machine virt -cpu cortex-a72 -m 768 -smp 1 -nodefaults \
    -display none -monitor none -serial stdio -nic none -no-reboot \
    -kernel out/debian/boot/vmlinuz-6.12.117+deb13-arm64 -initrd "out/$ram" \
    -append 'console=ttyAMA0 panic=0 loglevel=5' "${drives[@]}"
