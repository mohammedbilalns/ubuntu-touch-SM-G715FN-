#!/bin/sh
# Called from /scripts/halium after process_bind_mounts with rootmnt as $1.
# Seeds /home/phablet and button-free SM-G715FN Reboot-to-Download Mode helpers
# inside persistent xcover_data (no SUPER re-flash needed).
set -u
R="${1:-/root}"
SD="$R/userdata/system-data/etc/systemd/system"
PH="$R/userdata/user-data/phablet"
ROOT_HOME="$R/userdata/system-data/root"

mkdir -p "$SD/multi-user.target.wants" "$PH/.local/share/applications" "$ROOT_HOME"

cat > "$SD/xcover-reboot-download.service" <<'UNIT'
[Unit]
Description=SM-G715FN button-free warm reboot to Samsung Download Mode

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'rm -f /run/xcover-reboot-download /home/phablet/.cache/xcover-reboot-download; grep -q androidboot.em.model=SM-G715FN /proc/cmdline || exit 1; sync; rm -f /run/xcover-r; mkfifo /run/xcover-r; (printf "reboot-download\n" > /run/xcover-r &); exec /usr/sbin/usb-diag /run/xcover-r'
UNIT

cat > "$SD/xcover-reboot-download.path" <<'UNIT'
[Unit]
Description=Watch for button-free Download Mode trigger

[Path]
PathExists=/run/xcover-reboot-download
PathExists=/home/phablet/.cache/xcover-reboot-download
Unit=xcover-reboot-download.service

[Install]
WantedBy=multi-user.target
UNIT

ln -sf /etc/systemd/system/xcover-reboot-download.path "$SD/multi-user.target.wants/xcover-reboot-download.path"

cat > "$PH/reboot-download.sh" <<'SH'
#!/bin/sh
set -eu
grep -q 'androidboot.em.model=SM-G715FN' /proc/cmdline || { echo "Refused: not SM-G715FN"; exit 1; }
printf 'Type YES to reboot SM-G715FN to Samsung Download Mode: '
read -r ans
[ "$ans" = "YES" ] || { echo "Cancelled."; exit 0; }
mkdir -p "$HOME/.cache"
sync
touch "$HOME/.cache/xcover-reboot-download"
echo "Trigger sent. Entering Download Mode..."
SH
chmod 755 "$PH/reboot-download.sh"

cat > "$PH/.local/share/applications/xcover-reboot-download.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=Download Mode
Comment=Warm-reboot SM-G715FN to Samsung Download Mode (asks YES first)
Exec=/home/phablet/reboot-download.sh
Icon=system-reboot
Terminal=true
Categories=System;
DESK
chmod 644 "$PH/.local/share/applications/xcover-reboot-download.desktop"
chown -R 32011:32011 "$PH/.local" "$PH/reboot-download.sh"

cat > "$ROOT_HOME/reboot-download.sh" <<'SH'
#!/bin/sh
set -eu
grep -q 'androidboot.em.model=SM-G715FN' /proc/cmdline || { echo "Refused: not SM-G715FN"; exit 1; }
sync
rm -f /run/xcover-r && mkfifo /run/xcover-r
(printf 'reboot-download\n' > /run/xcover-r &)
exec /usr/sbin/usb-diag /run/xcover-r
SH
chmod 755 "$ROOT_HOME/reboot-download.sh"
