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

## Direct prompts in V.html

Try `ML_red_violin`, `ML_blue_banjo` or `ML_electric_bass` in F. Instrument bodies can be flat or arched with a depth of 65 to 125 percent. For example, enter `ML_outline_arched_angular_violin_with_scroll_at_110_percent_depth`. Use classical or angular violins with a scroll or open pegs, round or teardrop banjos with a paddle or slotted head, and waisted or spear basses with inline or paired tuners. Missing settings use the first option and 95 percent depth.

Try the horizontal instruments with elliptical sections using `ML_smooth_violin`, `ML_faceted_teardrop_banjo` or `ML_outline_horizontal_electric_bass_with_paired_tuners`. The terms `smooth`, `faceted`, `horizontal` and `lying down` select the horizontal construction. The default horizontal sections are faceted. Upright bodies keep the flat and arched profiles.

Mix a `straight`, `offset`, `hooked`, `bowed`, `slim` or `flared` handle with a `split claw`, `square peen`, `bearded blade`, `broad blade`, `double spike` or `chisel tip`. Try `ML_outline_hammer_with_split_claw_and_bowed_handle_twisted_30_degrees_left`. Give the grip an optional height from 65 to 125 percent and a signed twist from -45 to 45 degrees. The head stays fixed.

Try `ML_red_hammer`, `ML_outline_twisted_hatchet_with_broad_blade` or `ML_outline_slim_pickaxe_with_chisel_tip`. The head outline and its thickness edges share the same anchors. The attachment and handle are fitted separately.

Try `ML_outline_racing_glider_with_straight_wings_and_twisted_sections_at_80_percent_height`, `ML_red_submarine` or `ML_outline_reef_shark_with_crescent_tail`. The default is level sections at 95 percent height. Specify a whole percentage from 65 to 125. Level and twisted profiles each interpolate three training heights. To draw opposite rails around a varying centerline, one repeated parent combines a half-turn with a t spread. Height is stored in u on each rail anchor. Wing, mast and tail choices are fitted separately.

Use `ML_outline_red_laptop_with_faceted_base_and_oval_lid` to combine two shell profiles. Try `ML_outline_suitcase_with_elliptical_tray_and_faceted_cover_with_cross_straps_open_102_degrees`. Name both halves. Mixed profiles support whole angles from 44 to 114 degrees and default to 76 with the short base and lid syntax. The model assigns shape terms to the two halves and interpolates named F groups fitted on matching halves only. The tray and lid have separate native t values. The current G is preserved.

Try `ML_outline_slim_laptop_with_pointing_stick_open_64_degrees` or `ML_outline_blue_console_record_player_with_vinyl_record_93_degrees` in F. The hinged object reader covers laptops, compact mirrors, record players, waffle makers, jewelry boxes and suitcases. Short outline prompts such as `ML_outline_red_laptop` default to 76 degrees. To change the angle, specify one opening angle in whole degrees from 39 through 117. Depth defaults to the midpoint between shallow and deep. Style and fitting default to the first trained option if omitted. The reader learns component choices and numeric F parameters from eligible scenes. It parses degrees explicitly and uses trigonometry to rotate the lid. Generating F preserves G.


Open `eddie/V.html` in a current browser. The hosted and single-file editions use the existing F and G editors directly. Try `ML_red_apple`, `ML_russet_apple_with_leafy_stem`, `ML_latte_mug` or `ML_outline_camp_kettle`. The shape reader supports learned profiles with interchangeable details. Try `ML_trail_running_shoe_with_lace_bow`, `ML_outline_blue_vertical_computer_mouse`, `ML_espresso_mug_with_square_handle` and `ML_mushroom_umbrella_with_knob`. For top details, try `ML_nantes_carrot_with_leafy_stem` or `ML_outline_blue_reading_table_lamp_with_cone_shade`. These style words select the newer profiles. Plain object names still select the previous defaults. Replace the contents of F with a request from the first column and press Enter or tap outside. Then enter the matching request in G. To retain other G equations, add a comma and put the request after them.

| F | G |
| --- | --- |
| `ML_3D bicycle with a rear rack and pedals` | `ML_rotate the whole scene in 3D every 8 seconds` |
| `ML_wireframe chair with back slats but without armrests` | `ML_rotate the whole scene in 3D every 12 seconds` |
| `ML_a windmill with seven sails` | `ML_rotate the sails clockwise every six seconds` |
| `ML_a blue butterfly` | `ML_make the wings flap` |
| `ML_a helicopter with six blades` | `ML_rotate the main rotor every two seconds` |
| `ML_two wheels with a connecting rod` | `ML_make the connecting rod follow both wheels` |
| `ML_eight blue rings` | `ML_make the rings blink alternately` |

F takes one description, extracts an initial pose and rescales the parent transforms to fit the current camera. G stays intact. Existing G equations still apply if a new object shares a name. G expands each request into ordinary rules at its position, leaving F alone. Each G request must fit in one comma-delimited rule. It reads the current F, including handmade drawings. For example, try this F, then `ML_rotate the red wheel every 8 seconds,ML_spin the smaller wheel twice as fast` in G.

```text
Alpha*-7*-.5x*.5v±.5*0g*0b=Spokes*-2*.16y±.16*2a,Beta*-8*.5x*.5v±.5*0r*0g=Twigs*-2*.1y±.1*2a
```

Name an individual parent or child to resolve uncertainty. Remove an existing rule before asking for a different motion on the same property. Escape discards an unfinished request. Use **Undo generation** or Ctrl/Cmd+Z immediately after generation. **save D** exports normal VD code. The prefix only runs on live editor input. Existing F_, G_, D files and URL parameters keep their normal meaning.

The offline text workshop and motion readers combine trained predictors with native F constructions. Try “For my pocket compass, put four divisions on the dial. Close it with a hinged lid and leave off the cord ring.” Other supported descriptions include instruments, workshop objects, pairs and spatial edits. The motion reader supports trains, helicopters, orreries, fans, steamers, projectors, daisies, butterflies, jellyfish and fish. Short forms supply defaults for missing counts and timing. For a train and helicopter together, separate the two complete timed descriptions and their flight instruction with `|`.

G uses learned action and target scores with a fixed compiler for rotation, following touch, blinking, pulsing, swinging, flapping, morphing, bouncing, moving between guides and linking horizontal wheel pairs. Windmills, pines, spoke wheels and coupled wheels use explicit recipes. Requests outside these domains can fail or select an unintended object. Review the generated code. Only load trusted VD documents, since ordinary G can execute script.

### Wireframe objects

Use `3D` or `wireframe` to choose the wireframe reader explicitly, especially when another reader knows the same noun. Try `ML_3D Ferris wheel`, `ML_3D excavator` or `ML_3D teapot with handle and lid`. Open **Generate from text or image → Try an example → 3D wireframes** to browse the 250 objects. Selecting a name fills in a prompt with the supported accessories. Edit it and press **Generate VD** to replace the entire scene. The panel takes ordinary text without `ML_`.

The standalone API exposes `await VDModel.wireObjects()` as arrays of the form `[name, ...optionalParts]`. Use `await VDModel.fromText('3D wireframe of a house with windows and chimney')` to obtain the canonical F, G, D, object key and part mask. In the live F editor VD fits the geometry to your existing camera. It poses the parent nodes when the view is straight on. This can expand repeated groups and increase the F byte count.

The classifier learns object selection from words and adjacent word pairs and learns part inclusion from the wording around each accessory. Geometry comes from authored 3D lines and native F groups. The model supports one object at a time. Naming the object is the most reliable way to request it. Individual proportions, color, arbitrary new meshes and complex scenes are outside this reader's training.

The 250-object checkpoint used 29,939 captions from 308 eligible mesh programs. Sixteen objects have two independently attachable parts. Training excludes every assembly and caption that combines both parts. Their 16 complete assemblies matched the canonical F across three wordings, all three camera views and both changed-region checks. Of 73 independent indirect descriptions, 43 passed all checks. The byte gate compares the raw UTF-8 F value with comparable encodings in every view before any rescaling by the live editor.

To retrain using the wireframe archive, point the commands below at its extracted directory. The first step checks the source hashes, three-view grades and holdout exclusions. The trainer checks the native F fragments against their admitted complete programs. Omit `--install` to keep the checkpoint in the archive directory only.

```sh
python tools/vd-image/wire_corpus.py /path/to/VD-Wire-Training
node tools/vd-image/train_wire.cjs /path/to/VD-Wire-Training --install
```

### See-through outlines

Use `ML_outline` in the live F editor. The existing `ML_3D`, `ML_mesh` and `ML_clean mesh` readers remain available. Try these outline prompts.

```text
ML_outline spindle chair on sled runners
ML_outline round table on a pedestal
ML_outline lamp with a dome shade and tripod
ML_outline hourglass vase with a rolled lip and eight ribs
```

The optional workshop example picker lists three combinations per original object and two for each adjustable design. Mix one part from each original design, or request 6, 8 or 12 ribs on a curved vessel or lamp. Flat panels retain perimeter lines, with separate strokes for features such as slats and shelves. Curved profiles use rings and repeated meridians. Both keep rear edges visible. To inspect another side, enter `ML_rotate the whole scene in 3D every 8 seconds` in G. The live F editor keeps the current G and fits the drawing to it. This can expand repeated groups when baking a viewing angle into F.

Call `await VDModel.outlineObjects()` for example prompts or `await VDModel.fromText('outline round table on a pedestal')` for the native program. The outline family covers chairs, tables, stools, benches, sofas, bookcases, beds, cabinets, bottles, goblets, vases, bowls, planters, lamps, mugs and lanterns. Use one English object name per prompt. Unspecified parts take the first option. Unsupported modifiers can be missed.

The training set has six complete assemblies per object and three withheld combinations per object. The source shapes were authored as VD parts and line geometry, drawing on measurements from Kenney's CC0 models. Text classifiers learn object and part choices. The program fitter infers changing numeric fields from examples with 6 and 12 ribs, with 8 reserved. A small fixed parser reads the requested rib count. The reader can recombine known parts but cannot infer arbitrary unseen topology from prose.

The original reader used 6,030 captions from 96 whole assemblies that passed the size, three-camera and changed-region tests. The training archive includes the ledger, source meshes, camera views, captions and the separate test set. To install just the original reader, use

```sh
node tools/vd-image/train_outline.cjs /path/to/VD-Outline-Training --install
```

#### Adjustable outlines

The current model adds eight designs with independent width and height in drawing units. Enter whole numbers as width × height, use words such as `narrow` and `tall`, or leave a dimension at its midpoint. The display scales the complete drawing to fit the current view.

```text
ML_outline greenhouse with left door 28x26
ML_outline arched chair with cushion 20x40
ML_outline bunk bed with right ladder 38 wide and 34 high
ML_outline tall lighthouse with three stripes
```

| Design | Width | Height | Details |
|---|---|---|---|
| Arched chair | 16–24 | 34–46 | Bare seat or cushion |
| Bunk bed | 32–44 | 28–40 | Left or right ladder |
| Arched window | 22–34 | 36–46 | Two or four panes |
| Greenhouse | 24–32 | 22–30 | Left or right door |
| Corner desk | 32–44 | 16–24 | Left or right return |
| Glass table | 32–46 | 14–26 | Lower shelf or crossed legs |
| Lighthouse | 18–28 | 38–52 | One or three stripes |
| Hourglass | 18–30 | 32–46 | Three or four posts |

The extension uses 7,056 generated captions anchored to 64 additional qualifying objects. The classifiers select the design, detail and descriptive size words. A parser reads explicit numbers. The fitter learns how each varying number in the native F program changes with the two dimensions from four corner examples per design and detail. This supports intermediate sizes within those structures. Negation and unfamiliar shapes remain unreliable. The training archive includes the earlier checkpoint as `previous.js`. Rebuild the combined model with

```sh
node tools/vd-image/train_proportions.cjs /path/to/VD-Proportions-Training --install
```

#### Depth and corners

For the profile reader, give three integer dimensions in width × height × depth order. Type the word `radius` and a number for the corners, or `bevel` on a table. Depth, radius or bevel selects this reader for a chair, greenhouse or table. The other subjects can be named directly. Missing measurements use their middle value. Specifying `square` for a table makes the depth equal to the width if no depth is given.

```text
ML_outline travel trailer with left door 36x26x22 radius 4
ML_outline square glass table with crossed legs width 30 bevel 4
ML_outline arched chair with vertical slats 23x40x19 radius 4
```

| Form | Width | Height | Depth | Corner size | Details |
|---|---|---|---|---|---|
| Greenhouse | 24–32 | 22–30 | 22–36 | 3–9 | Left or right door |
| Steamer trunk | 28–38 | 18–26 | 16–28 | 2–6 | Lock or straps |
| Arched chair | 20–26 | 34–46 | 14–24 | 2–6 | Rail or slats |
| Glass table | 26–38 | 16–26 | 20–38 | 2–6 | Shelf or crossed legs |
| Travel trailer | 32–40 | 22–30 | 16–28 | 2–6 | Left or right door |
| Jukebox | 20–28 | 38–48 | 12–22 | 3–9 | Round speaker or grille |

The model fits varying F values by linear regression on complete admitted training objects. Classification selects a subject, detail and descriptive size words. Explicit measurements are parsed directly. The reader needs five independent dimension settings for each structure. Only familiar structures can be resized. Refit the combined checkpoint from the profile training archive with

```sh
node tools/vd-image/train_profiles.cjs /path/to/VD-Profiles-Training --install
```

#### Roofs and spouts

Describe a subject, a component and a detail. The model combines programs learned from complete size-qualified objects. The subject and the requested roof or spout can appear together for the first time at inference. The boundary between parts is specified by the training drawings. The two numbers are width and depth for buildings and vehicles, or width and height for vessels. The table gives the detail options.

```text
ML_outline birdhouse with a gable roof and perch 30x25
ML_outline railway carriage with two windows and barrel roof 34x22
ML_outline teapot with a straight spout and overhead handle 22x25
ML_outline ewer with a flared spout and side grip 24x22
```

| Subject | Details |
|---|---|
| Birdhouse | Perch or landing shelf |
| Doghouse | Nameplate or round window |
| Garden shed | Left or right door |
| Railway carriage | Two or three windows |
| Barn | Loft hatch or hayloft window |
| Market stall | Counter or striped awning |
| Teapot, coffee pot or ewer | Overhead handle or side grip |

Use a gable, barrel or gambrel roof on the first six subjects. Width runs from 24 to 36 and depth from 18 to 32. For a straight, gooseneck or flared spout use a vessel with width from 18 to 26 and height from 20 to 30. Short requests can miss parts. The classifiers recognize limited English vocabulary and the decoder uses explicit dimensions. To reproduce the complete checkpoint from the assembly training archive, run

```sh
node tools/vd-image/combine_outlines.cjs /path/to/VD-Assemblies-Training --install
```

#### Oval lamp shades

Choose a mount and a shade. Dimensions are shade width and depth, with width 24–36 and depth 12–20. The default is 30×16. Each mount can take a dome shade, tapered shade or schoolhouse shade.

| Light | Mount options |
|---|---|
| Table lamp | Round base or tripod |
| Pendant light | Single cord or twin cables |
| Wall sconce | Round plate or square plate |

```text
ML_outline table lamp with a dome shade and tripod 30x16
ML_outline pendant light with a tapered shade and twin cables 33x14
ML_outline wall sconce with a schoolhouse shade and round plate 27x18
```

The model learns from complete fixtures. Each oval end uses one rotating parent for its ribs. The straight sections have perimeter edges. Requests that specify a rib count still use the earlier lamp model.

#### Open boats

Choose a canoe with end thwarts or a center yoke, a sea kayak with deck straps or a cargo hatch, or a skiff with a middle seat or outboard motor. Specify a pointed, rounded or square bow. The two numbers give the beam (16–24) and depth (4–10). Without numbers the model uses 20 and 7.

```text
ML_outline canoe with center yoke and pointed bow 22x8
ML_outline sea kayak with cargo hatch and rounded bow 20x7
ML_outline skiff with middle seat and square bow 21x6
```

Use `ML_outline deep vee kayak with a rounded bow and cargo hatch 20x7` for a keel and angled lower frames. The model also recognizes `keeled` and `V bottom`. An unspecified bottom keeps the flat profile.

A vocabulary model reads short contrasts such as `ML_outline kayak with rounded bow 20x5, no straps, use a hatch`. The original hull and deck geometry weights stay fixed. The reader can confuse less familiar bow descriptions.

The model learns the hull and deck from separate groups of F coordinates. A negative scale paired with a half-turn mirrors each rail across the keel. Short ribs run toward a common guide point below the boat.

#### Instrument bodies

Choose an acoustic guitar, ukulele or mandolin with a pinched waist, rounded body or pear body and a square or pointed headstock. Give the width from 16 to 24 and depth from 4 to 10. Defaults are 20 and 7.

```text
ML_outline acoustic guitar with pinched waist and square headstock 20x7
ML_outline ukulele with rounded body and pointed headstock 18x8
ML_outline mandolin with teardrop and flat peghead 22x6
```

The instrument and the requested silhouette both affect the learned outline. A zero-count group holds the contour points. Two shared paths mirror the same landmarks across the neck and repeat them front to back.

A carved, arched or bowl back adds an inset rim and angled ribs. The back style has its own trained vocabulary. A flat peghead describes the neck and leaves the choice of back alone. Unspecified backs use the original flat construction.

```text
ML_outline carved acoustic guitar with a pinched waist and square headstock 20x7
ML_outline bowl back ukulele with full shoulders and a flat peghead 22x8
ML_outline mandolin with a teardrop and peaked peghead 22x6 and an arched back
```

### Detailed mesh wireframes

Type `ML_mesh chair` in F for all the triangle edges or `ML_clean mesh chair` for the edges that define the shape. Try `ML_mesh laptop`, `ML_mesh potted plant` or `ML_clean mesh round floor lamp`. Use `ML_rotate the whole scene in 3D every 8 seconds` in G to inspect the back. The input panel lists the supported objects in **Triangle edges** and **Crease edges**. It accepts the same prompts without `ML_`.

Use `await VDModel.designObjects()` to list `[name, ...styles]`. A call to `await VDModel.fromText('mesh laptop')` returns the selected object, its `style`, F, G, D and the canonical F byte count. The default is `all` when available, otherwise `creases`. Request `full mesh` or `clean mesh` to require one specific style. The original `3D` reader still handles its 250 objects and accessory requests.

This separate text classifier was fitted to 3,030 short English captions for 40 designs from the [Kenney Furniture Kit](https://kenney.nl/assets/furniture-kit) (CC0 1.0). It chooses a compiled native F program for a single known object. It cannot infer arbitrary new geometry. The compiler reads indexed triangles after node transforms, shares vertices across morph paths and uses repeated parents for rotational symmetry. Clean mode removes coplanar triangulation seams. Both modes show edges through the object.

The 72 programs comprise 36 full meshes and 36 crease drawings, with 32 designs in both styles. Each program passed three independent source projections and the size check before fitting. The comparison counts only the UTF-8 F value before live view fitting. The original GLB, extracted wire GLB, compressed versions and comparable projected SVG and raster encodings compete with F. The training archive includes the source split, image hashes, captions and grades. To reproduce the text model from the unpacked archive, run

```sh
node tools/vd-image/train_design.cjs /path/to/VD-Design-Training --install
```

### Portable editor and JavaScript library

Serve the checkout on localhost or HTTPS for offline caching. For Android or a computer without a web server, run the following command at the repository root with Python 3 and copy `dist/V.Offline.html` to the device. Open the saved file in a browser with WebGL, Web Workers and DecompressionStream. The file embeds the engine and models. No Python, AI agent or network connection is needed on the device.

```sh
python tools/vd-image/build_offline.py dist
```

The same command builds `dist/VD.Library.js`. Load it as a classic browser script in your own page. The API takes plain text without the editor prefix. Generated wire outlines use part names in F and the embedded D document. For example, a bicycle has separate RearWheel and FrontWheel parents with Rim children. The exported fBytes includes the names. Use `await VDModel.fromText(text,{names:false})` to replay the original compact prediction for comparisons. The live editor applies camera fitting after naming, so its byte count can differ. `fromText` and `fromImage` return promises for scenes containing F, G, D, model and fBytes. `fromBehavior` is synchronous and returns the additional G rules, action and target names. Supply existing G for conflict and relative-speed checks.

```js
const scene = await VDModel.fromText('a windmill with seven sails')
const motion = VDModel.fromBehavior('spin the sails', {F: scene.F, G: ''})
const fitted = await VDModel.fromImage(file, 'auto')
```

The checked-in reader packs support normal builds. `node tools/vd-image/train_behavior.cjs` refits G command and target weights from synthetic commands and authored layouts. These examples do not add image/F training pairs. To reproduce the two larger packs from the trusted archived workshop and motion runs, use `python tools/vd-image/export_readers.py OUTPUTS` then `node tools/vd-image/check_readers.cjs OUTPUTS`. Run `python tools/vd-image/check_library.py dist/VD.Library.js OUTPUTS` to check the combined router against the same archived predictions. For browser tests set `VD_IMAGE_BROWSER_TEST=1` and run `python -m unittest discover -s tools/vd-image` with the dependencies above.

### Full scene and image input

For the separate conversion tools, open `/eddie/Workshop.html` on the local VD service and expand **Generate from text or image**. Try “Three rows of four blue dots, smaller from left to right”, “A yellow bar chart with values 12, 12, 24, 24”, or “Two lanes of four scooters, make the back lane smaller, leave the second bay empty”. The panel previews the scene and downloads its editable D file. Prompts can request still scenes, timed rotation, or rotation by dragging the canvas. Lane numbers start at the front and bay numbers start at the left.

The built-in prompt interpreter, recipe compiler, and on-device image fitters run in JavaScript. Choose **Automatic on this device**, **Shapes**, **Charts**, or **Wheeled fleets** for supported dark-background images. The browser fits the layout, renders candidate F and G in VD, and lets you download the editable D. The input image stays on the device. The chart fitter recognizes a horizontal axis and can recover a modest shift or zoom in G. The fleet fitter expects separated side-view scooters, including several lanes and empty bays.

Serve the viewer as static files over HTTPS or localhost. After the browser caches the viewer, the on-device fitters and built-in prompt interpreter also work offline. The browser size check counts the UTF-8 F value against the input file, recipe SVG, and formats the browser can encode. It uses PNG, JPEG, WebP, AVIF when available, and SVGZ when gzip is available. The full training sweep uses additional codecs and encoder settings.

The optional local VD service enables the other image fitters, the Python checkpoint, local Gemma prompts, and the full codec check for static prompts. Start it from the repository root with Node.js and the regular conversion dependencies installed.

```sh
python tools/vd-image/vd_image.py serve
```

Open `http://127.0.0.1:8765/eddie/V.html` for direct F and G editing. Use `http://127.0.0.1:8765/eddie/Workshop.html` for the separate conversion panel. For a phone, use the address of the service on your local network or your workspace's forwarded preview. Use `--host 0.0.0.0` when you intend to reach the service from another device on a trusted network. Pass `--checkpoint /path/to/model.pt` to use the existing PyTorch image model. Pass `--gemma gemma4:e4b` when local Ollama is running with that model available. The prompt interpreter returns a typed recipe for the shared compiler.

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

Select **Charts** or **Wheeled fleets** under **Local VD service** in Workshop.html to try a Python checkpoint you loaded with that command. It reads bar counts and height ratios from pixels and estimates fleet spacing, scale, color, and vacant bays. It can recover a translated or uniformly scaled chart by setting the camera in G. VD renders the candidate and checks its visual and byte scores before the service uses it. The upload endpoint only runs inference.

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

### Rail stock and hull descriptions

In the live F editor, press Enter after a request such as

```text
ML_outline steam locomotive with arched roof and twin chimneys 40x15
ML_outline boxcar with pitched roof and plain sliding doors 36x16
ML_outline passenger coach with split windows and a clerestory roof 44x17
ML_outline kayak, rounded bow, deck straps 20x8. Give it a wedge section.
```

Rail measurements are length (32–48) and depth (12–18). The three vehicle families share a fitted roof model. Their cab lengths, eave heights and running gear vary. A boat defaults to the ordinary flat hull. The second hull reader uses short phrases about the underside and a vocabulary check to keep bow descriptions separate. The alternate geometry represents a deep V. Independent designs can have different end sections and fittings.

F changes preserve G. For a moving view use `ML_rotate the whole scene in 3D every 8 seconds` in G separately.

### Repeated details on rail vehicles

```text
ML_outline electric locomotive with 6 vents, paired pantographs and a barrel roof 37x14
ML_outline covered hopper with 4 outlets, end ladder and a gable roof 41x17
ML_outline gallery car with 8 window bays, double deck and a monitor roof 45x15
```

Choose 3–8 of the named feature, a body detail and a roof. The reader extracts the requested count and measurements as integers. The learned coefficients set both the repetition and its spacing along the available length. The fitter uses length divided by count plus one as a supplied input. The body and roof programs come from eligible complete drawings.

### Curved outlines

In F try `ML_outline rolling suitcase with pinched waist and side handle 23x17 squareness 3`.
Use widths 20–30, depths 12–20 and an integer squareness from 2 (round) to 8 (boxy).
Hiking backpacks and drink dispensers also support this control.
The reader learns the accessory, body profile and F fields from qualified examples.
Measurements and squareness are explicit. The test holds out whole body/profile combinations
and intermediate squareness values. It measures interpolation within this design system.

### Rounded rectangular outlines

Try `ML_outline desktop printer with paper feeder and double bevel 23x17 corner diameter 3`.
Slot toasters, portable radios and desktop printers accept whole corner diameters from 2 to 8.
The first dimension is width (20–30) and the second is depth (12–20).
For a rolling suitcase, hiking backpack or drink dispenser, add
`with flat sides and curved corners` to a squareness request to use the section
learned from toasters. The transfer connects the profile to explicit tangent points
and uses ten minus squareness for the diameter.

### Curved fish spines

Try `ML_outline swordfish with sail fin and forked tail 26x9 bend 5` in F.
The three subjects are reef shark, swordfish and flying fish. Each accepts
a crescent, forked or fan tail. Use length 20–40, depth 6–14 and bend 2–8.
The fitted slots use a depth times bend term for the center of each cross
section. Tests cover unseen combinations at smaller sizes within this
design system. The mesh and F share authored construction rules.

### Streamlined outlines

Try `ML_outline passenger airship with twin gondolas and conical nose 33x12 extension 5`.
Research submarines, passenger airships and cargo jets accept a rounded, conical or blunt nose.
Use lengths 28–40 and depths 8–14. Extension 2–8 sets the forward reach in tenths
of the diameter. Fitted parts share eight circular sections and four lengthwise lines.

For sea turtles, manta rays and diving beetles use ML_outline with a detail, shell profile, length 20–26, depth 14–18 and rise 3–7. For example, try ML_outline sea turtle with long flippers and oval shell 21x15 rise 4. The compact programs need the viewer with radial t support.

Try ML_outline dragonfly with curled abdomen and swept wings 24x32 rise 5. Choose sailplane, dragonfly or flying fish, length 20–26, span 28–36 and rise 3–7. For a flying fish, rise selects this arched wing construction and bend keeps the original narrow swimming profile.

Try ML_outline hot air balloon with square basket and pear profile 24x16 taper 5. Choose hot air balloon, amphora or spinning top. Use height 20–26, depth 14–18 and taper 3–7. The top width is that many tenths of the top depth. The compact program uses a repeated trace for the rings.

Try ML_outline perfume bottle with atomizer and fluted waist 24x16 top 5 base 6. Height 20–26, depth 14–18, top 3–7 and base 4–8 apply to the perfume bottle, milk churn and hurricane lamp. For four interior percentages between 20 and 100 use ML_outline amphora with high handles 23x16 taper 5 foot 63 waist 39 shoulder 58 neck 42. Hot air balloons and spinning tops also take four measurements.

Mix profiles in ML_outline milk churn with swing handle, rounded foot, sloping middle and broad collar 23x16 top 5 base 6. Choose rounded, wide or slim foot, pinched, sloping or full middle, and beaded, narrow or broad collar.

ML_outline model rocket with delta fins and column body 23x16 top 5 base 6 also supports bird feeders and church bells with lower flare, column body or bulb body. For the smaller measured amphora export try ML_outline compact amphora with high handles 23x16 taper 5 foot 65 waist 82 shoulder 91 neck 53.

Try ML_outline model rocket with swept fins, flared skirt, straight middle and round crown 23x16 top 5 base 6. The rocket, bird feeder and church bell accept a flared, straight or rounded skirt, a narrow, straight or broad middle, and a tight, sloped or round crown.

Try ML_outline model rocket with strap boosters and hourglass body 23x16 top 5 base 6 lift 1. Choose an hourglass, ogive or pear body. Rockets support strap boosters, escape tower or ring tail. Feeders have a gable roof, twin awnings or dome roof. Bells have a rope wheel, hanging chains or trestle stand. Lift 0 to 2 moves the interior cross sections.

For curved bodies try ML_outline shrimp with fan tail and even body on a wave spine 38x12 bend 5 girth 6. Use a banana, chili pepper or shrimp, choose a body and a fitting, and add a hooked spine, wave spine or arched spine. Bend varies centerline displacement from 3 to 7. Girth specifies height from 4 to 8 tenths of local depth.

Try ML_outline shrimp with walking legs, octagonal ribs and backward lean 38x12 bend 5 girth 6. Section choices are oval, octagonal and diamond ribs. Angle choices are forward lean, backward lean and fanned ribs. The static outline encoder reduces decimals only when all sampled vertices stay within .1 pixel and shared points stay within .01 pixel at a 512 pixel span. Run node test_compact_outline.cjs to verify.

Try ML_outline narwhal with twin tusks, high crown and clockwise twist 38x12 bend 5 girth 6. Airship, narwhal and hummingbird share high crown, deep keel and pinched waist sections with clockwise, reverse or alternating twist. The decoder uses separate upper and lower t values plus changing w along the body. For a simple colored wireframe replace F with ML_red_apple.
