#!/usr/bin/env bash
# Build a host-only Samsung-native 1 MiB-shifted sparse ext4 rootfs matching
# SM-G715FN sda25:super (6,644,826,112 B = 1 MiB DONT_CARE prefix + 6,643,777,536 B ext4).
# Never writes to any physical device. Never commits private firmware or SSH keys.
set -euo pipefail
cd "$(dirname "$0")/.."
super_bytes=6644826112
prefix_bytes=1048576
ext4_bytes=$((super_bytes - prefix_bytes))
ext4_blocks=$((ext4_bytes / 4096))
mkdir -p out private/stock
work=$(mktemp -d "$PWD/out/super-root.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tree" "$work/debs" "$work/bb"
echo '075d4abd2817a5023ab0a82f5cb314c5ec0aa64a9c0b40fd3154ca3bfdae979f  out/downloads/ubuntu-base.tar.gz' | sha256sum -c -
if [[ -f private/stock/wifi-fw/SHA256SUMS ]]; then
    sha256sum -c --quiet private/stock/wifi-fw/SHA256SUMS
    echo "OK private/stock/wifi-fw/SHA256SUMS"
fi
if [[ -f out/downloads/debs/SHA256SUMS ]]; then
    sha256sum -c --quiet out/downloads/debs/SHA256SUMS
    echo "OK out/downloads/debs/SHA256SUMS"
fi
python3 scripts/mobile-font.py > "$work/fonts.inc"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DMOBILE_FBDEV -I"$work" \
    linux/mobile.c linux/mobile-fbdev.c linux/touch.c -lm -o "$work/mobile-fbdev"
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DUSB_DIAG_MAIN \
    linux/usb-diag.c -o "$work/usb-diag"

# Unpack verified Ubuntu 22.04 arm64 debs (dropbear, wpasupplicant, iw, iproute2 + libs).
unpack_deb() {
    local deb="$1" dst="$2" sub
    sub=$(mktemp -d "$work/deb.XXXXXX")
    (cd "$sub" && ar x "$deb" && tar --numeric-owner -xf data.tar.* -C "$dst")
}
if [[ -d out/downloads/debs ]]; then
    for deb in "$PWD"/out/downloads/debs/*.deb; do
        [[ -f "$deb" ]] && unpack_deb "$deb" "$work/debs"
    done
fi
if [[ -f out/downloads/busybox.deb ]]; then
    unpack_deb "$PWD/out/downloads/busybox.deb" "$work/bb"
fi

ssh_pub="${XCOVER_SSH_PUBKEY:-$HOME/.ssh/id_ed25519.pub}"
fakeroot bash -eu -c '
    work="$1" ext4_bytes="$2" ext4_blocks="$3" super_bytes="$4" prefix_bytes="$5" ssh_pub="$6"
    tree="$work/tree"
    tar --numeric-owner -xpf out/downloads/ubuntu-base.tar.gz -C "$tree"
    if [[ -d "$work/debs" ]]; then
        for d in bin sbin lib; do
            if [[ -d "$work/debs/$d" && -L "$tree/$d" ]]; then
                mkdir -p "$work/debs/usr/$d"
                cp -a "$work/debs/$d"/. "$work/debs/usr/$d/"
                rm -rf "$work/debs/$d"
            fi
        done
        cp -a "$work/debs"/. "$tree/"
    fi
    if [[ -x "$work/bb/bin/busybox" ]]; then
        install -m755 "$work/bb/bin/busybox" "$tree/bin/busybox"
        mkdir -p "$tree/usr/local/bin" "$tree/usr/share/udhcpc"
        for app in udhcpc ifconfig route ping dmesg vi nc wget ps top netstat; do
            if [[ ! -e "$tree/bin/$app" && ! -e "$tree/usr/bin/$app" && ! -e "$tree/sbin/$app" && ! -e "$tree/usr/sbin/$app" ]]; then
                ln -sf /bin/busybox "$tree/usr/local/bin/$app"
            fi
        done
        cat > "$tree/usr/share/udhcpc/default.script" <<'"'"'EOF'"'"'
#!/bin/sh
case "$1" in
    deconfig)
        ip addr flush dev "$interface" 2>/dev/null || true
        ;;
    bound|renew)
        ip addr flush dev "$interface" 2>/dev/null || true
        ip addr add "$ip/${subnet:-24}" dev "$interface"
        if [ -n "$router" ]; then
            ip route replace default via "${router%% *}" dev "$interface"
        fi
        if [ -n "$dns" ]; then
            : > /tmp/resolv.conf
            for d in $dns; do
                echo "nameserver $d" >> /tmp/resolv.conf
            done
        fi
        ;;
esac
EOF
        chmod 755 "$tree/usr/share/udhcpc/default.script"
    fi
    if [[ -d private/stock/wifi-fw/wifi ]]; then
        mkdir -p "$tree/vendor/etc/wifi"
        cp -a private/stock/wifi-fw/wifi/. "$tree/vendor/etc/wifi/"
        chmod -R u=rwX,go=rX "$tree/vendor/etc/wifi"
    fi
    install -m755 linux/linux-init "$tree/usr/sbin/linux-init"
    install -m755 "$work/mobile-fbdev" "$tree/usr/sbin/mobile-fbdev"
    install -m755 "$work/usb-diag" "$tree/usr/sbin/usb-diag"
    mkdir -p "$tree/usr/local/sbin" "$tree/root/.ssh" "$tree/etc/dropbear" "$tree/etc/profile.d" "$tree/mnt/super" "$tree/dev/pts"
    chmod 700 "$tree/root" "$tree/root/.ssh"
    printf 'export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n' > "$tree/etc/profile.d/xcover-path.sh"
    chmod 644 "$tree/etc/profile.d/xcover-path.sh"
    printf 'export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n' > "$tree/root/.bashrc"
    chmod 644 "$tree/root/.bashrc"
    if [[ -f "$ssh_pub" ]]; then
        install -m600 "$ssh_pub" "$tree/root/.ssh/authorized_keys"
    fi
    ln -sf /tmp/resolv.conf "$tree/etc/resolv.conf"
    cat > "$tree/usr/local/sbin/wifi-up" <<'"'"'EOF'"'"'
#!/bin/sh
set -eu
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
conf="${1:-/tmp/wpa_supplicant.conf}"
ip link set wlan0 up
wpa_supplicant -B -i wlan0 -c "$conf" -f /tmp/wpa.log
exec udhcpc -i wlan0 -s /usr/share/udhcpc/default.script -n -q
EOF
    chmod 755 "$tree/usr/local/sbin/wifi-up"
    printf "target=super\noffset=%s\ncapacity=%s\n" "$prefix_bytes" "$super_bytes" > "$tree/etc/xcover-rootfs"
    /usr/bin/mke2fs -q -F -t ext4 -b 4096 -L linux-root -O ^orphan_file,^metadata_csum_seed \
        -E lazy_itable_init=0,lazy_journal_init=0 -d "$tree" "$work/super-root.ext4" "$ext4_blocks"
' bash "$work" "$ext4_bytes" "$ext4_blocks" "$super_bytes" "$prefix_bytes" "$ssh_pub"

test "$(stat -c %s "$work/super-root.ext4")" -eq "$ext4_bytes"
e2fsck -fn "$work/super-root.ext4"
raw_sha=$(sha256sum "$work/super-root.ext4" | awk '{ print $1 }')
img2simg "$work/super-root.ext4" "$work/super-root.img2simg"
if [[ -f private/stock/super-root-1m.sparse.img && ! -f private/stock/super-root-1m.trial17.sparse.img ]]; then
    cp -p private/stock/super-root-1m.sparse.img private/stock/super-root-1m.trial17.sparse.img
fi
python3 scripts/sparse-samsung.py "$work/super-root.img2simg" "$work/super-root-1m.sparse.img" \
    "$work/super-extents.inc" "$ext4_bytes" "$prefix_bytes"
sparse_size=$(stat -c %s "$work/super-root-1m.sparse.img")
sparse_sha=$(sha256sum "$work/super-root-1m.sparse.img" | awk '{ print $1 }')
mv -fT "$work/super-root-1m.sparse.img" private/stock/super-root-1m.sparse.img
mv -fT "$work/super-extents.inc" out/super-extents.inc
cat > out/super-rootfs.SHA256SUMS <<EOF
raw_bytes=$super_bytes
ext4_offset=$prefix_bytes
ext4_bytes=$ext4_bytes
raw_sha256=$raw_sha
sparse_bytes=$sparse_size
sparse_sha256=$sparse_sha
EOF
cat out/super-rootfs.SHA256SUMS
