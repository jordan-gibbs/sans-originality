"""Compare Black and Black Italic at the same scale, with one pair per code point."""

import io
from collections import Counter

from fontTools.ttLib import TTFont
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as PDFTT
from reportlab.pdfgen.canvas import Canvas


def groups():
    sections = []

    def alph(title, rows, abbrev):
        sections.append((title + "   /   Uppercase", abbrev, rows))
        sections.append(
            (
                title + "   /   Lowercase",
                abbrev.lower(),
                [s.lower().replace("i\u0307", "ı") for s in rows],
            )
        )

    alph("Alphabet", ["ABCDE", "FGHIJK", "LMNOP", "QRSTU", "VWXYZ"], "A-Z")
    alph("Extended Latin", ["ÀÁÂÃÄÅ", "ĀĂĄÆÇĆ", "ĊČÐĎĐ", "ÈÉÊËĒĖ", "ĘĚĞĠĢ"], "A-G")
    alph("Extended Latin", ["ÌÍÎÏĪĮ", "İĶĹĻĽŁ", "ÑŃŅŇÒÓ", "ÔÕÖØŌ", "ŐŒŔŖŘ"], "I-R")
    alph(
        "Extended Latin", ["ŚŞŠȘŤȚ", "ÙÚÛÜŪ", "ŬŮŰŲŴ", "ẀẂẄÝŶ", "ŸỲŹŻŽÞ"], "S-Z, thorn"
    )
    sections[-1][2][1] = "ßùúûüū"
    sections.extend(
        [
            (
                "Numbers and operators",
                "",
                ["01234", "56789", "¹²³ªº", "¼½¾⁄%", "+−±=×÷"],
            ),
            (
                "Punctuation",
                "",
                [".,:;…·", "!?¡¿•", "‘’‚“”„", "'" + '"' + "‹›«»", "-–—_"],
            ),
            (
                "Brackets and symbols",
                "",
                ["()[]{}", "<>/" + chr(92) + "|¦", "@#&*", "¢$€£¥¤", "©®™§¶"],
            ),
            (
                "Accents, marks and spaces",
                "",
                ["¨´" + chr(96) + "¯¸", "ˆˇ˘˙", "˚˛˜˝", "°^~¬µ", " \u00a0"],
            ),
        ]
    )
    return sections


def write_proof(files, out, version):
    fonts = {}
    for style in ("Regular", "Medium", "Black", "BlackItalic"):
        data = files[f"SansOriginality-{style}.ttf"]
        pdfmetrics.registerFont(PDFTT(style, io.BytesIO(data)))
        fonts[style] = TTFont(io.BytesIO(data))
    faces = ("Black", "BlackItalic")
    cmap = fonts["Black"].getBestCmap()
    upm = fonts["Black"]["head"].unitsPerEm
    sections = groups()
    seq = "".join("".join(rows) for name, lab, rows in sections)
    assert len(cmap) == 319 and Counter(seq) == Counter(map(chr, cmap)), (
        len(seq),
        set(map(chr, cmap)) - set(seq),
    )
    W, H = landscape(A3)
    inset = 44
    span = W - inset * 2
    pt = 78
    scale = pt / upm
    ink = "#171714"
    sub = "#50504A"
    signal = "#C8330E"
    rulecolor = "#D8D7D2"
    doc = Canvas(
        str(out),
        pagesize=(W, H),
        pageCompression=True,
        invariant=1,
        initialFontName="Regular",
    )
    doc.setTitle("Sans Originality 900 | Upright and italic")
    doc.setAuthor("Sans Originality")
    doc.setSubject(
        "319 characters at 100% width. Black on the left and Black Italic on the right."
    )
    doc.setCreator("Sans Originality")

    def text(x, y, label, size=14, face="Regular", color=ink, anchor="left"):
        doc.setFont(face, size)
        doc.setFillColor(HexColor(color))
        {
            "left": doc.drawString,
            "center": doc.drawCentredString,
            "right": doc.drawRightString,
        }[anchor](x, H - y, label)

    def rule(x1, x2, y, c=rulecolor, t=0.65):
        doc.setStrokeColor(HexColor(c))
        doc.setLineWidth(t)
        doc.line(x1, H - y, x2, H - y)

    records = []
    for j, (title, lab, rows) in enumerate(sections, 1):
        section = title + ("   /   " + lab if lab else "")
        doc.bookmarkPage("p" + str(j))
        doc.addOutlineEntry(section, "p" + str(j))
        text(inset, 55, "Sans Originality", 25, "Medium")
        text(inset + span * 0.337, 54, section, 18, "Regular")
        text(W - inset - 206, 54, "900", 19, "Medium", signal, "right")
        text(W - inset - 184, 54, "Upright", 20, "Black")
        text(W - inset - 89, 54, "/", 18, "Regular", sub)
        text(W - inset, 54, "Italic", 20, "BlackItalic", ink, "right")
        rule(inset, W - inset, 78, ink, 1.15)
        bottom = H - 65
        pitch = (bottom - 78) / 5
        assert len(rows) == 5
        for r, row in enumerate(rows):
            y0 = 78 + pitch * r
            if r:
                rule(inset, W - inset, y0)
            cell = span / len(row)
            # All glyphs share one baseline. Centre each pair using its visible ink.
            baseline = y0 + 87
            if j <= 2 or 9 <= j <= 11:
                baseline -= 8
            elif j in (4, 6, 8):
                baseline -= 3
            if j == 12:
                baseline -= 6
            for k, ch in enumerate(row):
                mid = inset + (k + 0.5) * cell
                name = cmap[ord(ch)]
                code = f"U+{ord(ch):04X}"
                if ch.isspace():
                    label = "Space" if ch == " " else "Nonbreaking space"
                    text(mid, y0 + 36, label, 18, "Medium", ink, "center")
                    for i, face in enumerate(faces):
                        advance = fonts[face]["hmtx"][name][0]
                        w = advance * scale
                        center = mid + (-49 if not i else 49)
                        rule(center - w / 2, center + w / 2, y0 + 67, signal, 1.6)
                        for x in (center - w / 2, center + w / 2):
                            doc.line(x, H - y0 - 58, x, H - y0 - 76)
                        text(
                            center,
                            y0 + 98,
                            f"{advance} units",
                            12,
                            "Regular",
                            sub,
                            "center",
                        )
                        records.append((j, ch, face, None))
                else:
                    gg = [fonts[face]["glyf"][name] for face in faces]
                    widths = [(g.xMax - g.xMin) * scale for g in gg]
                    gap = min(19, cell - sum(widths) - 16)
                    assert gap > 7, (j, ch, widths, cell, gap)
                    left = mid - (sum(widths) + gap) / 2
                    for face, g, w in zip(faces, gg, widths):
                        box = (
                            left,
                            baseline - g.yMax * scale,
                            left + w,
                            baseline - g.yMin * scale,
                        )
                        assert (
                            box[0] > mid - cell / 2 + 4 and box[2] < mid + cell / 2 - 4
                        ), (j, ch, box)
                        assert box[1] > y0 + 4 and box[3] < y0 + pitch - 30, (
                            j,
                            ch,
                            box,
                            box[1] - y0,
                            box[3] - y0,
                        )
                        records.append((j, ch, face, box))
                        text(left - g.xMin * scale, baseline, ch, pt, face)
                        left += w + gap
                text(mid, y0 + pitch - 12, code, 11.5, "Regular", sub, "center")
        rule(inset, W - inset, bottom, ink, 1.15)
        text(inset, H - 30, "v" + version, 14, "Medium")
        text(inset + 85, H - 30, "78 pt    /    100% width", 14, "Regular", sub)
        text(
            inset + span * 0.337,
            H - 30,
            "Upright on the left, italic on the right",
            14,
            "Regular",
            sub,
        )
        text(
            W - inset,
            H - 30,
            f"{j:02}   /   {len(sections):02}",
            15,
            "Medium",
            signal,
            "right",
        )
        doc.showPage()
    doc.save()
    assert len(records) == 638
    for face in faces:
        assert Counter(ch for _, ch, f, _ in records if f == face) == Counter(seq)
