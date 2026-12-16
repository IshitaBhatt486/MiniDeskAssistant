# README art (banner and icon)

`tools/make_readme_art.py` draws the README banner and the repository icon. It uses only Pillow and numpy, with no image
assets, so re-running it always rebuilds the same files.

```bash
python tools/make_readme_art.py     # from the top of the repository, about 1 minute
```

| File | Size | What it is |
|---|---|---|
| `media/art/banner.gif` / `banner.webp` | 720×300, 54 frames, ~5.5 s loop | The README banner (the README serves the WebP and falls back to the GIF) |
| `media/art/icon.gif` / `icon.webp` | 256×256, 24 frames, 2 s loop, **transparent** | The robot hopping and juggling its coffee, then saying a hand-lettered "hola!" (ink, red `!`). No table is drawn: the wheels sit 2 px above the bottom edge, so the icon can go straight onto a table drawn separately |

## Art style

Minimal, faceless, hand-drawn ink cartoon. The characters are stick figures and the robot has a blank screen instead of a
face, so they act only through posture, props and movement (pantomime). Motion annotations do the rest: speed lines,
smoke puffs, `!`, `z z z`, sweat drop, sparkles, music notes, impact bursts. The palette is ink on paper
(`#1B1918` on `#FBF8F0`) plus one accent red (`#DE4A34`) used only for the alarm, the heart and the `!` of the icon's "hola!".

## The story (banner)

| Frames | Robot | Person |
|---|---|---|
| 0–13 | Races in from the left with a coffee on its roof, leaning back, antenna dragged backwards | Slumped and asleep (`z z z`) |
| 14–23 | The edge sensor fires (red pings over the edge): it nose-dives, rocks back and settles. The coffee is launched | Jolted awake (`!`), hops |
| 15–26 | Sweats | Lunges and catches the coffee in a parabolic, spinning flight (held 3 frames on the catch) |
| 30–53 | Victory wiggle with music notes | Sips (cup tipped, "ahh" lines), then cheers; sparkles and a heart |

The gag shows a real feature: the edge sensors stop the robot at the desk edge (see the safety table in the README).

## How it is drawn

- **Supersampling.** Each frame is drawn at 3× size and shrunk with Lanczos, which gives smooth ink edges.
- **Wobbly strokes (`Pen.stroke`).** A polyline is resampled every 3 px. Each point is pushed sideways by the sum of two
  low-frequency sine waves (random amplitude, 25–70 px wavelength) plus a little per-point noise. The ends overshoot by
  up to 2 px, as a quick pen stroke does. Width follows a pressure curve (thin ends, thick middle) times a slow random ripple.
- **Imperfect circles and closed shapes.** They run slightly past their start point, so the overlap shows.
- **Line boil.** The random seed of every stroke is `crc32(stroke number, frame // 2)`, so the wobble is re-rolled
  every two frames ("animating on twos"). Still objects shimmer the way hand-redrawn frames do.
- **Characters.** The robot is a rounded body, a blank screen with one glint, an edge-sensor nub, a springy antenna
  (quadratic curve, bend follows a damped cosine after the brake) and spoked wheels that turn with distance. Tilt pivots
  on the front or back wheel, and the body squashes on impacts. The person is a pose rig (lean, head offset, two-segment
  arm angles, knee bend, hop) with five key poses (`slump`, `startle`, `catch`, `sip`, `cheer`) blended with smoothstep.
  The cup's flight ends exactly at the hand position of the `catch` pose, which is computed by the same rig.
- **Timing.** 12 fps. Extra holds on the last full-speed frame, on the catch, and 1.4 s before the loop restarts.

## Saving

- **Banner GIF:** each frame is quantised to 64 colours (median cut, no dither), then saved with `optimize=True`.
- **Banner WebP:** lossy, quality 80, about 40 % of the GIF's size.
- **Icon GIF (transparency):** GIF has only 1-bit alpha. Pixels with alpha ≥ 110/255 are kept, and the rest map to palette
  index 0, which is marked transparent. Frames use `disposal=2`, so each frame clears to transparent. The RGB values are
  taken unpremultiplied from the RGBA render, so edges keep their ink colour and leave no light halo on a dark table.
- **Icon WebP:** lossless, with full 8-bit alpha. Use it where WebP works, because its edges are smoother.
