# Sans Originality

[Try the font](https://jordangibbs.xyz/sans-originality/) · [Download everything](https://github.com/jordan-gibbs/sans-originality/releases/latest/download/SansOriginality.zip) · [See all 319 characters](proofs/SansOriginality-Specimen.pdf)

![Sans Originality, with examples of G, g, Œ, œ, Æ, æ and ß](web/specimen.png)

What happens if 16 popular sans serifs each get one vote? You get a remarkably familiar typeface and, at first, a very strange Œ.

Sans Originality started as an arithmetic mean of aligned outlines. I cleaned up a handful of joins, strokes and accents by hand. The font is free for personal and commercial use under the [SIL Open Font License 1.1](OFL.txt).

## Pick a format

| Download | Use |
| --- | --- |
| [Variable TTF](https://github.com/jordan-gibbs/sans-originality/releases/latest/download/SansOriginality-VF.ttf) | Install this one file in a desktop app with variable font support. |
| [Variable WOFF2](https://github.com/jordan-gibbs/sans-originality/releases/latest/download/SansOriginality-VF.woff2) | Self-host it with the [stylesheet](fonts/sans-originality.css). |
| [Static OTF](https://github.com/jordan-gibbs/sans-originality/releases/latest/download/SansOriginality-OTF.zip) · [Static TTF](https://github.com/jordan-gibbs/sans-originality/releases/latest/download/SansOriginality-TTF.zip) | Each ZIP has nine weights in upright and italic. Choose one format to avoid duplicate font menu entries. |

The three axes are weight (`wght`, 100–900), width (`wdth`, 80–120%) and italic (`ital`, 0–1). Regular starts at 400, 100%, 0. Normal width preserves the measured proportions. Other widths scale the letters and their spacing while preserving the measured lean. This release includes 319 Latin characters, marks, figures, punctuation and symbols. It is unhinted.

For the web, keep the WOFF2 and stylesheet together, include the stylesheet in your page and use the family name in CSS.

```css
.sample {
  font-family: "Sans Originality", sans-serif;
  font-weight: 550;
  font-stretch: 96%;
  font-style: italic;
}
```

## How the average works

I picked 16 regular-width families from the top 22 by 30-day Google Fonts views in a December 2026 snapshot of Latin sans serifs. Each family has equal influence after alignment. Roboto, Open Sans, Google Sans, Inter, Montserrat, Poppins, Lato, Arimo, Noto Sans, DM Sans, Raleway, Nunito Sans, Manrope, Rubik, Outfit and Plus Jakarta Sans make up the upright set. The italic set uses the 14 with separate italic files. Manrope and Outfit only contribute upright.

The build measures the baseline, x-height, capital height and lean at nine weights. When a source runs out of weights, its nearest endpoint contributes. For each letter the code chooses a representative structure, pairs corresponding contours and corners, and samples along each arc. For incompatible structures, such as one-storey and two-storey forms of g, it moves the shared shape smoothly toward the source edges. The choice of structure affects the result.

The builder averages corresponding coordinates and advances, fits compatible quadratic curves and checks spacing. The [optical corrections](src/optical.py) use each master's own stem thickness, roundness, inclination and dimensions. They affect 34 characters, including accented variants, and keep every advance width. The other 285 retain the fitted mean.

![The original mean and the revised G, g, Œ, œ and ß](web/changes.png)

[Source families and notices](src/sources.json) · [Pinned font files](src/styles.json) · [Measurements](fonts/measurements.json) · [Validation report](fonts/validation.json)

## Build

Use Python 3.11 in a virtual environment. Run these commands from the repository root. The first build downloads the source files from a [pinned Google Fonts revision](https://github.com/google/fonts/tree/731277002495d04cd9790f1ae3eddd88ec55a887/ofl), checks their SHA-256 hashes and caches intermediate geometry under `.cache`.

```sh
python -m pip install -r requirements.txt
python -X utf8 src/variable.py
python -X utf8 src/validate_vf.py
python -X utf8 src/specimen.py
python -X utf8 src/export.py
python -X utf8 src/webpage.py
python -m http.server 8000 --directory dist/site
```

The variable files are in `fonts`, the printable specimen is in `proofs` and release archives are in `dist`. The last command serves the specimen at [localhost:8000](http://localhost:8000/). The site uses relative paths and has no runtime dependencies.

The validator checks contours, holes, pair clearance, shaping, rasterization and TTF/WOFF2 parity. It tests all 54 masters and 48 intermediate settings. A finite sample cannot cover every possible coordinate or rendering engine.

To try different family weights, save e.g. `{"Inter": 0.7, "Poppins": 1.25}` in `weights.json` and run `python -X utf8 src/variable.py --mix weights.json --name "Custom Mean"`. Omitted families keep a weight of one. The new family goes in `mixes` and uses the same alignment. When changing the registration algorithm, use a fresh cache via `SANS_ORIGINALITY_CACHE`.

## License and credits

Keep [OFL.txt](OFL.txt) and the source notices with redistributed font files. The font and build sources are released under the [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/). Thanks to all 16 original type design teams.
