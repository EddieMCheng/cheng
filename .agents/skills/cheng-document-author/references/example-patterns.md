# Example Patterns

Use existing documents as idiom references.

## Minimal Runtime Defaults

`D_Tutorial.txt` and `D_New` show small documents with viewport/default values and a simple `F`.

Pattern:

- set title and core visual defaults.
- use one box/line primitive.
- keep navigation rules minimal.

## Shape Grammar

`F_Demo.txt` shows points, random, lines, dotted/dashed lines, polygons, tetrahedron, pyramids, cubes.

Pattern:

- one named parent per concept.
- child primitive names reveal visible form.
- repeated `*x`, `*y`, `*u`, `*v`, `*w`, `*a` transforms carry meaning.

## Evenly Spaced Copies of a Group

Put the negative count on the parent to repeat every child together. For example:

```text
F:row*-4*-.125x±.5=red*0g*0b+blue*.125y*0r*0g
```

This makes four red-and-blue pairs. Their parent `x` positions are `-.375`,
`-.125`, `.125`, and `.375`. The children keep their relative offsets. A negative
count on a child instead samples that child's own geometry inside each copy.

For a parent with count `-n` and `n > 1`, an axis with base `b` and spread `e`
samples `b + e*(2k/n - 1)` for `k = 1…n`. Consecutive copies are separated by
`2e/n` in world coordinates. To span endpoints `a` and `z`, set
`e = (z-a)*n/(2*(n-1))` and `b = z-e`. Use the formula separately for `x`, `y`,
or `z` for diagonal or 3D rows. VD projects these world coordinates afterward,
so the screen spacing also depends on the G camera.

The same sampling applies to `u` and `v`. Parent `u` scales each child's size
and local offset. Keep the child centered when you want the size to change
while an `x` spread controls the spacing. Parent `v` turns the child's local
offset around the parent. Give the child a local `y` offset to put it on an
arc. Use a round child when only the placement should change visually.

```text
F:taper*-4*-.125x±.5*.625u±.375=dot*-48*.05u*0v±.5*7a
F:arc*-6*0v±.3=dot*-48*.55y*.05u*0v±.5*7a
F:spiral*-8*.7u±.4*.25v±.5=dot*.6y
```

Combining `u` and `v` on an offset child produces a spiral. In the example,
the eight world radii run from `.24` to `.66` in steps of `.06`.

## Clock And Cyclic Time

`eddie/D_clock.txt` loads as `eddie/V.html?D_clock`. `E/Clock.txt` is the older folder form (`?E/Clock` or `?E_Clock`).

Pattern:

- F names hands and face without live `v`: `clock=sec*0.5u±0.5*2a+min*...+hrs*...+face*...`.
- G sets turns from wall clock with modulus 1:
  - `sec.v=time/1000/60∞1`
  - `min.v=time/1000/60/60∞1`
  - `hrs.v=(time/1000/60/60-timeZone)/12∞1`
- `dT=0.04` keeps the loop ticking.
- Reveal save chrome from G if needed: `this.saveDButton.hidden=false`.
- `sec.v` must match the real second, including wrap through 0. If the hand jumps when focusing F or G, F smoothing is fighting G.

## Orbit And Scale

`E/SpaceTime.txt` and `E/All.txt` show time, orbital phase, scale references, planets, city positions, and labels.

Pattern:

- use `time` to update phase.
- put physical/conceptual scale in `u`.
- derive labels and visibility from current scale or touch.

## Drawing Interface

`E/Draw.txt` uses touch/mouse to change count, position, spread, and color.

Pattern:

- small UI labels are `F` objects.
- `G` maps pointer regions to mode and values.
- object state is edited through equations.

## Self-Editing UI

`E/UI.txt` is a dense advanced example of selection, highlighting, duplicated/removed form, property editing, and UI controls.

Pattern:

- selection is a visible object and a state.
- editing tools are regular document objects.
- ranges like `first→last` apply behavior over many parts.

## Simulation

`E/D/Simulator/Gravity.txt` shows sampled history and force-like updates.

Pattern:

- keep the visible system compact in `F`.
- put recurrence/history in `G`.
- use buffered access when a trace or sampled path matters.
