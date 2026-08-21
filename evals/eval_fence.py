"""Run chitra over a generated frontage and write what happened to `evals/out`.

The picture is a house with a picket fence closed across its own driveway and a car parked behind it,
which is a model satisfying `car inside the fence` and `picket fence` without noticing that one needs
an opening in the other. `frontage_b.jpg` is a second generation of the same prompt.

Masks come from a cityscapes segmenter through anya. The committed label map is that model's answer,
so the run works with no network and no runtime installed. `--anya` recomputes it.
"""
import json, sys
from pathlib import Path

import numpy as np
from PIL import Image

from chitra.core import (Mask, align, arr, changed, gaps, graft, inpaint, inside, load, occludes,
                         op, outline, outside_unchanged, overlap, paint, save, sheet)

HERE = Path(__file__).parent
IN, OUT = HERE/'inputs', HERE/'out'
STAGE = OUT/'stages'                 # intermediates, regenerable, not committed
SEG = 'Xenova/segformer-b0-finetuned-cityscapes-1024-1024'
CITYSCAPES = ('road sidewalk building wall fence pole traffic-light traffic-sign vegetation terrain '
              'sky person rider car truck bus train motorcycle bicycle').split()
DRIVE = (100, 290, 530, 525)     # where the driveway meets the fence, in pixels of the 724x543 frame


def labelmap(img, use_anya=False):
    "The cityscapes label map for `img`: recomputed through anya, or the committed answer."
    if not use_anya: return arr(IN/'frontage_a.cityscapes.png', 'L').astype(np.int32), CITYSCAPES
    import anya
    m = anya.Model(SEG)
    p = m(str(img))
    return np.asarray(p['mask']), list(m.labels)


def measure(M, out):
    "What the frame says about itself before anything is edited."
    fence, car, road = M['fence'], M['car'], M['road']
    band = (car.bbox[0], fence.bbox[1], car.bbox[2], fence.bbox[3])
    out['measured'] = dict(
        fence=dict(frac=fence.frac, bbox=fence.bbox), car=dict(frac=car.frac, bbox=car.bbox),
        gate_over_the_car=gaps(fence, 'x', min_px=40, band=band),
        fence_over_car_overlap=overlap(fence, car),          # zero: a label map is a partition
        fence_across_the_car=occludes(fence, car),           # what an occluder actually looks like
        car_inside_the_road=inside(car, road))
    return out


def filters(im, car, out):
    "Every op, run inside the car mask and nowhere else."
    jobs = [('blur', dict(px=8)), ('sharpen', dict(amt=2.0)), ('smooth', {}),
            ('clahe', {}), ('pixelate', dict(px=10)), ('fractal', {})]
    paths, rows = [], {}
    for n, kw in jobs:
        v = op(im, n, mask=car, **kw)
        paths.append(save(v, STAGE/f'filter_{n}.jpg'))
        rows[n] = dict(changed=changed(im, v), inside_the_mask=outside_unchanged(im, v, car, tol=1, pad=6))
    out['filters'] = rows
    save(sheet(paths, cols=3, labels=[n for n, _ in jobs], long=380), OUT/'2_filters.jpg', q=82)


def removal(im, fence, out):
    "Take the fence panel over the driveway out, and look at what is behind it."
    panel = (fence & Mask.box(im.size, DRIVE)).close(4)
    save(outline(im, dict(panel=panel)), STAGE/'panel.jpg')
    coarse = inpaint(im, panel.dilate(2), px=3)
    fine = inpaint(im, panel.refine(im, px=8, iters=4).dilate(1), px=3)
    keyed = Mask.color(im, (226, 214, 178), tol=45) | Mask.color(im, (40, 60, 50), tol=45)
    pickets = (keyed & Mask.box(im.size, DRIVE))
    thin = inpaint(im, pickets.dilate(1), px=3)
    for n, v in (('coarse', coarse), ('refined', fine), ('pickets', thin)):
        save(v, STAGE/f'removal_{n}.jpg')
    out['removal'] = dict(
        panel=dict(frac=panel.frac, bbox=panel.bbox),
        coarse=changed(im, coarse), refined=changed(im, fine), pickets_only=changed(im, thin),
        stayed_in_the_mask=outside_unchanged(im, coarse, panel.dilate(2), tol=1, pad=6))
    save(sheet([IN/'frontage_a.jpg', STAGE/'panel.jpg', STAGE/'removal_coarse.jpg',
                STAGE/'removal_refined.jpg', STAGE/'removal_pickets.jpg', STAGE/'filter_fractal.jpg'], cols=3,
               labels=['0 input', '1 the panel over the drive', '2 inpaint, model mask',
                       '3 inpaint, mask refined onto edges', '4 inpaint, pickets colour-keyed',
                       '5 fractal fill for reference'], long=380),
         OUT/'4_removal.jpg', q=82)
    return panel


def compose(im, donor, panel, out):
    "Two generations of one prompt, and the good half of each."
    warped, rep = align(donor, im)
    d = np.abs(arr(im).astype(np.int16) - arr(warped).astype(np.int16)).max(-1)
    full = graft(im, warped, panel, feather=3)
    stub = graft(im, warped, panel - Mask.box(im.size, (100, 290, 190, 525)), feather=3)
    save(full, STAGE/'compose_full.jpg'); save(stub, STAGE/'compose_stub.jpg')
    out['compose'] = dict(align=dict(ok=rep.ok, inliers=rep.inliers, H=rep.get('H')),
                          median_diff=float(np.median(d)), frac_over_24=round(float((d > 24).mean()), 4),
                          full=changed(im, full), stub=changed(im, stub))
    save(sheet([IN/'frontage_a.jpg', IN/'frontage_b.jpg', STAGE/'compose_full.jpg', STAGE/'compose_stub.jpg'],
               cols=2, labels=['A: fence closed, car walled in', 'B: fence gone, car on the apron',
                               'A+B: panel taken from B', 'A+B: left stub kept'], long=470),
         OUT/'5_compose.jpg', q=82)


def main(use_anya=False):
    STAGE.mkdir(parents=True, exist_ok=True)
    im, donor = load(IN/'frontage_a.jpg'), load(IN/'frontage_b.jpg')
    lm, labels = labelmap(IN/'frontage_a.jpg', use_anya)
    M = {labels[i]: Mask.labels(lm, int(i)) for i in np.unique(lm)}
    out = dict(frame=dict(size=im.size), classes={k: v.frac for k, v in M.items()}, anya=use_anya)
    save(paint(im, {k: M[k] for k in ('fence', 'car', 'road', 'sidewalk') if k in M}), OUT/'1_classes.jpg', q=82)
    save(outline(im, {k: M[k] for k in ('fence', 'car') if k in M}), OUT/'1_outline.jpg', q=82)
    measure(M, out)
    filters(im, M['car'], out)
    panel = removal(im, M['fence'], out)
    compose(im, donor, panel, out)
    (OUT/'results.json').write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__': main(use_anya='--anya' in sys.argv)
