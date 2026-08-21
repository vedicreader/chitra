# What the tools did to a wrong picture

`python evals/eval_fence.py` writes the sheets in `out/` and the numbers in `out/results.json`.
Add `--anya` to recompute the masks through the segmenter instead of reading the committed label map.

The input is a generated frontage: a picket fence closed across its own driveway with a car parked
behind it. The model satisfied "car inside the fence" and "picket fence" separately and never checked
that one needs an opening in the other. `frontage_b.jpg` is a second generation of the same prompt,
where the fence opened and the car ended up on the apron instead of in the yard.

Masks are cityscapes classes from `Xenova/segformer-b0-finetuned-cityscapes-1024-1024`, run through
anya. Frame is 724x543.

## The frame measures its own mistake

| what | number |
|---|---|
| fence | 15.9% of the frame, bbox (107, 297, 724, 509) |
| car | 4.9%, bbox (153, 272, 560, 416) |
| opening in the fence across the car's columns | one span, 520 to 560 |
| fence and car masks overlapping | iou 0.0 |
| fence inside the car's silhouette | 14,414 of 16,225 pixels, 88.8% |
| car standing on road | false |

The car spans columns 153 to 560 and the only opening in the fence in front of it is 40 pixels wide
at the gate post. That is the contradiction, in two numbers.

The overlap row is the trap. A semantic label map is a partition. The fence mask and the car mask never share a pixel, and
`overlap` reads 0.0 however plainly the fence stands in front. `occludes`
measures the right thing: fill the car's silhouette, subtract the visible car, and ask what is in the
difference. 88.8% of it is fence.

## A filter that stays inside its mask

Six ops over the car mask, nothing else touched. `changed` is the share of the frame each one moved,
and every bounding box is the car.

| op | changed | bbox |
|---|---|---|
| blur px=8 | 5.24% | (150, 268, 563, 419) |
| sharpen amt=2 | 4.33% | (150, 268, 563, 419) |
| smooth | 3.82% | (151, 270, 561, 416) |
| clahe | 5.17% | (151, 269, 563, 417) |
| pixelate px=10 | 5.29% | (150, 268, 563, 419) |
| fractal | 5.86% | (149, 268, 564, 420) |

`outside_unchanged` is true for all six. The fence in front of the car keeps its pixels, because the
mask says so and nothing in the pipeline is free to repaint the frame.

## Removing the fence: right mask, wrong fill

The panel over the driveway is 12.1% of the frame. Three masks, all inpainted from the pixels around
them:

| mask | changed | what it looks like |
|---|---|---|
| the segmenter's panel | 13.5% | fence gone, a smear where the car's lower body should be |
| refined onto edges by grabcut | 12.7% | picket tips sharp, same smear |
| pickets colour-keyed | 17.2% | pickets gone, same smear |

`stayed_in_the_mask` is true every time. The failure is not leakage. The car's wheels, sills and
lower doors were never in the photograph, and the gaps between the pickets sit in deep shadow. A fill
that reads neighbouring pixels has nothing to read. Fractal fill puts plausible concrete
texture there and no car.

This is the boundary. Finding and cutting the occluder is deterministic. Rebuilding what it hid needs
a generative call, and chitra's job there is to keep it inside the mask.

## Two generations, one picture

`align` put B onto A with 600 of 600 inliers and a homography one hundredth of a pixel from identity.
The two frames differ by a median of 6 values out of 255, with 12.8% of pixels differing by more than
24. B is a local edit of A rather than a fresh render, and the local part is exactly the fence and the
car.

The panel can therefore come from B, which has no fence there and a fully visible car:

| result | changed |
|---|---|
| whole panel taken from B | 12.9% |
| left stub of fence kept | 10.5% |

`out/5_compose.jpg` is the one to look at. The car is in the yard, the fence is open where the
driveway is, and the house, sky and foliage are still A's pixels. No model ran in that step.

## What this says about the toolkit

Measurement is the part that pays. Three numbers caught a mistake that reads as fine at a glance and
that no amount of re-prompting is guaranteed to fix.

Locality is cheap to enforce and worth enforcing. `changed` and `outside_unchanged` cost one array
comparison and turn "the edit went wrong" into a number that a reviewer can act on.

Masks from a semantic segmenter are usable and coarse. Cityscapes had `fence`, `car`, `road` and
`sidewalk` ready, which is lucky for this scene and will not hold for the next one. Refinement snaps a
mask onto edges it can see and cannot separate 8 pixel pickets from their own shadows.

Composition across takes is the most useful thing here that needs no model at all. A generator that
misses in different places each time is a source of parts.
