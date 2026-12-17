"""Panel-mean kerning with a geometric clearance check for all ordered pairs."""

import unicodedata
import numpy as np
from scipy.ndimage import minimum_filter1d
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.otlLib.builder import buildPairPosGlyphs, buildValue
from fontTools.ttLib import newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.varLib.builder import buildVarDevTable
from fontTools.varLib.varStore import OnlineVarStoreBuilder

from geometry import Trace
from survey import KERNSET


def bounds(pen, step=10):
    # Mark all horizontal bins crossed by each line of the flattened boundary,
    # including both ends. This also covers flat or nearly horizontal tangents.
    a = np.vstack(pen.paths)
    b = np.vstack([np.roll(p, -1, axis=0) for p in pen.paths])
    u = np.floor(a[:, 1] / step).astype(int)
    v = np.floor(b[:, 1] / step).astype(int)
    count = abs(v - u) + 1
    ids = np.repeat(np.arange(len(a)), count)
    k = np.arange(len(ids)) - np.repeat(count.cumsum() - count, count)
    y = np.minimum(u, v)[ids] + k
    delta = b - a
    slope = delta[:, 0] / np.where(delta[:, 1] == 0, 1, delta[:, 1])
    x = a[ids, 0] + (step * y - a[ids, 1]) * slope[ids]
    x2 = x + step * slope[ids]
    xmin = np.minimum(a[ids, 0], b[ids, 0])
    xmax = np.maximum(a[ids, 0], b[ids, 0])
    left = np.maximum(xmin, np.minimum(x, x2))
    right = np.minimum(xmax, np.maximum(x, x2))
    flat = delta[ids, 1] == 0
    left[flat] = xmin[flat]
    right[flat] = xmax[flat]
    return y, left, right


def clearance(traces, widths, step=10, sweep=0):
    n = len(traces)
    bins = 4000 // step
    left = np.full((n, bins), 32000, dtype=np.float32)
    right = left.copy()
    for i, t in enumerate(traces):
        if not t.paths:
            continue
        y, x0, x1 = bounds(t, step)
        y += 1000 // step
        assert y.min() >= 0 and y.max() < bins
        np.minimum.at(left[i], y, x0)
        np.minimum.at(right[i], y, widths[i] - x1)
    if sweep:
        # Reserve a small vertical neighbourhood. Descenders can pass through
        # the height of a nearby bracket between two adjacent weight masters.
        left = minimum_filter1d(left, 2 * sweep + 1, axis=1)
    gaps = np.full((n, n), 32000, dtype=np.float32)
    # Search only the pairs whose ink boxes can approach one another.
    x, y = np.nonzero((right.min(1)[:, None] + left.min(1)[None, :]) < 500)
    for start in range(0, len(x), 1024):
        i = x[start : start + 1024]
        j = y[start : start + 1024]
        gaps[i, j] = (right[i] + left[j]).min(axis=1)
    return gaps


def positions(font, names, panel, weights):
    glyphs = font.getGlyphSet()
    traces = []
    advances = []
    for name in names.values():
        pen = Trace(glyphs)
        glyphs[name].draw(pen)
        traces.append(pen)
        advances.append(glyphs[name].width)
    gaps = clearance(traces, advances, sweep=3)
    # Precomposed letters inherit the pair adjustment of their base letter,
    # subject to the same clearance test with the actual accent present.
    idx = [KERNSET.find(unicodedata.normalize("NFD", c)[0]) for c in names]
    mat = np.zeros((len(KERNSET) + 1, len(KERNSET) + 1))
    mat[:-1, :-1] = np.average(panel.kern, axis=0, weights=weights).reshape(len(KERNSET), -1)
    base = mat[np.ix_(idx, idx)]
    base[abs(base) < 5] = 0
    return base, 20 - gaps


def install(vf, names, model, values):
    """Install variable pair adjustments with the same supports as gvar."""
    # Bootstrap script and language records. The lookup data is replaced below.
    addOpenTypeFeaturesFromString(
        vf,
        "languagesystem DFLT dflt;\nlanguagesystem latn dflt;\nfeature kern { pos A V -1; } kern;",
    )
    builder = OnlineVarStoreBuilder([a.axisTag for a in vf["fvar"].axes])
    builder.setModel(model)
    a = np.rint(values).astype(int)
    enabled = np.argwhere(np.any(a != 0, axis=0))
    glyphs = list(names.values())
    pairs = {}
    cache = {}
    for i, j in enabled:
        values = tuple(a[:, i, j].tolist())
        if values not in cache:
            base, idx = builder.storeMasters(values)
            cache[values] = buildValue({"XAdvance": base, "XAdvDevice": buildVarDevTable(idx)})
        pairs[glyphs[i], glyphs[j]] = (cache[values], None)
    lookup = vf["GPOS"].table.LookupList.Lookup[0]
    lookup.SubTable = buildPairPosGlyphs(pairs, vf.getReverseGlyphMap())
    lookup.SubTableCount = len(lookup.SubTable)
    vf["GDEF"] = newTable("GDEF")
    gdef = vf["GDEF"].table = ot.GDEF()
    gdef.Version = 0x00010003
    gdef.GlyphClassDef = gdef.AttachList = gdef.LigCaretList = None
    gdef.MarkAttachClassDef = gdef.MarkGlyphSetsDef = None
    gdef.VarStore = builder.finish()
    return len(pairs)
