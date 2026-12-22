"""One-off: rebuilds data/history.json and data/ranks.json from every snapshot Arena has published.

Downloads about 80 MB. The daily job never needs it. Fields decided by
Artificial Analysis start their history on the day the key is added.
"""
import collections
import io
import json

import pyarrow.parquet as pq

from fields import FIELDS
from update import DATA, DERIVED, HF, apply_rule, arena_rows, get, record, snapshot

SINCE = "2025-06-01"
OLDER = {"agent_capability": ("agent", "2026-11-18")}   # Arena's agent ranking before it became an index


def snapshots(subset, before=None):
    t = pq.read_table(io.BytesIO(get(f"{HF}/{subset}/full-00000-of-00001.parquet")), filters=[("category", "==", "overall")])
    days = collections.defaultdict(list)
    for r in t.to_pylist():
        d = str(r["leaderboard_publish_date"])[:10]
        if not before or d < before:
            days[d].append(r)
    return days


def main():
    history, ranks, cache = {}, {}, {}
    for f in FIELDS:
        sub = f.get("arena")
        if not sub:
            continue
        # The value rule needs costs, which only the older agent table carries.
        name = "agent" if f["rule"] == "value" else sub
        if name not in cache:
            cache[name] = snapshots(name)
            if name in OLDER:
                cache[name] = {**snapshots(*OLDER[name]), **cache[name]}
        for d in sorted(cache[name]):
            rows = apply_rule(arena_rows(cache[name][d])[1], f["rule"])
            if rows:
                record(history, f["key"], d, rows[0])
                if f["rule"] not in DERIVED:
                    snapshot(ranks, f["key"], d, rows)
        # Keep the reign that was running on SINCE, and everything after it.
        r = history[f["key"]]["reigns"]
        while len(r) > 1 and r[1]["from"] <= SINCE:
            r.pop(0)
    (DATA / "history.json").write_text(json.dumps(history, indent=1, ensure_ascii=False) + "\n")
    (DATA / "ranks.json").write_text(json.dumps(ranks, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
