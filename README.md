# chitra

> Image editing as tools. A mask, an op that respects it, and the numbers that say what changed.

[anya](https://github.com/vedicreader/anya) says where things are, chitra changes
the pixels, and a harness such as [ramabana](https://github.com/vedicreader/ramabana) drives both.

Nothing here loads a model. A mask arrives as a label map, a PNG, a box or a polygon.

## Install

``` sh
pip install chitra           # numpy, Pillow, headless OpenCV
pip install 'chitra[anya]'   # and the adapter for anya's segmentation output
```

## Four lines

``` python
from chitra.core import load, Mask, op, changed

im  = load('frontage.png')
car = Mask.box(im.size, (153, 272, 560, 416))   # or Mask.labels(pred['mask'], 13) from anya
out = op(im, 'blur', mask=car, px=8)            # every op in OPS takes mask=
changed(im, out)                                # {'frac': 0.049, 'bbox': (153, 272, 560, 416), ...}
```

`changed` is the point. An edit that claims to blur one car and reports 94% of the frame moved has
failed. The number says so before anyone looks at the picture.

## As tools

``` sh
chitra views_needed "move the fence back so a car can drive in"
chitra mask_labels labels.png 4 --out=fence.png      # a class out of anya's label map
chitra measure_masks fence.png car.png --px_per_m=179
chitra replace_region a.png b.png fence.png          # take that part from another take
chitra compare_images a.png a.v1.png --mask=fence.png
```

`chitra.tools.TOOLS` is the same 29 functions for `Chat(tools=...)`: paths in, small JSON out, a new
`name.vN.png` for every edit, and a number for what moved. `SAFE` is the subset that only reads.

## What is in the core

| group | what it does |
|---|---|
| loading | `load`, `arr`, `save`, `size`, `thumb` |
| masks | `Mask` from a box, polygon, colour, PNG or label map, with morphology, boolean algebra, `components`, `refine` |
| measure | `iou`, `overlap`, `occludes`, `gaps`, `footprint`, `inside`, `changed`, `outside_unchanged` |
| ops | `op(im, name, mask=)` over `OPS`: blur, sharpen, smooth, median, denoise, gray, bright, contrast, saturate, gamma, clahe, posterize, pixelate, fractal |
| composite | `cut`, `paste`, `graft`, `align`, `inpaint`, `erase`, `move`, `match`, `grabcut`, `edges` |
| annotate | `outline`, `paint`, `boxes`, `grid`, `sheet` |
| ground | `ruler`, `ground`, `plan_point`, `plan_dist`, `to_plan`, `reaches` |
| structure | `runs`, `stamp`, `tile_steps`, `tile_along`, `nextver`, `views_needed` |

Two of those are worth knowing about before reading the rest.

`Mask.refine` runs grabcut seeded by a coarse mask. A segmenter at 512x512 gives a blocky edge, and
this pulls it onto the edge in the photograph.

`graft` keeps one picture and takes the masked region from another, after `align` has put the two on
the same grid. When a model returns two near-misses of one scene, this is how the good half of each
becomes one picture.

## Evals

`evals/` runs the tools over a real generated frontage and writes contact sheets. `evals/README.md`
records what worked, with the measured numbers, and what needed a generative call instead.

``` sh
python evals/eval_fence.py
```

## Develop

nbdev. `nbs/*.ipynb` is the source and `chitra/*.py` is generated.

``` sh
uv sync --all-extras --group dev
uv run nbdev-export
uv run nbdev-test
uv run nbdev-clean
```

Docs: https://vedicreader.github.io/chitra/
