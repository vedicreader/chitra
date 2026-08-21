# An image toolkit three repos wide

How chitra, anya and ramabana fit together so an agent can correct a generated image instead of
re-rolling it. Written before chitra has any code, and it is the plan for chitra's first release.

## The verdict

Worth building, with one change of emphasis. The value is not a library of pixel operations. Pillow
and ImageMagick already have those and neither is short of users. The value is three things a
generative image model cannot do for itself.

Measurement. Where is the car, in pixels, and does its footprint fall inside the fence line? A
reviewer that can answer that numerically stops guessing.

Locality. A masked edit changes the pixels inside the mask and leaves every other pixel bit
identical. Whole-image regeneration cannot promise that, and the second example below is what
happens when it tries.

Provenance. A stack of recorded steps with undo lets the loop back out of a bad edit and try a
different one. Re-prompting a text-to-image model throws away the good parts along with the bad.

## What the two examples show

The first image has an unbroken picket fence drawn across the whole frontage with the car behind
it. The fence line has no gap anywhere along the driveway. The car cannot have driven in. The
model satisfied "car parked inside the fence" and "picket fence" separately and never checked that
one implies an opening in the other. Two measurements catch it. Scan the fence mask column by
column for a run with no fence pixels: there is none. Intersect the fence mask with the car mask:
they overlap, which means the fence is in front, and there is no opening in the columns the car
occupies.

The second image has the gap, and lost the picture to get it. The left half of the fence is gone
rather than half removed, the car sits on the driveway apron instead of inside the yard, and the
whole frame came back repainted: softened weatherboards, smeared foliage, a different sky. The
model regenerated 1.5 million pixels to change about 200,000 of them. A masked edit of the fence
band would have changed 6% of the frame and left the house alone.

Both failures are correctable by the same pipeline. Measure, cut a mask, regenerate inside the mask
only, measure again.

## The division of labour

anya measures. It loads a detector, a segmenter or an embedder and reports where things are. It
knows nothing about editing.

chitra edits. Masks, compositing, colour, geometry predicates, and a bridge to a generative editor
that is always masked. It knows nothing about which model produced a mask. `chitra.mask` takes a
label map or a PNG, and does not import anya.

ramabana runs the loop. It owns the conversation, the tool calls, the reviewer subagent and the
session record. Both toolkits reach it as installed packages that register tools, not as code
ramabana has to know about.

The rule that makes the loop honest: every generative step is masked, composited back by chitra,
and reported with the fraction of pixels that changed and their bounding box. A step that claims to
have removed a fence and changed 94% of the frame is a failed step, and the number says so before
anyone looks.

## chitra

nbdev, Python 3.11, Pillow and numpy in the core install. Every heavier dependency is an extra, the
rule anya already follows for runtimes.

    opencv   inpainting, grabcut, hough lines, guided filter
    magick   the ImageMagick binary, for seam carving, distorts, the format zoo
    anya     the adapter that turns a Pred into a Mask
    api      httpx, for a hosted generative editor

ImageMagick earns an extra rather than a place in the core. Pillow and numpy cover the compositing,
the mask algebra and the colour work at full control. Liquid rescale, `-distort` and PSD reading are
what the binary is for.

### Modules

`00_core`. `Img` load and save with EXIF kept, `items()` for expanding a folder the way anya does,
error types, and `Doc`.

`Doc` is the editing session and it lives on disk. A tool call is sometimes a new process, from the
`chitra` CLI or from a subagent, and an in-memory canvas cannot survive that.

```python
class Doc:
    "One editing session on disk: pixels now, the steps that got here, and named handles."
    def __init__(self, path, root=None): ...
    def step(self, name:str, im, **meta) -> int      # write vN.png, append to steps.json, return N
    def undo(self, n:int=1) -> int                   # back up N steps; nothing is deleted
    def put(self, handle:str, o)                     # a mask or a layer, by name
    def __getitem__(self, handle:str)                # 'car', 'fence', 'v3'
    def history(self) -> list                        # one row per step, for the transcript
```

`<session>/chitra/<name>/v0.png … vN.png` plus `steps.json` and `masks/`. Every intermediate stays
readable, which is what lets a person audit what the agent did.

`01_mask`. A `Mask` is a uint8 stencil the size of its picture.

```python
class Mask:
    @classmethod
    def box(cls, size, xyxy): ...                    # from a detector box
    @classmethod
    def poly(cls, size, pts): ...                    # from points a model or a person gave
    @classmethod
    def labels(cls, m, cls_id): ...                  # from an integer label map, anya's segment output
    @classmethod
    def png(cls, path): ...
    def dilate(self, px:int=1): ...
    def erode(self, px:int=1): ...
    def feather(self, px:int=2): ...                  # the difference between a paste and a halo
    def refine(self, img, px:int=4): ...              # guided filter where opencv is installed
    def largest(self): ...                            # the biggest connected component
    def components(self, min_area:int=64) -> list: ...
    def __and__(self, o), __or__(self, o), __sub__(self, o), __invert__(self)
    bbox, area, area_frac, centroid
```

`02_edit`. The deterministic pixel work. `cut(img, mask)`, `erase(img, mask, fill='inpaint')`,
`paste(img, layer, dxdy, feather=2, harmonize=True)`, `move(img, mask, dxdy)`,
`inpaint(img, mask, method='telea')`, `match_color(layer, img, ref)`, `shadow(mask, angle, blur)`,
crops, resizes, perspective. Nothing here calls a network.

`03_measure`. The predicates a reviewer reads.

```python
def gaps(mask, axis:str='x', min_px:int=8) -> list          # spans with no mask pixels: the fence opening
def footprint(mask, rows:float=0.1) -> tuple                # bottom tenth of a mask: where it meets the ground
def inside(a, b, frac:float=0.95) -> bool                   # is a's footprint within b
def overlap(a, b) -> dict                                   # iou, frac_a, frac_b: which is in front
def changed(a, b, tol:int=2) -> dict                        # frac and bbox of what an edit touched
def outside_unchanged(a, b, mask) -> bool                   # exact equality beyond the mask
def edges(img, min_len:int=40) -> list                      # hough lines: fence rails, driveway edges
```

`changed` and `outside_unchanged` are the two that keep a generative editor in its lane.

`04_generate`. One interface, two implementations, the shape ramabana's `Cart` already uses.

```python
class Editor:
    def edit(self, png:bytes, mask_png:bytes, prompt:str, size=None) -> bytes: ...

class ApiEditor(Editor):  "A hosted image edit endpoint. Model and base url are configuration."
class FakeEditor(Editor): "Fills the mask with a flat colour. What the notebooks and tests run against."

def edit_region(doc, mask, prompt:str, editor=None, feather:int=3) -> dict:
    "Regenerate inside `mask` only. Composites the reply back and reports what moved."
```

`edit_region` never accepts the reply whole. It pastes the reply through the feathered mask, records
a step, and returns `dict(step=, changed=, bbox=, mask_area=)`. A model that repainted the sky
cannot get that past the composite.

`05_annotate`. Drawing for the benefit of the reviewer. `outline(img, masks, labels=True)`,
`boxes(img, objs)`, `grid(img, step=100)`, `sheet(imgs, cols=2, labels=())`. A vision model asked
"is the car inside the fence" answers far better on a frame with the two masks outlined in different
colours and a coordinate grid burned in. Cheap to write, and it is what a before and after pair
looks like when it reaches the user.

`06_recipes`. The composed jobs. `remove(doc, mask, prompt=None)`, `open_gap(doc, fence, xs)`,
`relocate(doc, mask, dxdy=None, to=None, how='auto')`, `replace(doc, mask, prompt)`.

`how='auto'` in `relocate` picks between two mechanisms and the choice matters. A shift under about
10% of the image width along the ground plane can be cut, hole inpainted, pasted, harmonised. Beyond
that the object's scale and viewing angle are wrong at the destination and the paste reads as a
sticker. Past that width the recipe erases the object and regenerates it at the target through
`edit_region` instead. The docstring says which one it chose and why.

`07_tools`. `SAFE`, `WRITE`, `TOOLS`, a `chitra` CLI over the same functions, and `SKILL.md`. Copy
anya's `07_tools.ipynb` conventions exactly: plain functions, docments on every parameter, a
one-line docstring the model reads, strings in and small JSON out, `apply=False` on anything
destructive, errors as an `error` key rather than a raised exception.

Tool names: `open_image`, `image_info`, `mask_from_box`, `mask_from_polygon`, `mask_from_labels`,
`mask_info`, `annotate_image`, `crop_image`, `erase_region`, `replace_region`, `move_region`,
`paste_image`, `compare_images`, `check_geometry`, `undo_step`, `save_result`.

Two conventions hold across all of them. Handles, never blobs: a tool takes a doc name and a mask
name and returns a path, never base64 pixels through the model's context. And every tool that
writes an image also returns numbers about it. A text-only model can judge the result from those.

## What changes in anya

Masks have to leave the process. `segment_image` currently returns class names and the share of
pixels each covers, which is enough to sort a folder and not enough to edit one. Add
`save_mask(path, model, cls, out)` and a `masks=` option that writes one PNG per class beside the
picture. `decode_segment` already produces the label map. This is plumbing.

Promptable segmentation is the real gap. A semantic segmenter has no `fence` class and cannot
separate two cars, and both are needed here. What the workflow wants is a box or point prompt (SAM)
and a text prompt (an open vocabulary detector). anya's `Model` is one graph, one input, one shot,
with no prompt tensors. This is a new runtime shape rather than a new alias:

```python
class Promptable(Model):
    "A model that answers about a region: box, points or text in, masks out."
    def segment_at(self, x, box=None, points=None): ...
    def find(self, x, text:str, conf:float=0.25): ...
```

SAM is two ONNX graphs, an encoder run once per image and a decoder run per prompt, which also
means an image embedding cache keyed by file hash. Two new tools follow: `segment_region` and
`find_object`.

Staging matters here, because this is the largest single piece of work in the plan. Version one
needs none of it. A COCO detector gives the car box, and grabcut seeded from that box gives a usable
car mask. The fence comes from a polygon the agent draws after looking at an annotated frame. That is
enough to correct both example images.

A double, for testing the other two repos without a runtime installed. `anya.testing` with a `FakeModel` that
returns canned `Pred`s for a named scene. ramabana has `ramabana.testing` for exactly this reason
and anya has no equivalent, which means any chitra or ramabana test that touches anya today needs
onnxruntime installed.

Depth is the version three item. A monocular depth graph settles whether the car is in front of or
behind the fence, and gives the scale factor for moving an object along the ground plane. Useful,
not required.

## What changes in ramabana

The agent cannot see its own edits. This is the one blocking gap. Images enter a turn through
`Agent.compose(image=...)`, which is the frontend attaching a file, or as media on the model's own
response. A tool result is a string. `generate_image` writes a PNG and hands back the path, and
`on_media` puts it on the user's screen and not into the model's context. A reviewer agent in that
position is reviewing a filename.

Two ways to fix it, and the cheap one is worth doing first.

```python
def look_at(path: str, note: str = '') -> str:
    "Put a picture in front of me. Downscaled to fit the context budget."
```

The tool writes nothing. It appends the image as content for the next turn, downscaled to a long
edge around 1024 and capped per turn, and returns the size and the path as its text result. The
general fix underneath it is a tool result that can carry media: a small `ToolMedia` return type
that the tool loop turns into image content parts where the backend accepts them, and into a
following user message where it does not. Whether rishi's `Chat` accepts image blocks in a tool
result is the first thing to verify, and it decides which of the two paths lands first.

`image_tools` needs a sibling. `generate_image` covers drawing from nothing. Add
`edit_image(path, mask, prompt)` that goes through chitra's `edit_region`. The masked composite
rule is then enforced in one place rather than trusted to each caller. While there, the endpoint and the
model belong in configuration. `IMAGE_API`, `IMAGE_MODEL` and the `OPENAI_API_KEY` check are three
hardcoded constants that shut out every other provider.

Skill discovery misses a skill that is already written. anya ships `anya/SKILL.md` inside the
wheel, and `_pyskills` reads module docstrings while `_md_skills` reads directories under
`.agents/skills`. An installed package's own `SKILL.md` falls between them. Teach `_pyskills` to
resolve a `pyskills` entry point that names a package resource as well as one that names a module,
and anya and chitra each add three lines to `pyproject.toml` and are discoverable on install.

Registration is then one extension file, which is machinery that already exists:

```python
def setup(reg):
    "Register the image toolkits, quietly skipping either one that is not installed."
    for mod in ('anya.tools', 'chitra.tools'):
        try: tools = import_module(mod).SAFE
        except ImportError as e: reg.notes.append(f'{mod}: not installed ({e})'); continue
        for f in tools: reg.tool(f)
```

The reviewer is configuration rather than code. `SUB_MAX_STEPS` and `SUB_SP` already exist. The
reviewer is a subagent with a system prompt that says: run the checks, report numbers, propose one
edit, never edit. Keeping the critic unable to write is what stops it from talking itself into
accepting its own work.

## The loop, on the fence example

1. Take the generated frame. `open_image` returns a doc and its size.
2. `find_object` or a COCO detector gives the car box. `segment_region` or grabcut gives `car`.
   The fence comes from `mask_from_polygon` after the agent looks at an annotated frame, or from a
   text prompt once version two lands.
3. Check. `gaps(fence, axis='x')` over the driveway columns returns nothing, and `overlap(fence, car)`
   is 0.3 with the fence in front. Two failures, both numeric.
4. Act. `open_gap(doc, fence, xs=(290, 1010))` builds the mask of the pickets to remove and calls
   `edit_region` with "concrete driveway and grass, no fence". The composite keeps the house, the
   sky and the car untouched.
5. Re-measure. The gap now spans 720 columns, it covers the car's column range, and the car's
   footprint sits inside the yard polygon. `changed.frac` is 0.06, which is the proof that step four
   was local.
6. Orientation is the one check that stays a vision judgment. `annotate_image` then `look_at`, and
   the reviewer says which way the car points.
7. Anything still wrong goes back to step four against a different mask. `undo_step` when an edit
   made it worse.

Every step is a row in `steps.json` and a `vN.png` on disk, and the user gets a two-up sheet.

## Testing

The whole point of the synthetic fixture is that the expected numbers are known exactly.
`chitra.testing.scene()` draws a 320x240 frame with a grey rectangle car at a known box, twelve
picket bars at known x positions, and a driveway rectangle. Then `gaps` has an exact answer,
`inside` has an exact answer, and a regression in mask algebra shows up as an integer that moved.
No download, no model, milliseconds in CI.

What the tests assert: mask areas and gap spans to the pixel, `outside_unchanged` as exact equality,
`undo` returning the earlier bytes, and `changed.frac` within bounds for a `FakeEditor` step. What
they never assert: the pixels a generative editor returned. That test fails on a model update and
tells you nothing when it does.

Division of labour between notebooks and `tests/`, following ramabana. Readable `test_eq` examples
in the notebook cells, hand-written pytest with sentence-length names in `tests/` for the contracts
in bulk. Anything needing the network or a paid endpoint is `#| eval: false` and covered by the
double.

chitra's core suite runs on Pillow and numpy alone, which keeps CI free of wheels and downloads.
anya's fixture models stay as they are, and `anya.testing.FakeModel` lets chitra and ramabana test
the wiring without any runtime installed at all.

## Staging

Version one, no new models. COCO detector plus grabcut for the car, polygons for the fence, the
whole of chitra's deterministic half, `edit_region` against one hosted editor, `look_at` in
ramabana, the extension file. This corrects both example images.

Version two, promptable segmentation. SAM box and point prompts, text-prompted detection, matte
refinement, shadow synthesis, `relocate` with real harmonisation.

Version three, geometry. Depth for the ground plane and for scale, oriented placement, scenes with
several objects that occlude each other.

## Risks worth stating

A masked regeneration of a 700 pixel wide band is still a generative gamble. The loop lowers the
variance by keeping the rest of the frame and by measuring the result. It does not make any single
call reliable, and the budget is a few seconds and one API call per attempt.

Cut and paste translation has a narrow envelope. Perspective and scale change as an object moves
through a frame, and a pasted car at a new depth reads as a sticker however good the matte is. This
is why `relocate` prefers regeneration for anything beyond a nudge.

Semantic segmenters do not have the classes this work needs. Everything interesting here is a fence,
a gate, a driveway or a specific car, and none of those are in ADE20K or COCO in a usable form.
Version one works around it with boxes and polygons, and version two is where the toolkit gets
honest about it.

These are photographs of real property. The step record is not only for debugging: an edited frame
that leaves a `steps.json` beside it can be told apart from an unedited one, and it should be.
