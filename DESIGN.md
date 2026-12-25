---
name: HandoffPro
description: A handoff app that shows who is responsible for the patient. A handoff moves that only after the receiver passes a short check or uses a logged override.
colors:
  bg: "#F4F6F8"
  surface: "#FFFFFF"
  text: "#1B2733"
  muted: "#4A5868"
  line: "#D3DAE1"
  control: "#6B7785"
  accent: "#0E5A8A"
  accent-strong: "#0A4770"
  shell: "#0B3A57"
  shell-current: "#1D5273"
  holder: "#0B3A57"
  unstable: "#B42318"
  unstable-tint: "#FDECEA"
  watcher: "#8A4B00"
  watcher-tint: "#FFF0D6"
  stable: "#1A6B3C"
  override: "#5B2A86"
  override-tint: "#F3EDF9"
typography:
  title: { fontFamily: "IBM Plex Sans, system-ui, Segoe UI, Roboto, sans-serif", fontSize: "24px", fontWeight: 600, lineHeight: 1.25 }
  question: { fontFamily: "IBM Plex Sans, system-ui, Segoe UI, Roboto, sans-serif", fontSize: "28px", fontWeight: 600, lineHeight: 1.25 }
  section: { fontFamily: "IBM Plex Sans, system-ui, Segoe UI, Roboto, sans-serif", fontSize: "18px", fontWeight: 600, lineHeight: 1.25 }
  body: { fontFamily: "IBM Plex Sans, system-ui, Segoe UI, Roboto, sans-serif", fontSize: "16px", fontWeight: 400, lineHeight: 1.5 }
  small: { fontFamily: "IBM Plex Sans, system-ui, Segoe UI, Roboto, sans-serif", fontSize: "14px", fontWeight: 400, lineHeight: 1.5 }
rounded: { tag: "4px", control: "6px", panel: "8px" }
spacing: { xs: "4px", sm: "8px", md: "16px", lg: "24px", xl: "32px" }
---

# Design System: HandoffPro

## Overview
A calm clinical worklist. A tired nurse at 3 a.m. on a shared computer should see within seconds who needs them and who is responsible. The interface stays quiet, so that a sick patient does not have to compete with it.

One element is bold: the custody bar on the handoff page. Everything else is disciplined.

## Colors
- **Red, amber and green belong to the patient's condition and to deadlines.** Purple belongs to the emergency override. Blue is for actions and links.
- **Severity has three weights:** unstable is solid red with white text, watcher is a tinted box with a border, stable is plain text. It reads correctly in black and white.
- **Names.** They match the variables in the reference page. `holder` fills the responsible half of the custody bar.
- **Dark theme:** bg #0F1720, surface #17212C, text #E6EBF0, muted #A9B4C0, line #2C3947, control #7A8794, accent #6CB4E8 with text #0F1720, accent-strong #93C8EE, shell #0A2636, shell-current #17435C, holder #1D5478, unstable #FF8A80, watcher #F5B94A, stable #6FCF8E, override #C9A7EC. The solid unstable tag stays #B42318 with white text. Tints become transparent, with the border kept.
- Text has a contrast of at least 4.5:1. Borders of controls have at least 3:1.

## Typography
IBM Plex Sans in two weights, 400 and 600. The digit 1, the letter l and the capital I look different. Body text is 16 px and never smaller than 14 px. Sentence case everywhere.

## Layout
Left-aligned. Spacing in steps of 4 px. Rail 208 px wide. Rows, not cards, for lists. Comfortable rows are at least 48 px high, compact rows 36 px on desktop only. Touch targets are at least 44 px.

## Elevation & Depth
No shadows on resting parts. One soft shadow for dialogs only. Panels have a 1 px line.

## Shapes
Corners of 4 px for tags, 6 px for controls and 8 px for panels. No pills. No coloured stripe on one side of a box.

## Components
- **Severity:** icon and word, always both.
- **Status:** small icon and word in the muted colour. Escalated is red.
- **Buttons:** one filled button per view. The others are outlined. The override is outlined in purple. No red or green filled buttons.
- **Custody bar:** two halves, sender and receiver. The filled half is responsible now. The other half has a dashed border. It moves once, when the handoff is accepted.
- **Patient line:** severity, name, age, MRN and allergies. Always visible on the handoff page.
- **Messages:** what is wrong, then how to fix it, with a link to the place.

## Do's and Don'ts
### Do:
- **Do** use the same word for the same thing on every screen, in messages and in the check.
- **Do** name buttons by what they do: "Start the check", "Send for review".
- **Do** tell people what to do next on an empty page.

### Don't:
- **Don't** show a state by colour alone.
- **Don't** use gradients, decorative icons, emoji, all-capital labels, or dots between pieces of text.
- **Don't** animate anything except the custody bar, and what the user opens or closes.
- **Don't** write "safe", "verified understanding", "compliant" or "production-ready".
