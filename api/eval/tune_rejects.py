"""Sweep the reject-weighting knobs of the taste model on the *dev* personas only.

The held-out test personas are never loaded here, so tuning can't overfit to them.
Every config is scored on identical (seeded) trials, so differences are paired, not noise.

Usage (from api/):  uv run python eval/tune_rejects.py [--trials 12]
"""

from __future__ import annotations

import argparse
import itertools
import random
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import preferences  # noqa: E402
import run_eval as R  # noqa: E402

GRID = {
    "_NB_REJECT_WEIGHT": [1.0, 0.5, 0.25, 0.0],
    "_KNN_REJECT_WEIGHT": [1.0, 0.5, 0.0],
    "_NB_REJECT_PRIOR": [4.0, 12.0],
}


def build_trials(world: R.World, trials: int) -> list[dict]:
    """Fixed trial draws shared by every config."""
    out = []
    for label, (sex, names) in world.personas.items():
        others = [n for l, (s, ns) in world.all_personas.items() if l != label and s == sex for n in ns if n not in names]
        for k in R.KS:
            for t in range(trials):
                rng = random.Random(f"tune|{label}|{k}|{t}")
                likes = rng.sample(names, k)
                rejects = rng.sample(others, R.N_REJECTS)
                cands = [n for n in world.universe[sex] if n not in set(likes) | set(rejects)]
                out.append(dict(persona=label, sex=sex, k=k, likes=likes, rejects=rejects, cands=cands,
                                positives=set(names) - set(likes), seed=f"tune|{label}|{k}|{t}|rank"))
    return out


def evaluate(world: R.World, trials: list[dict], with_rejects: bool) -> dict[str, float]:
    ms = []
    for tr in trials:
        rejects = tr["rejects"] if with_rejects else []
        m = R.make_model(world, tr["sex"], tr["likes"], rejects)
        scores = {}
        for n in tr["cands"]:
            scores[n] = (1 - preferences._NB_SHARE) * m._knn(n)[0] + preferences._NB_SHARE * m._naive_bayes(n)
        ms.append(R.metrics(R.rank_by(scores, random.Random(tr["seed"])), tr["positives"] & set(tr["cands"])))
    return {key: statistics.fmean(x[key] for x in ms) for key in ("auc", "hit@10", "recall@50", "mrr")}


HOLDOUT_CONFIGS = {
    "before (full-strength rejects)": dict(_NB_REJECT_WEIGHT=1.0, _KNN_REJECT_WEIGHT=1.0, _NB_REJECT_PRIOR=4.0),
    "after (chosen defaults)": dict(_NB_REJECT_WEIGHT=0.25, _KNN_REJECT_WEIGHT=0.5, _NB_REJECT_PRIOR=12.0),
    "rejects ignored entirely": dict(_NB_REJECT_WEIGHT=0.0, _KNN_REJECT_WEIGHT=0.0, _NB_REJECT_PRIOR=4.0),
}


def holdout(trials_n: int) -> None:
    """Compare the configs on the test personas, which the sweep never saw."""
    world = R.World("test")
    trials = build_trials(world, trials_n)
    print(f"[holdout] {len(trials)} paired trials on test personas: {', '.join(world.personas)}", flush=True)
    likes_only = evaluate(world, trials, with_rejects=False)
    lines = ["# Held-out check (test personas, never used for tuning)\n",
             f"{len(trials)} paired trials (3 liked + 3 rejected names unless noted); personas: {', '.join(world.personas)}.\n",
             "| Config | AUC | Hit@10 | Recall@50 | MRR |", "|---|---|---|---|---|",
             f"| likes only, no rejects given | {likes_only['auc']:.3f} | {likes_only['hit@10']:.3f} | "
             f"{likes_only['recall@50']:.3f} | {likes_only['mrr']:.3f} |"]
    for label, cfg in HOLDOUT_CONFIGS.items():
        for key, val in cfg.items():
            setattr(preferences, key, val)
        res = evaluate(world, trials, with_rejects=True)
        lines.append(f"| {label} | {res['auc']:.3f} | {res['hit@10']:.3f} | {res['recall@50']:.3f} | {res['mrr']:.3f} |")
        print(f"[holdout] {label}: {res}", flush=True)
    (HERE / "HOLDOUT.md").write_text("\n".join(lines) + "\n")
    print("[holdout] wrote eval/HOLDOUT.md")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=12)
    ap.add_argument("--holdout", action="store_true", help="compare configs on the test personas instead of sweeping")
    args = ap.parse_args()
    if args.holdout:
        return holdout(args.trials)

    world = R.World("dev")
    trials = build_trials(world, args.trials)
    print(f"[tune] {len(trials)} paired trials on dev personas: {', '.join(world.personas)}", flush=True)

    ref = evaluate(world, trials, with_rejects=False)
    print(f"[tune] reference — likes only (rejects ignored entirely): {ref}", flush=True)

    rows = []
    keys = list(GRID)
    t0 = time.time()
    for combo in itertools.product(*GRID.values()):
        for key, val in zip(keys, combo):
            setattr(preferences, key, val)
        res = evaluate(world, trials, with_rejects=True)
        rows.append((dict(zip(keys, combo)), res))
        print(f"[tune] {dict(zip(keys, combo))} -> auc {res['auc']:.4f} hit@10 {res['hit@10']:.3f} "
              f"recall@50 {res['recall@50']:.3f}  ({time.time() - t0:.0f}s)", flush=True)

    rows.sort(key=lambda r: r[1]["auc"], reverse=True)
    lines = ["# Reject-weighting sweep (dev personas only)\n",
             f"{len(trials)} paired trials. Reference — likes only, rejects ignored: "
             f"AUC {ref['auc']:.3f}, Hit@10 {ref['hit@10']:.3f}, Recall@50 {ref['recall@50']:.3f}.\n",
             "| NB reject weight | kNN reject weight | NB reject prior | AUC | Hit@10 | Recall@50 | MRR |",
             "|---|---|---|---|---|---|---|"]
    for cfg, res in rows:
        lines.append(f"| {cfg['_NB_REJECT_WEIGHT']} | {cfg['_KNN_REJECT_WEIGHT']} | {cfg['_NB_REJECT_PRIOR']} | "
                     f"{res['auc']:.3f} | {res['hit@10']:.3f} | {res['recall@50']:.3f} | {res['mrr']:.3f} |")
    (HERE / "TUNING.md").write_text("\n".join(lines) + "\n")
    print("[tune] wrote eval/TUNING.md")


if __name__ == "__main__":
    main()
