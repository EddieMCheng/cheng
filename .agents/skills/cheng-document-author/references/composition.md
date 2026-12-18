# Constructing recognizable F

Use the smallest reference that demonstrates the **relation** you need. A windmill, a fan, and a wheel can all use one radial parent. Choosing the right number of blades alone cannot change a desk fan into a pedestal fan. Draw the new silhouette, base and side depth first.

## From the subject to the page

1. Block the main masses in a front view. Locate contacts, hinges, centers of rotation and negative spaces. Start with one distinctive feature at actual viewing size. For an image, estimate these from its silhouette and visible landmarks. Keep a fixed source image for comparison.
2. Choose a scale. For a normalized sketch, try `SW:256;SH:256;G:VP=4,Vu=.25,Vzu=1;` and stay within about ±.8 of center. For the larger numbers in the examples, use their entire camera. At 256×256, `VP=512,Vu=1e33/65536,Vzu=1e33,VF=0,Vw=0,Vo=0,Vv=0` gives approximately one pixel per world unit around the origin. At that camera x increases right, y increases up. The angular projection and viewport aspect matter. Keep margin for the **whole swept area**.
3. For an opaque object use `Bb=0`, separate surfaces in z and inspect oblique views. For luminous points use `Bb=1`. In additive mode, black adds nothing. It cannot cut a hole. Leave gaps, build a rim, or use a foreground surface in depth mode. Compare against the same target view after any framing change.
4. Compose a silhouette from just enough primitives to distinguish it. Attach small parts to the correct parent. Try another assembly if a called-for feature disappears behind its neighbor. A more distant camera can fit an object but cannot repair its depth.

## Reading and writing a group

`Parent*modifiers=Child*modifiers+Other*modifiers,Next=Part`

Only children emit vertices. A bare name like `F:point` is a childless parent. Start with `F:Mark=Dot`. One comma starts a new parent, one equals sign introduces children and plus joins siblings. For an extra level of hierarchy, either put children in the same parent frame or coordinate separate groups with G. Avoid nested equals signs.

A bare number after `*` multiplies the count. `*-8` requests eight deterministic copies or samples. `*8` with spreads samples randomly. A property token is a coefficient followed by its letter. `*x` contributes 1, `*0x` zero, `*-.25x` minus a quarter. Repeating a property multiplies its factors. Prefer one final value per property. Use `.5` and `-.5`. Give each referenced node a unique identifier, such as `Hub`. Avoid leading digits, property letters, punctuation and the `F_` include prefix.

### Repetition has two origins

For `n > 1` and base `b` with spread `e` the value at a sample is `b+e*(2*s-1)`. The parent and child differ by one step.

| Level | Samples | Set the first and last values to A and B |
| --- | --- | --- |
| Parent `*-n` | `s=1/n,…,1` | `e=(B-A)*n/(2*(n-1))`, `b=B-e` |
| Child `*-n` | `s=0,…,(n-1)/n` | Same e, `b=A+e` |

- Two **rim centers** at −46 and +46 need `Rims*-2*-46x±92=…`. A **single child line** joining them needs `Bar*-2*46x±92*2a`. Swapping the signs here puts a rim at +138. See [Crank](../examples/D_Crank.txt).
- Repeating a tree from −80 to +80 in five steps gives `Pines*-5*-20x±100`. Its `*.85u±.25` scales trunk and both crowns from .70 to 1.10. Increasing u scales the local offsets too. Put the roots at local y=0 to keep them grounded.
- To fit n spokes without doubling the seam, spread over a full turn with `*.5v±.5`. Put a child endpoint away from the origin. Vary parent u with v for shells or spirals. Use correlated x, y, z spreads for a diagonal spatial array. For fixed linear spacing h, `e=n*h/2`.
- A count and a draw mode have different jobs. In the 5-sail mill, changing parent `*-5` changes sail count. Changing child `*-3` changes the polygon. Neither changes the period.

### Primitive choices

These are child fragments for a roughly 256-unit frame. Keep parent a at zero initially.

| Goal | Child | Detail |
| --- | --- | --- |
| Point | `Dot*12x*8y` | Default child a=1. Use VS for size |
| Segment | `Line*-2*60y±60*2a` | Local y from 0 to 60 |
| Closed rim | `Rim*-32*27u*v±.5*3a` | Constant radius, 32 angular samples |
| Open spiral | `Curl*-48*23u±19*v±1*4a` | Change radius over two turns |
| Upright triangle | `Leaf*-3*23u*.5v±.5*7a` | First point at the top |
| Filled square | `Tile*-4*28u*.125v±.5*7a` | u is circumradius |
| Disk | `Cap*-24*9u*v±.5*7a` | Choose count by visible edge quality |

For crisp nonregular triangles, put vertices in a **zero-count key group**, then sample all three with `d`. This makes reusable named attachment locations.

```text
F:Keys*0=A*-48x*-28y+B*24x*38y+C*46x*-28y,
Panel*.65g*.22b=A.B.C*-3*.75d±.75*5a
```

`.75d±.75` yields 0, .5 and 1. Use `A→C` if every record from A through C is intended, `A.C.B` to change order. The keys contribute coordinates, radius, angles and RGB. Paint the keys or multiply color on the drawing **parent**. Paint on the interpolating child may be ignored. Its a controls topology. Check winding, sample count and separation between rims for [offset triangle strips](example-patterns.md).

### Shape change

Distinguish tracing a path from changing a whole shape. The default child selector `.5d±.5` walks the keys as sample index changes. To reach the last key on a negative-count child use `b=e=n/(2*(n-1))`. To interpolate an entire sampled shape at one phase use `*0d±0` on its drawing child. The parent's d adds to the child's d and can then control all samples together. Outside [0,1] the end segments extrapolate.

In [Wings](../examples/D_Wings.txt) both left wings reuse `FoldL.OpenL`. Each group samples 24 points from a pair of shapes at the same d. Parent u and y differentiate the pairs. G drives one pair twice as fast. For a row of staggered poses, spread the parent d instead. Compare the first, middle and last copy. The older parser can rewrite a reused first key during name resolution. Use a checkout with the morph endpoint fix for these forms.

## Editing and compression

For two instances of a subject, name left and right assemblies separately if either needs individual edits. Keep the untouched assembly's F and G fixed. Check orientation and count after moving an object, particularly when the front object hides a requested part. For compression try a shared parent, local named vertices or a repeated group before rounding numbers. Delete one modifier, render again, and keep it deleted only if the silhouette, part count, color and motion still hold. Count the raw UTF-8 F value alone when comparing shape cost.
