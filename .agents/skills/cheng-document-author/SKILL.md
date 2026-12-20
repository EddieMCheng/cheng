---
name: cheng-document-author
description: Create, revise, render or explain Cheng VD visual language. Use for text or image to VD, F geometry and parent/child morphs, G animation and interaction, full D files, clocks, linked mechanisms, multi-object composition, compactness reviews, and local model prompts. Targets eddie/V.html.
---

# Cheng VD authoring

Create the requested visual result in native VD. Treat the interpreter and the user's current document as the authority. Work in the user's units and preserve existing names, defaults, camera, inputs and timing when editing. For changes to the interpreter itself, also consult `cheng-language-maintainer`.

## Choose a deliverable

- A saved scene is UTF-8 `D_Title.txt` with a title, optional settings, `G:…;` then `F:…;`. Save next to `eddie/V.html` for `V.html?D_Title`. See [document anatomy](references/document-anatomy.md) for loading, memory and save behavior.
- For an F or G editor, give the raw value without the section label or final semicolon. For G alone, inspect the target F first. If absent, state which names the fragment expects or supply a tiny companion F. For F alone keep camera settings separate.
- For an explanation or lesson, use [notation to world](references/notation-to-world.md) and [progressive curriculum](references/progressive-curriculum.md). For a model without skill support, see [model setup and transfer tests](references/model-use.md). A local model such as Qwen can use [the compact system prompt](references/local-model.md).

## Design a scene

1. **Identify what must be visible.** From the request or image, extract the silhouette, distinctive parts, colors and empty spaces. Resolve each count, direction, accessory and action to its owner. Separate object size from travel distance, part count from cycle count, and a missing part from a part in a different state. Preserve unspecified parts in edits.
2. **Choose a construction.** Set a frame and an origin. Allocate a parent to each independent pivot or shared transform. Put a whole repeated assembly under a negative parent count. Use a negative child count to sample a primitive. Make one recognizable still before adding motion. See [composition](references/composition.md) and [property reference](references/property-reference.md).
3. **Connect F and G.** Give generated parents and children short names that describe the actual parts, including static geometry. For example, use `RearWheel=Rim+Spokes` in place of placeholder names. Keep morph references and existing G bindings intact. Count names in the UTF-8 F budget. Write down what drives each live property, what stays fixed, and which attachment must follow another part. Compute shared phases and positions once, before their consumers. Derive linked positions from the same pivot, radius and phase. See [motion and input](references/motion.md).
4. **Inspect the result, then revise.** Test the authored camera and two oblique views, more than one phase, and the loop seam or input release. Check the actual edited area separately. A tiny missing pin can disappear in a good overall score. Change one suspected cause at a time. See [verification](references/evaluation-rubric.md).
5. **Deliver the smallest clear working version.** Remove duplicate definitions and redundant settings after rendering. State which checks actually ran and any assumptions that affect the result. If the user asks for code only, return only the requested source.

**Decimal precision.** Prefer the shortest decimal that preserves the drawing and behavior. Try whole numbers, then tenths, hundredths and finer steps only where needed. Write `.5` and `-.25`. Drop trailing zeros. For generated static outlines, aim for less than a tenth of a pixel of displacement at the intended size across all views. Check joins and repeated endpoints separately. Preserve exact counts, drawing modes, time, branch conditions and loop closure. Keep extra digits for sensitive values such as a morph step or rotation if rounding changes the result. Compare against the original before accepting a shorter form.

## Small working example

A five-spoke wheel with a colored tip on every spoke. The parent rotates the complete spoke-and-tip assembly. Its angular spread stays in F.

```text
D_Wheel;SW:256;SH:256;
G:VP=4,Vu=.25,dT=0,go=1,cycleT=(time∞4000)/4000,Rotor.v=.5+cycleT;
F:Rotor*-5*v±.5=Arm*-2*.7y±.7*2a+Tip*-12*.7y*.065u*v±.5*7a*.6g*.2b;
```

Change `-5` for the spoke count, `4000` in both places for the period. Reverse by using `.5-cycleT`. Change both `.7y` offsets and the arm spread together to keep the tips attached. A circular disk spinning around its center looks stationary unless it has an asymmetric feature.

## Load only the closest examples

| Needed technique | Read | Adapt |
| --- | --- | --- |
| Static grouping, taper, precise row | [Pines](examples/D_Pines.txt) | One parent repeats a trunk and two crowns |
| Rotating assembly | [Mill](examples/D_Mill.txt) | One pivot, five repeated sails, stationary tower |
| Coupled rigid parts | [Crank](examples/D_Crank.txt) | Two wheel phases and one translating rod |
| Rotary to linear motion | [Piston](examples/D_Piston.txt) | Derive the slider and rod angle from a fixed-length constraint |
| Touch and state | [Crossing](examples/D_Crossing.txt) | Hold to raise the arm and change the signal |
| Interpolated geometry | [Wings](examples/D_Wings.txt) | Upper and lower pairs share keys with different morph rates |
| Moving reference frame | [Orrery](examples/D_Orrery.txt) | Add an inclined lunar orbit to the planet's center |
| Two moving objects | [Rail chase](examples/D_RailChase.txt) | Separate names and periods, shared staging and parallax |

For more corpus idioms including strips, clocks and UI, consult [example patterns](references/example-patterns.md). Select by geometry and behavior, even when the subject differs. Rebuild unfamiliar silhouettes from parts.

## Tools

Paths are relative to this skill. The Python prompt builder uses the standard library. The optional native probe needs Python, Playwright, Pillow and Chromium. Review G before running it because the player evaluates JavaScript.

```sh
python scripts/prompt.py --profile full --example Crank "Make a two-wheel pump with a shared drive"
python scripts/probe.py examples/D_Crank.txt --period-ms 4000 --watch Left.v Right.v Rod.x Rod.y
python scripts/test_examples.py
```

The PowerShell helpers in `scripts/` create a starter (`new_document.ps1 -Title Name`), inspect a document (`extract_document_parts.ps1 -Path file`) and print a local test URL (`render_smoke.ps1 -Repo path -Document D_Title`).
