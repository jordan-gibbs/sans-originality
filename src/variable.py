"""Compile one unhinted OpenType family from the mean of the registered samples."""

import argparse
import json
import os
from pathlib import Path
import re

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
from fontTools import varLib
from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.fontBuilder import FontBuilder
from fontTools.otlLib.builder import buildStatTable
import numpy as np

from font_helpers import notdef
from panel import FAMILY, LABELS, OUT, ROWS, WEIGHTS, members
from registration import panels, run
from spline import read_glyph, glyph_object, weights
from survey import LOCATIONS, repertoire, sample
import spacing
from optical import RINGS, correct, place_ring

STEM = "SansOriginality-VF"
VERSION = "1.003"
DATE = 3880310400
TRAITS = dict(
    zip(
        WEIGHTS,
        (
            "Thin",
            "ExtraLight",
            "Light",
            "Regular",
            "Medium",
            "SemiBold",
            "Bold",
            "ExtraBold",
            "Black",
        ),
    )
)
AXES = [
    ("wght", "Weight", 100, 400, 900),
    ("wdth", "Width", 80, 100, 120),
    ("ital", "Italic", 0, 0, 1),
]


def space():
    doc = DesignSpaceDocument()
    for tag, name, lo, default, hi in AXES:
        doc.addAxisDescriptor(tag=tag, name=name, minimum=lo, default=default, maximum=hi)
    return doc


def styles(vf):
    w = [dict(value=i, name=name, flags=2 if i == 400 else 0) for i, name in TRAITS.items()]
    w[3]["linkedValue"] = 700
    wd = [
        dict(value=80, name="Condensed"),
        dict(value=100, name="Normal", flags=2),
        dict(value=120, name="Expanded"),
    ]
    it = [dict(value=0, name="Roman", flags=2, linkedValue=1), dict(value=1, name="Italic")]
    buildStatTable(
        vf,
        [
            dict(tag=tag, name=name, ordering=i, values=vals)
            for i, ((tag, name, *_), vals) in enumerate(zip(AXES, [w, wd, it]))
        ],
        macNames=False,
    )


def licensing():
    notices = (
        "Copyright 2026 The Sans Originality Project Authors"
        + "\n"
        + "\n".join(r["notice"] for r in ROWS)
    )
    src = next(members(0, 400))[1].parent / "OFL.txt"
    text = src.read_text(encoding="utf8")
    return notices, text[text.index("This Font Software") :]


def master(family, bank, names, j, wd, widths, xh, cap, slope):
    f = FontBuilder(2000, isTTF=True)
    glyphs = {".notdef": notdef()}
    advances = {".notdef": 1100}
    for ci, (c, name) in enumerate(names.items()):
        pts, flags, ends = bank[c]
        p = pts[j].copy()
        body = p
        if c in RINGS:
            start = ends[-3] + 1 if len(ends) > 2 else 0
            body = p[:start]
            place_ring(p[start:], slope, cap, wd)
        if wd != 100:
            x0 = slope * (body[:, 1] - cap / 2)
            body[:, 0] = x0 + (body[:, 0] - x0) * (wd / 100)
        glyphs[name] = glyph_object(p, flags, ends)
        advances[name] = round(widths[ci] * 2 * wd / 100)
    f.setupGlyphOrder(list(glyphs))
    f.setupCharacterMap({ord(c): n for c, n in names.items()})
    f.setupGlyf(glyphs)
    f.setupHorizontalMetrics({n: (advances[n], getattr(g, "xMin", 0)) for n, g in glyphs.items()})
    f.setupHorizontalHeader(ascent=2140, descent=-600, lineGap=0)
    ps = family.replace(" ", "")
    notices, terms = licensing()
    f.setupNameTable(
        {
            "familyName": family,
            "styleName": "Regular",
            "fullName": family + " Regular",
            "psName": ps + "-Regular",
            "uniqueFontIdentifier": f"{VERSION};NONE;{ps}-Regular",
            "version": f"Version {VERSION}",
            "copyright": notices,
            "licenseDescription": terms,
            "licenseInfoURL": "https://openfontlicense.org/",
            "description": (
                "A geometric average of 16 sans serifs with optical corrections. Variable weight, width and italic."
            ),
            25: ps,
            8: "Sans Originality Project",
            11: "https://jordangibbs.xyz/sans-originality/",
        },
        mac=False,
    )
    f.setupOS2(
        sTypoAscender=2140,
        sTypoDescender=-600,
        sTypoLineGap=0,
        usWinAscent=2200,
        usWinDescent=650,
        sxHeight=round(xh * 2),
        sCapHeight=round(cap * 2),
        usWeightClass=400,
        usWidthClass=5,
        fsSelection=192,
        fsType=0,
        version=4,
        yStrikeoutSize=96,
        yStrikeoutPosition=540,
    )
    f.setupPost(underlinePosition=-215, underlineThickness=104)
    f.setupMaxp()
    f.font["head"].fontRevision = float(VERSION)
    f.font["head"].created = f.font["head"].modified = DATE
    f.font.recalcTimestamp = False
    return f.font


def compile_family(output=OUT, family=FAMILY, mix=None, finish=correct):
    output.mkdir(exist_ok=True, parents=True)
    names = repertoire()
    ps = panels()
    influences = weights(mix)
    bank = {c: read_glyph(c, influences) for c in names}
    report = {"family": family, "axes": AXES, "characters": "".join(names), "masters": []}
    report["corrections"] = finish(bank, ps, influences)
    doc = space()
    adjustments = []
    spaces = {}
    ring = np.array([c in RINGS for c in names])
    ring_pairs = ring[:, None] | ring[None, :]
    widths = (100, 80, 120)
    for j, (italic, weight) in enumerate(LOCATIONS):
        group = ps[j]
        w = influences[j]
        advances = np.average(group.widths, axis=0, weights=w)
        slope = np.average(group.slopes, weights=w)
        info = group.info
        report["masters"].append(
            {**info, "meanSlope": slope, "influence": dict(zip(group.labels, w))}
        )
        title = (
            TRAITS[weight]
            if not italic
            else ("Italic" if weight == 400 else TRAITS[weight] + " Italic")
        )
        doc.addInstanceDescriptor(
            name=family + " " + title,
            styleName=title,
            familyName=family,
            location={"Weight": weight, "Width": 100, "Italic": italic},
            styleMapStyleName="italic" if italic else "regular",
        )
        for width in widths:
            f = master(family, bank, names, j, width, advances, info["xh"], info["cap"], slope)
            # Only circular marks keep their diameter when the width changes.
            # Measure those pairs on the actual outlines of each width master.
            mean, clearance = spacing.positions(f, names, group, w)
            if width == 100:
                normal = clearance
            lower = np.where(ring_pairs, clearance, normal * (width / 100))
            spaces[italic, weight, width] = mean * (width / 100), lower
            doc.addSourceDescriptor(
                name=f"{weight}-{italic}-{width}",
                font=f,
                location={"Weight": weight, "Width": width, "Italic": italic},
            )
    for italic, weight in LOCATIONS:
        for width in widths:
            base, lower = spaces[italic, weight, width]
            for neighbor in [weight - 100, weight + 100]:
                if (italic, neighbor, width) in spaces:
                    limit = spaces[italic, neighbor, width][1] - 12 * (width / 100)
                    lower = np.maximum(lower, limit)
            adjustments.append(np.maximum(base, lower))
    print("Fitting variations", flush=True)
    vf, model, _ = varLib.build(doc, optimize=False)
    styles(vf)
    report["kernPairs"] = spacing.install(vf, names, model, adjustments)
    vf.recalcTimestamp = False
    vf["head"].created = vf["head"].modified = DATE
    stem = family.replace(" ", "") + "-VF"
    for ext in ("ttf", "woff2"):
        vf.flavor = None if ext == "ttf" else ext
        vf.save(output / f"{stem}.{ext}")
        print(output / f"{stem}.{ext}", flush=True)
    (output / "OFL.txt").write_text("\n\n".join(licensing()), encoding="utf8")
    (output / "measurements.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mix", type=Path, help="JSON mapping family names to relative weights")
    parser.add_argument("--name", help="Distinct family name for a custom mixture")
    args = parser.parse_args()
    mix = None
    if args.mix:
        if (
            not args.name
            or not re.fullmatch(r"[A-Za-z][a-zA-Z0-9 ]{1,43}", args.name)
            or args.name == FAMILY
        ):
            parser.error("A mix needs a distinct --name with ASCII letters, spaces or digits.")
        mix = json.loads(args.mix.read_text(encoding="utf8"))
        if set(mix) - set(LABELS):
            parser.error("Unknown source family in mix")
    sample()
    run()
    if args.mix:
        compile_family(OUT.parent / "mixes" / args.name, args.name, mix)
    else:
        compile_family()
