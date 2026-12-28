#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ulimit -c 0
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
awk '/^[[:space:]]*0x[[:xdigit:]][[:xdigit:]],/ { print $1 }' out/kernel/lib/fonts/font_8x16.c > "$work/font.inc"
test "$(wc -l < "$work/font.inc")" -eq 4096
cc -Wall -Werror -Wextra -I"$work" scripts/test-boot-status.c -o "$work/test"
"$work/test"
cc -Wall -Werror -Wextra scripts/test-touch.c linux/touch.c -o "$work/touch"
"$work/touch"
