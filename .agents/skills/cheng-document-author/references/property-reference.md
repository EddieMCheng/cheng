# F properties and G access

For this checkout the slot order in `eddie/V.html` is `slipxyzrgbuovwdta`. Defaults come from `CP` (parent), `CD` (child) and `CE` (child spread). Check for document-specific defaults, especially old schemas that omit o. Keep old documents intact while testing a migration.

| Slot | Parent | Child | Meaning |
| --- | --- | --- | --- |
| s | name | name | F node identifier. For a displayed label use a G assignment such as `Hub.name='Axis'` |
| l | 1 | 1 | Count, usually written as a bare `*number`. Negative uses regular spacing. Positive with spread normally uses randomness. Positive fractions provide reciprocal sampling |
| i | 0 | 1… | Parsed position within group. Zero identifies the parent |
| p | 1 | 1 | The product controls sampled proportion and reuse of the vertex cache. Zero is not a reliable hide switch |
| x y z | 0 | 0 | Parent translation and child local position |
| r g b | 1 | 1 | Channels multiply down the group. For red use `*0g*0b`. A suppressed channel cannot be restored by a child multiplier |
| u | 1 | 0 | Parent uniform scale including offsets. Child radial displacement |
| o v w | 0 | 0 | Turns. o tilts around X, v turns in XY, w rotates XZ around Y. The rotation order matters |
| d | 0 | .5±.5 | Add parent and child selectors to interpolate referenced keys. Use `*0d±0` for a child controlled entirely by the parent |
| t | 0 | 0 | Radial flattening or a blend across named paths. See [examples](example-patterns.md#oval-sections-and-profile-blends) |
| a | 0 | 1 | Add parent and child modes. Zero effective mode suppresses drawing. Fractions select opacity in additive mode |

For positive integers, a=1 points, 2 line pairs, 3 line loop, 4 open strip, 5 triangle triples, 6 triangle strip, 7 triangle fan. A fractional value like `6.5a` uses the ceiling mode with fractional alpha. Values ≥8 invoke specialized strip indexing. See [example patterns](example-patterns.md) before using them. To store hidden shape keys with no sampled vertices, use `Keys*0=A+…`.

## Camera and renderer

- `SW`, `SH` are framebuffer dimensions. `VS:4.0` gives a GLSL floating point size for points. `VB:1` fades point edges by one framebuffer pixel in additive mode. It is not a blur of the entire image. `LS` requests line width, which depends on WebGL support.
- `Bb=1` enables additive blending and disables depth testing. `Bb=0` enables depth testing and disables blending. `cl=1` clears previous pixels. `Vr,Vg,Vb,Va` set the background.
- `Vx,Vy,Vz` set the camera origin, `Vw,Vo,Vv` viewing angles, `Vu` world scaling, `Vzu` depth offset, `VP` angular projection scale, `VF` distance attenuation. See [composition](composition.md) for two consistent camera presets.

## Live values

The parser stores authored values in `targetD/targetE`. G reads and writes live primary and spread values through `D(Hub.x)`, `E(Hub.x)` and `Hub.x=baseX±stepX`. G executes before drawing. Use the same-frame scalar that drives the parent when positioning an attachment. Derived `X(Hub)`, `Y(Hub)` and `Z(Hub)` read cached averages from the previous geometry pass and should not be used as world coordinates for a new child. `B(name.property)(i)` accesses buffered history in documents that populate it.

Use `time` in milliseconds, `dT` in seconds, `Mx/My` for viewport pointer positions, `touch` for contact, `drag/click` for input state, and `Ev` for keys. Device values such as `LAT, LON, ALT, GPS` depend on available permissions and devices. For animation see [motion](motion.md).
