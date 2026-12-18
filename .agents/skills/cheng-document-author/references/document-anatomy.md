# Document Anatomy

Cheng documents are compact saved states for `V.html`.

## Shape

Most documents follow:

```text
D_Title.timestamp.gps;
Setting:value;
G:rule,rule,rule;
F:form,form,form;
source-url
```

Documents may be one line or multiple lines. The runtime removes line feeds while loading. Save UTF-8 with LF, one rule per line if helpful, keeping the commas and semicolons. Omit spaces around G names. Use a single F and G section for a new standalone document.

## Where To Save And How To Load

- Put a document next to `eddie/V.html` as `D_Title.txt` so `eddie/V.html?D_Title` loads it.
- `?D_clock` fetches `eddie/D_clock.txt`.
- If that 404s and the name contains `_`, the first `_` becomes a folder: `E_Clock` → `E/Clock.txt`.
- `index.html` redirects to `?D_New`.
- The **save D** button downloads `Dout` to the user's Downloads folder. It does not write the repository. To keep a document in git, write the `.txt` file into `eddie/` (or the matching fallback folder).
- Reveal the button from G: `this.saveDButton.hidden=false`. The element id is `saveDButton`, not `saveFileButton`.

## Header And Settings

The first title-like part names the document and becomes `T`. Settings such as `SW`, `SH`, `Font`, `VS`, `LS`, `Va`, `Vw`, `Vo`, `VP`, `dT`, `C`, `CD`, and `CE` become runtime memory/defaults through `setVar()`. `G` can also set `T='Clock'` after load.

Treat these as authored memory: they preserve camera, timing, visual defaults, and context.

## G Section

`G:` contains behavior rules separated by commas. Use [motion and input](motion.md) for control ownership, expression syntax and motion examples.

Use it for:

- time-based motion, especially modulus-1 angles: `sec.v=time/1000/60∞1`.
- interaction with `Mx`, `My`, `touch`, `drag`, `click`, `Ev`.
- state updates through `D(...)`, `E(...)`, and direct object assignments.
- dynamic labels with `.name`, `.font`, `.align`, `.baseline`.
- simulation equations and UI state.
- revealing interpreter chrome (`this.saveDButton.hidden=false`).

When G drives a property, omit the live snapshot from F. Keep the needed spread in F, for example `Rotor*-5*v±.5` with `Rotor.v=.5+turnT` in G. The live angle changes while the five spokes stay evenly spaced.

## F Section

`F:` contains form definitions.

Use it for:

- points, lines, surfaces, rings, primitives, and groups.
- repetition/count through length/count properties.
- color and alpha/type.
- spatial transform through `x y z u o v w d`.
- composition through `=`, `+`, and `,`.

Do not snapshot live G angles into F (`*0.558v` on a clock hand). Focusing F serializes authored `targetD`, not the current second.

## Source URL

Many documents end with the URL they were saved from. Preserve it when editing existing documents; include it when useful, but do not let it dominate authoring.
