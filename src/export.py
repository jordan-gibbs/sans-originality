"""Export the named static styles and assemble the end-user downloads."""

import hashlib
import io
import json
import math
import zipfile

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont, OverlapMode
from PIL import ImageFont
import uharfbuzz as hb

from black_proof import write_proof
from variable import FAMILY, TRAITS, OUT, STEM, VERSION
from sources import ROOT

DIST = ROOT / "dist"


def named(vf, weight, italic, slope):
    f = instantiateVariableFont(
        vf,
        {"wght": weight, "wdth": 100, "ital": italic},
        overlap=OverlapMode.KEEP_AND_DONT_SET_FLAGS,
    )
    f.recalcTimestamp = False
    # Legacy family and subfamily names allow regular/bold/italic style linking.
    weight_label = TRAITS[weight].replace("Extra", "Extra ").replace("Semi", "Semi ")
    base = FAMILY if weight in (400, 700) else FAMILY + " " + weight_label
    sub = ("Bold" if weight == 700 else "") + (" Italic" if italic else "")
    style = "Italic" if weight == 400 and italic else weight_label + (" Italic" if italic else "")
    ps = "SansOriginality-" + style.replace(" ", "")
    fields = {
        1: base,
        2: sub.strip() or "Regular",
        3: f"{VERSION};NONE;{ps}",
        4: FAMILY + " " + style,
        6: ps,
        16: FAMILY,
        17: style,
    }
    names = f["name"]
    names.names = [n for n in names.names if n.nameID < 25]
    for key, value in fields.items():
        names.setName(value, key, 3, 1, 0x409)
    if "STAT" in f:
        del f["STAT"]
    flags = (1 if weight == 700 else 0) + 2 * italic
    f["head"].macStyle = flags
    f["OS/2"].fsSelection = 128 + (64 if not flags else 0) + 32 * int(weight == 700) + italic
    if italic:
        f["post"].italicAngle = -round(math.degrees(math.atan(slope)), 2)
        f["hhea"].caretSlopeRise = 2000
        f["hhea"].caretSlopeRun = round(slope * 2000)
    return f, ps


def cff(f, ps):
    glyphs = f.getGlyphSet()
    strings = {}
    for name in f.getGlyphOrder():
        pen = T2CharStringPen(glyphs[name].width, glyphs, roundTolerance=0)
        glyphs[name].draw(pen)
        strings[name] = pen.getCharString()
    del f["glyf"], f["loca"]
    fb = FontBuilder(font=f)
    fb.setupCFF(
        ps,
        {
            "FullName": f["name"].getDebugName(4),
            "FamilyName": FAMILY,
            "Weight": TRAITS[f["OS/2"].usWeightClass],
            "ItalicAngle": f["post"].italicAngle,
            "version": VERSION,
        },
        strings,
        {},
    )
    fb.setupMaxp()
    f["maxp"].numGlyphs = len(strings)
    f["head"].indexToLocFormat = 0
    f["post"].formatType = 3
    return f


def as_bytes(f):
    stream = io.BytesIO()
    f.save(stream)
    return stream.getvalue()


def check(data, base, ps, italic, weight, kind):
    ff = TTFont(io.BytesIO(data), checkChecksums=2)
    assert ff.getBestCmap() == base.getBestCmap()
    assert "fvar" not in ff and "GPOS" in ff
    assert ("CFF " if kind == "otf" else "glyf") in ff
    assert ff["name"].getDebugName(6) == ps
    assert ff["name"].getDebugName(5) == "Version " + VERSION
    assert abs(ff["head"].fontRevision - float(VERSION)) < 0.00001
    assert ff["name"].getDebugName(16) == FAMILY
    assert ff["OS/2"].usWeightClass == weight
    assert ff["OS/2"].fsSelection & 1 == italic
    assert ff["name"].getDebugName(0) == base["name"].getDebugName(0)
    assert ff["name"].getDebugName(13) == base["name"].getDebugName(13)
    font = ImageFont.truetype(io.BytesIO(data), 41)
    for ch in ff.getBestCmap():
        if not chr(ch).isspace():
            assert font.getmask(chr(ch)).getbbox(), (ps, chr(ch))
    hbfont = hb.Font(hb.Face(data))
    buf = hb.Buffer()
    buf.add_str("AVG To Gg Œuvre, Straße, Æsir. ½ Åå Ůů Įį Őő Čč SsȘș Qat 12347")
    buf.guess_segment_properties()
    hb.shape(hbfont, buf)
    assert all(g.codepoint for g in buf.glyph_infos)
    return [p.x_advance for p in buf.glyph_positions]


def archive(name, files):
    target = DIST / name
    with zipfile.ZipFile(target, "w") as bundle:
        for arcname, content in sorted(files.items()):
            info = zipfile.ZipInfo(arcname, (2026, 12, 17, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(target) as bundle:
        assert bundle.testzip() is None
        assert set(bundle.namelist()) == set(files)
    print(target.name, target.stat().st_size, flush=True)


def run():
    DIST.mkdir(exist_ok=True)
    results = json.loads((OUT / "validation.json").read_text("utf8"))
    assert results["locations"] == 102 and results["problems"] == 0
    vf = TTFont(OUT / (STEM + ".ttf"), recalcTimestamp=False)
    info = json.loads((OUT / "measurements.json").read_text("utf8"))
    both = {"OFL.txt": (OUT / "OFL.txt").read_bytes()}
    (ROOT / "OFL.txt").write_bytes(both["OFL.txt"])
    static = {"ttf": {}, "otf": {}}
    for m in info["masters"]:
        w, it = m["weight"], m["italic"]
        f, ps = named(vf, w, it, m["meanSlope"])
        tt = as_bytes(f)
        ot = as_bytes(cff(f, ps))
        assert check(tt, vf, ps, it, w, "ttf") == check(ot, vf, ps, it, w, "otf")
        static["ttf"][ps + ".ttf"] = tt
        static["otf"][ps + ".otf"] = ot
    black = ROOT / "proofs" / "SansOriginality-900.pdf"
    write_proof(static["ttf"], black, VERSION)
    all_files = {
        black.name: black.read_bytes(),
        **both,
        "README.txt": (ROOT / "src" / "install.txt").read_bytes(),
    }
    for fmt, group in static.items():
        assert len(group) == 18
        archive("SansOriginality-" + fmt.upper() + ".zip", {**both, **group})
        all_files.update({"Static/" + fmt.upper() + "/" + k: v for k, v in group.items()})
    all_files.update(
        {
            "Variable/" + STEM + ".ttf": (OUT / (STEM + ".ttf")).read_bytes(),
            "Web/" + STEM + ".woff2": (OUT / (STEM + ".woff2")).read_bytes(),
            "Web/sans-originality.css": (OUT / "sans-originality.css").read_bytes(),
            "Web/LICENSE": (ROOT / "LICENSE").read_bytes(),
            "SansOriginality-Specimen.pdf": (
                ROOT / "proofs" / "SansOriginality-Specimen.pdf"
            ).read_bytes(),
        }
    )
    archive("SansOriginality.zip", all_files)
    targets = [
        OUT / (STEM + ".ttf"),
        OUT / (STEM + ".woff2"),
        ROOT / "proofs" / "SansOriginality-Specimen.pdf",
        black,
        DIST / "SansOriginality.zip",
        DIST / "SansOriginality-TTF.zip",
        DIST / "SansOriginality-OTF.zip",
    ]
    (DIST / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in targets),
        encoding="ascii",
        newline="\n",
    )


if __name__ == "__main__":
    run()
