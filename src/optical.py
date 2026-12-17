"""Small, explicit corrections to the registered mean. Units are 1/1000 em.

All recipes operate in the upright coordinates of their own weight and style,
preserve the measured advance and put the measured inclination back afterwards.
"""

from dataclasses import dataclass
from unicodedata import normalize

import numpy as np
from fontTools.cu2qu.cu2qu import curves_to_quadratic

from geometry import area
from heavy import refine as refine_heavy
import joins


class Outline:
    """One closed contour with a compatible command sequence in all masters."""

    def __init__(self, x, y):
        self.start = self.last = (x, y)
        self.segs = []

    def line(self, x, y):
        self.segs.append([self.last, (x, y)])
        self.last = (x, y)
        return self

    def curve(self, a, b, c, d, x, y):
        self.segs.append([self.last, (a, b), (c, d), (x, y)])
        self.last = (x, y)
        return self


def poly(*coords):
    p = Outline(*coords[0])
    for xy in coords[1:]:
        p.line(*xy)
    return p


def oval(left, b, r, t, squareness=0.566):
    x, y = (left + r) / 2, (b + t) / 2
    dx, dy = (r - x) * squareness, (t - y) * squareness
    p = Outline(x, t)
    p.curve(x + dx, t, r, y + dy, r, y).curve(r, y - dy, x + dx, b, x, b)
    p.curve(x - dx, b, left, y - dy, left, y).curve(left, y + dy, x - dx, t, x, t)
    return p


def quadratic(outlines, hole):
    assert len({len(p.segs) for p in outlines}) == 1
    result = [[p.start] for p in outlines]
    flags = [1]
    for group in zip(*(p.segs for p in outlines)):
        if len(group[0]) == 4:
            splines = curves_to_quadratic(list(group), [0.33] * len(group))
        else:
            splines = group
        flags.extend([0] * (len(splines[0]) - 2) + [1])
        for row, curve in zip(result, splines):
            row.extend(curve[1:])
    if all(p.start == p.last for p in outlines):
        flags.pop()
        for row in result:
            row.pop()
    xyz = np.asarray(result, dtype=float)
    if (area(xyz[0]) > 0) != hole:
        xyz = xyz[:, ::-1].copy()
        flags = flags[::-1]
    assert all((area(p) > 0) == hole for p in xyz)
    return xyz, flags


def split(glyph):
    points, flags, ends = glyph
    start = 0
    for end in ends:
        yield points[:, start : end + 1].copy(), flags[start : end + 1]
        start = end + 1


def join(parts):
    return (
        np.concatenate([p for p, _ in parts], axis=1),
        sum([list(f) for _, f in parts], []),
        list(np.cumsum([len(f) for _, f in parts]) - 1),
    )


def box(p):
    return (*p.min(axis=0), *p.max(axis=0))


@dataclass
class Master:
    bank: dict
    j: int
    h: float
    x: float
    slope: float

    def plain(self, c, i=0):
        a = list(split(self.bank[c]))[i][0][self.j]
        a[:, 0] -= self.slope * (a[:, 1] - self.h / 2)
        return a

    def bounds(self, c, i=0):
        return box(self.plain(c, i))

    def __post_init__(self):
        # Stem and arch thickness come from this master's own mean O and o.
        left, b, r, t = self.bounds("O")
        il, ib, ir, it = self.bounds("O", 1)
        self.v = (il - left + r - ir) / 2
        self.t = (ib - b + t - it) / 2
        self.over = t - self.h
        left, b, r, t = self.bounds("o")
        il, ib, ir, it = self.bounds("o", 1)
        self.s = (il - left + r - ir) / 2
        self.u = (ib - b + t - it) / 2
        self.low = t - self.x


def capital_g(m):
    # Retain the open C terminal. The lower arc flows directly into the
    # crossbar without a faceted spur where incompatible G forms met.
    left, _, r, _ = m.bounds("G")
    h = m.h
    v, t = m.v, m.t
    b, top = -m.over, h + m.over
    x = left + (r - left) * 0.514
    mid = h * 0.5
    z = h * 0.513
    bar = z - 0.94 * t
    start = x + 0.036 * (r - left)
    tip = r - 16
    rim = 0.757 * h
    p = Outline(tip, rim)
    p.curve(tip - 26, top - 66, x + 0.53 * (tip - x), top, x, top)
    p.curve(x - 0.598 * (x - left), top, left, mid + 0.57 * (top - mid), left, mid)
    p.curve(left, mid - 0.585 * (mid - b), x - 0.60 * (x - left), b, x, b)
    y = bar + 0.22 * (z - bar)
    p.curve(x + 0.62 * (r - x), b, r, b + 0.39 * (y - b), r, y)
    p.line(r, z).line(start, z).line(start, bar).line(r - v, bar)
    a, ib, it = r - v, b + t, top - t
    p.curve(a - 0.035 * (a - x), bar - 0.635 * (bar - ib), x + 0.592 * (a - x), ib, x, ib)
    il = left + v
    p.curve(x - 0.60 * (x - il), ib, il, mid - 0.56 * (mid - ib), il, mid)
    p.curve(il, mid + 0.56 * (it - mid), x - 0.58 * (x - il), it, x, it)
    end = tip - 0.93 * v
    ey = rim - 0.23 * t
    p.curve(x + 0.53 * (end - x), it, end - 0.155 * (end - x), it - 0.47 * (it - ey), end, ey)
    return [p]


def small_g(m):
    # Keep the single-storey construction. Match the roundness of q, give the
    # right side one straight downstroke and finish in a smooth open hook.
    left, b, r, _ = m.bounds("g")
    r -= min(5, 0.035 * m.s)
    x = m.x
    s, u = m.s, m.u
    top = x + m.low
    low = 4 + 0.08 * u
    cy = (top + low) / 2
    stem = r - s
    il = left + s
    cx = (il + stem) / 2
    cx0 = cx - 0.034 * (r - left)
    bottom = b - 1.7
    tail = (left + r) / 2 + 0.013 * (r - left)
    ln = left + 16
    end = -92
    toe = ln + 0.90 * s
    ty = end + u * 0.34
    inside = bottom + u * 0.93
    bottom_join = low + 0.19 * (top - low)
    lip = top - 0.18 * (top - low)
    ear = r - 0.94 * s
    p = Outline(r, x)
    p.line(r, 1)
    p.curve(r, 0.65 * bottom, tail + 0.58 * (r - tail), bottom, tail, bottom)
    p.curve(
        tail - 0.53 * (tail - ln),
        bottom,
        ln + 0.18 * (tail - ln),
        bottom + 0.37 * (end - bottom),
        ln,
        end,
    )
    p.line(toe, ty)
    p.curve(
        toe + 0.16 * (tail - toe),
        ty + 0.64 * (inside - ty),
        tail - 0.49 * (tail - toe),
        inside,
        tail,
        inside,
    )
    p.curve(tail + 0.64 * (stem - tail), inside, stem, inside * 0.67, stem, 1)
    p.line(stem, bottom_join)
    p.curve(
        stem - 0.19 * (stem - cx0),
        low + 0.29 * (bottom_join - low),
        cx0 + 0.51 * (stem - cx0),
        low,
        cx0,
        low,
    )
    p.curve(cx0 - 0.60 * (cx0 - left), low, left, cy - 0.585 * (cy - low), left, cy)
    p.curve(left, cy + 0.58 * (top - cy), cx0 - 0.60 * (cx0 - left), top, cx0, top)
    p.curve(
        cx0 + 0.51 * (ear - cx0), top, ear - 0.19 * (ear - cx0), lip + 0.72 * (top - lip), ear, lip
    )
    p.line(ear, x)
    return [p, oval(il, low + u * 0.97, stem + 0.012 * s, top - u, 0.595)]


def e_bars(p, stem, right, h, stroke):
    # The same three bars and square inside corners for AE and OE.
    mid = h * 0.51
    p.line(right - 4, h).line(right - 4, h - stroke).line(stem, h - stroke)
    p.line(stem, mid + 0.485 * stroke).line(right - 39, mid + 0.485 * stroke)
    p.line(right - 39, mid - 0.485 * stroke).line(stem, mid - 0.485 * stroke)
    p.line(stem, stroke).line(right, stroke).line(right, 0)


def capital_oe(m):
    left, _, r, _ = m.bounds("Œ")
    left += 0.68 * (m.bounds("O")[0] - left)
    r -= 7
    v, t, h = 0.964 * m.v, 0.966 * m.t, m.h
    mid = h / 2
    stem = left + 0.569 * (r - left) - 0.17 * (v - 85)
    top = left + 0.362 * (r - left)
    p = Outline(top, 0)
    p.curve(top - 0.633 * (top - left), 0, left, 0.385 * mid, left, mid)
    p.curve(left, h - 0.385 * mid, top - 0.633 * (top - left), h, top, h)
    e_bars(p, stem + v, r, h, t)
    q = Outline(stem, t)
    q.line(stem, h - t).line(top, h - t)
    il = left + v
    q.curve(top - 0.64 * (top - il), h - t, il, mid + 0.616 * (mid - t), il, mid)
    q.curve(il, mid - 0.616 * (mid - t), top - 0.64 * (top - il), t, top, t)
    return [p, q]


def capital_ae(m):
    left, _, r, _ = m.bounds("Æ")
    h, v, t = m.h, m.v * 0.965, m.t * 0.966
    stem = left + (r - left) * 0.518 - 0.13 * (v - 85)
    crown = stem - 0.60 * v
    bar = h * 0.272
    inner = 1.06 * v
    end = stem - 0.06 * v
    y = (end - left - inner) * h / (crown - left)
    qx = left + inner + (bar + t) * (crown - left) / h
    p = Outline(left, 0).line(crown, h)
    e_bars(p, stem + v, r, h, t)
    p.line(stem, 0).line(stem, bar).line(left + inner + bar * (crown - left) / h, bar).line(
        left + inner, 0
    )
    return [p, poly((qx, bar + t), (stem, bar + t), (stem, min(y, h - t * 0.72)))]


def lower_join(m, a):
    # Shared e at the right. Use the average's own eye height, but a level bar.
    letter = "æ" if a else "œ"
    left, _, r, _ = m.bounds(letter)
    t = m.x + m.low
    b = -m.low
    s, u = m.s * 0.982, m.u * 0.974
    x = left + (r - left) * (0.469 if a else 0.505)
    mid = (b + t) / 2
    y = mid + 0.105 * u
    topjoin = t - 0.178 * (t - b)
    bottomjoin = b + 0.178 * (t - b)
    eye_left = x + 0.49 * s
    center = (eye_left + r - s) / 2
    bar = m.bounds(letter, 1)[1]
    bar2 = max(202, bar - u * 0.92)
    tx = r - 8
    ty = b + 0.261 * (t - b)
    end = tx - s * 0.89
    ey = ty + 0.27 * u
    p = Outline(x, topjoin)
    p.curve(
        x + 0.19 * (center - x), t - 0.052 * (t - b), center - 0.455 * (center - x), t, center, t
    )
    p.curve(center + 0.643 * (r - center), t, r, y + 0.567 * (t - y), r, y)
    p.line(r, bar2).line(eye_left, bar2)
    p.curve(
        eye_left + 0.037 * (center - eye_left),
        bar2 - 0.63 * (bar2 - b - u),
        center - 0.568 * (center - eye_left),
        b + u,
        center,
        b + u,
    )
    p.curve(
        center + 0.521 * (end - center),
        b + u,
        end - 0.19 * (end - center),
        ey - 0.53 * (ey - b - u),
        end,
        ey,
    )
    p.line(tx, ty)
    p.curve(
        tx - 0.14 * (tx - center), b + 0.086 * (t - b), center + 0.51 * (tx - center), b, center, b
    )
    p.curve(
        center - 0.469 * (center - x),
        b,
        x + 0.197 * (center - x),
        b + 0.061 * (t - b),
        x,
        bottomjoin,
    )
    q = Outline(eye_left, bar)
    ht = t - u * 0.954
    q.curve(
        eye_left + 0.058 * (center - eye_left),
        bar + 0.63 * (ht - bar),
        center - 0.562 * (center - eye_left),
        ht,
        center,
        ht,
    )
    q.curve(center + 0.576 * (center - eye_left), ht, r - s, bar + 0.603 * (ht - bar), r - s, bar)
    inner = x - 0.49 * s
    if not a:
        cx = (left + s + inner) / 2
        p.curve(x - 0.2 * (x - cx), b + 0.057 * (t - b), cx + 0.484 * (x - cx), b, cx, b)
        p.curve(cx - 0.615 * (cx - left), b, left, mid - 0.588 * (mid - b), left, mid)
        p.curve(left, mid + 0.588 * (t - mid), cx - 0.615 * (cx - left), t, cx, t)
        p.curve(cx + 0.484 * (x - cx), t, x - 0.2 * (x - cx), t - 0.057 * (t - b), x, topjoin)
        hole = oval(left + s, b + u, inner, t - u, 0.577)
    else:
        cx = left + 0.454 * (x - left)
        cy = b + 0.293 * (t - b)
        upper = left + 0.52 * (x - left)
        outer = left + 0.048 * (x - left)
        inner_end = outer + 0.904 * s
        p.curve(x - 0.227 * (x - cx), b + 0.057 * (t - b), cx + 0.533 * (x - cx), b, cx, b)
        p.curve(cx - 0.63 * (cx - left), b, left, cy - 0.618 * (cy - b), left, cy)
        p.curve(
            left,
            bar - 0.067 * (t - b),
            left + 0.244 * (x - left),
            bar - 0.023 * (t - b),
            x - 0.34 * (x - left),
            bar - 0.004 * (t - b),
        )
        p.line(inner, bar + 5)
        p.curve(inner, bar + 0.695 * (ht - bar), upper + 0.553 * (inner - upper), ht, upper, ht)
        p.curve(
            upper - 0.5 * (upper - inner_end),
            ht,
            inner_end + 0.164 * (upper - inner_end),
            ht - 0.063 * (t - b),
            inner_end,
            ht - 0.164 * (t - b),
        )
        p.line(outer, t - 0.269 * (t - b))
        p.curve(
            outer + 0.125 * (upper - outer),
            t - 0.088 * (t - b),
            upper - 0.53 * (upper - outer),
            t,
            upper,
            t,
        )
        p.curve(
            upper + 0.512 * (x - upper), t, x - 0.18 * (x - upper), t - 0.05 * (t - b), x, topjoin
        )
        foot = b + u * 0.924
        cx = left + 0.47 * (x - left)
        ceiling = bar + 6 - u * 0.793
        middle = foot + 0.434 * (ceiling - foot)
        hole = Outline(inner, ceiling)
        hole.line(x - 0.344 * (x - left), ceiling - 8)
        hole.curve(
            cx - 0.095 * (x - left),
            ceiling - 15,
            left + s,
            middle + 0.59 * (ceiling - middle),
            left + s,
            middle,
        )
        hole.curve(
            left + s, middle - 0.66 * (middle - foot), cx - 0.59 * (cx - left - s), foot, cx, foot
        )
        hole.curve(
            cx + 0.59 * (inner - cx),
            foot,
            inner,
            foot + 0.4 * (ceiling - foot),
            inner,
            ceiling - 10,
        )
    return [p, q, hole]


def sharp_s(m):
    # Continuous round shoulder and a soft return through the middle of ß.
    left, _, r, t = m.bounds("ß")
    s, u = m.s * 0.973, m.u * 0.977
    w = r - left
    a = left + s
    bend = left + 0.461 * w
    y = 0.739 * t
    upper = r - 39
    b = -10
    mid = 0.51 * t
    bottom = left + 0.524 * w
    stop = a + max(29, 0.084 * w)
    neck = a + max(39, 0.119 * w)
    p = Outline(left, 0).line(left, y)
    p.curve(left, y + 0.64 * (t - y), bend - 0.617 * (bend - left), t, bend, t)
    p.curve(bend + 0.627 * (upper - bend), t, upper, y + 0.59 * (t - y), upper, y)
    p.curve(
        upper,
        y - 0.48 * (y - mid),
        upper - 0.12 * w,
        mid + 0.238 * (y - mid),
        upper - 0.24 * w,
        mid + 9,
    )
    p.curve(r - 0.117 * w, mid - 22, r, mid - 0.212 * (mid - b), r, 0.248 * t)
    p.curve(r, 0.081 * t, bottom + 0.607 * (r - bottom), b, bottom, b)
    p.curve(
        bottom - 0.414 * (bottom - stop), b, stop + 0.275 * (bottom - stop), b + 4, stop, b + 12
    )
    p.line(stop, b + u + 12)
    p.curve(
        stop + 0.36 * (bottom - stop),
        b + u + 3,
        bottom - 0.269 * (bottom - stop),
        b + u,
        bottom,
        b + u,
    )
    p.curve(
        bottom + 0.63 * (r - s - bottom),
        b + u,
        r - s,
        b + u + 0.35 * (0.248 * t - b - u),
        r - s,
        0.248 * t,
    )
    p.curve(
        r - s,
        mid - 0.585 * (mid - 0.248 * t),
        neck + 0.51 * (r - s - neck),
        mid - 0.428 * u,
        neck,
        mid - 0.408 * u,
    )
    p.line(neck, mid + 0.512 * u)
    p.curve(
        neck + 0.668 * (upper - s - neck),
        mid + 0.658 * u,
        upper - s,
        y - 0.455 * (y - mid),
        upper - s,
        y,
    )
    p.curve(
        upper - s, y + 0.62 * (t - u - y), bend + 0.577 * (upper - s - bend), t - u, bend, t - u
    )
    p.curve(bend - 0.601 * (bend - a), t - u, a, y + 0.597 * (t - u - y), a, y)
    p.line(a, 0)
    return [p]


def thorn(m):
    left, _, r, _ = m.bounds("Þ")
    stem = left + m.v * 0.97
    _, b, ir, t = m.bounds("Þ", 1)
    mid = 0.51 * m.h
    t = mid + (t - b) / 2
    b = mid - (t - mid)
    x = stem + 0.365 * (ir - stem)
    top = t + 0.95 * m.t
    low = b - 0.95 * m.t
    p = poly((left, 0), (left, m.h), (stem, m.h), (stem, top), (x, top))
    p.curve(x + 0.652 * (r - x), top, r, mid + 0.613 * (top - mid), r, mid)
    p.curve(r, mid - 0.613 * (mid - low), x + 0.652 * (r - x), low, x, low)
    p.line(stem, low).line(stem, 0)
    hole = poly((stem, b), (stem, t), (x, t))
    hole.curve(x + 0.668 * (ir - x), t, ir, mid + 0.592 * (t - mid), ir, mid)
    hole.curve(ir, mid - 0.592 * (mid - b), x + 0.668 * (ir - x), b, x, b)
    return [p, hole]


def pound(m):
    left, _, r, t = m.bounds("£")
    w = r - left
    a = left + 0.194 * w
    b = a + 0.936 * m.v
    mid = 0.489 * m.h
    bar = m.t * 0.416
    y = mid + bar
    z = mid - bar
    base = 0.946 * m.t
    x = a - 0.023 * w
    c = x + 0.5 * (r - x)
    ty = t - 0.219 * w
    shoulder = t - 0.38 * w
    it = t - m.t
    end = r - 0.626 * m.v
    p = poly((left, 0), (left, base), (left + 0.101 * w, base))
    p.curve(a - 0.012 * w, base + 0.14 * (z - base), a, z - 0.34 * (z - base), a, z)
    p.line(left, z).line(left, y).line(a - 2, y)
    p.curve(a - 4, y + 0.38 * (shoulder - y), x, shoulder - 0.281 * (shoulder - y), x, shoulder)
    p.curve(x, shoulder + 0.631 * (t - shoulder), c - 0.61 * (c - x), t, c, t)
    p.curve(c + 0.456 * (r - c), t, r - 0.17 * (r - c), t - 0.41 * (t - ty), r, ty)
    p.line(end, ty - 0.635 * m.t)
    p.curve(
        end - 0.26 * (end - c), it - 0.29 * (it - ty + 0.635 * m.t), c + 0.42 * (end - c), it, c, it
    )
    ix = x + b - a
    p.curve(c - 0.612 * (c - ix), it, ix, shoulder + 0.572 * (it - shoulder), ix, shoulder)
    p.curve(ix, shoulder - 0.352 * (shoulder - y), b - 3, y + 0.34 * (shoulder - y), b - 1, y)
    p.line(left + 0.755 * w, y).line(left + 0.755 * w, z).line(b, z)
    p.curve(b, z - 0.48 * (z - base), b - 0.02 * w, base + 0.26 * (z - base), b - 0.07 * w, base)
    p.line(r, base).line(r, 0)
    return [p]


def comma_mark(m, c):
    # Related short carons and comma accents get one consistent curved taper.
    left, b, r, t = m.bounds(c, 1)
    w = r - left
    d = t - b

    def pos(x, y):
        if c == "ģ":
            x, y = 1 - x, 1 - y
        return (left + x * w, b + y * d)

    p = poly(pos(0.18, 1), pos(0.99, 1))
    p.curve(*pos(0.97, 0.64), *pos(0.829, 0.286), *pos(0.55, 0))
    p.line(*pos(0, 0))
    p.curve(*pos(0.116, 0.36), *pos(0.18, 0.635), *pos(0.18, 1))
    return [p]


def numerator_one(m, c):
    left, b, r, t = m.bounds(c, 0 if c == "¹" else 2)
    w = r - left
    r -= 0.041 * w
    stem = r - (0.53 * m.s + 22)
    step = 0.436 * m.u + 22
    return [
        poly(
            (r, b),
            (stem, b),
            (stem, t - step - 10),
            (left + step * 0.22, t - step - 55),
            (left, t - 54),
            (stem + 4, t),
            (r, t),
        )
    ]


def draw(masters, recipe, *, counters=True):
    shapes = [recipe(m) for m in masters]
    curves = []
    for k, segments in enumerate(zip(*shapes, strict=True)):
        coords, flags = quadratic(segments, counters and k > 0)
        for xy, m in zip(coords, masters):
            xy[:, 0] += m.slope * (xy[:, 1] - m.h / 2)
        curves.append((coords, flags))
    return curves


RINGS = "ÅåŮů˚°"


def ring(m, c):
    # The lower edge on Å can disappear when the source rings meet the A.
    # Take both radii from the three detached rings, with one shared center.
    if c == "°":
        x0, y0, x1, y1 = m.bounds(c)
        a, b, r, t = m.bounds(c, 1)
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        outer = (x1 - x0 + y1 - y0) / 4.14
        inner = (r - a + t - b) / 4.14
    else:

        def radius(i):
            sizes = [m.bounds(ch, i) for ch in "åŮů"]
            # The fitted quadratic handles sit outside the ink.
            return np.mean([(r - left + t - b) / 4 for left, b, r, t in sizes]) * (
                0.96 if i == 1 else 0.93
            )

        outer, inner = radius(1), radius(2)
        left, b, r, t = m.bounds(c, 0 if c == "˚" else 1)
        x = (left + r) / 2
        if c == "˚":
            y = (b + t) / 2
        else:
            base = normalize("NFD", c)[0]
            if c == "Å":
                a = m.plain(base)
                x = a[a[:, 1] > m.h - 20, 0].mean()
            y = m.bounds(base)[3] + max(39, 64 - 0.15 * m.s) + outer
    return [oval(x - r, y - r, x + r, y + r, 0.55228475) for r in (outer, inner)]


def place_ring(pair, slope, cap, width):
    # Keep the mark circular even on slanted, compressed or expanded letters.
    # Its center follows the same transform as the base.
    y = (pair[:, 1].min() + pair[:, 1].max()) / 2
    pair[:, 0] -= slope * (pair[:, 1] - y)
    x = (pair[:, 0].min() + pair[:, 0].max()) / 2
    pair[:, 0] += (x - slope * (y - cap / 2)) * (width / 100 - 1)


def accent(m, c, kind, indices):
    # Retain the position and size of the average. Corresponding diagonal
    # strokes share level ends. Both halves of a caron meet at the same point.
    boxes = sorted(m.bounds(c, i) for i in indices)
    left, b, right, t = np.mean(boxes, axis=0)
    w, h = right - left, t - b
    mid = (left + right) / 2
    if kind in "´`˝":
        sign = -1 if kind == "`" else 1
        bottom = w * np.clip(0.162 + 0.00183 * m.s, 0.218, 0.52)
        top = w * np.clip(0.295 + 0.00223 * m.s, 0.33, 0.66)
        if kind == "˝":
            bottom, top = 0.96 * bottom, 0.97 * top
        marks = []
        for x0, _, x1, _ in boxes:
            a = (x0 + x1) / 2 - sign * w / 2
            z = a + sign * w
            marks.append(poly((a, b), (a + sign * bottom, b), (z, t), (z - sign * top, t)))
        return marks
    if kind in "ˆˇ":
        b, t = (b, t) if kind == "ˆ" else (t, b)
        stroke = 14 + 0.625 * m.s
        cap = 9 + 0.354 * m.s
        notch = t + (b - t) * min(0.60, 0.19 + 0.00213 * m.s)
        return [
            poly(
                (left, b),
                (mid - cap, t),
                (mid + cap, t),
                (right, b),
                (right - stroke, b),
                (mid, notch),
                (left + stroke, b),
            )
        ]
    if kind == "˘":
        # Draw concentric half-ellipses with horizontal terminals.
        stem = 12 + 0.523 * m.s
        bottom = b + 14 + 0.5 * m.u
        p = Outline(left, t)
        p.curve(left, t - 0.62 * h, mid - 0.302 * w, b, mid, b)
        p.curve(mid + 0.302 * w, b, right, t - 0.62 * h, right, t)
        a, z = left + stem, right - stem
        p.line(z, t)
        p.curve(z, t - 0.59 * (t - bottom), mid + 0.56 * (z - mid), bottom, mid, bottom)
        p.curve(mid - 0.56 * (mid - a), bottom, a, t - 0.59 * (t - bottom), a, t)
        return [p]
    if kind == "˙":
        # Use the dot of İ as the common reference, including Ġ and ġ.
        x0, y0, x1, y1 = m.bounds("İ", 1)
        dx, dy = 0.49 * (x1 - x0), 0.49 * (y1 - y0)
        y = (y0 + y1) / 2 if c.isupper() else (b + t) / 2
        return [oval(mid - dx, y - dy, mid + dx, y + dy, 0.775)]
    raise ValueError(kind)


def straight_stem(bank, masters, c):
    # Retain the ogonek below the baseline, replace the wavy stem above it.
    parts = list(split(bank[c]))
    coords, flags = parts[0]
    start, _, _, end = np.flatnonzero((coords[0, :, 1] >= -5) & np.asarray(flags, bool))
    stem = draw(masters, lambda m: [i_stem(m, c)])[0]
    parts[0] = (
        np.concatenate((coords[:, :start], stem[0], coords[:, end + 1 :]), axis=1),
        flags[:start] + stem[1] + flags[end + 1 :],
    )
    return join(parts)


def i_stem(m, c):
    left, _, right, t = m.bounds("I" if c == "Į" else "i")
    return poly((left, 0), (left, t), (right, t), (right, 0))


def refine_accents(bank, masters):
    # Read all measurements before replacing any reference contours.
    changes = {c: straight_stem(bank, masters, c) for c in "Įį"}
    changes["Ï"] = join([next(split(bank["I"]))] + list(split(bank["Ï"]))[1:])
    for c in RINGS:
        base = [] if c in "˚°" else list(split(bank[normalize("NFD", c)[0]]))
        changes[c] = join(base + draw(masters, lambda m: ring(m, c)))
    kinds = dict(zip("\u0301\u0300\u030b\u0302\u030c\u0306\u0307", "´`˝ˆˇ˘˙"))
    for c, glyph in bank.items():
        kind = kinds.get(normalize("NFD", c)[-1], c)
        if kind not in kinds.values() or c in "ďťĽľ":
            continue
        parts = list(split(glyph))
        ids = [i for i, (xy, _) in enumerate(parts) if xy[0, :, 1].min() > 550]
        assert len(ids) == (2 if kind == "˝" else 1), c
        marks = draw(masters, lambda m: accent(m, c, kind, ids), counters=False)
        for i, mark in zip(ids, marks, strict=True):
            parts[i] = mark
        changes[c] = join(parts)
    bank.update(changes)
    return "".join(changes)


def correct(bank, panels, weights):
    masters = [
        Master(bank, j, f.info["cap"], f.info["xh"], np.average(f.slopes, weights=w))
        for j, (f, w) in enumerate(zip(panels, weights))
    ]
    replacements = {}
    for c, recipe in {
        "G": capital_g,
        "g": small_g,
        "Œ": capital_oe,
        "Æ": capital_ae,
        "œ": lambda m: lower_join(m, False),
        "æ": lambda m: lower_join(m, True),
        "ß": sharp_s,
        "Þ": thorn,
        "£": pound,
    }.items():
        replacements[c] = draw(masters, recipe)
    marks = "ĢģĶķĻļŅņŖŗȘșȚțďťĽľ"
    accents = {c: draw(masters, lambda m: comma_mark(m, c))[0] for c in marks}
    fractions = "¹¼½"
    smalls = {c: draw(masters, lambda m: numerator_one(m, c))[0] for c in fractions}
    for c, parts in replacements.items():
        bank[c] = join(parts)
    for c in marks:
        parts = list(split(bank[c]))
        parts[1] = accents[c]
        bank[c] = join(parts)
    for c in fractions:
        parts = list(split(bank[c]))
        parts[0 if c == "¹" else 2] = smalls[c]
        bank[c] = join(parts)
    for c in "ĞĠĢğġģ":
        base = "G" if c.isupper() else "g"
        mark = list(split(bank[c]))[1]
        bank[c] = join(replacements[base] + [mark])
    refined = refine_accents(bank, masters)
    heavy = refine_heavy(bank, masters, panels)
    glyphs = {c: [(p, list(flags)) for p, flags in split(bank[c])] for c in joins.TARGETS}
    joins.refine(glyphs, masters, panels)
    bank.update({c: join(parts) for c, parts in glyphs.items()})
    return {
        "redrawn": "".join(replacements),
        "inherited": "ĞĠĢğġģ",
        "marks": marks,
        "numerators": fractions,
        "accents": refined,
        "heavy": heavy,
        "joins": joins.TARGETS,
    }
