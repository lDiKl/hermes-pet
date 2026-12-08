# hermes-pet vector character contract

A character is a `<slug>/` folder with `character.svg` and `meta.json`.
The host (`../host.py`) inlines the SVG into the `web/pet.html` page and
switches states with classes on `<body>`.

## meta.json

```json
{"name": "Orbitron", "order": 1}
```

`order` — the distribution order of characters to conversations (smaller —
earlier). Folders starting with `_` are ignored (templates/drafts).

## character.svg

- Root `<svg viewBox="0 0 200 230">` (proportions are free, but the pet
  window is 220×300 — keep the character inside this area).
- Transparent background; do not set width/height — the page provides them.
- Prefix all ids and classes (Orbitron uses `vx-`) so the SVG does not
  conflict with the page CSS.
- A `<style>` block inside the SVG is allowed; use state selectors based on
  `body.state-*` (styles of an inline SVG apply to the whole document).

## States

The host puts one class on `<body>`:

| Class             | When                          | Expectations from the character            |
|-------------------|-------------------------------|--------------------------------------------|
| `state-idle`      | conversation open, agent idle | ambient: hover/breathing, blink, antenna sway |
| `state-working`   | agent processes a turn        | motion (Orbitron: rocking walk left-right, eye glow in the state color) |
| `state-asking`    | waiting for a human answer    | alarm: hop/antenna wag, eye glow, "!" marker |
| `state-offline`   | broker unreachable >=10s      | the page dims/desaturates it itself        |

State colors are set by the page via CSS variables (no need to change them
in the character):

- `--dot` — main indicator and eye-glow color: `#59c8f5` (idle),
  `#65efb5` (working), `#fbbf24` (asking), `#8a93a0` (offline);
- `--eye` — pupil/cone/satellite color: `#aee6ff` (idle, fallback),
  `#bbffe2` (working), `#fde68a` (asking), `#8a93a0` (offline).

In the character use `var(--dot, #59c8f5)` with a fallback — then the SVG
remains suitable for standalone viewing.

## Shell color (tint)

The host assigns each pet a shell color so that simultaneously open
conversations are distinguishable: the first is the standard one (no class),
the rest follow the order `red, yellow, green, purple, orange, cyan` (see
`TINT_ORDER` in `../host.py`), then the color repeats. Mechanics: a
`tint-<name>` class on `<body>` + CSS variables from `web/pet.css`.

For a character to support tints, define its "shell" colors through the same
variables with a fallback (in Orbitron — `vx-sh1..4`, `vx-ring-hi/lo`,
`vx-ant-hi/lo`, seams/rivets — `vx-seam`/`vx-rivet`):

```css
.vx-sh1 { stop-color: var(--shell-1, #64809e); }
```

Variables: `--shell-1..4` (body gradient), `--ring-hi/--ring-lo` (rings,
seams, rivets), `--ant-hi/--ant-lo` (antennas). The state colors `--dot`/
`--eye` are not touched by tints — the indicators remain state signals.

## Animations

- Ambient (always): CSS `@keyframes` + `animation` on wrapper groups
  (`vx-bob`, `vx-tilt`, …) or SMIL (`<animate>`, `<animateMotion>`) —
  Qt WebEngine (Chromium-based) supports both.
- States: selectors like `body.state-working #vx-walk { animation: ... }`.
  For transform animations on SVG elements, `transform-box: view-box` and an
  explicit `transform-origin` are required.
- The question bubble with text is drawn by the page (not the character); the
  "!" marker is part of the character in the asking state.

## Verification

1. Static: `rsvg-convert -w 400 character.svg -o preview.png` (SMIL/CSS
   states are not visible in a static render).
2. Live: open `web/pet.html` in a browser, in the console:
   `petUpdate({svg: document.querySelector... })` — or simpler, start the
   host and switch the state via the broker
   (`POST /event {"type":"ask_open",...}`).
3. Desktop screenshot + pixel color check (see the commit history).