---
name: Mobile Linux
description: A touch notebook for a single ARM64 QEMU session.
colors:
  mint: "#94efb4"
  coral: "#ffad99"
  bg: "#11191c"
  ink: "#f4f7f3"
  dim: "#b2c3bf"
  line: "#374648"
  keyboard: "#192529"
  dark: "#223034"
  key: "#39484d"
typography:
  display: {fontFamily: "Noto Sans", fontSize: "96px", fontWeight: 400}
  headline: {fontFamily: "Noto Sans", fontSize: "43px", fontWeight: 700}
  title-large: {fontFamily: "Noto Sans", fontSize: "36px", fontWeight: 700}
  body-large: {fontFamily: "Noto Sans", fontSize: "30px", fontWeight: 400}
  title: {fontFamily: "Noto Sans", fontSize: "27px", fontWeight: 700}
  body: {fontFamily: "Noto Sans", fontSize: "24px", fontWeight: 400}
  label: {fontFamily: "Noto Sans", fontSize: "21px", fontWeight: 700}
  small: {fontFamily: "Noto Sans", fontSize: "18px", fontWeight: 400}
rounded:
  key: "11px"
  button: "18px"
  switch: "23px"
  app: "30px"
spacing:
  margin: "28px"
  key-column: "54px"
  key-row: "88px"
components:
  button:
    backgroundColor: "{colors.mint}"
    textColor: "{colors.bg}"
    typography: "{typography.label}"
    rounded: "{rounded.button}"
    height: "68px"
  button-delete:
    backgroundColor: "{colors.coral}"
    textColor: "{colors.bg}"
    typography: "{typography.label}"
    rounded: "{rounded.button}"
    height: "68px"
  back:
    textColor: "{colors.mint}"
    typography: "{typography.label}"
    width: "170px"
    height: "72px"
  switch:
    backgroundColor: "{colors.key}"
    rounded: "{rounded.switch}"
    width: "82px"
    height: "46px"
  switch-on:
    backgroundColor: "{colors.mint}"
  letter:
    backgroundColor: "{colors.key}"
    textColor: "{colors.ink}"
    typography: "{typography.body-large}"
    rounded: "{rounded.key}"
    width: "48px"
    height: "78px"
  letter-pressed:
    backgroundColor: "{colors.mint}"
    textColor: "{colors.bg}"
  editor:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
---
# Design System: Mobile Linux

## Overview

**Creative North Star: "The twilight notebook"**

A low sun and six mountain ridges give the launcher depth. Opening an app clears the landscape and leaves a quiet charcoal page.

The writing surface shares its mint controls and pale lettering with the guest information screens. A short reminder keeps the lifetime of a note visible while the keyboard is open.

**Key Characteristics:**
- Hand-drawn app symbols with plain text labels
- Open rows with fine dividers
- A visible insertion point above a fixed keyboard

## Colors

### Primary
Mint marks navigation, ordinary actions, enabled switches and the insertion point.

### Secondary
Coral marks deletion and the character limit.

### Neutral
Charcoal (`bg`) backs each app. Use `ink` for content, `dim` for supporting text and `line` for dividers and unavailable scroll arrows. The keyboard base carries slate keys and darker shift and backspace controls.

**The Contrast Rule.** Use charcoal lettering on mint and coral fills. Use the accent itself for actions drawn directly on charcoal.

## Typography

Noto Sans is rasterized at build time from printable ASCII. The launcher clock uses regular display type. Screen headings, note titles and action labels use bold. Counts and session reminders use the small face.

**The First Line Rule.** Keep the note bold through the first explicit newline, including wrapped lines. Large text increases both title and body sizes and moves the baseline interval from 42 to 51 pixels.

## Layout

The guest draws a fixed 540 × 1170 portrait frame. The host scales it down uniformly to fit. Keep a 28 px inset for text and dividers. Extend row targets to both screen edges. The keyboard starts at y = 744, with centered rows of keys above the home control.

## Elevation & Depth

Overlapping ridges and a textured sky create depth on Home. App screens use flat fills and one-pixel rules without shadows. Delete confirmation takes over the page.

## Shapes

App tiles are rounded squares (98 px). Buttons have softer corners than keys. The switch track and its circular thumb share a centerline.

## Components

- **Launcher** pairs a page, sliders and a terminal with labels. Each tile and label share a 152 × 170 px target.
- **Navigation** pairs a mint chevron with the destination. The bottom home bar has a 340 × 62 px touch area.
- **Actions** use a full-width New note button or paired Cancel and Delete buttons. The editor keeps Done and Delete as text actions.
- **Editor** places a 3 px mint caret at the nearest insertion point on tap. Text reflows with the keyboard open.
- **Keyboard** lights pressed letters in mint. Return rests in mint and lights up in ink when pressed.
- **Settings** lets a tap anywhere in the row move the switch thumb and change the track color.

## Do's and Don'ts

### Do:
- **Do** keep the session reminder visible beside the character count.
- **Do** give small visible controls a larger touch area.

### Don't:
- **Don't** place wallpaper behind editable text.
- **Don't** imply handset status with simulated battery or signal indicators.
