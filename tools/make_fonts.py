"""Builds the site's three small font files. Needs fonttools and brotli; the site itself does not.

python tools/make_fonts.py GLOOCK.woff2 INSTRUMENT_SANS_VARIABLE.woff2 PINYON.woff2
The poster face is Gloock drawn to 60% width. It is renamed, as its license asks of changed versions.
"""
import pathlib
import subprocess
import sys

from fontTools.ttLib import TTFont

OUT = pathlib.Path(__file__).parent.parent / "site"
CHARS = "U+0020-007E,U+00A0,U+2013,U+2018,U+2019,U+201C,U+201D,U+2026"
K = .60


def squeeze(src, dst):
    f = TTFont(src)
    f.flavor = None
    glyf = f["glyf"]
    for name in f.getGlyphOrder():
        g = glyf[name]
        if g.isComposite():
            for c in g.components:
                c.x = round(c.x * K)
        elif g.numberOfContours > 0:
            g.coordinates.scale((K, 1))
            g.coordinates.toInt()
        w, _ = f["hmtx"][name]
        if g.numberOfContours:
            g.recalcBounds(glyf)
        f["hmtx"][name] = (round(w * K), getattr(g, "xMin", 0) or 0)
    for lookup in f["GPOS"].table.LookupList.Lookup if "GPOS" in f else []:
        for st in lookup.SubTable:
            st = getattr(st, "ExtSubTable", st)
            values = []
            if getattr(st, "PairSet", None):
                values = [v for ps in st.PairSet for r in ps.PairValueRecord for v in (r.Value1, r.Value2)]
            elif getattr(st, "Class1Record", None):
                values = [v for a in st.Class1Record for b in a.Class2Record for v in (b.Value1, b.Value2)]
            for v in values:
                for k in ("XAdvance", "XPlacement"):
                    if v is not None and getattr(v, k, 0):
                        setattr(v, k, round(getattr(v, k) * K))
    for r in f["name"].names:
        if r.nameID in (1, 3, 4, 6, 16):
            r.string = "TitleholderPoster" if r.nameID == 6 else "Titleholder Poster"
    for t in ("fpgm", "prep", "cvt ", "gasp"):
        if t in f:
            del f[t]
    f.save(dst)


def subset(src, dst, *extra):
    subprocess.run(["pyftsubset", src, f"--unicodes={CHARS}", f"--output-file={dst}", "--no-hinting", *extra], check=True)


if __name__ == "__main__":
    gloock, sans, script = sys.argv[1:]
    squeeze(gloock, "/tmp/poster.ttf")
    subset("/tmp/poster.ttf", OUT / "display.ttf")
    subset("/tmp/poster.ttf", OUT / "display.woff2", "--flavor=woff2")
    subprocess.run(["fonttools", "varLib.instancer", sans, "wght=400:600", "-o", "/tmp/sans.ttf", "-q"], check=True)
    subset("/tmp/sans.ttf", OUT / "text.woff2", "--flavor=woff2", "--layout-features=kern,tnum")
    subset(script, OUT / "script.woff2", "--flavor=woff2")
