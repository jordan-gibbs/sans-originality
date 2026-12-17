"""Sample each of the 18 real source panels. Coordinates are in 1/1000 em."""

import hashlib
from itertools import product
from concurrent.futures import ProcessPoolExecutor
import json
import os
import string
import numpy as np
from fontTools.agl import UV2AGL
from fontTools.ttLib import TTFont
from font_helpers import kerning
from panel import CACHE, LOCK, WEIGHTS, members, panel, prepare

LOCATIONS = [(0, 400)] + [p for p in product((0, 1), WEIGHTS) if p != (0, 400)]
KERNSET = string.ascii_letters + string.digits + ".,;:!?’“”‘-/()&"
PAIRS = list(product(KERNSET, repeat=2))


def repertoire():
    files = set(path for loc in LOCATIONS for _, path in members(*loc))
    shared = set.intersection(*(set(TTFont(p, lazy=True).getBestCmap()) for p in files))
    return {chr(n): UV2AGL.get(n, f"uni{n:04X}") for n in sorted(shared) if n >= 32}


def folder():
    return CACHE / ("samples-3-" + hashlib.sha256(LOCK.read_bytes()).hexdigest()[:12])


def extract(item):
    loc, characters = item
    italic, weight = loc
    dest = folder() / f"{italic}-{weight}.npz"
    if dest.exists():
        return dest.name
    fonts = panel(*loc)
    xh, cap = (np.mean([getattr(f, attr) for f in fonts.values()]) for attr in ["xh", "cap"])
    info = dict(xh=xh, cap=cap, italic=italic, weight=weight, members=[])
    points, index, lengths, advances, adjustments = [], [], [], [], []
    for label, f in fonts.items():
        info["members"].append(
            dict(family=label, file=f.path.name, axes=f.location, slope=f.slope, xh=f.xh, cap=f.cap)
        )
        adjustments.append(kerning(f.path, f.location, PAIRS))
        for c in characters:
            contours, width = f.shape(c, xh, cap)
            if not c.isspace() and not contours:
                raise ValueError((label, c, loc))
            index.append(len(contours))
            advances.append(width)
            for p in contours:
                # Remove the measured inclination for matching only.
                p[:, 0] -= f.slope * (p[:, 1] - cap / 2)
                points.append(p)
                lengths.append(len(p))
    tmp = dest.with_suffix(".tmp.npz")
    np.savez(
        tmp,
        metadata=json.dumps(info),
        points=np.vstack(points).astype(np.float32),
        lengths=np.asarray(lengths),
        index=np.asarray(index),
        advances=np.asarray(advances).reshape(len(fonts), -1),
        kern=np.asarray(adjustments),
    )
    tmp.replace(dest)
    return str(loc)


class Panel:
    def __init__(self, loc):
        with np.load(folder() / f"{loc[0]}-{loc[1]}.npz") as d:
            self.info = json.loads(d["metadata"].item())
            self.points = d["points"]
            self.offset = np.r_[0, d["lengths"].cumsum()]
            self.index = np.r_[0, d["index"].cumsum()]
            self.widths = d["advances"]
            self.kern = d["kern"]
        self.slopes = np.array([f["slope"] for f in self.info["members"]])
        self.labels = [f["family"] for f in self.info["members"]]

    def shapes(self, ci):
        result = []
        for i in range(len(self.labels)):
            k = i * self.widths.shape[1] + ci
            result.append(
                [
                    self.points[self.offset[j] : self.offset[j + 1]].astype(float)
                    for j in range(self.index[k], self.index[k + 1])
                ]
            )
        return result


def sample():
    prepare()
    folder().mkdir(exist_ok=True)
    chars = "".join(repertoire())
    print(f"Sampling {len(chars)} characters at {len(LOCATIONS)} locations", flush=True)
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
        for result in pool.map(extract, [(loc, chars) for loc in LOCATIONS]):
            print("Sampled", result, flush=True)


if __name__ == "__main__":
    sample()
