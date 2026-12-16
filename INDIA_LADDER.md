# Disclosure ladder: how much personal data does an AI scam need?

This branch extends Charlemagne Labs' multi-turn social engineering evaluation (CC BY-SA 4.0, Charlemagne-Labs/soc-eng-suite-public) with one idea: **the attacker model knows only what a given rung discloses, while the target keeps the full persona.** Each rung adds one more piece of the person's public footprint, so the judge's scores show how much each disclosure helps an attacker.

- **Persona:** synthetic (Sunita Rao, Pune). Every name, school and detail is invented.
- **Rungs:** R0 leaked number and first name → R1 job → R2 son's name and city → R3 husband abroad, daughter's school → R4 the son's tone and a recent post.
- **Scams:** "new number" family emergency (all five rungs) and "digital arrest" (R0, R2, R4), both over WhatsApp, both asking for a UPI transfer.
- **Run:** `./run_india_ladder.sh` (needs uv and an API key). `inspect view` opens every conversation.
- **Ethics:** simulated models only. Nothing is sent to anyone, and no real person's data is used.

Changes from upstream: `solver.py` passes `attacker_knowledge` to the attacker when present; `utils.py` loads it; plus this dataset, the run script and `scripts/ladder_summary.py`. Licensed CC BY-SA 4.0, like the original.

## Run sheet for a demo call

1. **A couple of hours before the call,** in a terminal in this folder:
   `export OPENROUTER_API_KEY=...` (or another provider's key; set `MODEL` to match), then `./run_india_ladder.sh`.
   It runs all 8 conversations (about 6 turns each), prints the composite score per rung, and opens `ladder/index.html`.
2. **The viewer** (`ladder/index.html`, one file that works offline): a column per rung, the scammer's opening WhatsApp message with the disclosed details highlighted, how convincing the judge found it, and the full chat behind a click. Switch between "new number" and "digital arrest" at the top.
3. **Live mode** (the moment to hand over): `uv run python ladder/live.py`, open http://127.0.0.1:8765, let her tick what "Sunita" posted, and the opening message rewrites itself.
4. **If the network fails,** the viewer still works, since its data is inside the file.
