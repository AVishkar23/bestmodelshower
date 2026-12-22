"""Fetches today's rankings and records any change of title holder.

Writes data/current.json and data/history.json. A source that fails, or returns
something implausible, leaves yesterday's data for its fields in place.
"""
import datetime as dt
import io
import json
import math
import os
import pathlib
import sys
import time
import urllib.request

import pyarrow.parquet as pq

from fields import AA, AA_API, ARENA, FIELDS, ORG_ALIAS, ORG_NAMES
from names import listed, org_key, same_key, split

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data"
HF = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/resolve/main"
ROUTER = "https://openrouter.ai/api/v1/models"
CLOSED = {"", "-", "other", "unknown", "proprietary"}
TOP = 10


class BadData(Exception):
    pass


def get(url, headers=None, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bestmodel.today/1.0", **(headers or {})})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(5 * (n + 1))


# ---- Arena -----------------------------------------------------------------

def arena_rows(raw_rows, costs=None):
    """The newest 'overall' ranking in a subset, in rank order."""
    rows = [r for r in raw_rows if r["category"] == "overall"]
    if not rows:
        raise BadData("no overall ranking")
    date = max(str(r["leaderboard_publish_date"])[:10] for r in rows)
    out = []
    for r in rows:
        if str(r["leaderboard_publish_date"])[:10] != date:
            continue
        kind = next((k for k in ("rating", "index_score", "score") if r.get(k) is not None), None)
        if not kind:
            raise BadData("row without a score")
        lo, hi = {"rating": ("rating_lower", "rating_upper"),
                  "index_score": ("index_score_ci_lower", "index_score_ci_upper"),
                  "score": ("score_ci_lower", "score_ci_upper")}[kind]
        name, note = split(r["model_name"])
        org = org_key(r["organization"])
        cost = r.get("cost_per_task_p50") or (costs or {}).get(r["model_name"])
        out.append(dict(name=name, note=note, id=same_key(r["model_name"]), org=ORG_ALIAS.get(org, org),
                        org_name=r["organization"] or "", rank=int(r["rank"]), score=float(r[kind]),
                        lo=r.get(lo), hi=r.get(hi), n=int(r.get("vote_count") or r.get("session_count") or 0),
                        open=(r["license"] or "").strip().lower() not in CLOSED, cost=cost))
    out.sort(key=lambda r: r["rank"])
    return date, out


def apply_rule(rows, rule):
    if rule == "open":
        rows = [r for r in rows if r["open"]]
    elif rule == "value":
        rows = sorted((r for r in rows[:TOP] if r["cost"]), key=lambda r: r["cost"])
        rows = [{**r, "score": r["cost"], "lo": None, "hi": None} for r in rows]
    return rows


def fetch_arena(subset):
    return pq.read_table(io.BytesIO(get(f"{HF}/{subset}/latest-00000-of-00001.parquet"))).to_pylist()


# ---- Artificial Analysis ---------------------------------------------------

def aa_rows(items, rule):
    out = []
    for m in items:
        ev = m.get("evaluations") or {}
        iq = ev.get("artificial_analysis_intelligence_index")
        cost = ((m.get("artificial_analysis_intelligence_index_cost") or {}).get("cost_per_task") or {}).get("total_cost")
        speed = (m.get("performance_v3") or {}).get("mean_output_tokens_per_second")
        score = {"intelligence": iq, "value": cost, "speed": speed, "elo": m.get("elo"), "wer": m.get("aa_wer_index")}[rule]
        if score is None or (rule in ("value", "speed") and iq is None) or not math.isfinite(score):
            continue
        name, note = split(m["name"])
        who = (m.get("model_creator") or {}).get("name") or ""
        org = org_key(who)
        ci = m.get("ci_95")
        half = ci if isinstance(ci, (int, float)) else None
        out.append(dict(name=name, note=note, id=same_key(m["name"]), org=ORG_ALIAS.get(org, org), org_name=who,
                        score=float(score), lo=score - half if half else None, hi=score + half if half else None,
                        n=0, iq=iq))
    if rule in ("value", "speed"):
        out.sort(key=lambda r: -r["iq"])
        out = out[:TOP if rule == "value" else 20]
        if rule == "value":
            out = [r for r in out if r["score"] > 0]
    out.sort(key=lambda r: r["score"] if rule in ("value", "wer") else -r["score"])
    for i, r in enumerate(out):
        r["rank"] = i + 1
        r.pop("iq")
    return out


def fetch_aa(path, key):
    items, page = [], 1
    while True:
        url = f"{AA_API}/{path}/models/free" + (f"?page={page}" if path == "language" else "")
        body = json.loads(get(url, {"x-api-key": key}))
        items += body["data"]
        if not (body.get("pagination") or {}).get("has_more") or page >= 10:
            return items
        page += 1


# ---- New releases ----------------------------------------------------------

def releases(models, ranked, today, days=30):
    """Models that known makers released lately, newest first.

    Rankings need days of votes, so a new model shows up here first. `ranked` holds
    the ids of every model that some ranking already lists.
    """
    out = {}
    # Models released together are ordered by price, so the larger one comes first.
    for m in sorted(models, key=lambda m: (-m["created"], -float((m.get("pricing") or {}).get("completion") or 0))):
        maker, _, name = m["name"].partition(": ")
        org = org_key(maker)
        org = ORG_ALIAS.get(org, org)
        date = dt.datetime.fromtimestamp(m["created"], dt.timezone.utc).date()
        # ":" marks a price variant and "~" an alias of a model that is already listed.
        if not name or ":" in m["id"] or m["id"].startswith("~") or org not in ORG_NAMES or (today - date).days > days:
            continue
        makes = (m.get("architecture") or {}).get("output_modalities") or ["text"]
        kind = next((k for k in ("video", "image", "audio") if k in makes), "text")
        i = same_key(name)
        if i not in out:
            out[i] = dict(id=i, name=split(name)[0], org=org, org_name=maker, date=date.isoformat(), kind=kind, ranked=listed(i, ranked))
    return list(out.values())


# ---- Titles ----------------------------------------------------------------

def record(history, key, date, leader):
    """Adds a reign when the holder changes. Settings of one model count as one holder."""
    h = history.setdefault(key, {"last": date, "reigns": []})
    if h["reigns"] and date < h["last"]:
        raise BadData(f"{date} is older than the {h['last']} ranking already stored")
    if not h["reigns"] or h["reigns"][-1]["id"] != leader["id"]:
        h["reigns"].append({"from": date, **{k: leader[k] for k in ("name", "id", "org", "org_name")}})
    h["last"] = date


DERIVED = {"open", "value", "speed"}     # re-cuts of another field, so they would count twice
KEEP_DAYS = 60


def snapshot(ranks, key, date, rows):
    """Remembers the ten best models of the day, one line per model, to show who is climbing."""
    best = {}
    for r in rows:
        best.setdefault(r["id"], {k: r[k] for k in ("id", "name", "org", "org_name")})
    days = ranks.setdefault(key, {})
    days[date] = list(best.values())[:TOP]
    # Keep one ranking from before the window: it still stood when the window began.
    oldest = (dt.date.fromisoformat(max(days)) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    before = [d for d in sorted(days) if d < oldest]
    for d in before[:-1]:
        del days[d]


def check(rows):
    if len(rows) < 2:
        raise BadData(f"only {len(rows)} models")
    if not all(r["name"] and math.isfinite(r["score"]) for r in rows):
        raise BadData("a model has no name or score")


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else default


def main():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date().isoformat()
    current = load("current.json", {"fields": {}})
    history = load("history.json", {})
    ranks = load("ranks.json", {})
    aa_key = os.environ.get("AA_API_KEY", "").strip()
    cache, problems, fresh, ranked = {}, [], 0, set()

    def once(kind, name, fn):
        if (kind, name) not in cache:
            try:
                cache[kind, name] = fn()
            except Exception as e:
                cache[kind, name] = e
        got = cache[kind, name]
        if isinstance(got, Exception):
            raise got
        return got

    def costs():
        return {r["model_name"]: r["cost_per_task_p50"] for r in once("arena", "agent", lambda: fetch_arena("agent"))}

    for f in FIELDS:
        key, entry = f["key"], current["fields"].get(f["key"], {})
        second = None
        if f.get("aa") and aa_key:
            try:
                rows = aa_rows(once("aa", f["aa"], lambda: fetch_aa(f["aa"], aa_key)), f["aa_rule"])
                check(rows)
                ranked |= {r["id"] for r in rows}
                second, second_all = dict(source=AA, date=today, rows=rows[:TOP]), rows
            except Exception as e:
                problems.append(f"{key}: Artificial Analysis: {e}")
        try:
            if f.get("arena"):
                raw = once("arena", f["arena"], lambda: fetch_arena(f["arena"]))
                date, rows = arena_rows(raw, costs() if f["rule"] == "value" else None)
                ranked |= {r["id"] for r in rows}
                rows = apply_rule(rows, f["rule"])
                check(rows)
                main_ = dict(source=ARENA, date=date, rows=rows[:TOP])
            elif second:
                main_, rows, second = second, second_all, None
            else:
                continue
            record(history, key, main_["date"], main_["rows"][0])
            if (f.get("rule") or f.get("aa_rule")) not in DERIVED:
                snapshot(ranks, key, main_["date"], rows)
            entry["main"] = main_
            fresh += 1
        except Exception as e:
            problems.append(f"{key}: {e}")
        if second:
            entry["second"] = second
        if entry.get("main"):
            current["fields"][key] = entry

    try:
        new = releases(json.loads(get(ROUTER))["data"], ranked, now.date())
        if not new:
            raise BadData("no recent models")
        current["new"] = new
    except Exception as e:
        problems.append(f"new releases: {e}")

    for p in problems:
        print("::warning::" + p)
    if not fresh:
        sys.exit("Nothing could be refreshed; the site keeps its last good data.")
    current["checked"] = now.isoformat(timespec="minutes")
    DATA.mkdir(exist_ok=True)
    (DATA / "current.json").write_text(json.dumps(current, indent=1, ensure_ascii=False) + "\n")
    (DATA / "history.json").write_text(json.dumps(history, indent=1, ensure_ascii=False) + "\n")
    (DATA / "ranks.json").write_text(json.dumps(ranks, ensure_ascii=False, separators=(",", ":")).replace("]},", "]},\n") + "\n")
    print(f"{fresh} fields refreshed, {len(problems)} problems")


if __name__ == "__main__":
    main()
