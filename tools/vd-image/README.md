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

Conversion, evaluation, and discovery fit two numeric G settings within the render budget. `VP` controls the projection and `Vu` controls scale. The fitted view is saved in G and reported for reproducibility. Use `--camera 2 .5` to pin a view, or `--camera 1 1` to use the original view. Synthetic generation still uses the fixed front view. The gate scores the camera-adjusted render against the original normalized target and counts only the UTF-8 F value. This can correct VD's radial distortion and overall scale. Arbitrary source-image warps and tilted views remain outside this fit.

## Byte gate

All accepted pairs have a valid bounded `F` with a visual error at or below 0.27. The sweep considers the supplied source and complete SVG, compressed SVG, GIF, JPEG, PNG, WebP, AVIF, JPEG 2000, and JPEG XL alternatives. Raster encodes are tested at 256, 128, and 64 pixels and scored at the same 256-pixel viewport. SVG is tested with traced and geometry-derived variants. Qualifying alternatives may be at most 0.02 above F on the same normalized error. The trained corpus only contains pairs whose raw UTF-8 F size is at most the smallest qualifying file found. An equal size qualifies.

The sweep is reproducible for the recorded codec and renderer versions. It provides evidence against the tested encoders and settings. To widen the comparison, extend the candidate list and regenerate the corpus with a bumped policy version. Codec failures abort corpus generation. Rejected cases appear in `decisions.jsonl` and only the accepted cases appear in `pairs.jsonl`. A low-scoring conversion is marked partial independently of the byte rule.

## Checks

```sh
python -m unittest discover -s tools/vd-image
VD_IMAGE_BROWSER_TEST=1 VD_CHROMIUM=/usr/bin/chromium python -m unittest discover -s tools/vd-image
```
