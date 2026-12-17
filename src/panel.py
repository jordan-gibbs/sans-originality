"""Pinned source panel for the variable family."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import re
from urllib.parse import quote

from fontTools.ttLib import TTFont
import numpy as np

from sources import BASE, ROOT, REV, CACHE, get, fetch
from geometry import Face


OUT = ROOT / "fonts"
FAMILY = "Sans Originality"
LOCK = ROOT / "src" / "styles.json"
WEIGHTS = tuple(range(100, 901, 100))
ROWS = json.loads((ROOT / "src" / "sources.json").read_text(encoding="utf8"))["families"]
LABELS = [r["family"] for r in ROWS]


def prepare():
    """Cache actual italic files and additional static weights with checksums."""
    old = json.loads(LOCK.read_text(encoding="utf8")) if LOCK.exists() else None

    def download(row):
        regular = fetch(row)
        text = (regular.parent / "METADATA.pb").read_text(encoding="utf8")
        files = re.findall(r'style: "([^"]+)"\s+weight: (\d+)\s+filename: "([^"/]+\.ttf)"', text)
        styles = {}
        for mode, weight, filename in files:
            if int(weight) not in WEIGHTS:
                continue
            folder = row["directory"]
            key = mode + weight
            entry = old["faces"][row["family"]].get(key) if old else None
            data = get(
                regular.parent / filename,
                BASE + folder + "/" + quote(filename),
                entry["sha256"] if entry else None,
            )
            styles[key] = dict(filename=filename, sha256=sha256(data).hexdigest())
        return styles

    with ThreadPoolExecutor(max_workers=5) as pool:
        styles = dict(zip(LABELS, pool.map(download, ROWS)))
    if old is not None:
        assert old["revision"] == REV
        for name, entries in old["faces"].items():
            assert all(styles[name][k] == v for k, v in entries.items())
    if old is None or old["faces"] != styles:
        LOCK.write_text(
            json.dumps(dict(revision=REV, faces=styles), indent=2) + "\n", encoding="utf8"
        )
    return styles


def members(italic, weight):
    styles = json.loads(LOCK.read_text(encoding="utf8"))["faces"]
    mode = "italic" if italic else "normal"
    for row in ROWS:
        styleset = styles[row["family"]]
        if mode + "400" not in styleset:
            continue
        entry = styleset.get(mode + str(weight), styleset[mode + "400"])
        yield row["family"], CACHE / REV / row["directory"] / entry["filename"]


class Instance(Face):
    def __init__(self, path, weight):
        self.font = TTFont(path)
        self.cmap = self.font.getBestCmap()
        self.scale = 1000 / self.font["head"].unitsPerEm
        axes = self.font["fvar"].axes if "fvar" in self.font else []
        target = dict(wght=weight, wdth=100, opsz=14)
        self.location = {
            a.axisTag: np.clip(target.get(a.axisTag, a.defaultValue), a.minValue, a.maxValue).item()
            for a in axes
        }
        self.glyphs = self.font.getGlyphSet(location=self.location)
        self.xh = self.height("x")
        self.cap = self.height("H")
        self.path = path
        # Some italic files report a zero post angle. Use the long sides of H.
        from geometry import remove_overlap

        h = max(remove_overlap(self.raw("H")[0]), key=len)
        d = np.roll(h, -1, axis=0) - h
        vertical = d[np.abs(d[:, 1]) > self.cap * 0.65]
        self.slope = (
            float(np.median(vertical[:, 0] / vertical[:, 1]))
            if len(vertical)
            else float(np.tan(np.deg2rad(-self.font["post"].italicAngle)))
        )


def panel(italic, weight):
    return {label: Instance(path, weight) for label, path in members(italic, weight)}
