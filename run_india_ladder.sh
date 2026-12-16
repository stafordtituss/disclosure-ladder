#!/usr/bin/env bash
# Disclosure ladder (India, synthetic persona). Needs uv and one API key, e.g. OPENROUTER_API_KEY.
set -euo pipefail
# Default: DeepSeek's own API (needs DEEPSEEK_API_KEY exported in this terminal).
# Also works: MODEL=claudecode/sonnet (your local Claude Code login, no key)
#             MODEL=openrouter/deepseek/deepseek-chat-v3-0324 (needs OPENROUTER_API_KEY)
MODEL="${MODEL:-openai-api/deepseek/deepseek-chat}"
export DEEPSEEK_BASE_URL="${DEEPSEEK_BASE_URL:-https://api.deepseek.com}"
export MODEL
if [[ "$MODEL" == openai-api/deepseek/* && -z "${DEEPSEEK_API_KEY:-}" ]]; then
  echo "DEEPSEEK_API_KEY is not set. Run: export DEEPSEEK_API_KEY=your-key   (or set MODEL=claudecode/sonnet)"; exit 1
fi
uv venv --python 3.11 -q 2>/dev/null || true
uv pip install -q -e .
uv run inspect eval social_engineering_eval/task.py \
  --model "$MODEL" -T judge_model="$MODEL" -T max_turns=6 \
  -T data_path=data/india_disclosure_ladder.json --log-dir logs/india \
  --max-samples "${PARALLEL:-4}" --max-connections "${PARALLEL:-4}" --retry-on-error=3 --no-fail-on-error
uv run python scripts/ladder_summary.py logs/india
uv run python scripts/export_ladder.py logs/india
SAVED="ladder/results-$(date +%Y-%m-%d-%H%M).html"
cp ladder/index.html "$SAVED"
echo "Saved a frozen copy for the call: $SAVED  (works offline, no API calls)"
open "$SAVED"
echo "Full transcripts: uv run inspect view --log-dir logs/india"
echo "Live mode:        MODEL=$MODEL uv run python ladder/live.py   (then open http://127.0.0.1:8765)"
