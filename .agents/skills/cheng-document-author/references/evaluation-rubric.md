# Verify the requested result

Use the smallest test that can disprove a design. A parse, a visible scene, a working motion and a faithful reconstruction answer different questions.

## Native review

Work from the skill folder. The optional probe requires Python 3.10+, Pillow, Playwright and Chromium. It tries `VD_CHROMIUM`, then a `chromium` executable, then Playwright's browser. The prompt builder has no external dependencies.

```sh
python -m pip install pillow playwright
python -m playwright install chromium
python scripts/probe.py examples/D_Pines.txt --centers Trunk
python scripts/probe.py examples/D_Piston.txt --period-ms 5000 --watch Rod.v Slide.x --centers BigEnd SmallEnd Piston
python scripts/probe.py examples/D_Crossing.txt --touch --watch Arm.v Light.g --centers Tip
python scripts/test_examples.py
```

Pass `--player /path/to/eddie/V.html` if the skill is installed outside the Cheng repo. Review G first. The script runs trusted standalone documents in the native interpreter. It intercepts page requests locally, blocks external resources, loads the D via the URL reader and manually samples the renderer. It does not support external F/G includes or arbitrary input peripherals. Normal player startup and live pointer timing still deserve a manual check for interactive work.

In `vd-check/`, open the PNG and JSON with the same name as the D file. Rows show the authored camera and two yaw/pitch offsets in turns. Columns show time samples or release, hold, release. The JSON reports F and G bytes separately, non-background bounds, vertex counts, selected live numeric cells and any requested child centers in world coordinates. A center is the mean of a child's emitted samples, one per parent copy. A partial arc's mean need not be its pivot.

- Use the common period in milliseconds. The loop test checks change within the cycle and compares the two endpoint images exactly. Run it on deterministic periodic work. For a clock or stochastic scene, inspect selected times or the live player instead of requiring a short repeat.
- `--touch` tests a momentary hold via synthetic pointer events at one point. Use a real gesture check for dragging, pressure, tap targets, latched toggles or multiple fingers.
- A uniform frame, including an intentional blank, is flagged. Samples can miss a jump or clip between frames. The native probe does not establish aesthetics or subject identity.

## Review checklist

| Question | Useful control |
| --- | --- |
| Can the subject be recognized? | Compare its silhouette with a close alternative. Verify holes, end stops, depth and proportions at the intended size |
| Is the count correct? | Increment it by one. Check which features change and whether another part accidentally changes too |
| Did the right part move? | Freeze one driver at a time. At the same phase compare the local region, unaffected neighbors and contact point |
| Is the language interpreted correctly? | Reverse direction without changing speed, exchange colors without changing movement, then ask for the same edit in different words |
| Did both objects survive composition? | Toggle each requested part separately, try the wrong owner and examine an oblique angle. If the feature is hidden, record it as unobservable |
| Can the result be saved? | Reload through `V.html?D_Title` and check the same controls. Focus F and G. Confirm the authored F has no baked-in live angles |
| Did compression preserve behavior? | Re-render at the same camera and phases. Prefer clear named relationships over a few saved characters |

Report failed checks explicitly. Fix the source of the mismatch before changing tolerances or cameras. For teaching examples, keep each new relationship easy to locate in both F and G.

## Training evidence and size

When **building training pairs**, keep all wordings, poses and near variants of a held-out source out of fitting. Fit on qualifying complete F forms only. Count distinct designs separately from captions, training states, camera views and repeated predictions. Separate hand-specified construction, nearest whole retrieval, fitted components and unrestricted generation. In a prompt-only evaluation, distinguish correct labels from actual rendering.

Use the existing project codec comparison at the same quality for each required view. Count only the UTF-8 bytes of the F value after the section label, excluding the label, separators outside the value, metadata and G. Preserve internal source whitespace. For saved documents the probe measures the value after the player's line-feed removal. The glyph ± costs two UTF-8 bytes. Avoid claiming total file or animation compression from F alone.

A probe pass is **not** a codec decision. Record canonical F equality when a reference exists, pixel equality, visual thresholds, each changed-region test and the full codec decision separately. If a smaller comparable representation wins, retain the result for diagnosis only. A new camera or supplemental angle may diagnose occlusion but must not silently replace a failed benchmark view.

The orrery and rail chase are exports from the Motion Studio 4 evaluation. Treat them as examples for authoring. Once a model sees them in a prompt, reserve different designs and wording for an independent test. The supplied demonstrations have no automatic status as training pairs.
