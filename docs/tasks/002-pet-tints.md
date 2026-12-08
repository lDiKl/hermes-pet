# 002. Pet shell color (tint) for distinguishing conversations

Each simultaneously open conversation is assigned a shell color of the
character: the first pet stays the standard gray-blue, the second is red, the
third yellow, the fourth green, then purple, orange, and cyan (`TINT_ORDER` in
`src/webpet/host.py`). When the palette is exhausted, colors repeat cyclically;
a freed color goes to a new conversation.

Mechanics: a `tint-<name>` class on `<body>` and the CSS variables
`--shell-1..4`, `--ring-hi/lo`, `--ant-hi/lo` in `web/pet.css`. In Orbitron's
`character.svg`, the shell colors (sphere gradient, rings, antennas, seams,
rivets) are taken from these variables with a fallback to the original
gray-blue values, so the standalone render and the states (`--dot`/`--eye`)
are unchanged.

Assignments are stored in `session-characters.json` as
`{"slug": ..., "tint": ...}`; old plain-string values are read as `tint=null`
and migrate on the first update.

Verified on December 8, 2026: unit test of the assignment (color order,
reuse after closing, stability after restart, legacy migration, cycling for
>7 conversations, petUpdate payload) — all passed; browser-harness computed
styles for all seven tint classes and compatibility with the working/asking
states; pixel scan of the live screen on OMEN-MAX: two open conversations —
average sphere hue 208° (default) and 326° (red), state dot colors unaffected.