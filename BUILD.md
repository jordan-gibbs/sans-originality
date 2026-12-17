# Sources

The [16 families](src/sources.json) came from the [22 most viewed Latin sans serifs](src/ranking.csv) on Google Fonts by 30-day views on December 17, 2026. Each family has equal weight. The italic uses the 14 families with italic files.

The build aligns the baselines, x-heights and capitals, then averages corresponding outline points and advance widths. [Manual corrections](src/optical.py) preserve those widths. The [heavy outlines](src/heavy.py) interpolate from 400 to 600. [Final adjustments](src/joins.py) straighten the stems and joins in the lowercase a family, refine æ and clean up the tails of Q, @ and &.

## Build

Run these commands in a Python 3.11 virtual environment. The first build fetches [pinned sources](src/styles.json) from Google Fonts and checks their SHA-256 hashes.

```sh
python -m pip install -r requirements.txt
python -X utf8 src/variable.py
python -X utf8 src/validate_vf.py
python -X utf8 src/specimen.py
python -X utf8 src/export.py
python -X utf8 src/webpage.py
python -m http.server 8000 --directory dist/site
```

[Preview locally](http://localhost:8000/). Outputs are in `fonts/`, `proofs/` and `dist/`. The [validation report](fonts/validation.json) covers 54 masters and 48 intermediate settings.

To change the mix, save `{"Inter": 0.7, "Poppins": 1.25}` as `weights.json`. Unlisted families keep a weight of 1.

```sh
python -X utf8 src/variable.py --mix weights.json --name "Custom Mean"
```

Custom builds go in `mixes/`. Set `SANS_ORIGINALITY_CACHE` to a fresh directory after changing how outlines are aligned.
