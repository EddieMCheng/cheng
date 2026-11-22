# Image to editable VD

The tool fits compact **F** programs to still graphics and renders them using the checked-out VD engine. It runs separately from the editor. Start with light or colored graphics on a dark or transparent background. The first viewport uses black with additive blending, so black-on-transparent graphics need a light-ink version. Disks and regular polygons can be filled or combined with a subtractive cutout to model thick outlines. Detailed fills, photos, depth, and behavior reconstruction remain limited. A partial match is still exported with its measured error.

## Setup

Use Python 3.11 or newer, Chromium with WebGL, and an environment outside the checkout for datasets and weights.

```sh
python -m venv /tmp/vd-image-venv
. /tmp/vd-image-venv/bin/activate
python -m pip install -r tools/vd-image/requirements.txt
python -m playwright install chromium
```

For installed Chromium, set `VD_CHROMIUM=/usr/bin/chromium` in place of the Playwright download. Install `requirements-train.txt` for model fitting and checkpoint use. To use CUDA, install a PyTorch build for the machine's CUDA version and pass `--device cuda`. Install Ollama and run `ollama pull gemma4:e4b` for optional local coaching. This workflow sends images only to Ollama on loopback when requested.

## Run

From the repository root:

```sh
python tools/vd-image/vd_image.py convert icon.svg /tmp/vd-result
python tools/vd-image/vd_image.py generate /tmp/vd-pilot --attempts 1000
python tools/vd-image/vd_image.py generate /tmp/vd-corpus --seed 1000 --attempts 40000 --accepted 20000
python tools/vd-image/vd_image.py train /tmp/vd-corpus /tmp/vd-model.pt --device cuda
python tools/vd-image/vd_image.py evaluate /tmp/vd-eval.json licensed-icon.svg --dataset /tmp/vd-corpus --checkpoint /tmp/vd-model.pt
```

The accepted-count target includes held-out cases. The training command uses only the train split and chooses the best validation checkpoint. Start evaluation with a small `--limit` to measure runtime. Supply real evaluation images separately in an evaluation-only directory. Start repeated experiments in fresh output directories.

Use `evaluate /tmp/vd-real.json --manifest tools/vd-image/benchmarks/bootstrap-v1/manifest.json --budget 12` for the fixed evaluation-only set of 24 outline, filled, and repeated icons. The manifest records the hash of each input. The fixtures are from Bootstrap Icons v1.13.1 under the included MIT license, with `currentColor` replaced by white for the black VD viewport. Run the same command with `--camera 1 1` for a fixed-camera control. Report failures by quality, bytes, or both. Keep these assets out of `learn` and training.

The filled and cutout recipes passed 8 of 24 icons with a fitted camera and 6 with a fixed camera. With the repeated-fill recipe, 11 of 24 pass at the same 12-render budget. The three added passes are horizontal dots, vertical dots, and a filled grid. Regenerate training corpora with the current codec policy before training on the new shapes.

The repeated-fill recipe detects similar disconnected components and tries rows and columns. It fits their spacing in VD world coordinates and shares one child form under a negative-count F parent when the centers are evenly spaced. `VP=4,Vu=.25` and `VP=2,Vu=.5` give two ways to reduce radial distortion while keeping the near-center scale. The renderer scores each candidate against the same target. Generate extra examples with `generate /tmp/vd-stamps --family stamps --attempts 24` to learn from horizontal, vertical, and diagonal rows and small grids. Only byte-qualified pairs enter training.

The `taper` and `arc` families use the same parent sampling for scale and rotation. A straight row with an evenly changing radius shares a child and uses parent `u±…`. A circular sweep moves a round child away from the parent's center and uses parent `v±…` to place each copy. The fitter orders detected disks around the circle and checks that their angles are evenly spaced before emitting one parent. Generate these families separately with `--family taper` and `--family arc`.

The `list` family detects horizontal bars with or without bullets. It tilts a filled square with child `w` and turns it into a bar in the image plane with parent `v`. One negative-count parent moves the entire row, including a bullet if present. The list fitter tries flatter views such as `VP=32,Vu=.031` to reduce the thickness variation caused by each tilted square's depth. The two list fixtures raise the benchmark to 13 of 24 passes. Generate new examples with `--family list`. The bar adds a model token, so retrain using the current corpus policy for this vocabulary.

Add `--checkpoint /tmp/vd-model.pt` to `convert` for model proposals. Add `--gemma` to `convert` or `evaluate` to compare local coaching. Harvest improved, byte-qualified programs into a separate directory with `learn /tmp/vd-discoveries fresh-icon.svg --holdout licensed-icon.svg --gemma`. Rebuild a model with `train ... --discoveries /tmp/vd-discoveries`. Exact normalized target hashes and held-out programs are excluded from the training split. Keep near-duplicates and asset families separated manually for real images.

`convert` writes `image.f.txt`, `image.g.txt`, the rendered `image.png`, editable `D_Image_VD.txt`, and `report.json`. To open the D file from a URL, place it beside `eddie/V.html` and use `?D_Image_VD`.

## Text and image input in V.html

Open **Generate from text or image** in `eddie/V.html`. Try “Three rows of four blue dots, smaller from left to right”, “A yellow bar chart with values 12, 12, 24, 24”, or “Two lanes of four scooters, make the back lane smaller, leave the second bay empty”. The panel previews the scene and downloads its editable D file. Prompts can request still scenes, timed rotation, or rotation by dragging the canvas. Lane numbers start at the front and bay numbers start at the left.

The built-in prompt interpreter and the two small routing models run in JavaScript. The routers select scene families and fitters. The Python image checkpoint can run on the local service. That service also enables image uploads and the full codec check for static prompts. Start it from the repository root with Node.js and the regular conversion dependencies installed.

```sh
python tools/vd-image/vd_image.py serve
```

Open `http://127.0.0.1:8765/eddie/V.html` in the browser on the computer running the service. For a phone, use the address of the service on your local network or your workspace's forwarded preview. Use `--host 0.0.0.0` when you intend to reach the service from another device on a trusted network. Pass `--checkpoint /path/to/model.pt` to use the existing PyTorch image model. Pass `--gemma gemma4:e4b` when local Ollama is running with that model available. The prompt interpreter returns a typed recipe for the shared compiler.

Use the same compiler from the command line to save F, G, D, the VD render, the intended SVG, and a report.

```sh
python tools/vd-image/vd_image.py text 'An orbit of eight cyan rings' /tmp/vd-text-example
python tools/vd-image/vd_image.py text-corpus /tmp/vd-prompt-corpus --attempts 36 --image-test
```

The corpus command saves the prompt paraphrases, raster, F/G/D, and byte comparison for every qualified scene. It holds out complete scenes, trains fresh text and image family routers, and measures both routes on the same held-out layouts. `--image-test` also reconstructs the held-out rasters through the ordinary image converter. `browser-model.json` contains the JavaScript routing weights. The existing primitive checkpoint uses its own Python training command. The byte gate for text compares the still rendering with the intended SVG and raster alternatives. The panel shows render checks even when a still scene exceeds its byte budget.

To continue training, generate a new corpus with a different seed and compare the new checkpoint with the previous one on the same fresh holdout.

```sh
python tools/vd-image/vd_image.py text-corpus /tmp/vd-new-corpus --attempts 150 --seed 91243
python tools/vd-image/vd_image.py train-prompt /tmp/vd-prompt-corpus /tmp/vd-new-corpus /tmp/vd-prompt-trained
python tools/vd-image/vd_image.py serve --shape-model /tmp/vd-prompt-trained/shape-model.json
```

`train-prompt` checks each admitted pair's raw UTF-8 F byte count and separates matching layouts across splits, including recolors and charts with identical ratios. It retrains the JavaScript routers and fits a model that learns mark shape and taper from pixels. The learned shape model combines those predictions with the detected layout and count, compiles a small set of recipes, and renders them in VD. `summary.json` reports routing, exact F, and byte-qualified image reconstructions. `qualified-pairs.zip` contains the training and test pairs used in the run.

In **Generate from text or image**, choose an image and use **General** to try the loaded shape model. It handles repeated, separated dots, discs, rings, squares, and triangles on the compiler's centered rows, columns, grids, and orbits. The service uses a learned result when it passes the visual and byte checks and falls back to the general fitter otherwise. Publish `browser-model.json` as `eddie/vd-prompt-model.json` to use its new routing weights in the viewer.

`text-corpus --curriculum structured-compact` adds uneven heights, zero-height bars, and varied fleet gaps. The compact compiler shares bar keyframes and samples a contiguous range of scooter frame keys. `structured-multilane` adds more three-lane fleets and tests pale colors that need fewer F channel overrides. Both curricula run the same visual and raw F byte gate.

```sh
python tools/vd-image/vd_image.py train-structures /tmp/vd-structures /tmp/vd-training-corpus \
    --holdout /tmp/vd-separate-corpus --baseline
python tools/vd-image/vd_image.py serve --structure-model /tmp/vd-structures/structure-model.json
```

Select **Charts** or **Wheeled fleets** in V.html to try the fitted model. It reads bar counts and height ratios from pixels and estimates fleet spacing, scale, color, and vacant bays. It can recover a translated or uniformly scaled chart by setting the camera in G. VD renders the candidate and checks its visual and byte scores before the service uses it. The upload endpoint only runs inference.

`tools/vd-image/train_until.py` keeps growing and testing checkpoints through a supplied UTC deadline. Supply one or more completed training corpus directories, a separate `--holdout` directory, and a future `--until` timestamp such as `2026-11-22T18:00:00Z`. The first checkpoint freezes its holdout geometry. Later cycles exclude those geometries from training. Read `status.json` for the active stage and `rounds.jsonl` for the completed results.

Use `convert panel.svg /tmp/vd-panel --grouped-signals` to try native F parents for two separated rows of repeated signals. The supported layout has bar-and-dot motifs above triangle-and-ring motifs, with even spacing and optional gradual size changes. The fitter estimates each parent's count, spacing, height, and scale from visible components. It uses `VP=2,Vu=.5` and checks up to 12 grouped candidates within the budget specified by `--budget`. The regular converter gets its own render budget and supplies the result when grouping is unavailable or produces a weaker candidate. A grouped report records `method: grouped-signals` and lists the parent counts under `parents`. Use the D file to edit the parent and child transforms.

Use `convert orbits.svg /tmp/vd-orbits --grouped-radial` for two or three concentric groups of repeating filled marks. The fitter groups evenly spaced bands with matching repeat counts, fits their angular offsets, and emits one rotating F parent per count. It expects at least two bands per parent and can separate lightly touching marks if each retains a distinct center. It uses the same camera and render budget as the signal fitter and compares its result with the regular conversion. Select one grouping mode per conversion.

Use `convert mixed.svg /tmp/vd-mixed --grouped-mixed` to detect radial groups and horizontal signal rows in the same image. The mode fits marks left over after grouping as standalone forms. It looks for gutters between regions, supports an independent mark inside an orbit, and uses the flatter camera `VP=8,Vu=.125` for a shared projection. The grouped candidate uses at most half of `--budget`, up to six renders. The regular converter uses the remainder, or the entire budget when the grouped pass makes no proposal. The byte and quality checks score the complete render. The report lists the chosen parent groups, standalone form count, and budget allocation.

When the mixed fitter finds no row or radial proposal, it can also recognize two to four vertically repeated outlines with matching interior indicators. It estimates the rim and opening from visible contours and supports panels that share a border. This fallback uses `VP=32,Vu=.031` to reduce skew in the tilted fills and reports the parent kind as `outlined-panel`.

If those fitters find no proposal, mixed mode also checks evenly spaced rows of discs, bars, and outlined tiles. Parallel rows with the same pitch can share one F parent with several children. The fitter checks candidate renders against the byte gate and shares the existing render budget with the regular converter. It uses a flat view, reports `repeated-motif` parents, and can approximate rounded tile corners with straight edges.

The same fallback fits bar stacks that share a left edge, center, or right edge, including uneven widths. For progressively varying widths it also tries one flat F triangle strip using `8a` and a parent `w` spread. The spread changes the projected width while preserving the bar's height. If a stack has a separate narrow arrow, the fitter also tries a repeated arm and a straight or bent shaft. Other fits repeat a cutout child for evenly spaced openings, or pair a horizontal or vertical chevron with two repeated outlines. Reports identify these parts under `parents`.

The mixed fallback also fits complete outlined circles arranged around a common center, such as the Seed of Life. Bands with the same repeat count share a rotating F parent, with editable offsets for each child circle. Center circles and boundary rings are emitted together under a separate parent. The report records these as `circle-orbit` and `concentric-ring`. The byte check tests SVG and SVGZ versions with both explicit circles and reusable rotated groups.

For dense hexagonal lattices, the fitter verifies support for every circle in the third or fourth shell. One six-copy F parent sets the scale and orientation. Its children define a single sector. A `d` midpoint can reuse two circles with identical radius and color, and centered rings use sample counts relatively prime to six so the rotations interleave their points. Reports label these exports `hex-lattice`. The byte gate also checks an SVG made from a single reusable sector.

Use `convert lattice.svg /tmp/vd-lattice --lattice-search --budget 12` to try a wider raster search for these two lattice structures. It ranks candidate poses and checks up to four distinct ones against the image before rendering. `--lattice-checkpoint /path/to/lattice-ranker.npz` runs the same search with a trained ranking model. Both options use mixed mode and share its existing F render budget and byte gate. The `.npz` ranker needs only the standard conversion dependencies at inference time.

Add `--fit-lattice-strokes` to measure stroke width away from circle crossings and try point size `VS` and edge fade `VB`. This option enables the wider search and can be combined with `--lattice-checkpoint`. The full mixed-mode F search runs first. When it finds a qualifying lattice, up to two of the remaining renders test point settings on that same F. A style is used when it improves the visual score and passes the byte gate. The selected settings are exported in G and D.

Use `convert dial.svg /tmp/vd-dial --composed-radial --budget 12` to try full radial compositions. The fitter estimates the center and frame, then looks for repeated tick marks, visible hands, circular accents, and color-separated ornament. It writes editable F parents and compares the complete scene with raster encodings and compact SVG versions using shared shapes. For filled faces, candidate selection also measures how closely the lighter details match. The search uses up to three of the existing mixed-mode renders and leaves the rest available to the usual fitters. Reports record `composed_radial_renders` and name the recovered groups under `parents`.

This mode also recovers F `d` morphs when evenly spaced, separate petals change radial offset, size, projected shape, or color. A negative-length parent repeats the petal and spreads `d` across two editable endpoints. The sequence can travel once between the endpoints or return to the first one. Reports identify these groups as `radial-morph` and give the endpoints and sequence type. Separate inner and outer bands can use independent morphs.

Use `train-morph /path/to/pairs morph.npz --epochs 120` to train a small radial morph model from random weights with the training dependencies. The corpus must provide verified F pairs and the independent source geometry for each morph band. Training reserves whole images for validation and records source and image fingerprints. Use `convert petals.png /tmp/vd-petals --morph-checkpoint morph.npz --budget 12` to try that checkpoint. The model ranks band sequences and adjusts the geometric endpoints from the measured petals. The normal F serializer, render budget, and visual and byte checks apply. Reports identify the selected morph decoder as `learned` or `analytic`. Numeric checkpoint inference uses the standard conversion dependencies.

Use `convert bridge.png /tmp/vd-bridge --cable-bridge --budget 12` for front-facing cable-stayed bridge illustrations. The fitter measures the horizontal deck, upright piers, and straight cables that converge near the top of each pier and meet the deck at regular intervals. Each cable group uses a negative-length F parent and a `d` spread between line recipes. The full scene competes with raster formats and compact SVG variants, including SVG that reuses a cable fan with transforms. Bridge fitting uses up to three renders from the shared budget. Reports give the recovered cable counts when the bridge is selected and include its byte and quality results when the regular fitter is selected. The fitter expects an isolated silhouette on the dark viewport.

Use `convert school.png /tmp/vd-fish --fish-school --budget 12` for illustrated schools of separate fish on the dark viewport. The fitter measures elliptical bodies, contrasting forked tails and dorsal fins, and bright eyes that indicate heading. One repeated F parent per school controls position, size, and turn. The fitter supports straight progressions, circular arcs, complete circles, and spirals where fish size changes in proportion to the distance from the center. When size changes along a fixed-radius arc, `x` and `y` spreads compensate for the `u` spread within the fit's position tolerance. In a curved school, the parent's `v` spread turns each fish and rotates its offset from the center. The full render competes with shared-shape SVG and the regular codec alternatives. The mode uses up to three renders from the shared budget and records the path, fish count, fitted child geometry, and compensating pivot endpoints when used.

Use `convert fleet.png /tmp/vd-fleet --wheeled-fleets --budget 12` for side-view drawings of three to eight disjoint wheeled objects with contrasting wheels and frames. The fitter groups related objects, fits a position and scale spread for each set, and shares frame and wheel keys across parents. Several parents can represent separate lanes or leave bays empty. The camera can use small `Vu` values for compact F coordinates, and the exported G also carries the blend setting. The mode uses up to six of the shared renders and compares the result with the supplied format, compact SVG using shared objects, and the regular codec alternatives. Reports record `wheeled-fleets` when this method is selected. When the scene or camera falls outside the supported fit, the usual converter supplies the result.

Use `chart chart.svg /tmp/vd-chart --budget 12` for an editable export of one horizontal color strip with a nearby horizontal axis or evenly spaced vertical ticks. The command keeps the detected segment boundaries and colors when grouping repeats, then reads back the rendered vertices to check segment count, position, color, and axis geometry. The output includes the regular F, G, D, image, and report files when it finds a strip. The report marks unresolved labels or other unmatched artwork as partial. A partial export can still be edited in VD. The report records the visual and F-only byte gate independently of that status.

Conversion, evaluation, and discovery fit two numeric G settings within the render budget. `VP` controls the projection and `Vu` controls scale. The fitted view is saved in G and reported for reproducibility. Use `--camera 2 .5` to pin a view, or `--camera 1 1` to use the original view. Synthetic generation still uses the fixed front view. The gate scores the camera-adjusted render against the original normalized target and counts only the UTF-8 F value. This can correct VD's radial distortion and overall scale. Arbitrary source-image warps and tilted views remain outside this fit.

## Byte gate

All accepted pairs have a valid bounded `F` with a visual error at or below 0.27. The sweep considers the supplied source and complete SVG, compressed SVG, GIF, JPEG, PNG, WebP, AVIF, JPEG 2000, and JPEG XL alternatives. Raster encodes are tested at 256, 128, and 64 pixels and scored at the same 256-pixel viewport. SVG is tested with traced and geometry-derived variants. Qualifying alternatives may be at most 0.02 above F on the same normalized error. The trained corpus only contains pairs whose raw UTF-8 F size is at most the smallest qualifying file found. An equal size qualifies.

The sweep is reproducible for the recorded codec and renderer versions. It provides evidence against the tested encoders and settings. When a supplied source is SVG, the sweep also tests its gzip-compressed SVGZ bytes. To widen the corpus comparison, extend the candidate list and regenerate the corpus with a bumped policy version. Codec failures abort corpus generation. Rejected cases appear in `decisions.jsonl` and only the accepted cases appear in `pairs.jsonl`. A low-scoring conversion is marked partial independently of the byte rule.

## Checks

```sh
python -m unittest discover -s tools/vd-image
VD_IMAGE_BROWSER_TEST=1 VD_CHROMIUM=/usr/bin/chromium python -m unittest discover -s tools/vd-image
```
