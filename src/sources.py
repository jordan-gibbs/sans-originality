"""Cache checksum-verified font files and license notices from Google Fonts."""

from hashlib import sha256
import os
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("SANS_ORIGINALITY_CACHE", ROOT / ".cache"))
REV = "731277002495d04cd9790f1ae3eddd88ec55a887"
BASE = "https://raw.githubusercontent.com/google/fonts/" + REV + "/ofl/"


def get(path, url, digest=None):
    if not path.exists():
        with urlopen(url, timeout=40) as r:
            data = r.read()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    data = path.read_bytes()
    if digest and sha256(data).hexdigest() != digest:
        raise ValueError(f"Source checksum mismatch in {path}")
    return data


def fetch(row):
    url = BASE + row["directory"] + "/"
    folder = CACHE / REV / row["directory"]

    def read(file, key):
        data = get(folder / file, url + quote(file), row.get(key))
        row[key] = sha256(data).hexdigest()
        return data

    meta = read("METADATA.pb", "metadata_sha256").decode("utf8")
    ofl = read("OFL.txt", "ofl_sha256").decode("utf-8-sig")
    if (
        'license: "OFL"' not in meta
        or "SIL OPEN FONT LICENSE Version 1.1" not in ofl
        or not meta.startswith('name: "' + row["family"] + '"')
    ):
        raise ValueError(f"Check the license for {row['family']}")
    row["notice"] = ofl.split("This Font Software")[0].strip()
    record = re.search(r'style: "normal"\s+weight: 400\s+filename: "([^"/]+\.ttf)"', meta)
    if not record:
        raise ValueError(f"Missing Regular in {row['family']}")
    row["file"] = record[1]
    read(row["file"], "ttf_sha256")
    return folder / row["file"]
