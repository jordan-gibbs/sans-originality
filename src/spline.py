"""Quadratic B-spline fit with a shared knot count across every master."""

from functools import lru_cache
import numpy as np
from scipy.interpolate import BSpline
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates
from registration import cache_dir, panels
from geometry import norm, unit


@lru_cache(maxsize=1200)
def basis(n, m, closed):
    # Consecutive TT off-curve points imply their midpoint on the curve.
    # A uniform quadratic B-spline has exactly this representation.
    if closed:
        t = np.arange(n) * m / n
        k = np.floor(t).astype(int)
        f = t - k
        a = np.zeros((n, m))
        for j, coef in enumerate([0.5 * (1 - f) ** 2, 0.5 + f - f * f, 0.5 * f * f]):
            a[np.arange(n), (k + j - 1) % m] = coef
        b = a
    else:
        knots = np.r_[0.0, 0.0, np.arange(m + 1), m, m]
        a = BSpline.design_matrix(np.linspace(0, m, n), knots, 2).toarray()
        b = a[:, 1:-1]
    return a, np.linalg.pinv(b)


def section(points, closed):
    # Fit the same number of handles in all locations. Stop at a small
    # normal error, ignoring harmless displacement along the outline.
    masters, n, _ = points.shape
    if closed:
        ts = range(6, min(n - 1, 56), 2)
    else:
        start, end = points[:, :1], points[:, -1:]
        line = unit(end - start)
        d = np.abs(((points - start) * line[:, :, ::-1] * [-1, 1]).sum(2))
        magnitude = norm(end - start)[:, 0]
        relative = (d.max(axis=1) - 1.75) / (magnitude + 50)
        if d.max() < 2.0 or n < 5 or (np.median(relative) < 0.013 and relative.max() < 0.045):
            return start, [1]
        ts = range(1, min(n - 2, 1 + max(3, int(n / 7)), 65))
    t = unit(np.roll(points, -1, axis=1) - np.roll(points, 1, axis=1))
    normal = t[:, :, ::-1] * [-1, 1]
    mtx = points.transpose(1, 0, 2).reshape(n, -1)
    for m in ts:
        a, inv = basis(n, m, closed)
        if closed:
            control = inv @ mtx
        else:
            sub = mtx - a[:, 0:1] * mtx[0] - a[:, -1:] * mtx[-1]
            control = np.vstack([mtx[0], inv @ sub, mtx[-1]])
        diff = (a @ control - mtx).reshape(n, masters, 2).transpose(1, 0, 2)
        error = abs((diff * normal).sum(2))
        if error.max() <= 1.45 and np.max(norm(diff)) < 9:
            break
    ctrl = control.reshape(-1, masters, 2).transpose(1, 0, 2)
    if closed:
        return ctrl, [0] * len(ctrl[0])
    return ctrl[:, :-1], [1] + [0] * (len(ctrl[0]) - 2)


def fit(samples, counts, components):
    coords = []
    flags = []
    ends = []
    off = idx = 0
    for total in components:
        ring_size = sum(counts[idx : idx + total])
        ring = samples[:, off : off + ring_size]
        off += ring_size
        j = 0
        for n in counts[idx : idx + total]:
            if total == 1:
                p, f = section(ring, True)
            else:
                pts = ring[:, np.arange(j, j + n + 1) % ring_size]
                p, f = section(pts, False)
            coords.append(p)
            flags.extend(f)
            j += n
        idx += total
        ends.append(len(flags) - 1)
    return np.concatenate(coords, axis=1), flags, ends


def read_glyph(c, weights):
    if c.isspace():
        return np.empty((len(weights), 0, 2)), [], []
    with np.load(cache_dir() / f"{ord(c)}.npz") as d:
        means = np.stack([np.average(d[f"m{i}"], axis=0, weights=w) for i, w in enumerate(weights)])
        return fit(means, d["counts"], d["rings"])


def glyph_object(coords, flags, ends):
    g = Glyph()
    g.numberOfContours = len(ends)
    if ends:
        g.coordinates = GlyphCoordinates(np.rint(coords * 2).astype(int).tolist())
        g.flags = bytearray(flags)
        g.endPtsOfContours = ends
        from fontTools.ttLib.tables.ttProgram import Program

        g.program = Program()
        g.program.fromBytecode(b"")
        g.recalcBounds(None)
    return g


def weights(mix=None):
    mix = mix or {}
    rows = []
    for panel in panels():
        row = np.array([float(mix.get(name, 1)) for name in panel.labels])
        if np.any(row < 0) or not np.isfinite(row).all() or np.sum(row) == 0:
            raise ValueError("Family weights must be finite and nonnegative with a positive total.")
        rows.append(row / row.sum())
    return rows
