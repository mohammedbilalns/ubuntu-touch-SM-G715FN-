#!/usr/bin/env python3
"""End-to-end tests compare actual frames, without a guest test API or phone access."""
from contextlib import closing
import sys
from PIL import Image
from mobile import Guest, WIDTH, HEIGHT, ROOT


def capture(name, pixels):
    if "--screenshots" in sys.argv:
        folder = ROOT / "out/mobile-preview"
        folder.mkdir(exist_ok=True)
        Image.frombytes("RGB", (WIDTH, HEIGHT), pixels).save(folder / f"{name}.png")


def content(frame):
    return frame[WIDTH*55*3:]


def tap(x, y):
    guest.send(f"tap {x} {y}")
    return guest.frame()


def type_text(s):
    for c in s:
        guest.send(f"key {ord(c)}")
        frame = guest.frame()
    return frame


def check_title_taps():
    start = content(tap(32, 190))
    assert content(tap(32, 201)) == start
    assert content(tap(32, 207)) == start
    assert content(tap(32, 238)) != start
    tap(450, 600)


with closing(Guest()) as guest:
    home = guest.frame()
    capture("home", home)
    blank = tap(106, 945)
    capture("blank", blank)
    assert content(home) != content(blank)
    # Type "Hi" with touch alone, correct a typo and insert at the beginning.
    for xy in [(40, 970), (324, 880), (405, 794), (27, 794), (500, 970), (29, 190)]:
        tap(*xy)
    prefixed = tap(81, 794)
    assert content(prefixed) != content(blank)
    tap(500, 970)
    corrected = tap(400, 194)
    tap(464, 104)
    assert content(tap(80, 330)) == content(corrected)
    tap(500, 970)
    tap(500, 970)
    assert content(type_text("Hi")) == content(corrected)
    tap(500, 970)
    tap(500, 970)
    guest_frame = tap(54, 1050)
    assert content(guest_frame) != content(blank)
    capture("symbols", guest_frame)
    extra = tap(40, 970)
    capture("extra", extra)
    assert content(extra) != content(guest_frame)
    tap(55, 1050)
    type_text("Saturday walk")
    tap(465, 1060)
    note = type_text("\nMeet at the old bridge at 7.\nBring water and a rain jacket.\n\nTake the path by the river.")
    capture("editor", note)
    check_title_taps()
    saved = tap(460, 100)
    capture("notes", saved)
    assert content(tap(80, 330)) == content(note)
    capture("delete", tap(319, 100))
    assert content(tap(145, 673)) == content(note)
    tap(270, 1143)
    settings = tap(268, 945)
    tap(469, 320)
    changed = tap(469, 432)
    assert content(settings) != content(changed)
    capture("settings", changed)
    tap(60, 100)
    capture("system", tap(434, 945))
    tap(65, 100)
    assert content(tap(106, 945)) == content(saved)
    larger = tap(80, 330)
    assert content(larger) != content(note)
    capture("large", larger)
    check_title_taps()
    tap(466, 100)
    tap(236, 1021)
    type_text("Temporary")
    tap(319, 100)
    assert content(tap(394, 672)) == content(saved)
    tap(236, 1021)
    long_note = type_text("Tasks\n" + "Check the weather and pack lunch.\n"*6)
    capture("long", long_note)
    assert content(tap(396, 710)) != content(long_note)
    assert content(tap(484, 710)) == content(long_note)
    tap(460, 100)
    for i in range(4):
        tap(240, 1024)
        type_text(f"Item {i+1}")
        full = tap(460, 100)
    capture("full", full)
    assert content(tap(240, 1024)) == content(full)

# A fresh guest must open a blank editor instead of reopening the retained list.
with closing(Guest()) as guest:
    guest.frame()
    assert content(tap(106, 945)) == content(blank)
print("PASS ARM64 launcher, keyboard, edits, notes, delete, settings and fresh RAM session")
