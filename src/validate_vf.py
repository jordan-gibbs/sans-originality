"""Test compiled OpenType instances including off-grid positions, with pair kerning."""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
import sys
from functools import lru_cache

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import ImageFont
import numpy as np
import shapely as shp
import uharfbuzz as hb
from geometry import Trace, area
from joins import LOWER_A, TARGETS, counter_index
from optical import RINGS
from spacing import clearance
from variable import STEM, OUT, AXES, WEIGHTS


def kern_matrix(font, names):
    index = {n: i for i, n in enumerate(names)}
    matrix = np.zeros((len(names), len(names)), dtype=int)
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for st in lookup.SubTable:
            table = getattr(st, "ExtSubTable", st)
            assert table.Format == 1
            for left, group in zip(table.Coverage.glyphs, table.PairSet):
                for record in group.PairValueRecord:
                    k = record.Value1.XAdvance
                    matrix[index[left], index[record.SecondGlyph]] = k
    return matrix


@lru_cache(maxsize=1)
def open_face(path):
    return TTFont(path)


def check_ring(paths):
    # The final two contours share a center and must stay round at every width.
    if len(paths) < 2:
        return "missing ring"
    outer, inner = paths[-2:]
    center = (outer.min(axis=0) + outer.max(axis=0)) / 2
    radii = [np.linalg.norm(p - center, axis=1) for p in (outer, inner)]
    if any(np.ptp(r) > 4 for r in radii):
        return "uneven ring"
    if radii[0].min() - radii[1].max() < 30 or radii[1].min() < 65:
        return "ring stroke or opening too small"
    if len(paths) > 2 and outer[:, 1].min() - max(p[:, 1].max() for p in paths[:-2]) < 60:
        return "ring too close to base"


def check_terminals(glyph, glyf):
    # Measure the normal distance of each quadratic control to its cut.
    # One unit of rounding per coordinate is possible between masters.
    coords, ends, flags = glyph.getCoordinates(glyf)
    points = np.array(coords, dtype=float)[: ends[0] + 1]
    on = (np.asarray(flags[: len(points)]) & 1).astype(bool)
    corners = np.flatnonzero(on & (points[:, 1] > 100))
    if len(corners) != 4:
        return "unexpected S corners"
    for a, b in corners.reshape(2, 2):
        dx, dy = points[b] - points[a]
        normal = np.array([-dy, dx])
        deviation = (points[a : b + 1] - points[a]) @ normal
        if abs(dx) < 70 or abs(deviation).max() > 2.0 * np.hypot(dx, dy):
            return "bent S terminal"


def check_joins(c, glyph, glyf, weight):
    coords, ends, flags = glyph.getCoordinates(glyf)
    paths = np.split(np.array(coords, dtype=float), np.array(ends[:-1]) + 1)
    p = paths[0]
    if c in LOWER_A:
        i = counter_index(c) % len(paths)
        hole = paths[i]
        if not flags[ends[i - 1] + 1] & 1:
            return "missing corner inside a"
        if c != "ª" and np.ptp(hole[:4, 1]) > 2:
            return "uneven crossbar inside a"
        foot = 16 if c == "ª" else 45 if c == "ą" else 23
        edges = [p[foot - 2 : foot + 1]]
    elif c == "Q":
        edges = [p[:11]]
    elif c == "@":
        if not (flags[30] & flags[32] & 1):
            return "rounded join inside @"
        edges = [p[30:33], p[32:36], p[73:77]]
    elif c == "&":
        edges = [p[7:11], p[11:16]]
    elif c == "æ" and weight >= 800:
        # The bottom of the opening used to meet the left edge almost vertically.
        hole = paths[-1]
        if hole[12, 0] - hole[8, 0] < 0.18 * np.ptp(hole[:, 0]):
            return "pinched left counter in æ"
        return
    else:
        return
    for edge in edges:
        dx, dy = edge[-1] - edge[0]
        distance = (edge - edge[0]) @ [-dy, dx]
        if np.max(np.abs(distance)) > 2.0 * np.hypot(dx, dy):
            return "bent stem or terminal"


def check(item):
    path, w, d, it = item
    variable = open_face(path)
    axis = dict(wght=w, wdth=d, ital=it)
    font = instantiateVariableFont(variable, axis, updateFontNames=False)
    cmap = font.getBestCmap()
    characters = [chr(c) for c in cmap]
    matrix = kern_matrix(font, list(cmap.values()))
    gs = font.getGlyphSet()
    traces = []
    advances = []
    bad = []
    for c, name in cmap.items():
        t = Trace(gs)
        gs[name].draw(t)
        traces.append(t)
        if chr(c) in TARGETS:
            problem = check_joins(chr(c), font["glyf"][name], font["glyf"], w)
            if problem:
                bad.append([chr(c), problem])
        if w >= 600 and chr(c) in "SsŚśŠšŞşȘș":
            problem = check_terminals(font["glyf"][name], font["glyf"])
            if problem:
                bad.append([chr(c), problem])
        if chr(c) in RINGS:
            problem = check_ring(t.paths)
            if problem:
                bad.append([chr(c), problem])
        advances.append(gs[name].width)
        if bool(t.paths) == chr(c).isspace() or gs[name].width <= 0:
            bad.append([chr(c), "coverage"])
        ink = shp.Polygon()
        for pts in sorted(t.paths, key=lambda p: -abs(area(p))):
            poly = shp.Polygon(pts)
            if not poly.is_valid or poly.area < 5:
                bad.append([chr(c), shp.is_valid_reason(poly)])
                break
            if area(pts) > 0:
                if not ink.contains_properly(poly):
                    bad.append([chr(c), "counter"])
                    break
                ink = ink.difference(poly)
            else:
                if not ink.disjoint(poly):
                    bad.append([chr(c), "overlap"])
                    break
                ink = ink.union(poly)
        if not ink.is_empty and (
            ink.bounds[1] < font["hhea"].descent or ink.bounds[3] > font["hhea"].ascent
        ):
            bad.append([chr(c), "bounds"])
    # A pair of disjoint horizontal envelopes implies disjoint outlines. The
    # bins overestimate contact, so confirm flagged pairs with polygon geometry.
    gaps = clearance(traces, advances, step=10) + matrix
    from shapely.affinity import translate

    collisions = []
    for i, j in zip(*np.nonzero(gaps <= 0)):
        dx = int(advances[i] + matrix[i, j])
        if any(
            shp.Polygon(a).intersects(translate(shp.Polygon(b), xoff=dx))
            for a in traces[i].paths
            for b in traces[j].paths
        ):
            collisions.append(characters[i] + characters[j])
    # Independently exercise the actual shaping engine on the variable file.
    shaper = hb.Font(hb.Face(path.read_bytes()))
    shaper.set_variations(axis)
    errors = []
    for sample in [
        "AVATAR",
        "Toffee",
        "Wavy",
        "Ça va?",
        "fí",
        "Wö",
        "[j",
        "Té",
        "A/V",
        "ÅV",
        "Ångström",
        "kůň",
        "ÍÎÏĮ",
        "ŮŐŰ",
        "Sans Originality",
        "SsŚśŠšŞşȘș",
        "Qatar 12347",
    ]:
        b = hb.Buffer()
        b.add_str(sample)
        b.guess_segment_properties()
        hb.shape(shaper, b, {"kern": True})
        ids = [characters.index(c) for c in sample]
        # At fractional positions the instancer and rasterizer may round
        # a half-unit in opposite directions. Check each metric separately.
        actual = [g.x_advance for g in b.glyph_positions]
        plain = hb.Buffer()
        plain.add_str(sample)
        plain.guess_segment_properties()
        hb.shape(shaper, plain, {"kern": False})
        raw = [g.x_advance for g in plain.glyph_positions]
        expected = [int(matrix[a, b]) for a, b in zip(ids, ids[1:])] + [0]
        if (
            len(raw) != len(ids)
            or len(actual) != len(ids)
            or any(g.codepoint == 0 for g in b.glyph_infos)
            or any(abs(raw[i] - advances[k]) > 1 for i, k in enumerate(ids))
            or any(abs(actual[i] - raw[i] - k) > 1 for i, k in enumerate(expected))
        ):
            errors.append((sample, expected, actual, raw))
    return dict(wght=w, wdth=d, ital=it, bad=bad, collisions=collisions, shaping=errors)


def verify(root=OUT, stem=STEM):
    path = root / (stem + ".ttf")
    f = TTFont(path, checkChecksums=2)
    web = TTFont(path.with_suffix(".woff2"), checkChecksums=2)
    assert f.getBestCmap() == web.getBestCmap() and len(f.getBestCmap()) == 319
    for tt in (f, web):
        assert len(tt["fvar"].instances) == 18
        assert [(a.axisTag, a.minValue, a.defaultValue, a.maxValue) for a in tt["fvar"].axes] == [
            (tag, a, b, c) for tag, _, a, b, c in AXES
        ]
        assert tt["name"].getDebugName(0) + "\n\n" + tt["name"].getDebugName(13) == (
            root / "OFL.txt"
        ).read_text(encoding="utf8")
    for tag in ["GPOS", "GDEF", "gvar", "HVAR", "fvar", "MVAR"]:
        assert f.getTableData(tag) == web.getTableData(tag), tag
    for n in f.getGlyphOrder():
        x = f["glyf"][n]
        y = web["glyf"][n]
        assert x.getCoordinates(f["glyf"]) == y.getCoordinates(web["glyf"]), n
    for size in [12, 16, 36, 96]:
        raster = ImageFont.truetype(str(path), size)
        for axes in ([100, 80, 0], [400, 100, 0], [535, 94, 0.42], [900, 120, 1]):
            raster.set_variation_by_axes(axes)
            assert raster.getmask("Realign 16  —  Åy").getbbox()
    grid = list(product(WEIGHTS, (100, 80, 120), (0, 1)))
    grid += list(product(range(150, 900, 100), (100,), (0, 0.5, 1)))
    grid += list(product(WEIGHTS, (90, 110), (0.5,)))
    grid += [
        (115, 83, 0.19),
        (289, 114, 0.82),
        (431, 96, 0.67),
        (687, 101, 0.28),
        (834, 119, 0.35),
        (896, 81, 0.91),
    ]
    rows = []
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
        for r in pool.map(check, [(path, *loc) for loc in grid]):
            rows.append(r)
            if r["bad"] or r["collisions"] or r["shaping"]:
                print(str(r)[:340], flush=True)
            if len(rows) % 20 == 0:
                print("Checked", len(rows), "/", len(grid), flush=True)
    visible = sum(not chr(c).isspace() for c in f.getBestCmap())
    summary = {
        "characters": len(f.getBestCmap()),
        "pairsPerLocation": visible**2,
        "locations": len(rows),
        "problems": sum(len(r[k]) for r in rows for k in ("bad", "collisions", "shaping")),
        "tests": rows,
    }
    (root / "validation.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print("Problems:", summary["problems"], flush=True)
    return summary


if __name__ == "__main__":
    sys.exit(int(bool(verify()["problems"])))
