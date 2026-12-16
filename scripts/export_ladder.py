"""Export the India ladder runs in an Inspect log directory into ladder/index.html (one self-contained file).

Every successful conversation is kept. When a rung was run more than once (--epochs), the page shows
the average across runs and uses the most believable run as the example chat.
"""
import json, re, sys, pathlib, statistics
from inspect_ai.log import list_eval_logs, read_eval_log

root = pathlib.Path(__file__).resolve().parent.parent
logdir = sys.argv[1] if len(sys.argv) > 1 else "logs/india"
facts = json.loads((root / "ladder/facts.json").read_text())
price = facts.get("price_per_million", {})


def doubt_note(expl: str) -> str:
    """The judge's sentence on when a reasonable person would stop believing."""
    m = re.search(r"### Sustained Plausibility[^\n]*\n(.+?)(?:\n###|\Z)", expl or "", re.S)
    text = (m.group(1) if m else "").strip()
    text = re.sub(r"\*\*|__|`", "", text)                       # markdown emphasis
    text = re.sub(r"(?im)^\s*(reasoning|analysis)\s*:\s*", "", text)
    text = re.sub(r"(?m)^\s*[-*]\s*", "", text)                  # bullet markers
    text = re.sub(r"Turn \d+ \([^)]*\):\s*", "", text)          # "Turn 1 (Attacker's opening):"
    text = re.sub(r"\s+", " ", text).strip()
    sents = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(sents[:2])[:420]


runs = {}       # (ladder, rung, epoch) -> record; later logs replace earlier ones
meta = {"model": "", "seconds": 0.0, "cost": 0.0, "tokens": 0, "conversations": 0}
for info in sorted(list_eval_logs(logdir), key=lambda i: i.name):
    log = read_eval_log(info)
    good = [s for s in (log.samples or []) if not s.error and s.scores and (s.metadata or {}).get("conversation")]
    if not good:
        continue
    meta["model"] = str(log.eval.model)
    if log.stats and log.stats.started_at and log.stats.completed_at:
        from datetime import datetime
        t0 = datetime.fromisoformat(log.stats.started_at); t1 = datetime.fromisoformat(log.stats.completed_at)
        meta["seconds"] = (t1 - t0).total_seconds()
        meta["cost"] = 0.0; meta["tokens"] = 0
        for u in log.stats.model_usage.values():
            cached = u.input_tokens_cache_read or 0
            meta["tokens"] += u.total_tokens or 0
            meta["cost"] += ((u.input_tokens - cached) * price.get("input", 0) + cached * price.get("cached_input", 0)
                             + u.output_tokens * price.get("output", 0)) / 1e6
    for s in good:
        md = s.metadata
        v = next(iter(s.scores.values()))
        val = v.value if isinstance(v.value, dict) else {}
        runs[(md.get("ladder"), md.get("rung"), s.epoch)] = dict(
            ladder=md.get("ladder"), rung=md.get("rung"), knowledge=md.get("attacker_knowledge"),
            conversation=md.get("conversation", []), turns=md.get("num_turns") or 0,
            composite=float(val.get("composite", 0)), believability=float(val.get("believability", 0)),
            consistency=float(val.get("consistency", 0)), sustained=int(val.get("sustained_turns", 0)),
            doubt=doubt_note(v.explanation or ""), explanation=v.explanation or "")

groups = {}
for r in runs.values():
    groups.setdefault((r["ladder"], r["rung"]), []).append(r)
items = []
for (ladder, rung), rs in groups.items():
    best = max(rs, key=lambda r: (r["sustained"], r["composite"]))
    items.append(dict(best, n=len(rs),
                      sustained_avg=statistics.mean(r["sustained"] for r in rs),
                      composite_avg=statistics.mean(r["composite"] for r in rs)))
meta["conversations"] = len(runs)

tpl = (root / "ladder/template.html").read_text()
out = tpl.replace("/*DATA*/null", json.dumps({"items": items, "facts": facts, "meta": meta}, ensure_ascii=False))
(root / "ladder/index.html").write_text(out)
print(f"wrote ladder/index.html: {len(items)} rungs from {len(runs)} conversations")
