# Connecting G to F

For each instruction, identify the object, moving part, local axis, direction, period, range and fixed attachment. “A big orange helicopter that barely bobs” has a large body and a small y displacement. “Make the tail spin three times” changes a rate. “Three tail blades” changes a count. “The second train keeps its wheels still” should leave the first train alone.

## A frame in VD

The parser builds the authored form. On a frame the player eases unowned cells, runs G in order and then samples the geometry. A live assignment such as `Rotor.v=turnT` writes the primary property of a named node. A separate assignment to a global such as `turnT=…` makes a value for later expressions. Read a node with `D(Rotor.v)` and its spread with `E(Rotor.v)`. An RHS like `Rotor.v` is not the VD accessor. Prefer a shared scalar to repeatedly reading the node you are changing.

- Use one writer per moving property. Omit live snapshots from F. A primary in F can still be needed to carry a spread. `Rotor*-5*v±.5` in F plus `Rotor.v=.5+turnT` in G keeps the angular distribution. A paired assignment `Rotor.v=.5+turnT±.25` would also narrow it.
- Do not use global names already taken by VD or the browser, especially `D`, `E`, `L`, `G`, `F`, `time` or `name`. Give temporary scalars descriptive names such as `trainTurn`. Use separate prefixes for separate objects. Child names for independent targets must also be unique.
- In saved G use comma-separated assignments, with no spaces around names. The loader splits on commas, colons, semicolons and equals signs before evaluation. Keep a single assignment equals per rule. Use `≡`, `≠`, `≤`, `≥`, `∧` and `∨` for comparisons and logic. Use `condition?yes!no` for a conditional. Use separate intermediate assignments or `≝max(a)(b)` for multiple arguments. A comma inside ordinary JavaScript calls can split a rule. Avoid embedded delimiters in labels.
- `A→B.v=…` addresses a forward contiguous range of like-level records. `←` expands to the current name on its right side. Check every intervening record. Prefer explicit names for independent edits.
- G is executable. Inspect model output before opening it. Keep generated rules to arithmetic, properties, time and the requested input. Do not copy external loaders, device actions, or unrelated script from a reference.

## A clock you can control

```text
dT=0,go=1,turnT=(time∞4000)/4000,angleT=turnT*6.28318530718
```

`time` is wall-clock milliseconds. `dT` is the interval in seconds for scheduling redraws. Zero snaps authored changes. `go=1` inside G requests another draw even when dT is zero. A positive dT such as `.04` can schedule a slower update instead. Use `t` for shape, for example `Oval.t=.4+.3*≝cos(angleT)`. Derive phase from time rather than accumulating a frame increment.

| Goal | Expression |
| --- | --- |
| Clock hand with a 60-second period | `Hand.v=time/60000∞1` |
| Reverse one part | `Rotor.v=.5-turnT` |
| Three revolutions with a phase lead | `tailT=(3*turnT+.083)∞1` |
| Move about a center | `Cab.y=baseY+liftT*≝cos(angleT)` |
| Start folded and return smoothly | `Wing.d=.5-.5*≝cos(angleT)` |
| Same rhythm, smaller excursion | `Wing.d=.5-.2*≝cos(angleT)` |
| Twice the frequency | `Wing.d=.5-.5*≝cos(2*angleT)` |
| Opposite motion | `Other.d=1-D(Wing.d)` |

`v`, `o` and `w` use turns. Trigonometry uses radians. The front-view vector for radius r is `(r*sin(angle),r*cos(angle))`, so zero points up and positive v turns clockwise. `∞` is remainder. For a backwards repeating scalar that must stay nonnegative, use `(1-turnT)∞1`. A wrapped rotation is continuous. A wrapped translation teleports unless it repeats exactly in the scenery or the part vanishes at the reset. In the rail chase, a plume's radius goes to zero at both ends of its travel.

## Transfer the mechanism

- **Rigid linkage.** In [Crank](../examples/D_Crank.txt), the wheel centers are (−46,0) and (46,0). Both pins have offset (16 sin θ, 16 cos θ). A rod with local endpoints ±46 translates by this offset. The distance between pins remains 92. Rotating the rod around its own center would detach it. When changing gauge or radius, update rim centers, spoke origins, rod endpoints and pin offsets as a set.
- **Rotors on different axes.** In [RailChase](../examples/D_RailChase.txt), `AirQ.w` spins the main rotor around Y. `AirJ.v` spins the tail around Z. Add the same lift to body, cockpit, skids and both hubs. Leave hub offsets in the appropriate frame. Check that the rotor center stays 8 right and 16 above the body. Tip placement and speed are independent.
- **A moving origin.** In [Orrery](../examples/D_Orrery.txt) the planet uses radius 29. Both moon and orbit ring follow its center. Add the moon's own local circle, tilted .1 turns, to the planet. Multiply the local cosine by cos(.1 turns) for y and by −sin(.1 turns) for z. Check the three-dimensional planet-to-moon distance, including when a front view hides the separation.
- **Morphing and timing.** In [Wings](../examples/D_Wings.txt), keys define shape, each drawing child fixes its own selector at zero, and G owns the parent d. Change only the lower pair's cosine multiplier to alter its rhythm. To phase-shift rather than accelerate, add a constant inside the cosine.
- **Several clocks.** Define the loop by a common multiple of the component periods. A 4-second wheel and a 2-second aircraft repeat together at 4 seconds. At 2 seconds the aircraft returns but the crank should be opposite. Namespace F nodes and update every G target, dotted reference, range endpoint and lookup. Keep one camera. Only an intentional rigid shift should move every part.
- **Touch.** [Crossing](../examples/D_Crossing.txt) tests `touch>0` and reverses the action on release. The arm is a local y segment hinged at its base. `.25v` points right, `0v` points up. For a draggable control, use `Mx` and `My` in viewport coordinates, `dMx/dMy` for contact start and `lMx/lMy` for last stored coordinates. Map to the authored world scale before assigning a position. Test a press, movement and release. A tap can miss a held state.

## Derive a new mechanism from constraints

In [Piston](../examples/D_Piston.txt), the wheel pin moves in a circle, but the other end of the rod must slide horizontally. A copy of the crank translation would move the piston off its rails. Solve the geometry instead.

1. The wheel center is (−55,0) and its radius to the pin is 30. Compute `pinX=-55+30*≝sin(thetaT)` and `pinY=30*≝cos(thetaT)`.
2. The rod has length 98. With the slider at y=0 the rightward distance is `runX=≝sqrt(9604-pinY*pinY)`. Choose the positive root to put the piston to the right. Keep the rod longer than the largest vertical gap.
3. Put the rod origin at the pin. Its local line extends from y=0 to 98. The target vector in the world is (runX,−pinY). Since VD starts at +Y, use `Rod.v=≝atan2(runX)(0-pinY)/6.28318530718`. This uses VD's two-argument notation and converts radians back to turns.
4. Set `Slide.x=pinX+runX`. Inspect the centers of `BigEnd`, `SmallEnd` and `Piston`. The near pin must stay on the wheel, the far pin and slider must have equal x and both must have y=0. Their z values may differ to keep the pin visible.
5. For a different length, update the squared term in G, the segment endpoint and spread, and the far pin's local y in F together. For a mirrored scene, choose the other root and move the guide.

## Repair one failure at a time

If all parts are still, check the loop trigger and whether the G targets exist. If only a spinning disk appears still, add an asymmetric marker. If one part jumps, check its pivot and whether camera motion is being added twice. If a child flickers, check for positive random sampling, uninitialized live values, or a zero-depth tie. For exact clocks, inspect phase on both sides of wrap. Avoid recurrences with an undefined first value. When a repeat count changes, edit F and reparse so the parent draw list is rebuilt.
