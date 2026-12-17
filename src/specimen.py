"""Specimen pages drawn from the unchanged default master of the variable font."""

import io
import string
from collections import Counter
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont, OverlapMode
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as PDFTT
from reportlab.pdfgen.canvas import Canvas


root = Path(__file__).resolve().parents[1]
src = root / "fonts" / "SansOriginality-VF.ttf"
pdf = root / "proofs" / "SansOriginality-Specimen.pdf"
pdf.parent.mkdir(parents=True, exist_ok=True)
master = TTFont(src)
font = instantiateVariableFont(
    master, {"wdth": 100, "wght": 400, "ital": 0}, overlap=OverlapMode.KEEP_AND_DONT_SET_FLAGS
)
font.recalcTimestamp = False
out = io.BytesIO()
font.save(out)
buf = out.getvalue()
pdfmetrics.registerFont(PDFTT("ML", io.BytesIO(buf)))
cmap = font.getBestCmap()
upm = font["head"].unitsPerEm
assert len(cmap) == 319
for code, g in cmap.items():
    assert master["glyf"][g].getCoordinates(master["glyf"]) == font["glyf"][g].getCoordinates(
        font["glyf"]
    )
    assert master["hmtx"][g] == font["hmtx"][g]


def pairs(*groups):
    return [row for group in groups for row in (group, group.lower().replace("i\u0307", "ı"))]


pages = [
    ("Alphabet", "A-Z", 72, pairs("ABCDEF", "GHIJKLM", "NOPQRST", "UVWXYZ")),
    ("Extended Latin", "A-G", 61, pairs("ÀÁÂÃÄÅÆ", "ĀĂĄÇĆĊČ", "ÐĎĐÈÉÊË", "ĒĖĘĚĞĠĢ")),
    ("Extended Latin", "I-R", 61, pairs("ÌÍÎÏĪĮİ", "ĶĹĻĽŁÑŃ", "ŅŇÒÓÔÕÖ", "ØŌŐŒŔŖŘ")),
    ("Extended Latin", "S-Z, thorn", 61, pairs("ŚŞŠȘŤȚ", "ÙÚÛÜŪŬŮ", "ŰŲŴẀẂẄÝ", "ŶŸỲŹŻŽÞ")),
    (
        "Numbers and punctuation",
        "",
        56,
        [
            "01234",
            "56789",
            "¹²³¼½¾",
            ".,:;…·•",
            "!?¡¿/\\⁄",
            "‘’‚“”„",
            "'\"‹›«»",
            "()[]{}<>",
            "-–—_",
        ],
    ),
    (
        "Symbols and marks",
        "",
        56,
        [
            "@#&%",
            "*§¶©®™",
            "¢$€£¥¤",
            "+−±=×÷",
            "|¦¬~^",
            "ªºßµ°",
            "¨´" + chr(96) + "¯¸ˆˇ",
            "˘˙˚˛˜˝",
            " \u00a0",
        ],
    ),
]
allchars = "".join("".join(rows) for _, _, _, rows in pages)
assert Counter(allchars) == Counter(map(chr, cmap))
assert allchars[:52:1].count("a") == 1 and set(allchars[:52]) == set(string.ascii_letters)

width, height = letter
inset = 34
span = width - 2 * inset
ink = "#111318"
muted = "#586171"
accent = "#B33718"
line = "#C8CEDA"
guide = "#DFE4EF"
doc = Canvas(str(pdf), pagesize=letter, pageCompression=1, initialFontName="ML", invariant=1)
doc.setTitle("Sans Originality | Regular 400 | Character proof")
doc.setAuthor("Sans Originality")
doc.setSubject("319 characters at normal width, upright")
doc.setCreator("Sans Originality proof")
geometry = []


def text(x, y, s, pt, fill=ink, align="left", family="ML"):
    doc.setFont(family, pt)
    doc.setFillColor(HexColor(fill))
    func = {"left": doc.drawString, "right": doc.drawRightString, "center": doc.drawCentredString}[
        align
    ]
    func(x, height - y, s)


def rule(x, y, x2, y2, fill=line, weight=0.52):
    doc.setStrokeColor(HexColor(fill))
    doc.setLineWidth(weight)
    doc.line(x, height - y, x2, height - y2)


def frame(n, title, label, pt):
    page_title = title if not label else title + "   /   " + label
    doc.bookmarkPage("sheet" + str(n))
    doc.addOutlineEntry(title + (" " + label if label else ""), "sheet" + str(n))
    doc.setLineWidth(1.07)
    doc.setStrokeColor(HexColor(accent))
    for x in [inset + 6.5, inset + 10, inset + 13.5]:
        doc.ellipse(x - 6.1, height - 35 - 8.3, x + 6.1, height - 35 + 8.3, stroke=1, fill=0)
    text(inset + 27, 41, "Sans Originality", 17.2)
    text(width - inset, 39.3, page_title, 12.3, ink, "right")
    rule(inset, 55, width - inset, 55)
    rule(inset, 739, width - inset, 739)
    text(inset, 761, "Regular 400", 10)
    text(inset + 78, 761, "Upright", 10, muted)
    text(inset + 129, 761, "100% width", 10, muted)
    text(inset + 198, 761, str(pt) + " pt", 10, muted)
    text(width - inset, 761, f"{n:02}  /  {len(pages):02}", 10.3, accent, "right")


for n, (title, label, pt, rows) in enumerate(pages, 1):
    frame(n, title, label, pt)
    alpha = n <= 4
    pitch = 84 if alpha else 74.7
    top = 123.6 if n == 1 else 126.5 if alpha else 113.8
    for i, seq in enumerate(rows):
        baseline = top + i * pitch
        cell = span / len(seq)
        if not seq.isspace():
            rule(inset, baseline, width - inset, baseline, guide, 0.38)
            for x in (inset, width - inset):
                rule(x, baseline, x + (3 if x == inset else -3), baseline, "#A2B4E1", 0.8)
        for k, c in enumerate(seq):
            x = inset + (k + 0.5) * cell
            name = cmap[ord(c)]
            code = f"U+{ord(c):04X}"
            aw = font["hmtx"][name][0] * pt / upm
            assert abs(aw - pdfmetrics.stringWidth(c, "ML", pt)) < 0.01
            if c.isspace():
                x0 = x - aw / 2
                x1 = x + aw / 2
                y = baseline - 6
                rule(x0, y, x1, y, accent, 0.72)
                for end in (x0, x1):
                    rule(end, y - 5, end, y + 5, accent, 0.72)
                text(
                    x,
                    baseline - 23,
                    "Space" if c == " " else "Nonbreaking space",
                    11,
                    ink,
                    "center",
                )
                text(x, baseline, c, pt, ink, "center")
            else:
                g = font["glyf"][name]
                left = x - aw / 2 + g.xMin * pt / upm
                right = x - aw / 2 + g.xMax * pt / upm
                high = baseline - g.yMax * pt / upm
                low = baseline - g.yMin * pt / upm
                assert inset - 0.5 < left < right < width - inset + 0.5, (n, c, left, right)
                assert 56 < high < low < 736, (n, c, high, low)
                rect = (left, high, right, low)
                for q in geometry:
                    if q["page"] == n:
                        x0, y0, x1, y1 = q["box"]
                        assert (
                            right <= x0 - 2 or x1 <= left - 2 or y1 <= high - 2 or low <= y0 - 2
                        ), (c, q, rect)
                geometry.append(dict(page=n, letter=c, box=rect))
                text(x, baseline, c, pt, ink, "center")
            if not alpha:
                text(x, baseline + 20.5, code, 8, muted, "center")
    doc.showPage()
doc.save()
print(pdf, pdf.stat().st_size, "bytes")
assert len(geometry) == 317
print([len("".join(r)) for _, _, _, r in pages], len(allchars))
