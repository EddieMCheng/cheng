# Notation Style

## Naming

Use names that carry spatial or conceptual role:

- Good: `sun`, `earth`, `line_0`, `pt_3`, `UI`, `Selection`, `orbit_`, `paint_`.
- Avoid: long prose ids, framework-like component names, ids that only describe implementation.

Use short names when the pattern is obvious. Use slightly longer names when the concept is educational.

## Property Letters

Preserve the existing property-letter feel:

- `p`: visibility/point/text presence style.
- `l`: count/length/repetition.
- `x y z`: spatial position.
- `r g b`: color.
- `u`: scale/radius.
- `o v w`: orientation/orbit angles.
- `d`: phase/index/data selector.
- `t` scales local radial Y by `1-t` or selects between paths in `A→B.C→D`. Keep the native loop and offline sampler in sync. Use G `time` for motion.
- `a`: draw/type/alpha-like rendering role.

Do not add a new letter unless it earns its place across multiple documents.

## Decimal precision

For generated F and G, choose the shortest decimals that preserve geometry and behavior. Write `.5` and `-.25`, with no trailing zeros. Test simpler values first. Keep exact counts, topology, thresholds and timing. For static outlines check every sampled vertex at the intended viewing scale, aiming below .1 pixel displacement, and inspect coincident edges and all three views. For motion, check the loop boundary and intermediate poses. Leave user-entered values and saved source untouched during editing and loading.

## Symbols

Prefer existing symbolic vocabulary:

- `*` for applying numeric/property modifiers.
- `+` for composing parts.
- `=` for defining grouped form.
- `,` for separating definitions/rules.
- `±` for spread/secondary value.
- `→` for ranges.
- `←` for current object in a range rule.
- `?` and `!` for compact conditional behavior.
- `∞` for modulo (`time/1000/60∞1` is fraction of a minute). `o v w` are turns, modulus 1, not degrees.

## When To Split

Split a dense expression when:

- A subexpression has conceptual value and can be named.
- The same calculation appears twice.
- A beginner document needs to teach one idea at a time.
- A future maintainer would not know what visual behavior changed.

Keep a dense expression when the repetition itself is the explanation.
