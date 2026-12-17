"""All-family registration. The template supplies topology and parameterization only.

Corresponding arcs are sampled directly. For incompatible constructions, register
the consensus boundary to the source by a smooth local displacement field.
The final averaging step uses all family rows and never applies a traffic weight.
"""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import os
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from geometry import Arc, Shape, choose, landmarks, norm, unit
from survey import Panel, LOCATIONS, folder, repertoire


def bounds(paths):
    p = np.concatenate(paths)
    return p.min(axis=0), np.ptp(p, axis=0)


def template(paths):
    boxes = [bounds(ps) for ps in paths]
    target = np.median([w[0] for _, w in boxes])
    shapes = []
    for i, (ps, (lo, span)) in enumerate(zip(paths, boxes)):
        arcs = [Arc((p - [lo[0], 0]) * [target / span[0], 1]) for p in ps]
        shapes.append(Shape(i, arcs, lo[0], span[0] / target))
    # Only the medoid's winding, corner sequence and sampling grid are shared.
    ref, _ = choose(shapes)
    reference = [Arc(ref.restore(a.p[:-1])) for a in ref.arcs]
    counts = []
    for a in reference:
        r = a.t[a.corners] if len(a.corners) else np.array([0.0])
        counts.append(
            np.maximum(4, np.rint(np.diff(np.r_[r, r[0] + 1]) * a.length / 4)).astype(int)
        )
    return ref.index, reference, counts


def match_loop(ref, counts, arc, scale, offset):
    paired = landmarks(ref, arc)
    if paired is None:
        return None
    r, s = paired
    dt = np.diff(np.r_[s, s[0] + 1])
    ratio = dt / np.diff(np.r_[r, r[0] + 1])
    if ratio.min() < 0.17 or ratio.max() > 4:
        return None
    ts = np.concatenate([a + np.arange(n) * (b / n) for a, b, n in zip(s, dt, counts)])
    tr = np.concatenate(
        [a + np.arange(n) * (b / n) for a, b, n in zip(r, np.diff(np.r_[r, r[0] + 1]), counts)]
    )
    q = arc.point(ts)
    # Defer to elastic registration when landmarks represent different structures.
    err = norm(q - ref.point(tr))
    if err.max() > 165 or (err**2).mean() > 74**2:
        return None
    # Reject reversals within a matched arc (e.g. a foot inserted on a stem).
    v1 = unit(np.roll(q, -2, axis=0) - np.roll(q, 2, axis=0))
    v2 = ref.tangent(tr, step=8)
    if ((v1 * v2).sum(axis=1) < -0.2).sum() > 3:
        return None
    return q / scale + offset


def direct(refs, counts, src, box, median_ink):
    lo, span = bounds(src)
    anchor, extent = box
    scale = extent / span
    offset = lo - anchor / scale
    if span[0] / median_ink < 0.53 or span[0] / median_ink > 1.85:
        return [None] * len(refs)
    arcs = [Arc((p - offset) * scale) for p in src]
    pairs = linear_sum_assignment(cdist([a.features for a in refs], [a.features for a in arcs]))
    result = [None] * len(refs)
    for i, j in zip(*pairs):
        if refs[i].features[-1] != arcs[j].features[-1]:
            continue
        result[i] = match_loop(refs[i], counts[i], arcs[j], scale, offset)
    return result


def oriented(p):
    tangent = unit(np.roll(p, -1, axis=0) - np.roll(p, 1, axis=0))
    return np.column_stack([p, 42 * tangent])


def edges(src):
    features = []
    for ring in src:
        a = Arc(ring)
        t = np.arange(0, a.length, 3.0) / a.length
        features.append(oriented(a.point(t)))
    return cKDTree(np.vstack(features))


def displacement(p, deltas, weight, radius):
    # Compute a smooth field in the plane. Adjacent sides of an acute join
    # must move together even when distant in the path traversal.
    xy = (p - p.min(0)) / (radius * 0.5) + 1
    shape = tuple(np.ceil(xy.max(0)).astype(int) + 2)
    idx = xy.astype(int)
    frac = xy - idx
    grid = np.zeros((*shape, 3))
    values = np.column_stack([weight * deltas, weight])
    for dx, dy in [(0, 0), (0, 1), (1, 0), (1, 1)]:
        b = np.prod(1 - abs(frac - [dx, dy]), axis=1)
        np.add.at(grid, (idx[:, 0] + dx, idx[:, 1] + dy), values * b[:, None])
    blurred = gaussian_filter(grid, (2, 2, 0), mode="constant", truncate=3.0)
    field = np.stack([map_coordinates(blurred[:, :, k], xy.T, order=1) for k in range(3)], axis=1)
    return field[:, :2] / (field[:, 2:] + 0.014 * radius / 8)


def elastic(base, tree):
    """Positive Gaussian smoothing of oriented closest-edge displacement.

    Unlike making a new starting point into an invented corner on a mismatched
    curve, a smooth displacement preserves the panel's shared contour topology.
    """
    current = base.copy()
    for bandwidth in (76.0, 38.0, 19.0):
        d, j = tree.query(oriented(current))
        weight = (1 / (1 + (d / 38.0) ** 2))[:, None]
        delta = tree.data[j, :2] - current
        # Softly bound how much a distant edge can move a shared feature.
        delta /= np.sqrt(1 + (norm(delta) / (0.68 * bandwidth)) ** 2)[:, None]
        current += displacement(current, delta, weight, bandwidth)
    return current


def register(refs, counts, paths, box, widths, seed):
    median_ink = np.median([bounds(ps)[1][0] for ps in paths])
    matches = [direct(refs, counts, ps, box, median_ink) for ps in paths]
    trees = {}
    loops = []
    modes = []
    for j, ref in enumerate(refs):
        arcs = [m[j] for m in matches]
        valid = [i for i, a in enumerate(arcs) if a is not None]
        if valid:
            center = np.mean([arcs[i] - [widths[i] / 2, 0] for i in valid], axis=0)
        else:
            center = seed[j]
        for i, a in enumerate(arcs):
            if a is not None:
                continue
            if i not in trees:
                trees[i] = edges(paths[i])
            arcs[i] = elastic(center + [widths[i] / 2, 0], trees[i])
        loops.append(np.stack(arcs))
        modes.append(valid)
    return loops, modes


@lru_cache(maxsize=1)
def panels():
    return [Panel(loc) for loc in LOCATIONS]


def cache_dir():
    return folder() / "registered-2"


def process(item):
    ci, c = item
    if c.isspace():
        return
    target = cache_dir() / f"{ord(c)}.npz"
    if target.exists():
        return
    ps = panels()
    regular = ps[0].shapes(ci)
    source, refs, counts = template(regular)
    box = bounds(regular[source])
    seed = [None] * len(refs)
    output = {"counts": np.concatenate(counts), "rings": [len(q) for q in counts], "source": source}
    for h, panel in enumerate(ps):
        widths = panel.widths[:, ci]
        loops, modes = register(refs, counts, panel.shapes(ci), box, widths, seed)
        if h == 0:
            seed = [a.mean(axis=0) - [widths.mean() / 2, 0] for a in loops]
        # Put the measured inclination back onto each family's registered samples.
        pts = np.concatenate(loops, axis=1)
        pts[:, :, 0] += panel.slopes[:, None] * (pts[:, :, 1] - panel.info["cap"] / 2)
        output[f"m{h}"] = pts.astype(np.float32)
        output[f"direct{h}"] = np.array([sum(1 << i for i in ids) for ids in modes])
    tmp = target.with_suffix(".tmp.npz")
    np.savez(tmp, **output)
    tmp.replace(target)


def run(chars=None):
    cache_dir().mkdir(exist_ok=True)
    work = [
        (i, c)
        for i, c in enumerate(repertoire())
        if not c.isspace()
        and (not chars or c in chars)
        and not (cache_dir() / f"{ord(c)}.npz").exists()
    ]
    if not work:
        return
    with ProcessPoolExecutor(max_workers=min(7, os.cpu_count() or 1)) as pool:
        for n, _ in enumerate(pool.map(process, work), 1):
            if n % 25 == 0 or n == len(work):
                print(f"Aligned {n}/{len(work)}", flush=True)


if __name__ == "__main__":
    run()
