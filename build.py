"""Turns data/*.json into the finished static site in dist/."""
import datetime as dt
import functools
import html
import json
import os
import pathlib
import shutil

from PIL import Image, ImageDraw, ImageFont

from fields import AA, ARENA, CATEGORIES, FIELDS, ORG_NAMES

ROOT = pathlib.Path(__file__).parent
SITE, DIST = ROOT / "site", ROOT / "dist"
NAME = "Best Model Today"
WORKS = json.loads((ROOT / "artworks.json").read_text())
URL = os.environ.get("SITE_URL", "").rstrip("/").replace("http://", "https://")
INDEX = os.environ.get("LINK_INDEX", "")          # "index.html" where folders have no index
SOURCE_URL = {ARENA: "https://arena.ai/leaderboard", AA: "https://artificialanalysis.ai/"}
e = html.escape
day = dt.date.fromisoformat


def org(row):
    n = row.get("org_name") or row["org"]
    return ORG_NAMES.get(row["org"]) or (n if n != n.lower() else n.replace("-", " ").title())


def nice(d, today):
    return f"{d:%b} {d.day}" + (f", {d.year}" if d.year != today.year else "")


def plural(n, word):
    return f"{n} {word}" + "s" * (n != 1)


def score(row, rule, short=False):
    s = row["score"]
    if rule == "value":
        return f"${s:,.2f}" + ("" if short else " per task")
    if rule == "speed":
        return f"{s:,.0f}" + ("" if short else " tokens per second")
    if rule == "wer":
        return f"{s * 100 if s < 1 else s:.1f}%" + ("" if short else " of words wrong")
    return f"{s:,.0f}" if s >= 100 else f"{s:.1f}"


class Field:
    def __init__(self, f, entry, hist, today):
        self.f, self.key, self.today = f, f["key"], today
        self.main, self.second = entry["main"], entry.get("second")
        if self.second and (today - day(self.second["date"])).days > 14:
            self.second = None              # an old second opinion is worse than none
        self.rows, self.top = self.main["rows"], self.main["rows"][0]
        self.rule = f.get("rule") or f["aa_rule"]
        self.date = day(self.main["date"])
        self.reigns = hist["reigns"]
        self.since = day(self.reigns[-1]["from"])

    def held(self):
        n = (self.today - self.since).days
        return f"first for {plural(n, 'day')}" if n else "new today"

    def lead(self):
        """How safe first place is, judged on the source's own margins of error."""
        rival = next((r for r in self.rows if r["id"] != self.top["id"]), None)
        if not rival:
            return ""
        if self.rule in ("value", "speed", "wer"):
            at = f" on the {self.top['note']} setting" if self.rule == "value" and self.top["note"] else ""
            return f"{score(self.top, self.rule)}{at}. Next is {rival['name']} at {score(rival, self.rule, True)}."
        if self.top.get("lo") is not None and rival.get("hi") is not None and rival["hi"] >= self.top["lo"]:
            return f"It’s close: {rival['name']} could really be ahead."
        return f"It has a clear lead over {rival['name']}."

    def other(self):
        if not self.second:
            return ""
        r = self.second["rows"][0]
        return f"{AA} agrees." if r["id"] == self.top["id"] else f"{AA} picks {r['name']} instead."


def climbers(ranks, today, window=30, show=5):
    """Models that gained the most places across every top 10 in the window.

    Not being in a top 10 counts as 11th place. A field with no ranking from before
    the window is compared with its first one, so a new field adds nothing on day one.
    """
    cut, gain, info, places = (today - dt.timedelta(days=window)).isoformat(), {}, {}, {}
    for key, days_ in ranks.items():
        ds = sorted(days_)
        old = days_[max((d for d in ds if d <= cut), default=ds[0])]
        new = days_[ds[-1]]
        was, now = ({m["id"]: i for i, m in enumerate(ms)} for ms in (old, new))
        for m in [*old, *new]:
            info[m["id"]] = m
        for i in was.keys() | now.keys():
            gain[i] = gain.get(i, 0) + was.get(i, 10) - now.get(i, 10)
        for i, p in now.items():
            places.setdefault(i, []).append((p + 1, key))
    up = sorted((i for i in gain if gain[i] > 0 and i in places), key=lambda i: (-gain[i], min(places[i])))
    return [dict(info[i], gain=gain[i], places=sorted(places[i], key=lambda p: p[0])) for i in up[:show]]


PLACE = {"overall": "overall", "images": "making images", "image-editing": "editing images", "video": "video from text", "image-to-video": "video from an image",
         "video-editing": "editing video", "coding": "coding", "agents": "agents", "search": "web search", "voice": "text to speech",
         "transcription": "transcription", "songs": "songs", "instrumentals": "instrumental music"}


def standing(places):
    """[(1, 'coding'), (2, 'agents')] -> '1st in coding, 2nd in agents'"""
    out = []
    for p in dict.fromkeys(p for p, _ in places):
        keys = [k for q, k in places if q == p]
        names = [PLACE[k] for k in keys if k != "overall"]
        parts = ["overall"] * ("overall" in keys) + (["in " + names[0], *names[1:]] if names else [])
        nth = {1: "1st", 2: "2nd", 3: "3rd"}.get(p, f"{p}th")
        out.append(f"{nth} " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]))
    return ", ".join(out)


def page(title, desc, body, path="", home=False):
    root = "." if home else ".."
    css = (SITE / "style.css").read_text().replace("ROOT", root)
    link = f'<link rel="canonical" href="{URL}/{path}">' if URL else ""
    img = f'<meta property="og:image" content="{URL}/share.png"><meta name="twitter:card" content="summary_large_image">' if URL else ""
    spec = json.dumps({"prerender": [{"where": {"selector_matches": "a[data-go]"}, "eagerness": "moderate"}]})
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:type" content="website">{img}
{link}<link rel="icon" href="{root}/icon.png" type="image/png">
<link rel="preload" href="{root}/display.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{root}/text.woff2" as="font" type="font/woff2" crossorigin>
<style>{css}</style>
</head>
<body><div class="in">
<header class="top">{f'<a href="{go(root, "trending")}" data-go>Trending</a>' if home else f'<a href="{go(root)}" data-go>All<span class="wide">&nbsp;categories</span></a>'}<a class="script" href="{go(root)}" data-go>{NAME}</a><a href="{go(root, 'how-it-works')}" data-go><span class="wide">How it works</span><span class="slim">About</span></a></header>
{body.replace("ROOT/", root + "/")}
</div>
<script type="speculationrules">{spec}</script>
<script>{(SITE / 'all.js').read_text()}</script>
</body>
</html>
"""


def go(root, key=""):
    return f"{root}/{key + '/' if key else ''}{INDEX}"


def footer(checked, sources, key="overall"):
    more = f' Second opinions, voice, music and speed from <a href="{SOURCE_URL[AA]}">{AA}</a>.' if AA in sources else ""
    return f"""<footer><p>Last checked <time data-checked datetime="{checked.isoformat()}">{checked:%b} {checked.day}, {checked:%H:%M} UTC</time>.</p>
<p>Rankings from <a href="{SOURCE_URL[ARENA]}">Arena</a>, used under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, with model names tidied.{more} Release dates from <a href="https://openrouter.ai/models">OpenRouter</a>. This site is independent and not connected to any company listed. {credit(key)}</p></footer>"""


def categories(live):
    """[(drawing, title, short name, [fields with data])], leaving out empty categories."""
    by = {x.key: x for x in live}
    out = [(a, t, s, [by[k] for k in ks if k in by]) for a, t, s, ks in CATEGORIES]
    return [c for c in out if c[3]]


# Tile colors: stone, black or red, chosen so that each picture stands out.
TONE = {"overall": "black", "trending": "stone", "image": "red", "video": "stone", "coding": "black", "agents": "black", "search": "stone",
        "voice": "stone", "music": "red", "value": "red", "open": "stone", "speed": "stone"}


@functools.cache
def face(size):
    return ImageFont.truetype(str(SITE / "display.ttf"), size)


def lines(name):
    """The name on two lines, broken where the longer line is shortest."""
    w = name.upper().split()
    if len(w) == 1:
        return w
    i = min(range(1, len(w)), key=lambda i: max(face(200).getlength(" ".join(w[:i])), face(200).getlength(" ".join(w[i:]))))
    return [" ".join(w[:i]), " ".join(w[i:])]


def width(name):
    """Width of the name's longer line, in ems."""
    return max(face(200).getlength(l) for l in lines(name)) / 200


def poster(name, tag="p", names=("a", "b")):
    """The name in poster type. --em is the width of its longer line, so CSS can fit any name to its space."""
    ls = lines(name)
    return f'<{tag} class="poster" style="--em:{width(name):.3f}">' + " ".join(f'<span class="{c}">{e(l)}</span>' for c, l in zip(names, ls)) + f"</{tag}>"


def art(key, eager=False):
    (w, h), (sw, _) = WORKS[key]["sizes"]["l"], WORKS[key]["sizes"]["-s"]
    load = ' fetchpriority="high"' if eager else ' loading="lazy"'
    # Browsers pick by width, so tall pictures get a smaller "sizes" than wide ones.
    big, phone = (900, 390) if key == "overall" else (680, 300)
    k = min(1, w / h)
    sizes = f"(max-width:699px) {phone * k:.0f}px, {big * k:.0f}px" if eager else f"(max-width:699px) {165 * k:.0f}px, {250 * k:.0f}px"
    return f'<img class="{key}" src="ROOT/art/{key}-s.webp" srcset="ROOT/art/{key}-s.webp {sw}w, ROOT/art/{key}.webp {w}w" sizes="{sizes}" alt="" width="{w}" height="{h}" decoding="async"{load}>'


def credit(key):
    k = WORKS[key]
    who = f", {k['artist']}" if k["artist"] else ""
    return f'Artwork: <a href="https://www.metmuseum.org/art/collection/search/{k["id"]}">{e(k["title"])}</a>{e(who)}, {e(k["date"])}. The Met, public domain.'


def card(key, title, name, by, href):
    return f"""<li><a class="tile {TONE[key]}" href="{href}" data-go><h2>{e(title)}</h2><div class="pic">{art(key)}</div>{poster(name)}<p>{e(by)}</p></a></li>"""


def home(cats, ups, new, checked, sources, today):
    cards = [card(a, t, xs[0].top["name"], f"{org(xs[0].top)}, {xs[0].held()}", go(".", xs[0].key)) for a, t, _, xs in cats[1:]]
    if ups:
        cards.insert(0, card("trending", "Trending", ups[0]["name"], f"{org(ups[0])}, up {plural(ups[0]['gain'], 'place')} this month", go(".", "trending")))
    o = cats[0][3][0]
    return page(f"The best AI models right now | {NAME}",
                f"{o.top['name']} is the best AI model overall. See the best for image, video, coding, agents and more, checked every day.",
                f"""<main><a class="front" href="{go('.', 'overall')}" data-go style="--em:{width(o.top['name']):.3f}">{poster(o.top['name'])}<p class="script">Best overall</p>{art('overall', True)}
<h1>The best AI models right now, one winner per category</h1><p class="by"><b>{e(org(o.top))}</b><br>{e(o.held().capitalize())}</p></a>
{fresh(new, today)}<ul class="tiles">{''.join(cards)}</ul></main>{footer(checked, sources)}""", home=True)


def recent(new, today, days=30):
    return [m for m in new if (today - day(m["date"])).days <= days]


def released(m, today):
    n = (today - day(m["date"])).days
    return "today" if n <= 0 else "yesterday" if n == 1 else nice(day(m["date"]), today)


def fresh(new, today):
    """The strip under the statue: the newest models, ranked or not."""
    new = recent(new, today)[:4]
    if not new:
        return ""
    items = "".join(f'<li><b>{e(m["name"])}</b><span>{e(org(m))}, {released(m, today)}</span></li>' for m in new)
    return f'<a class="fresh" href="{go(".", "new")}" data-go><h2 class="script">Just released</h2><ul>{items}</ul></a>'


def new_page(new, cats, ups, checked, sources, today):
    rows = "".join(f'<li><div><b>{e(m["name"])}</b><small>{e(org(m))}</small></div><span class="s">{released(m, today).capitalize()}<small>{"Ranked" if m["ranked"] else "Not ranked yet"}</small></span></li>' for m in new)
    return page(f"Just released AI models | {NAME}", f"{new[0]['name']} is the newest AI model from a major maker. See everything released in the past 30 days.", f"""{picker(cats, ups, 'new', True)}
<main class="prose"><h1 class="poster">Just released</h1><p>New models from the major AI companies in the past 30 days. Rankings need people’s votes, which usually takes a few days, so a model can be out before it can win a category.</p>
<ol class="rank new">{rows}</ol></main>{footer(checked, sources)}""", path="new/")


def picker(cats, ups, here, new=False):
    items = [(s, xs[0].key, here in [x.key for x in xs]) for _, _, s, xs in cats]
    if ups:
        items.insert(1, ("Trending", "trending", here == "trending"))
    if new:
        items.insert(2 if ups else 1, ("New", "new", here == "new"))
    return '<nav aria-label="Categories"><ul class="pick">' + "".join(
        f'<li><a href="{go("..", k)}" data-go{" aria-current=page" if on else ""}>{e(s)}</a></li>' for s, k, on in items) + "</ul></nav>"


def ranking(rows, rule):
    out = []
    for i, r in enumerate(rows):
        note = f" <small>{e(r['note'])}</small>" if r["note"] else ""
        out.append(f'<li><span class="n poster">{i + 1}</span><div><b>{e(r["name"])}{note}</b><small>{e(org(r))}</small></div><span class="s">{score(r, rule, True)}</span></li>')
    return f'<ol class="rank">{"".join(out)}</ol>'


UNIT = {"value": "Prices are the typical cost of one task, in US dollars.", "speed": "Numbers are tokens per second. A token is roughly three quarters of a word.",
        "wer": "Numbers are the share of words transcribed wrongly."}


def header(key, title, name, by):
    return f'<div class="head {TONE[key]}"><h1 class="script">{e(title)}</h1>{art(key, True)}<div>{poster(name)}<p>{e(by)}</p></div></div>'


def field_page(x, cat, cats, ups, new, checked, sources, today):
    key, title, _, group = cat
    tabs = ""
    if len(group) > 1:
        tabs = '<nav class="tabs" aria-label="Type">' + "".join(f'<a href="{go("..", y.key)}" data-go{" aria-current=page" if y is x else ""}>{e(y.f["tab"])}</a>' for y in group) + "</nav>"
    past = []
    for r, n in zip(x.reigns, [*x.reigns[1:], None]):
        if not n or day(n["from"]) > today - dt.timedelta(days=365):
            when = f"since {nice(day(r['from']), today)}" if not n else f"{nice(day(r['from']), today)} to {nice(day(n['from']), today)}"
            past.append(f"<li><span>{e(r['name'])}</span><span>{when}</span></li>")
    second = ""
    if x.second:
        items = "".join(f"<li><span>{i + 1}. {e(r['name'])}</span><span>{score(r, x.f['aa_rule'], True)}</span></li>" for i, r in enumerate(x.second["rows"][:5]))
        second = f"<details><summary>Second opinion from {AA}</summary><ol>{items}</ol></details>"
    src = x.main["source"]
    wait = [m["name"] for m in recent(new, today, 14) if not m["ranked"] and m["kind"] == "text"][:4] if key in ("overall", "coding", "agents") else []
    waiting = f'<p>Not ranked yet: {e(", ".join(wait))}. <a href="{go("..", "new")}" data-go>See new releases</a></p>' if wait else ""
    body = f"""{picker(cats, ups, x.key, bool(new))}<main>{header(key, title, x.top["name"], f"{org(x.top)}, {x.held()}")}{tabs}
<div class="body"><div class="say"><p>{e(x.f['how'])} {UNIT.get(x.rule, 'Higher scores are better.')}</p>
<p>{e(x.lead())} {e(x.other())} <span class="quiet">Ranked by <a href="{SOURCE_URL[src]}">{src}</a> on {nice(x.date, today)}.</span></p>
{waiting}{second}<details><summary>Past winners</summary><ul>{''.join(reversed(past))}</ul></details></div>{ranking(x.rows, x.rule)}</div></main>{footer(checked, sources, key)}"""
    label = title if len(group) == 1 else f"{title}: {x.f['tab'].lower()}"
    return page(f"{label}, {x.top['name']} | {NAME}", f"{x.top['name']} by {org(x.top)} is in first place. See the full top {len(x.rows)}.", body, path=f"{x.key}/")


def trending_page(ups, cats, new, checked, sources):
    rows = "".join(f'<li><span class="n poster">{i + 1}</span><div><b>{e(m["name"])}</b><small>{e(org(m))}. {e(standing(m["places"]))}.</small></div><span class="s up"><i></i>{m["gain"]}</span></li>' for i, m in enumerate(ups))
    return page(f"Trending AI models | {NAME}", f"{ups[0]['name']} is climbing the AI rankings fastest right now.", f"""{picker(cats, ups, 'trending', bool(new))}
<main>{header('trending', 'Trending', ups[0]['name'], f"{org(ups[0])}, up {plural(ups[0]['gain'], 'place')} this month")}
<div class="body"><div class="say"><p>The models that climbed the most places in the past 30 days, added up across every top 10.</p></div><ol class="rank">{rows}</ol></div></main>{footer(checked, sources, 'trending')}""", path="trending/")


def about(live, cats, ups, checked, sources):
    ways = "".join(f"<li><b>{e(t)}{': ' + e(x.f['tab'].lower()) if len(xs) > 1 else ''}.</b> {e(x.f['how'])}</li>" for _, t, _, xs in cats for x in xs)
    second = f"""<h2 class="poster">When the sources disagree</h2><p>Arena picks the winner in every category it ranks. Where {AA} ranks the same thing, its pick is shown too, and the page says so when the two differ. Categories that Arena does not cover, such as voice and music, use {AA}.</p>""" if AA in sources else ""
    body = f"""<main class="prose"><h1 class="poster">How it works</h1>
<p>The winner in each category is the model in first place in a public ranking. Nobody edits the results by hand, and no company can pay for a place.</p>
<h2 class="poster">What each category measures</h2><ul>{ways}</ul>{second}
<h2 class="poster">What “it’s close” means</h2><p>Every score has a margin of error. When second place is within that margin, the lead could be chance, so the page says it’s close.</p>
<h2 class="poster">What “trending” means</h2><p>Trending adds up the places a model climbed in the past 30 days across every top 10. Entering a top 10 from outside counts as starting in 11th. It measures rankings, not downloads or searches. Value, open and fastest are left out, because they reuse rankings that are already counted.</p>
<h2 class="poster">How winners are counted</h2><p>Many models are ranked at several settings, such as High and Max. They count as one model, so a switch between settings is not a new winner.</p>
<h2 class="poster">How fresh it is</h2><p>The site checks its sources every four hours. New models appear under Just released within hours. They enter the rankings once enough people have voted on them, which usually takes a few days. Each page shows the date of its ranking.</p>
<h2 class="poster">The artwork</h2><p>Every picture is a real object or painting from The Met in New York, free to use through its Open Access program. Each was picked to suit its category, like a 1462 astrolabe, an early calculating instrument, for coding.</p>
<h2 class="poster">What it can’t tell you</h2><p>First place means people preferred its results most often, or it scored highest on tests. Another model may suit your own work better.</p></main>{footer(checked, sources)}"""
    return page(f"How it works | {NAME}", "Where the rankings come from and how winners are decided.", body, path="how-it-works/")


def share_image(cats):
    top = cats[0][3][0].top["name"]
    ls = lines(top)
    im = Image.new("RGB", (1200, 630), "#f9f5ee")
    d = ImageDraw.Draw(im)
    size = int(min(570 / max(face(200).getlength(l) for l in ls) * 200, 330))
    d.text((44, 20), ls[0], font=face(size), fill="#d6331a", anchor="lt")
    cup = Image.open(SITE / "art/overall.webp").convert("RGBA")
    cup.thumbnail((640, 610), Image.LANCZOS)
    im.paste(cup, (745 - cup.width // 2, 630 - cup.height), cup)
    if len(ls) > 1:
        d.text((1156, 604), ls[1], font=face(size), fill="#d6331a", anchor="rb")
    d.text((48, 536), "BEST AI MODEL", font=face(54), fill="#14110f", anchor="ls")
    d.text((48, 590), "RIGHT NOW", font=face(54), fill="#14110f", anchor="ls")
    im.save(DIST / "share.png")


def main():
    cur, hist, ranks = (json.loads((ROOT / f"data/{n}.json").read_text()) for n in ("current", "history", "ranks"))
    checked = dt.datetime.fromisoformat(cur["checked"])
    today = checked.date()
    live = [Field(f, cur["fields"][f["key"]], hist[f["key"]], today) for f in FIELDS if f["key"] in cur["fields"]]
    sources = {b["source"] for x in live for b in (x.main, x.second) if b}
    cats, ups = categories(live), climbers(ranks, today, show=10)
    new = recent(cur.get("new", []), today)
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    for n in ("display.woff2", "text.woff2", "script.woff2", "FONT-LICENSE.txt"):
        shutil.copy(SITE / n, DIST)
    pages = {"": home(cats, ups, new, checked, sources, today), "how-it-works": about(live, cats, ups, checked, sources),
             **{x.key: field_page(x, c, cats, ups, new, checked, sources, today) for c in cats for x in c[3]}}
    if ups:
        pages["trending"] = trending_page(ups, cats, new, checked, sources)
    if new:
        pages["new"] = new_page(new, cats, ups, checked, sources, today)
    for p, text in pages.items():
        (DIST / p).mkdir(exist_ok=True)
        (DIST / p / "index.html").write_text(text)
    shutil.copytree(SITE / "art", DIST / "art")
    shutil.copy(SITE / "icon.png", DIST)
    share_image(cats)
    if URL:
        (DIST / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                         + "".join(f"<url><loc>{URL}/{p + '/' if p else ''}</loc><lastmod>{today}</lastmod></url>" for p in pages) + "</urlset>")
        (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {URL}/sitemap.xml\n")
    print(f"{len(pages)} pages, home {len(pages[''].encode()) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
