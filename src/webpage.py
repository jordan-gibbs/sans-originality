"""Assemble the portable static type tester under dist/site."""

from pathlib import Path
import json
import shutil
import string
import unicodedata as ud

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
FONTS = ROOT / "fonts"
DIST = ROOT / "dist"
TARGET = DIST / "site"


def label(c):
    name = ud.name(c)
    if name.startswith("LATIN CAPITAL"):
        return "Capital " + c
    if name.startswith("LATIN SMALL"):
        return "Lowercase " + c
    return name.capitalize()


def characters():
    cmap = TTFont(FONTS / "SansOriginality-VF.ttf").getBestCmap()
    unused = set(map(chr, cmap))
    groups = []

    def add(name, chars):
        groups.append(dict(name=name, letters=[[ord(c), label(c)] for c in chars]))
        unused.difference_update(chars)

    add("A–Z", string.ascii_uppercase + string.ascii_lowercase)
    for category, title in [("Lu", "À É Œ"), ("Ll", "à é œ")]:
        seq = sorted(
            (c for c in unused if ud.category(c) == category and c != "µ"),
            key=lambda c: (ud.normalize("NFD", c)[0], c),
        )
        add(title, seq)
    add("Numbers", "0123456789¹²³¼½¾")
    add("Symbols", sorted(unused))
    assert len(cmap) == sum(len(g["letters"]) for g in groups) == 319
    return groups


def build():
    TARGET.mkdir(parents=True, exist_ok=True)
    for src in [
        WEB / "index.html",
        WEB / "proof.js",
        WEB / "proof.css",
        WEB / "specimen.png",
        WEB / "changes.png",
        FONTS / "SansOriginality-VF.ttf",
        FONTS / "SansOriginality-VF.woff2",
        FONTS / "sans-originality.css",
        FONTS / "OFL.txt",
        ROOT / "proofs" / "SansOriginality-Specimen.pdf",
        ROOT / "proofs" / "SansOriginality-900.pdf",
        DIST / "SansOriginality.zip",
        DIST / "SansOriginality-TTF.zip",
        DIST / "SansOriginality-OTF.zip",
        DIST / "SHA256SUMS",
    ]:
        shutil.copyfile(src, TARGET / src.name)
    data = json.dumps(characters(), ensure_ascii=False, separators=(",", ":"))
    (TARGET / "characters.js").write_text(
        "window.proofCharacters = " + data + ";\n", encoding="utf8"
    )
    print(TARGET)


if __name__ == "__main__":
    build()
