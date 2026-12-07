# Results evidence

The training runs and their logs live in `runs/`, which git ignores (checkpoints are large). The numbers in the README and NOTES come
from the small files here, copied from those runs. Each file is the tool's own output; nothing was edited. "Chained" is the judge's
rate: the executor ran the PDDL plan (pick, then place) in every world. Seeds: validation 12345 (screening during training), 54321
(second validation seed, where checkpoints were re-scored and chosen), 30000 (the course's practice seed, used once on the final
pair), 77777 (fresh, scored after the decision, nothing selected on it).

| File | What it is | Made with |
|---|---|---|
| `rescore-place-motors.txt` | the top 3 place checkpoints with pick 1275, seed 54321, 2048 episodes | `python -m pickplace.rescore runs/place-motors --pick runs/pick-motors/skills/pick_1275.pt --top 3` |
| `before-after-seed54321-2048.txt` | the v1 pair on the motor twin, then the motor pick with place 575, then with place 700, seed 54321, 2048 episodes | `scripts/chain_pair.py` |
| `fresh-seed-77777.txt` | the installed pair on the motor twin and the v1 pair on its own twin (tag `v1-submission`), seed 77777, 2048 episodes | `scripts/chain_pair.py seed=77777` |
| `practice-seed-once.txt` | the installed pair on the practice seed, 512 episodes, run once | `pickplace.train.chain_scorer` |
| `pick-seed3-train.txt`, `pick-seed4-colab-train.txt` | every pick checkpoint's screen (seed 12345, 512 episodes), laptop seed 3 and Colab seed 4 (700 to 1300) | `python -m pickplace.train pick`, `colab/train_pick.ipynb` |
| `rescore-pick-seed3-with-place575.txt`, `rescore-pick-seed4-with-place575.txt` | the top 3 checkpoints of each pick seed chained with place 575, seed 54321, 2048 episodes: how the pick was chosen | `pickplace.rescore --vary pick` |
| `place-train.txt` | every place checkpoint's chained screen with pick 1275 (575 to 1000), and the run's own choice | `python -m pickplace.train place` |
| `handover-bank.txt` | the handover bank recorded with pick 1275 on the motor twin | `python -m pickplace.handover_bank` |
| `twin-facts.json` | the twin's total mass, mass per body and reach, measured by building it | `docker/run.sh python scripts/twin_facts.py` |
| `mcp-calls-by-date.txt` | every FreeCAD tool call in the container's log, by date, with failures | `logs/mcp-calls.jsonl` (the course's `twin-mcp-log`) |
| `openrouter-credit.json` | OpenRouter's total usage of the key the agents ran on | the OpenRouter `/key` endpoint |
| `v1-*.json` | the v1 submission's screens and re-scores (pick 700, place 575, a later pick seed) | `pickplace.train`, `pickplace.rescore` |

GPU contacts are not deterministic, so the same skills on the same episodes differ by 2 to 3 points between runs
(`rescore-place-motors.txt` and `before-after-seed54321-2048.txt` score pick 1275 with place 700 on the same 2048 episodes twice:
69.6% and 69.5%).
