"""Match related glyphs on their boundaries, preserving corners and winding.

Coordinates throughout the matching step are in thousandths of an em.
"""

from dataclasses import dataclass
import numpy as np
import shapely as shp
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from scipy.optimize import linear_sum_assignment
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont


def norm(a):
    return np.linalg.norm(a, axis=-1)


def unit(a):
    return a / np.maximum(norm(a)[..., None], 1e-8)


def area(p):
    return (p[:, 0] @ np.roll(p[:, 1], -1) - p[:, 1] @ np.roll(p[:, 0], -1)) / 2


class Trace(BasePen):
    """Flatten each quadratic to sub-unit accuracy, retaining its exact ends."""

    def __init__(self, glyphs):
        super().__init__(glyphs)
        self.paths = []

    def _moveTo(self, p):
        self.pts = [np.array(p, float)]

    def _lineTo(self, p):
        self.pts.append(np.array(p, float))

    def _qCurveToOne(self, q, r):
        p = self.pts[-1]
        q, r = np.array(q), np.array(r)
        count = max(2, int(np.ceil(np.sqrt(norm(p - 2 * q + r) * 2))))
        t = np.arange(1, count + 1)[:, None] / count
        self.pts.extend((1 - t) ** 2 * p + 2 * (1 - t) * t * q + t * t * r)

    def _closePath(self):
        if len(self.pts) >= 3:
            self.paths.append(np.array(self.pts))


def remove_overlap(paths):
    # Node intersections first. Keep faces by the nonzero winding rule. This
    # merges e.g. three rectangular strokes in H and preserves the holes in B.
    lines = shp.union_all([shp.LineString(np.vstack([p, p[0]])) for p in paths])
    regions = list(shp.get_parts(shp.polygonize([lines])))
    filled = []
    for region in regions:
        x, y = region.representative_point().coords[0]
        winding = 0
        for p in paths:
            a, b = p.T
            c, d = np.roll(p, 1, axis=0).T
            cross = (a - c) * (y - d) - (x - c) * (b - d)
            winding += np.sum((d <= y) & (b > y) & (cross > 0))
            winding -= np.sum((d > y) & (b <= y) & (cross < 0))
        if winding:
            filled.append(region)
    polygons = shp.orient_polygons(shp.union_all(filled), exterior_cw=True)
    result = []
    for polygon in shp.get_parts(polygons):
        for ring in (polygon.exterior, *polygon.interiors):
            pts = np.array(ring.coords[:-1])
            pts = pts[norm(pts - np.roll(pts, 1, axis=0)) > 0.01]
            if len(pts) > 2 and abs(area(pts)) > 6:
                result.append(pts)
    return sorted(result, key=area)


class Face:
    def __init__(self, path):
        self.font = TTFont(path)
        axes = self.font["fvar"].axes if "fvar" in self.font else []
        target = dict(wght=400, opsz=14, wdth=100, slnt=0, ital=0)
        self.location = {
            a.axisTag: min(a.maxValue, max(a.minValue, target.get(a.axisTag, a.defaultValue)))
            for a in axes
        }
        self.glyphs = self.font.getGlyphSet(location=self.location)
        self.scale = 1000 / self.font["head"].unitsPerEm
        self.cmap = self.font.getBestCmap()
        self.xh = self.height("x")
        self.cap = self.height("H")

    def raw(self, char):
        glyph = self.glyphs[self.cmap[ord(char)]]
        pen = Trace(self.glyphs)
        glyph.draw(pen)
        return [p * self.scale for p in pen.paths], glyph.width * self.scale

    def height(self, char):
        return np.vstack(self.raw(char)[0])[:, 1].max()

    def shape(self, char, xh, cap):
        paths, width = self.raw(char)
        # Use shared writing lines for letters, keeping overshoots intact.
        # Numbers and punctuation use cap scaling. Match widths separately.
        for p in paths:
            if char.islower():
                y = p[:, 1]
                p[:, 1] = np.where(
                    y <= self.xh,
                    y * xh / self.xh,
                    xh + (y - self.xh) * (cap - xh) / (self.cap - self.xh),
                )
            else:
                p[:, 1] *= cap / self.cap
        return remove_overlap(paths), width


class Arc:
    """A closed boundary indexed by fractional arc length."""

    def __init__(self, p):
        self.p = np.vstack([p, p[0]])
        delta = np.diff(self.p, axis=0)
        s = np.r_[0, np.cumsum(norm(delta))]
        self.length = s[-1]
        self.t = s / s[-1]
        # A change of tangent greater than 28 degrees denotes a corner.
        tangents = unit(delta)
        prev = np.roll(tangents, 1, axis=0)
        self.turn = np.arctan2(
            prev[:, 0] * tangents[:, 1] - prev[:, 1] * tangents[:, 0], (prev * tangents).sum(axis=1)
        )
        ids = np.flatnonzero(abs(self.turn) > 0.49)
        # Short flats at the joins in m, p, w etc. are a single landmark.
        if len(ids) > 1:
            gaps = np.diff(np.r_[s[ids], s[ids[0]] + s[-1]])
            ids = ids[gaps > 16]
        self.corners = ids
        self.center = (p.max(0) + p.min(0)) / 2
        self.features = [*self.center, np.sqrt(abs(area(p))), 1000 * np.sign(area(p))]

    def point(self, t):
        return np.stack([np.interp(t % 1, self.t, c) for c in self.p.T], axis=-1)

    def tangent(self, t, step=9):
        h = step / self.length
        return unit(self.point(t + h) - self.point(t - h))

    def sample(self):
        t = np.arange(0, self.length, 12) / self.length
        return np.hstack([self.point(t), 33 * self.tangent(t)])


@dataclass
class Shape:
    index: int
    arcs: list
    left: float
    scale: float

    def __post_init__(self):
        self.kind = tuple(np.sign(area(a.p[:-1])) for a in self.arcs)
        self.samples = np.vstack([a.sample() for a in self.arcs])
        self.tree = cKDTree(self.samples)
        self.corners = sum(len(a.corners) for a in self.arcs)
        self.features = [a.features for a in self.arcs]

    def restore(self, xy):
        return xy * [self.scale, 1] + [self.left, 0]


def choose(shapes):
    """Find the most supported structure, then its central outline (medoid)."""
    n = len(shapes)
    dist = np.full((n, n), 1e4)
    for i, a in enumerate(shapes):
        for j, b in enumerate(shapes[: i + 1]):
            if a.kind != b.kind:
                continue
            d = np.r_[a.tree.query(b.samples)[0], b.tree.query(a.samples)[0]]
            # Penalize local mismatches e.g. the upper hook of a two-storey a.
            dist[i, j] = dist[j, i] = np.sqrt(np.mean(d * d)) + 0.23 * d.max()
    cutoff = 47
    score = np.minimum(dist, cutoff).sum(axis=1)
    nc = np.array([s.corners for s in shapes])
    # Prefer clear landmarks over rounded corners in the reference.
    score += 4 * abs(nc - np.median(nc))
    best = score.argmin()
    return shapes[best], [s for s, d in zip(shapes, dist[best]) if d <= cutoff]


def landmarks(ref, arc):
    """Return paired landmarks, unwrapped in traversal order around a loop."""
    c = ref.corners
    if not len(c):
        # Smooth loops have no obvious start. Find the best cyclic offset.
        t = np.arange(96) / 96
        samples = arc.point(t)
        costs = cdist(ref.point(t), samples, "sqeuclidean")
        i = np.arange(len(t))
        offset = np.argmin(costs[i, (i + i[:, None]) % len(t)].sum(1))
        return np.array([0.0]), np.array([offset / len(t)])
    r = ref.t[c]
    # Candidate points include both true corners and rounded approximations.
    q = np.unique(np.r_[arc.t[arc.corners], np.arange(0, arc.length, 3) / arc.length])

    def features(a, t):
        p = a.point(t)
        h = min(22 / a.length, 0.12)
        return np.hstack([p, 48 * unit(p - a.point(t - h)), 48 * unit(a.point(t + h) - p)])

    d = cdist(features(ref, r), features(arc, q))
    d[:, np.isin(q, arc.t[arc.corners])] *= 0.42
    picked = q[d.argmin(axis=1)]
    diff = (np.roll(picked, -1) - picked) % 1
    if len(r) > 1 and (abs(diff.sum() - 1) > 1e-5 or diff.min() < 1e-5):
        return None
    return r, picked[0] + np.r_[0, diff[:-1].cumsum()]


def align(paths_by_face):
    boxes = [(np.vstack(ps)[:, 0].min(), np.ptp(np.vstack(ps)[:, 0])) for ps in paths_by_face]
    ink = np.median([w for x, w in boxes])
    shapes = []
    for i, (ps, (left, w)) in enumerate(zip(paths_by_face, boxes)):
        # Do not compress a wide, barred I into the width of a plain stem.
        if w / ink > 1.8 or w / ink < 0.5:
            continue
        arcs = [Arc((p - [left, 0]) * [ink / w, 1]) for p in ps]
        shapes.append(Shape(i, arcs, left, w / ink))
    ref, candidates = choose(shapes)
    result, used = [], []
    for shape in candidates:
        correspondence = linear_sum_assignment(cdist(ref.features, shape.features))[1]
        loops = []
        for a, j in zip(ref.arcs, correspondence):
            b = shape.arcs[j]
            lm = landmarks(a, b)
            if lm is None:
                break
            r, p = lm
            sections = []
            for u, v, start, end in zip(r, np.r_[r[1:], r[0] + 1], p, np.r_[p[1:], p[0] + 1]):
                count = max(3, round((v - u) * a.length / 4))
                sections.append(shape.restore(b.point(np.linspace(start, end, count + 1))))
            loops.append(sections)
        else:
            result.append(loops)
            used.append(shape.index)
    if len(used) < 2:
        raise ValueError(f"Insufficient matching outlines ({used})")
    # Store one array per section, with a row for each contributing family.
    stack = [[np.stack(section) for section in zip(*loop)] for loop in zip(*result)]
    return used, stack
