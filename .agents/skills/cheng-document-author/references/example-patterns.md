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

## Oval sections and profile blends

In the updated viewer, `P=K*-96*u*v±.5*.5t*3a` draws an ellipse in XY. The default `0t` gives a circle. The parent and child values add. A change of `.5t` halves the local radial Y component, leaving the center and XZ dimensions fixed. Values below zero stretch the section and values above one reflect it. Use parent turns to orient the whole ellipse. In a single path such as `A→B`, the interpolated key t is also added.

For two independent curves, give each a complete range. This example draws nine ribs between two paths.

```text
Keys*0=A*-.8x*-.4y+B*.4y+C*.8x*-.4y+D*-.8x*.4y+E*-.4y+F*.8x*.4y,
Ribs*-9*.4375t±.5625=A→C.D→F*-3*.75d±.75*4a
```

Here `d` samples along each path and the sum of parent and child `t` selects across paths. The latter clamps to 0 through 1, with any intermediate paths evenly spaced. Key t still shapes their radial components. Arrows can reverse or repeat a single key. Use `A.B.C` for the original single path through named keys. Earlier viewers ignore t and cannot reproduce these drawings.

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

## Draw Modes, Depth, and Offset Strips

Treat the effective `a` as the sum of the child and parent values. Use positive
integer modes first when learning the geometry. `1` draws points, `2` draws
independent line pairs, `3` closes a line loop, and `4` leaves the line strip
open. `5` fills independent triangles, `6` draws a triangle strip, and `7`
draws a triangle fan. A positive fractional mode rounds up to select topology
and uses its fractional part for opacity. For example, `6.5a` draws a half-opacity
fan. Negative modes can subtract color in additive blending. Check the runtime
before combining subtraction with the specialized strips.

In the current runtime, `a>=8` uses triangle-strip drawing. `8` and `9` skip the
first one and two samples respectively. From `10` onward, the runtime takes
`ceil(a)-7` initial sample positions and interleaves them with later positions.
Use `11a` to pair corresponding positions of a four-corner rim with an offset
rim. Match the angular increment to the rim count before experimenting with
depth or twist. A second rim drawn at exactly the same position can leave the
strip degenerate.

```text
F:Strip=wall*-9*.25u*.25v*0w±1.125*0y±.281*11a
F:Helix=wire*-48*.27u*.25v*0w±1.5*0z±.2*0y±.4*4a
```

Parent or child `w` turns X/Z around Y, so a planar form can turn edge-on.
`z±…` introduces depth differences that affect the apparent scale and position
under the camera. Try an oblique camera such as `Vw=.08,Vo=-.06` to make the
depth visible. Both examples are in `D_Offset_Strips.txt`.

## Morph a Child and Repeat the Morph

Put shape values on named children, then reference them from another child.
`lo.mid.hi` uses the written order. `lo→hi` visits all records between the two
keys in F order, including the endpoints. `hi→lo` walks that range backward.
Keep a range's keys contiguous. Use dots to skip or reorder keys. Position,
color, radius, and rotation interpolate. The sampling child's `a` still selects
how the result draws. Keys with `0a` can supply values without drawing.

```text
F:keys=lo*-.1x*0g*0b*0a+mid*.19y*0r*0b*0a+hi*.1x*0r*0g*0a,
path=lo→hi*-5*.625d±.625*4a
```

With a child count of `-n`, samples run from `j=0` to `n-1` at `j/n`.
`.5d±.5` samples `0,.2,.4,.6,.8` for a five-sample child. To include the last key
exactly, use base and spread both equal to `n/(2*(n-1))`. A selector outside
`[0,1]` extrapolates the first or last segment.

Parent `d` adds to child `d`. For a single fixed-phase child, set `*0d±0` to
leave all phase selection to the parent. For repeated strips, split the phase
between both levels:

```text
F:stages*-5*-.12x±.6*-.55y*.225d±.375=lo→hi*-5*.25d±.25*4a
```

The parent starts the five copies at `0,.15,.3,.45,.6`. Each child samples a
window from that start through `start+.4`, so the last copy reaches `1`.
`D_Parent_Morph.txt` shows a contiguous range, a reordered dotted list, and
these five staggered morph windows. Use the literal `→` in saved notation.
The current F parser also accepts `->` and `-->`.

For a compact bar proposal, start with a filled square and turn its parent:
`F:plate*.2w=face*-4*.3u*.125v±.5*7a`. In a 256-pixel front view with
`VP=4,Vu=.25`, the unturned square is 55×55 pixels and the tilted one is 17×58.
At `.25w` the fill is edge-on and covers no pixels. Use `v` on the parent to
turn the result in the image plane. Verify the silhouette at the chosen camera
before reusing this as a rectangle recipe.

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
