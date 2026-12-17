"""Local corrections for the heavier masters, in upright 1/1000 em coordinates.

Keep the original point order, flags and contour ends. This lets a corrected
Black interpolate with the original Regular without refitting the light styles.
"""

import numpy as np

from spline import basis


def line(points):
    """Put the existing quadratic controls on the chord."""
    points[:] = np.linspace(points[0], points[-1], len(points))


def respline(points, samples):
    # Fit a clamped quadratic spline between two existing on-curve points.
    # Consecutive off-curve handles are separated by implied midpoints.
    matrix, inverse = basis(len(samples), len(points) - 2, False)
    points[0], points[-1] = samples[0], samples[-1]
    residual = samples - matrix[:, :1] * points[0] - matrix[:, -1:] * points[-1]
    points[1:-1] = inverse @ residual


def fit_cubics(points, *pieces):
    """Fit a smooth arc into a fixed number of handles, sampled by arc length."""
    start = points[0]
    samples = [start[None, :]]
    t = np.linspace(0, 1, 97)[1:, None]
    u = 1 - t
    for a, b, end in pieces:
        samples.append(u**3 * start + 3 * u * u * t * a + 3 * u * t * t * b + t**3 * end)
        start = end
    path = np.vstack(samples)
    lengths = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    distance = np.linspace(0, lengths[-1], 161)
    respline(points, np.column_stack([np.interp(distance, lengths, axis) for axis in path.T]))


def fair_arc(p, start, stop):
    # Smooth the changes in curvature while holding the two cut ends fixed.
    # Extend the quadratic controls across the on-curve endpoints to keep
    # the same spacing as the implied midpoints inside the spline.
    ids = np.arange(start, stop + 1 if stop > start else stop + len(p) + 1) % len(p)
    arc = p[ids]
    if len(arc) < 6:
        return
    extension = np.eye(len(arc))
    extension[0, :2] = (2, -1)
    extension[-1, -2:] = (-1, 2)
    change = np.diff(extension, n=3, axis=0)
    delta = change[:, 1:-1]
    penalty = np.eye(len(arc) - 2) + 0.75 * delta.T @ delta
    p[ids[1:-1]] -= np.linalg.solve(penalty, 0.75 * delta.T @ change @ arc)


def terminals(p, on, m, capital):
    # The straight cuts start and finish at the four corners above the
    # baseline. The cedilla, when present, is part of the same contour.
    corners = on[p[on, 1] > 0.1 * m.x]
    assert len(corners) == 4
    for (a, b), direction in zip(corners.reshape(2, 2), (1, -1)):
        span = max(abs(p[b, 0] - p[a, 0]), 0.77 * m.v if capital else 0.67 * m.s)
        middle = (p[a, 1] + p[b, 1]) / 2
        rise = direction * span * (0.30 if capital else 0.34)
        p[a, 1] = middle - rise / 2
        p[b, 1] = middle + rise / 2
        p[b, 0] = p[a, 0] + direction * span
        line(p[a : b + 1])
        # Ease the two shoulders into the corners, keeping the cut sharp.
        for i, neighbor, lean in [(a, a - 1, 0.31), (b, b + 1, 0.44)]:
            p[neighbor, 0] = p[i, 0] + lean * (p[i, 1] - p[neighbor, 1])
    fair_arc(p, corners[1], corners[2])
    if len(on) == 4:
        fair_arc(p, corners[3], corners[0])
    else:
        fair_arc(p, corners[3], on[-1])
        fair_arc(p, on[on < corners[0]][-1], corners[0])


def match_s(p, on, reference):
    # The S with comma below averaged lighter than S. Reuse the S
    # bowls without moving the separate mark or changing the point count.
    source, anchors = reference
    for i in (0, 2):
        start, end = on[i + 1], on[(i + 2) % 4]
        a, b = anchors[i + 1], anchors[(i + 2) % 4]
        src = source[a : b + 1] if b else np.vstack([source[a:], source[0]])
        ids = np.arange(start, (end or len(p)) + 1) % len(p)
        segment = p[ids]
        respline(segment, basis(161, len(src) - 2, False)[0] @ src)
        p[ids] = segment
    for a, b in on.reshape(2, 2):
        line(p[a : b + 1])


def small_a(p, on, m):
    # Retain the left terminal and measured right stem. One horizontal
    # tangent at the crown removes the shelf on the heavy italic.
    start = on[np.argmin(p[on, 0])]
    end = on[on > start][0]
    arc = p[start : end + 1]
    x, y = arc[0]
    right = np.median(arc[(arc[:, 1] > 0.18 * m.x) & (arc[:, 1] < 0.51 * m.x), 0])
    crest = x + (right - x) * 0.49
    top = m.x + m.low
    shoulder = m.x * 0.602
    fit_cubics(
        arc,
        (
            (x + 0.145 * (crest - x), y + 0.64 * (top - y)),
            (crest - 0.565 * (crest - x), top),
            (crest, top),
        ),
        (
            (crest + 0.64 * (right - crest), top),
            (right, shoulder + 0.615 * (top - shoulder)),
            (right, shoulder),
        ),
        ((right, shoulder * 0.667), (right, shoulder * 0.333), (right, 0)),
    )
    arc[arc[:, 1] < shoulder - 18, 0] = right
    if end != on[-1]:
        p[end + 1, 1] = 0


def bowl(p, on):
    # Square up the inside of the flat stem where it joins a rounded bowl.
    x = p[on, 0].min()
    anchors = on[p[on, 0] < x + 5]
    p[anchors, 0] = x = p[anchors, 0].mean()
    for i in (anchors[p[anchors, 1].argmin()], anchors[p[anchors, 1].argmax()]):
        side = -1 if (i + 1) % len(p) in on else 1
        ids = (i + side * np.arange(3)) % len(p)
        y = np.mean(p[ids[:2], 1])
        p[ids[:2], 1] = y
        if abs(p[ids[-1], 1] - y) < 6:
            p[ids[-1], 1] = y
    return x


def align_sides(p):
    # Nearly vertical stems and horizontal flats in the polygonal letters.
    for j in range(len(p)):
        dx, dy = abs(p[j] - p[j - 1])
        if dx < 0.054 * dy:
            p[[j - 1, j], 0] = p[[j - 1, j], 0].mean()
        elif dy < 0.054 * dx:
            p[[j - 1, j], 1] = p[[j - 1, j], 1].mean()


def three(p, on):
    # The first bowl had a flat patch and two corners at its extrema.
    *_, inside, start, join = on
    p[inside, 1] = p[start, 1] = p[[inside, start], 1].mean()
    arc = p[start : join + 1]
    x, y = arc[0]
    end, low = arc[-1]
    r, t = arc.max(axis=0)
    peak = x + (r - x) * 0.505
    cy = low + (t - low) * 0.446
    fit_cubics(
        arc,
        ((x + 0.065 * (peak - x), y + 0.675 * (t - y)), (peak - 0.57 * (peak - x), t), (peak, t)),
        ((peak + 0.64 * (r - peak), t), (r, cy + 0.61 * (t - cy)), (r, cy)),
        (
            (r, cy - 0.49 * (cy - low)),
            (end + 0.589 * (r - end), low + 0.20 * (cy - low)),
            (end, low),
        ),
    )
    p[on[2:4], 0] = p[on[2:4], 0].mean()


def seven(p, on):
    # The crossbar turns into a straight diagonal at its lower edge.
    a, b, c, inner, d, e = on
    p[[b, c], 1] = 0
    p[[a, e], 1] = p[[a, e], 1].mean()
    p[[inner, d], 1] = p[[inner, d], 1].mean()
    p[[d, e], 0] = p[[d, e], 0].mean()
    corner = np.array([p[a, 0], p[inner, 1]])
    k = np.argmin(np.linalg.norm(p[:b] - corner, axis=1))
    p[1:k] = np.linspace(p[a], corner, k + 1)[1:-1]
    p[k] = corner
    p[k + 1 : b] = np.linspace(corner, p[b], b - k + 1)[1:-1]


TARGETS = "SsŚśŠšŞşȘșQJMNŃŅŇBDÐĎĐPRŔŖŘftťțlĺļľpqaàáâãäåāăąeèéêëēėęě12347"


def refine(bank, masters, panels):
    for m, panel in zip(masters, panels):
        weight = panel.info["weight"]
        if weight <= 400:
            continue
        # Half the correction at Medium, full correction from Semibold up.
        amount = min(1, (weight - 400) / 200)
        reference = {}
        for c in TARGETS:
            coords, flags, ends = bank[c]
            parts = [m.plain(c, j) for j in range(len(ends))]
            anchors = [np.flatnonzero(f) for f in np.split(flags, np.asarray(ends[:-1], int) + 1)]
            p, on = parts[0], anchors[0]
            if c in "SsŚśŠšŞş":
                terminals(p, on, m, c.isupper())
                if c in "Ss":
                    reference[c] = p, on
            elif c in "Șș":
                match_s(p, on, reference["S" if c.isupper() else "s"])
            elif c == "Q":
                _, right, left, _ = on
                p[[right, left], 1] = p[[right, left], 1].mean()
                line(p[: right + 1])
            elif c == "J":
                p[[0, 1], 1] = m.h
                p[0, 0] = np.median(p[-6:, 0])
                p[-6:, 0] = p[0, 0]
                p[1:7, 0] = np.median(p[1:7, 0])
            elif c in "MNŃŅŇlĺļľ":
                align_sides(p)
            elif c in "BDÐĎĐPRŔŖŘ":
                stems = [
                    bowl(q, ids)
                    for q, ids in zip(parts[1:], anchors[1:])
                    if q[:, 1].min() < m.x and q[:, 1].max() > 100
                ]
                if c in "PRŔŖŘ":
                    stem = np.mean(stems)
                    p[on[abs(p[on, 0] - stem) < 22], 0] = stem
            elif c in "ftťț":
                cross = on[abs(p[on, 1] - m.x) < 25]
                p[cross, 1] = p[cross, 1].max()
                low = on[(p[on, 1] > 0.66 * m.x) & (p[on, 1] < m.x - 25)]
                p[low, 1] = p[low, 1].mean()
            elif c in "pq":
                indices = on[[-2, -1] if c == "p" else [0, 1]]
                p[indices, 0] = p[indices, 0].mean()
            elif c in "aàáâãäåāăą":
                small_a(p, on, m)
            elif c in "eèéêëēėęě":
                for q, ids in [(p, on), (parts[-1], anchors[-1])]:
                    edge = ids[(q[ids, 1] > 0.38 * m.x) & (q[ids, 1] < 0.70 * m.x)]
                    q[edge, 1] = q[edge, 1].mean()
            elif c == "1":
                p[[0, -1], 0] = p[[0, -1], 0].mean()
                p[[1, 2], 0] = p[[1, 2], 0].mean()
                p[[0, 1], 1] = 0
                p[3:5, 0] = p[3:5, 0].mean()
                line(p[4 : on[-2] + 1])
            elif c == "2":
                p[:2, 0] = p[:2, 0].mean()
                p[[-1, 0], 1] = 0
                p[-2:, 0] = p[-2:, 0].mean()
                p[-3:-1, 1] = p[-3:-1, 1].mean()
                fair_arc(p, on[1], on[2])
                fair_arc(p, on[3], on[4])
            elif c == "3":
                three(p, on)
            elif c == "4":
                align_sides(p)
                p[[2, 3], 1] = 0
                p[[1, 2, 8, 9], 0] = p[[1, 2, 8, 9], 0].mean()
                p[5:7, 0] = p[5:7, 0].mean()
                parts[1][[0, 2], 0] = parts[1][[0, 2], 0].mean()
            elif c == "7":
                seven(p, on)
            adjusted = np.vstack(parts)
            adjusted[:, 0] += m.slope * (adjusted[:, 1] - m.h / 2)
            coords[m.j] += amount * (adjusted - coords[m.j])
    return TARGETS
