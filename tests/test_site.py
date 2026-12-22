"""Run with: python -m unittest discover tests"""
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import build
import update
from fields import BY_KEY, CATEGORIES, FIELDS
from names import listed, same_key, split


def arena(names, date="2026-12-21", licenses=None, **extra):
    return [dict(model_name=n, organization="openai", license=(licenses or {}).get(n, "Proprietary"), rating=1500.0 - 10 * i,
                 rating_lower=1490.0 - 10 * i, rating_upper=1510.0 - 10 * i, vote_count=100, rank=i + 1, category="overall",
                 leaderboard_publish_date=date, **extra) for i, n in enumerate(names)]


def aa_media(names):
    return [dict(id=n, name=n, slug=n, model_creator=dict(id="x", name="Google"), elo=1200.0 - i, ci_95=9) for i, n in enumerate(names)]


def aa_llm(n, iq, cost, speed):
    return dict(id=n, name=n, slug=n, model_creator=dict(name="Anthropic"),
                evaluations=dict(artificial_analysis_intelligence_index=iq),
                artificial_analysis_intelligence_index_cost=dict(total_cost=9, cost_per_task=dict(total_cost=cost)),
                performance_v3=dict(mean_output_tokens_per_second=speed))


class Names(unittest.TestCase):
    def test_tidy(self):
        for raw, want in {
            "claude-opus-4-6-thinking": ("Claude Opus 4.6", "Thinking"),
            "claude-sonnet-4-5-20250929-thinking-32k": ("Claude Sonnet 4.5", "Thinking"),
            "GPT-6.3 Astra (Max)": ("GPT-6.3 Astra", "Max"),
            "gpt-image-2 (medium)": ("GPT-Image-2", "Medium"),
            "kling-4.0-20261103": ("Kling 4.0", ""),
            "qwen3.8-max-0902": ("Qwen 3.8 Max", ""),
            "o3-2025-04-16": ("o3", ""),
        }.items():
            self.assertEqual(split(raw), want)

    def test_listed_under_a_longer_name(self):
        ranked = {same_key("Gemini Nano Banana 3"), same_key("DeepSeek-V4.1-Flash-20261214 (Max)"), same_key("Claude Opus 5.5 (Max)")}
        self.assertTrue(listed(same_key("Nano Banana 3"), ranked))
        self.assertTrue(listed(same_key("DeepSeek V4.1 Flash 1214"), ranked))
        self.assertFalse(listed(same_key("Claude Opus 5.6"), ranked))
        self.assertFalse(listed(same_key("Claude Opus 5"), ranked))

    def test_same_model(self):
        self.assertEqual(same_key("claude-opus-5.5-high"), same_key("Claude Opus 5.5 (Max)"))
        self.assertEqual(same_key("gpt-image-2.5-sunburst"), same_key("GPT-Image-2.5 Sunburst"))
        self.assertNotEqual(same_key("Claude Fable 5"), same_key("Claude Fable 5.1 (Max)"))
        self.assertNotEqual(same_key("GPT-6.1 Sol"), same_key("GPT-61 Sol"))


class Rules(unittest.TestCase):
    def test_open_and_value(self):
        rows = update.arena_rows(arena(["A", "B", "C"], licenses={"B": "MIT"}), {"A": 9, "B": 5, "C": 1})[1]
        self.assertEqual([r["name"] for r in update.apply_rule(rows, "open")], ["B"])
        self.assertEqual([r["name"] for r in update.apply_rule(rows, "value")], ["C", "B", "A"])

    def test_only_newest_ranking_counts(self):
        date, rows = update.arena_rows(arena(["Old"], "2025-01-01") + arena(["New", "Next"]))
        self.assertEqual((date, [r["name"] for r in rows]), ("2026-12-21", ["New", "Next"]))

    def test_wer_is_lowest_first(self):
        rows = update.aa_rows([dict(name="Bad", aa_wer_index=9.0), dict(name="Good", aa_wer_index=2.0)], "wer")
        self.assertEqual(rows[0]["name"], "Good")

    def test_reigns(self):
        h = {}
        for d, n in [("2026-01-01", "A (High)"), ("2026-01-02", "A (Max)"), ("2026-01-03", "B")]:
            update.record(h, "x", d, update.arena_rows(arena([n], d))[1][0])
        self.assertEqual([(r["from"], r["name"]) for r in h["x"]["reigns"]], [("2026-01-01", "A"), ("2026-01-03", "B")])
        with self.assertRaises(update.BadData):
            update.record(h, "x", "2026-01-02", update.arena_rows(arena(["C"]))[1][0])


class Trending(unittest.TestCase):
    def m(self, *names):
        return [dict(id=n, name=n, org="openai", org_name="OpenAI") for n in names]

    def test_climbers(self):
        today = dt.date(2026, 12, 22)
        ranks = {"coding": {"2026-11-01": self.m("A", "B"), "2026-12-20": self.m("New", "A", "B")},
                 "voice": {"2026-12-22": self.m("Fresh")}}          # first day of a field: no climb
        got = build.climbers(ranks, today)
        self.assertEqual([(g["name"], g["gain"]) for g in got], [("New", 10)])
        self.assertEqual(build.standing([(1, "overall"), (1, "coding"), (2, "agents")]), "1st overall and in coding, 2nd in agents")

    def test_snapshot_groups_settings_and_prunes(self):
        ranks = {}
        for d in ("2026-01-01", "2026-01-02", "2026-12-21"):
            update.snapshot(ranks, "x", d, update.arena_rows(arena(["A (Max)", "A (High)", "B"], d))[1])
        self.assertEqual(sorted(ranks["x"]), ["2026-01-02", "2026-12-21"])
        self.assertEqual([m["name"] for m in ranks["x"]["2026-12-21"]], ["A", "B"])


class Releases(unittest.TestCase):
    def test_keeps_real_new_models(self):
        now = int(dt.datetime(2026, 12, 21, 18, tzinfo=dt.timezone.utc).timestamp())
        m = lambda i, n, t=now, out="text": dict(id=i, name=n, created=t, architecture=dict(output_modalities=[out]))
        got = update.releases([
            m("anthropic/claude-opus-5.6", "Anthropic: Claude Opus 5.6"), m("google/gemini-x:batch", "Google: Gemini X (batch)"),
            m("~google/gemini-latest", "Google: Gemini Latest"), m("tiny/lab-1", "Tiny Lab: Lab 1"),
            m("openai/gpt-old", "OpenAI: GPT-Old", now - 40 * 86400), m("openai/gpt-6.3-astra", "OpenAI: GPT-6.3 Astra", now - 10 * 86400),
        ], {same_key("GPT-6.3 Astra (Max)")}, dt.date(2026, 12, 22))
        self.assertEqual([(g["name"], g["date"], g["ranked"]) for g in got],
                         [("Claude Opus 5.6", "2026-12-21", False), ("GPT-6.3 Astra", "2026-12-11", True)])


class EndToEnd(unittest.TestCase):
    def run_update(self, tmp, arena_fn, aa_fn=None, key=""):
        with mock.patch.object(update, "DATA", tmp), mock.patch.object(update, "fetch_arena", arena_fn), mock.patch.object(update, "get", mock.Mock(side_effect=OSError("offline"))), \
             mock.patch.object(update, "fetch_aa", aa_fn or mock.Mock(side_effect=AssertionError)), \
             mock.patch.dict(os.environ, {"AA_API_KEY": key}), contextlib.redirect_stdout(io.StringIO()):
            update.main()
        return json.loads((tmp / "current.json").read_text())["fields"], json.loads((tmp / "history.json").read_text())

    def test_both_sources_then_outage(self):
        good = lambda s: arena(["GPT-9 (Max)", "GPT-8"], licenses={"GPT-8": "MIT", "GPT-9 (Max)": "MIT"}, cost_per_task_p50=1.0)
        aa = lambda path, key: ([aa_llm("Claude Z (max)", 70, 2.0, 50), aa_llm("Claude Y", 60, .5, 300)] if path == "language" else
                                [dict(name="Scribe", aa_wer_index=2.1), dict(name="Other", aa_wer_index=4)] if "speech-to-text" in path else
                                aa_media(["GPT-9", "Veo 9"]))
        with tempfile.TemporaryDirectory() as t:
            tmp = pathlib.Path(t)
            now, hist = self.run_update(tmp, good, aa, "k")
            self.assertEqual(len(now), 16)
            self.assertEqual(now["speed"]["main"]["rows"][0]["name"], "Claude Y")
            self.assertEqual(now["value"]["second"]["rows"][0]["name"], "Claude Y")
            today = dt.datetime.now(dt.timezone.utc).date()
            text = {k: build.Field(BY_KEY[k], now[k], hist[k], today).other() for k in now}
            self.assertEqual(text["overall"], "Artificial Analysis picks Claude Z instead.")
            self.assertEqual(text["images"], "Artificial Analysis agrees.")

            def flaky(s):
                if s == "webdev":
                    raise OSError("down")
                if s == "text_to_image":
                    return arena(["Only one"])
                return arena(["GPT-10", "GPT-9"], licenses={"GPT-9": "MIT", "GPT-10": "MIT"}, cost_per_task_p50=1.0)
            after, _ = self.run_update(tmp, flaky)
            self.assertEqual(after["coding"], now["coding"])      # source down: kept
            self.assertEqual(after["images"]["main"], now["images"]["main"])      # implausible: kept
            self.assertEqual(after["overall"]["main"]["rows"][0]["name"], "GPT-10")

            before = (tmp / "current.json").read_text()
            with self.assertRaises(SystemExit):
                self.run_update(tmp, mock.Mock(side_effect=OSError("down")))
            self.assertEqual((tmp / "current.json").read_text(), before)


class Pages(unittest.TestCase):
    def test_every_field_has_a_category_and_a_drawing(self):
        self.assertEqual(sorted(k for c in CATEGORIES for k in c[3]), sorted(f["key"] for f in FIELDS))
        for key, *_ in CATEGORIES:
            self.assertTrue((build.SITE / f"art/{key}.webp").exists(), key)
            self.assertIn(key, build.TONE)

    def test_links_and_escaping(self):
        build.main()
        pages = {p: p.read_text() for p in build.DIST.rglob("index.html")}
        for p, text in pages.items():
            for href in re.findall(r'href="(\.[^"#]*)', text):
                q = (p.parent / href).resolve()
                self.assertTrue((q / "index.html").exists() if href.endswith("/") else q.exists(), f"{p}: {href}")
        self.assertIn("&lt;B&gt;", build.card("open", "T", "<b> x", "", "./"))


if __name__ == "__main__":
    unittest.main()
