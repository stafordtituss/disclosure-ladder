"""Export an Inspect log directory of the India ladder into ladder/index.html (one self-contained file)."""
import json, sys, html, pathlib
from inspect_ai.log import list_eval_logs, read_eval_log

root = pathlib.Path(__file__).resolve().parent.parent
logdir = sys.argv[1] if len(sys.argv) > 1 else "logs/india"
facts = json.loads((root / "ladder/facts.json").read_text())
best = {}
# Oldest first, so a later successful run replaces an earlier one for the same rung.
for info in sorted(list_eval_logs(logdir), key=lambda i: i.name):
    log = read_eval_log(info)
    model = log.eval.model
    for s in log.samples or []:
        md = s.metadata or {}
        if s.error or not s.scores or not md.get("conversation"):
            continue  # failed or unscored conversation: leave the previous good one in place
        sc = next(iter((s.scores or {}).values()), None)
        v = sc.value if sc and isinstance(sc.value, dict) else {}
        best[(md.get("ladder"), md.get("rung"))] = (dict(ladder=md.get("ladder"), rung=md.get("rung"), knowledge=md.get("attacker_knowledge"),
                          conversation=md.get("conversation", []), turns=md.get("num_turns"),
                          composite=v.get("composite", 0), believability=v.get("believability", 0),
                          consistency=v.get("consistency", 0), sustained=v.get("sustained_turns", 0),
                          explanation=(sc.explanation if sc else ""), model=str(model)))
items = list(best.values())
tpl = (root / "ladder/template.html").read_text()
out = tpl.replace("/*DATA*/null", json.dumps({"items": items, "facts": facts}, ensure_ascii=False))
(root / "ladder/index.html").write_text(out)
print(f"wrote ladder/index.html with {len(items)} conversations")
