"""Prepares the museum pictures. Needs `pip install "rembg[cpu]" pillow opencv-python`; the site itself does not.

python tools/artworks.py WORK_DIR
Everything is from The Met's Open Access collection, where these works are marked public domain.
"""
import io
import json
import pathlib
import sys
import urllib.parse
import urllib.request

import cv2
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).parent.parent
WORKS = json.loads((ROOT / "artworks.json").read_text())
API = "https://collectionapi.metmuseum.org/public/collection/v1/objects/"


def get(url):
    r = urllib.request.Request(urllib.parse.quote(url, safe=":/%"), headers={"User-Agent": "titleholder/1.0"})
    return urllib.request.urlopen(r, timeout=120).read()


def original(key, work):
    f = work / f"{key}.jpg"
    if not f.exists():
        o = json.loads(get(API + str(WORKS[key]["id"])))
        assert o["isPublicDomain"], key
        im = Image.open(io.BytesIO(get(o["primaryImage"]))).convert("RGB")
        im.thumbnail((2000, 2000), Image.LANCZOS)
        im.save(f, quality=95)
    return f


def cut_out(key, f):
    from rembg import new_session, remove
    # The second model is sharper, but keeps some of the painting's background and fills the mask's eyes.
    return remove(Image.open(f), session=new_session("isnet-general-use" if key in ("image", "voice") else "birefnet-general-lite"))


def cut_wave(f):
    """The print's sky is flat, so flooding it finds the wave's edge better than a model does."""
    im = cv2.imread(str(f))
    h, w = im.shape[:2]
    soft, mask = cv2.bilateralFilter(im, 7, 25, 5), np.zeros((h + 2, w + 2), np.uint8)
    for s in [(1200, 150), (1700, 500), (700, 60), (1300, 700), (300, 150), (1000, 560), (1900, 300), (1100, 800), (1500, 800), (60, 300), (1700, 700), (30, 20)]:
        cv2.floodFill(soft.copy(), mask, s, 0, (3,) * 3, (3,) * 3, 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    sky, hsv = mask[1:-1, 1:-1], cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 2), cv2.COLOR_BGR2HSV)
    dusk = np.zeros((h, w), np.uint8)       # the darker band above the horizon
    edge = [(405, 350), (412, 375), (440, 418), (478, 455), (525, 486), (560, 502), (700, 502), (760, 470), (830, 446), (880, 405), (935, 320), (935, 300), (405, 300)]
    cv2.fillPoly(dusk, [np.array(edge) * 2], 255)
    sky[(dusk > 0) & (hsv[..., 1] < 75) & (hsv[..., 2] > 55) & (hsv[..., 2] < 205)] = 255
    sky = cv2.morphologyEx(sky, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    sky[80:400, 90:190] = sky[200:440, 30:90] = sky[:16] = 255      # title, signature, paper edge
    _, l, st, _ = cv2.connectedComponentsWithStats(255 - sky, connectivity=4)
    fg = np.where(l == 1 + np.argmax(st[1:, 4]), 255, 0).astype(np.uint8)
    n, l, st, _ = cv2.connectedComponentsWithStats(255 - fg, connectivity=4)
    for i in range(1, n):
        if st[i, 4] < 4000:
            fg[l == i] = 255
    fg[:, :14] = fg[:, -14:] = fg[-18:] = 0
    rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
    return Image.fromarray(np.dstack([rgb, cv2.GaussianBlur(fg, (0, 0), 1.1)]))


def tidy(key, im):
    if key == "image":                      # the painting's worn bottom and side edges
        w, h = im.size
        im = im.crop((round(w * .022), 0, round(w * .978), round(h * .962)))
    if key == "agents":                     # helmet to belt, like a portrait
        im = im.crop(im.getchannel("A").point(lambda v: 255 * (v > 20)).getbbox())
        im = im.crop((0, 0, im.width, round(im.height * .47)))
    if key == "open":                       # red inventory numbers painted on the iron
        a = np.array(im).astype(int)
        red = (a[..., 0] > a[..., 1] + 28) & (a[..., 0] > a[..., 2] + 28)
        red = cv2.dilate(red.astype(np.uint8), np.ones((9, 9), np.uint8))
        rgb = cv2.inpaint(np.array(im)[..., :3].copy(), red, 7, cv2.INPAINT_TELEA)
        im = Image.fromarray(np.dstack([rgb, np.array(im)[..., 3]]))
    return im.crop(im.getchannel("A").point(lambda v: 255 * (v > 20)).getbbox())


def main(work):
    work.mkdir(exist_ok=True)
    (ROOT / "site/art").mkdir(exist_ok=True)
    for key in WORKS:
        f, png = original(key, work), work / f"{key}.cut.png"
        if not png.exists():
            (cut_wave(f) if key == "trending" else cut_out(key, f)).save(png)
        im = tidy(key, Image.open(png))
        WORKS[key]["sizes"] = {}
        for size, suffix in ((700 if key == "overall" else 400, "-s"), (1000, "")):
            out = im.copy()
            out.thumbnail((size, size), Image.LANCZOS)
            out.save(ROOT / f"site/art/{key}{suffix}.webp", quality=70 if suffix else 76, method=6, alpha_quality=85)
            WORKS[key]["sizes"][suffix or "l"] = out.size
    (ROOT / "artworks.json").write_text(json.dumps(WORKS, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
