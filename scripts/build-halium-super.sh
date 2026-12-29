#!/usr/bin/env bash
# Offline builder for SM-G715FN Halium 13 + Ubuntu Touch 24.04-1.x super partition image.
# Never writes to any physical device. Leaves physical sda32:userdata and sda28:cache untouched.
set -euo pipefail
umask 022
cd "$(dirname "$0")/.."

SUPER_SIZE=6644826112       # exact sda25:super byte size
GROUP_MAX_SIZE=6640631808   # stock group_basic max size
UBUNTU_SIZE=3774873600      # 3600 MiB (fits UT 24.04-1.x 2.20 GiB + android-rootfs 411 MiB + ~900 MiB headroom)
DATA_SIZE=1992294400        # 1900 MiB (persistent ext4 /userdata inside super, isolated from sda32)

ut_tar="private/halium/ubuntu-touch-24.04-1.x-arm64.tar.gz"
android_img="private/halium/android-rootfs.img"
vendor_img="private/halium/vendor.img"
odm_img="private/halium/odm.img"
out_sparse="private/halium/super-halium.sparse.img"
ssh_pubkey="${SSH_PUBKEY:-$HOME/.ssh/id_ed25519.pub}"

for f in "$ut_tar" "$android_img" "$vendor_img" "$odm_img"; do
    test -f "$f" || { echo "Missing required input: $f" >&2; exit 1; }
done

vendor_size=$(stat -c %s "$vendor_img")
odm_size=$(stat -c %s "$odm_img")
total_lv=$((vendor_size + odm_size + UBUNTU_SIZE + DATA_SIZE))
(( total_lv <= GROUP_MAX_SIZE )) || {
    echo "ERROR: logical partitions ($total_lv B) exceed group_basic ($GROUP_MAX_SIZE B)" >&2
    exit 1
}

# Build static usb-diag binary (button-free reboot-download + USB telemetry).
usb_diag_bin=$(mktemp "$PWD/private/halium/usb-diag.XXXXXX")
stage=$(mktemp -d "/tmp/xcover-ut-stage.XXXXXX")
data_stage=$(mktemp -d "/tmp/xcover-data-stage.XXXXXX")
ubuntu_img="private/halium/ubuntu.img"
data_img="private/halium/xcover_data.img"
raw_sparse="private/halium/super-halium.lpmake.sparse.img"

cleanup() {
    rm -rf -- "$stage" "$data_stage" "$usb_diag_bin" "$ubuntu_img" "$data_img" "$raw_sparse"
}
trap cleanup EXIT

echo "[1/5] Compiling static usb-diag..."
aarch64-linux-gnu-gcc -Os -Wall -Wextra -Werror -static -s -DUSB_DIAG_MAIN \
    linux/usb-diag.c -o "$usb_diag_bin"

echo "[2/5] Staging Ubuntu Touch 24.04-1.x rootfs + Halium 13 android-rootfs.img under fakeroot..."
fakeroot -- bash -euo pipefail -c '
    stage="$1"
    ut_tar="$2"
    android_img="$3"
    usb_diag_bin="$4"
    ssh_pubkey="$5"
    ubuntu_img="$6"
    data_stage="$7"
    data_img="$8"
    UBUNTU_SIZE="$9"
    DATA_SIZE="${10}"

    tar -xzpf "$ut_tar" --numeric-owner -C "$stage"
    mkdir -p "$stage/var/lib/lxc/android"
    cp -f "$android_img" "$stage/var/lib/lxc/android/android-rootfs.img"
    chmod 644 "$stage/var/lib/lxc/android/android-rootfs.img"

    # Apply SM-G715FN adaptation overlay.
    cp -a halium/overlay/system/. "$stage/"
    mkdir -p "$stage/usr/sbin" "$stage/etc/systemd/system/multi-user.target.wants" "$stage/etc/ssh/sshd_config.d"
    cp -f "$usb_diag_bin" "$stage/usr/sbin/usb-diag"
    chmod 755 "$stage/usr/sbin/usb-diag" "$stage/usr/local/sbin/xcover-usb-setup.sh"

    # Enable usb-diag safety channel and SSH; mask usb-moded/force-adb so ACM+RNDIS (qmult=2) owns USB.
    ln -sf /etc/systemd/system/xcover-usb-diag.service "$stage/etc/systemd/system/multi-user.target.wants/xcover-usb-diag.service"
    ln -sf /lib/systemd/system/ssh.service "$stage/etc/systemd/system/multi-user.target.wants/ssh.service"
    ln -sf /dev/null "$stage/etc/systemd/system/ssh.socket"
    ln -sf /dev/null "$stage/etc/systemd/system/usb-moded.service"
    ln -sf /dev/null "$stage/etc/systemd/system/usb-rescue-mode-off.service"
    ln -sf /dev/null "$stage/etc/systemd/system/force-adb.service"

    # Install authorized SSH public key for key-only root debugging (never stored in git).
    if [ -f "$ssh_pubkey" ]; then
        mkdir -p "$stage/root/.ssh"
        chmod 700 "$stage/root/.ssh"
        cp -f "$ssh_pubkey" "$stage/root/.ssh/authorized_keys"
        chmod 600 "$stage/root/.ssh/authorized_keys"
    fi

    # Build ext4 ubuntu.img (no journal bloat? keep default ext4 features compatible with 4.14).
    rm -f "$ubuntu_img"
    mke2fs -q -t ext4 -L ubuntu-root -d "$stage" -b 4096 "$ubuntu_img" "$((UBUNTU_SIZE / 4096))"

    # Build ext4 xcover_data.img (persistent /userdata inside super, isolated from sda32).
    # Do NOT pre-create user-data/ so process_bind_mounts transitions /home/phablet cleanly.
    mkdir -p "$data_stage/android-data/cache" "$data_stage/system-data"
    rm -f "$data_img"
    mke2fs -q -t ext4 -L xcover-data -d "$data_stage" -b 4096 "$data_img" "$((DATA_SIZE / 4096))"
' _ "$stage" "$ut_tar" "$android_img" "$usb_diag_bin" "$ssh_pubkey" "$ubuntu_img" "$data_stage" "$data_img" "$UBUNTU_SIZE" "$DATA_SIZE"

rm -rf -- "$stage" "$data_stage" "$usb_diag_bin"

echo "[3/5] Packing Android dynamic partitions (super) with lpmake..."
lpmake \
    --metadata-size 65536 \
    --super-name super \
    --metadata-slots 2 \
    --device "super:${SUPER_SIZE}" \
    --group "group_basic:${GROUP_MAX_SIZE}" \
    --partition "vendor:readonly:${vendor_size}:group_basic" --image "vendor=${vendor_img}" \
    --partition "odm:readonly:${odm_size}:group_basic" --image "odm=${odm_img}" \
    --partition "ubuntu:none:${UBUNTU_SIZE}:group_basic" --image "ubuntu=${ubuntu_img}" \
    --partition "xcover_data:none:${DATA_SIZE}:group_basic" --image "xcover_data=${data_img}" \
    --sparse \
    --output "$raw_sparse"

rm -f -- "$ubuntu_img" "$data_img"

echo "[4/5] Verifying sparse chunks (converting FILL -> RAW if present) and LP metadata offsets..."
python3 - "$raw_sparse" "$out_sparse" "$SUPER_SIZE" <<'PY'
import struct, sys, tempfile, subprocess

src, dst, expected_size = sys.argv[1], sys.argv[2], int(sys.argv[3])
with open(src, "rb") as sf:
    hdr = sf.read(28)
    magic, maj, minv, fhdr_sz, chdr_sz, blk_sz, total_blks, total_chunks, crc = struct.unpack("<IHHHHIIII", hdr)
    assert magic == 0xED26FF3A, f"bad sparse magic {hex(magic)}"
    assert total_blks * blk_sz == expected_size, f"bad size {total_blks * blk_sz} != {expected_size}"

    counts = {0xCAC1: 0, 0xCAC2: 0, 0xCAC3: 0, 0xCAC4: 0}
    head = bytearray(1024 * 1024)
    pos = 0
    with open(dst, "wb") as df:
        df.write(hdr)
        for _ in range(total_chunks):
            chdr = sf.read(chdr_sz)
            ctype, res, csz, tsz = struct.unpack("<HHII", chdr)
            counts[ctype] = counts.get(ctype, 0) + 1
            nbytes = csz * blk_sz
            if ctype == 0xCAC1:  # RAW
                df.write(chdr)
                rem = nbytes
                cur = pos
                while rem > 0:
                    buf = sf.read(min(rem, 4 * 1024 * 1024))
                    df.write(buf)
                    if cur < len(head):
                        take = min(len(buf), len(head) - cur)
                        head[cur:cur + take] = buf[:take]
                    cur += len(buf)
                    rem -= len(buf)
            elif ctype == 0xCAC2:  # FILL -> normalize to RAW for Samsung sboot/Download Mode compatibility
                pat = sf.read(4)
                # Keep all-zero FILL as DONT_CARE so sparse stays small!
                if pat == b"\x00\x00\x00\x00":
                    df.write(struct.pack("<HHII", 0xCAC3, 0, csz, chdr_sz))
                else:
                    df.write(struct.pack("<HHII", 0xCAC1, 0, csz, chdr_sz + nbytes))
                    block = pat * (1024 * 1024 // 4)
                    rem = nbytes
                    cur = pos
                    while rem > 0:
                        take = min(len(block), rem)
                        buf = block[:take]
                        df.write(buf)
                        if cur < len(head):
                            htake = min(take, len(head) - cur)
                            head[cur:cur + htake] = buf[:htake]
                        cur += take
                        rem -= take
            elif ctype == 0xCAC3:  # DONT_CARE
                df.write(chdr)
            elif ctype == 0xCAC4:  # CRC32
                crc_data = sf.read(4)
                df.write(chdr)
                df.write(crc_data)
            pos += nbytes

print(f"Input chunks: RAW={counts[0xCAC1]} FILL={counts[0xCAC2]} DONT_CARE={counts[0xCAC3]} CRC={counts[0xCAC4]}")
assert head[0x1000:0x1004] == b"gDla", f"Missing gDla geometry magic at 0x1000: {head[0x1000:0x1004]!r}"
assert all(b == 0 for b in head[0x400:0x800]), "Unexpected non-zero bytes in sboot 0x400..0x7ff range!"
print("Verified: gDla at 0x1000, bytes 0x400..0x7ff are all zero (safe for sboot).")

with tempfile.NamedTemporaryFile(suffix=".bin", delete=True) as tf:
    tf.write(head)
    tf.flush()
    res = subprocess.run(["lpdump", tf.name], capture_output=True, text=True, check=True)
    print(res.stdout)
PY

echo "[5/5] Checksumming $out_sparse..."
ls -lh "$out_sparse"
sha256sum "$out_sparse" | tee out/halium-super.SHA256SUMS
