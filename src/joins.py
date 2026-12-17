"""Preserve the averaged bowls while straightening joins and terminal cuts."""

import numpy as np

from heavy import fit_cubics, line

LOWER_A = "aàáâãäåāăąª"
TARGETS = LOWER_A + "Q@æ&"


def counter_index(c):
    # Ring contours follow the bowl in å. Other marks precede the counter.
    return 1 if c in "aå" else -1


def small_a(c, parts, m):
    # The measured bowl is a periodic spline with no corner. Preserve the
    # points on the round part and give its two tangents a shared corner.
    xy, flags = parts[0]
    p = xy[m.j]
    on = np.flatnonzero(flags)
    baseline = p[:, 1].min() if c == "ª" else 0.0
    h = m.x if c != "ª" else m.h - baseline
    ids = on[(p[on, 1] > baseline - 0.06 * h) & (p[on, 1] < baseline + 0.10 * h)]
    end = ids[np.argmax(p[ids, 0])]
    start = end - 1
    while (
        start > 0
        and p[start - 1, 1] < baseline + 0.58 * h
        and p[start - 1, 1] > p[start, 1]
    ):
        start -= 1
    assert end - start >= 2, (c, m.j, end, start)
    stem = p[start : end + 1]
    r = np.median(stem[: max(2, len(stem) - 2), 0])
    stem[:, 0] = r
    if c != "ą":
        p[end : end + 2, 1] = 0 if c != "ª" else p[end : end + 2, 1].mean()
    ctr, flags = parts[counter_index(c)]
    ctr = ctr[m.j]
    flags[0] = 1
    # Ignore the overshooting controls nearest the join. Both the top and
    # the right edge follow the measured contour further from the corner.
    right = ctr[-3:-1, 0].mean()
    height = ctr[2:5, 1].mean()
    ctr[0] = right, height
    ctr[-2:, 0] = right
    ctr[1:4, 1] = height
    if c == "ª":
        # Some ordinal masters have a sloped ceiling. Continue that curve
        # through the join instead of imposing a level shelf.
        arc = np.arange(10)
        fit = np.polyfit(arc[2:], ctr[2:10, 1], 2)
        ctr[:8, 1] = np.polyval(fit, arc[:8])
    if (
        p[0, 0] > r - 0.43 * h
        and p[0, 1] > baseline + 0.32 * h
        and p[0, 1] < baseline + 0.75 * h
    ):
        p[0:2, 0] = right
        p[[-1, 0], 1] = p[[-1, 0], 1].mean()


def at_sign(p, flags):
    # Resolve the round shoulder against the straight stem inside the @.
    assert flags[35] and flags[73] and flags[76]
    flags[30] = flags[32] = 1
    top = p[35, 1]
    at = p[30:32, 0].mean()
    y = min(p[30:32, 1].min(), top - 25)
    p[30] = at, y
    p[32] = at + 0.12 * (top - y), top
    line(p[30:33])
    line(p[32:36])
    peak = p[26:28, 1].max()
    k = np.argmax(p[25:29, 1]) + 25
    start = p[k, 0]
    t = np.linspace(0, 1, 31 - k)
    p[k:31, 0] = start + (at - start) * t
    p[k:31, 1] = peak - (peak - y) * t**2
    line(p[73:77])


def small_ae(parts, j, w):
    # Keep the terminal clear of the left bowl. A heavy master can have
    # too little horizontal space for the original inside Bézier handles.
    if w <= 400:
        return
    amount = min(1, (w - 400) / 400)
    base = parts[0][0][j]
    p = parts[-1][0][j]
    old = p.copy()
    assert len(p) == 18 and len(base) == 60
    right, top = p[0]
    low = p[12, 1]
    left = p[8, 0]
    span = right - left
    x = left + span * 0.36
    y = low + (top - low) * 0.435
    p[1] = left + 0.65 * span, top - 0.039 * (top - low)
    p[8] = left, y
    p[12] = x, low
    fit_cubics(
        p[1:9],
        (
            (left + 0.22 * span, p[1, 1] - 0.055 * (top - low)),
            (left, y + 0.60 * (top - y)),
            p[8].copy(),
        ),
    )
    fit_cubics(
        p[8:13],
        ((left, y - 0.62 * (y - low)), (x - 0.59 * (x - left), low), p[12].copy()),
    )
    fit_cubics(
        p[12:],
        (
            (x + 0.56 * (right - x), low),
            (right, low + 0.42 * (p[-1, 1] - low)),
            p[-1].copy(),
        ),
    )
    p[:] = old + amount * (p - old)
    v = base[49, 1] - base[52, 1]
    base[52, 0] -= amount * 15
    base[52, 1] += amount * 0.26 * v
    base[50, 0] -= amount * 5
    base[51, 0] = base[52, 0] + 0.23 * (base[49, 0] - base[52, 0])
    base[51, 1] = base[52, 1] + 0.51 * (base[49, 1] - base[52, 1])


def shifted(part, dx):
    points, flags = part
    out = points.copy()
    out[:, :, 0] += dx[:, None]
    return out, list(flags)


def inherit_bowls(glyphs):
    # Some accented averages round the upper join. Keep each mark and
    # transfer the plain a's bowl using the counter as a shared anchor.
    base, counter = glyphs["a"]
    for c in LOWER_A[1:-1]:
        parts = glyphs[c]
        idx = counter_index(c)
        dx = parts[idx][0][:, 0, 0] - counter[0][:, 0, 0]
        p, flags = shifted(base, dx)
        if c == "ą":
            # Splice in just the ogonek below the baseline.
            q, f = parts[0]
            assert len(f) == 82 and f[8] and f[76] and flags[25] and flags[23]
            p = np.concatenate([q[:, :8], p[:, 25:], p[:, :24], q[:, 77:]], axis=1)
            flags = list(f[:8]) + flags[25:] + flags[:24] + list(f[77:])
        parts[0] = (p, flags)
        parts[idx] = shifted(counter, dx)


def refine(glyphs, masters, panels):
    for c, parts in glyphs.items():
        for m, panel in zip(masters, panels, strict=True):
            weight = panel.info["weight"]
            j = m.j
            # Work in upright coordinates, then restore this master's slope.
            for points, _ in parts:
                points[j, :, 0] -= m.slope * (points[j, :, 1] - m.h / 2)
            p, flags = parts[0][0][j], parts[0][1]
            if c in LOWER_A:
                small_a(c, parts, m)
            elif c == "Q" and weight < 600:
                p[10:12, 1] = p[10:12, 1].mean()
                line(p[:11])
            elif c == "@":
                at_sign(p, flags)
            elif c == "&":
                p[10:12, 1] = 0
                line(p[7:11])
                line(p[11:16])
            elif c == "æ":
                small_ae(parts, j, weight)
            for points, _ in parts:
                points[j, :, 0] += m.slope * (points[j, :, 1] - m.h / 2)
    inherit_bowls(glyphs)
