#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ulimit -c 0
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
python3 scripts/mobile-font.py > "$work/fonts.inc"
cc -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -I"$work" scripts/test-mobile.c -lm -o "$work/check"
"$work/check"
