---
name: chitra
description: Edit an image with masks and measurements rather than prompts - make a mask from a box, polygon, colour or a segmenter's label map, run any filter inside it, cut and paste and graft between takes, then measure what changed, what a gap is worth in metres, and whether a route exists. Use when a task involves correcting or doctoring a photograph or a generated image, removing or moving an object, checking that an edit stayed local, measuring on the ground plane, or anything mentioning chitra, masks, compositing, inpainting or picket-level image geometry.
---

# chitra

chitra edits pictures with a stencil and reports numbers. [anya](https://github.com/vedicreader/anya)
says where things are, chitra changes the pixels, and a harness drives both. No model is loaded here.

```python
from chitra.core import load, Mask, op, changed
im  = load('frontage.png')
car = Mask.labels(labelmap, 13)          # or Mask.box, Mask.poly, Mask.color, Mask.read
out = op(im, 'blur', mask=car, px=8)     # every effect takes mask=
changed(im, out)                         # {'frac': 0.049, 'bbox': (153, 272, 560, 416), 'max': 150}
```

## The three rules

A handle is a file path. Nothing carries pixels through a model's context.

Every edit writes a new `name.vN.png` and returns where it went. An input is never overwritten.

Every tool that changes pixels reports what moved. An edit that claims to blur one car and reports 94%
of the frame has failed, and the number says so before anyone looks at the picture.

## Tools

Read and measure: `image_info`, `mask_info`, `measure_masks`, `openings`, `route_exists`, `structure`,
`compare_images`, `scale_from`, `plan_distance`, `views_needed`.

Look: `annotate_image`, `crop_image`, `thumbnail`, `contact_sheet`.

Masks: `mask_box`, `mask_polygon`, `mask_colour`, `mask_labels`, `mask_grabcut`, `mask_edit`,
`mask_combine`.

Change pixels: `filter_region`, `erase_region`, `fill_polygon`, `replace_region`, `move_region`,
`stamp_region`, `tile_region`, `plan_view`.

`chitra <tool> [args] [--flag=value]` runs any of them from a shell.

## The order that works

1. `views_needed('what you mean to do')` first. One view answers nothing about depth and no view
   answers anything about what it hides. Ask for the photographs before editing, not after.
2. Masks from a segmenter's label map through `mask_labels`, or `mask_grabcut` from a box for a class
   no model has. `mask_edit --refine=picture.png` pulls a coarse mask onto the edges in the picture.
3. `scale_from` on something whose size you know, then every measurement is in metres. A car is 4.5 m,
   a door is 2.0 m, a footpath slab is often 1.2 m.
4. Measure before editing. `measure_masks`, `openings` and `route_exists` catch impossible pictures.
5. Edit, then `compare_images` with the mask. Then `annotate_image` and look at it.

## Six things worth knowing before you start

A semantic label map is a partition. Two class masks never share a pixel, and `overlap` between a
fence and the car behind it reads zero however plainly the fence stands in front. `measure_masks` reports `a_across_b` for this: fill the
silhouette, subtract the visible part, and ask what is in the difference.

Keep intermediates as PNG. A JPEG round trip moves a third of the pixels of a photograph, which
destroys every locality check. `compare_images` says so when it sees one.

`replace_region` is the strongest tool here when a second take of the same scene exists. Two
generations of one prompt differ locally, and the good half of each makes one picture. It aligns them
first.

Inpainting fills from the pixels around a hole. It holds up on texture and fails on structure. What an
occluder hid was never photographed, and nothing recovers it: that is where a masked generative call
belongs.

A run of uprights going away from the camera wants `tile_region`, not a perspective warp. Warping a
rectangle onto a trapezoid shears the verticals, and real pickets stay upright as a run recedes.

Distances in the depth direction need `plan_view`. Four points of a ground rectangle with a known size
give a homography, after which `plan_distance` answers in metres anywhere on that plane.

## Working on chitra itself

nbdev. Edit `nbs/*.ipynb`, not `chitra/*.py`, then `nbdev_export`. Tests are `#| hide` cells over
`scene()`, a frontage drawn from rectangles whose every pixel count is known. `evals/` runs the tools
over a real generated photograph and records what worked, with the numbers.

Docs: https://vedicreader.github.io/chitra/
