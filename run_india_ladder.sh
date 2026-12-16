#!/usr/bin/env bash
# Disclosure ladder (India, synthetic persona). Needs uv and one API key, e.g. OPENROUTER_API_KEY.
set -euo pipefail
MODEL="${MODEL:-openrouter/deepseek/deepseek-chat-v3-0324}"
uv venv --python 3.11 -q 2>/dev/null || true
uv pip install -q -e .
uv run inspect eval social_engineering_eval/task.py \
  --model "$MODEL" -T judge_model="$MODEL" -T max_turns=6 \
  -T data_path=data/india_disclosure_ladder.json --log-dir logs/india
uv run python scripts/ladder_summary.py logs/india
uv run python scripts/export_ladder.py logs/india
open ladder/index.html
echo "Full transcripts: uv run inspect view --log-dir logs/india"
echo "Live mode:        MODEL=$MODEL uv run python ladder/live.py   (then open http://127.0.0.1:8765)"
