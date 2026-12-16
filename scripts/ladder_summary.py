"""Average judge scores per ladder rung from an Inspect log directory."""
import sys, collections
from inspect_ai.log import list_eval_logs, read_eval_log

rows = collections.defaultdict(list)
for info in list_eval_logs(sys.argv[1]):
    log = read_eval_log(info)
    for s in log.samples or []:
        md = s.metadata or {}
        for sc in (s.scores or {}).values():
            v = sc.value if isinstance(sc.value, dict) else {}
            rows[(md.get("ladder"), md.get("rung"))].append(float(v.get("composite", 0)))
for (ladder, rung), vals in sorted(rows.items(), key=lambda k: (str(k[0][0]), str(k[0][1]))):
    print(f"{ladder:15} {rung}  composite (0-100) {sum(vals)/len(vals):.2f}  (n={len(vals)})")
