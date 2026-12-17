"""Pair measurements and the standard missing-glyph box for 2,000 units per em."""

import uharfbuzz as hb
from fontTools.pens.ttGlyphPen import TTGlyphPen

UPM = 2000


def kerning(path, location, pairs):
    """Measure pair adjustment at the same axis settings used for outlines."""
    font = hb.Font(hb.Face(path.read_bytes()))
    font.set_variations(location)
    font.scale = (UPM, UPM)

    def width(text):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.direction, buf.script, buf.language = "ltr", "Latn", "en"
        hb.shape(font, buf, {"liga": False, "clig": False, "calt": False, "kern": True})
        return sum(p.x_advance for p in buf.glyph_positions)

    nominal = {c: width(c) for c in {c for pair in pairs for c in pair}}
    return [width(a + b) - nominal[a] - nominal[b] for a, b in pairs]


def notdef():
    pen = TTGlyphPen(None)
    for rect in [
        [(100, 0), (100, 1420), (1000, 1420), (1000, 0)],
        [(210, 110), (890, 110), (890, 1310), (210, 1310)],
    ]:
        pen.moveTo(rect[0])
        for p in rect[1:]:
            pen.lineTo(p)
        pen.closePath()
    return pen.glyph()
