"""Does the spelling-feature group help, and how much of it, without hurting other tastes?

Rule personas are split into dev (used to choose the feature strength) and test (never used to
choose anything). The list-based personas are a regression check: tastes the spelling features
shouldn't matter for must not get worse.

Usage (from api/):  uv run python eval/spelling_eval.py [--trials 20]
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import preferences  # noqa: E402
import rule_benchmark as RB  # noqa: E402
import run_eval as R  # noqa: E402

RULE_SPLIT = {
    "melodic girls": "dev", "double-letter girls": "dev", "vowel-start girls": "dev", "n-ending boys": "dev",
    "rooted long boys": "dev", "k/z/x boys": "dev", "o-name boys": "dev",
    "crisp girls": "test", "revival girls": "test", "k/z/x girls": "test", "double-letter boys": "test",
    "vowel-start boys": "test", "novel short boys": "test",
}

ALL_SPELLING = set(preferences._SPELLING_FEATURES)
GROUPS = {
    "double letter only": {"double"},
    "per-letter flags only": {f for f in ALL_SPELLING if f.startswith("has_")},
    "shape only (vowel ratio, c/v start/end)": {"vowel_ratio", "first_class", "last_class", "cv_start", "cv_end"},
    "uncommon letters only": {"rare_letters"},
}


def configs() -> dict[str, dict]:
    cfgs = {"no spelling features": dict(scale=0.0, keep=set())}
    for sc in (0.5, 1.0, 1.5, 2.0):
        cfgs[f"all spelling features, scale {sc}"] = dict(scale=sc, keep=ALL_SPELLING)
    for name, keep in GROUPS.items():
        cfgs[f"{name} (scale 1)"] = dict(scale=1.0, keep=keep)
    for sc in (1.0, 1.5, 2.0, 3.0):
        cfgs[f"without per-letter flags, scale {sc}"] = dict(scale=sc, keep=ALL_SPELLING - GROUPS["per-letter flags only"])
    return cfgs


def prior_sweep() -> dict[str, dict]:
    cfgs = {"no spelling features": dict(scale=0.0, keep=set()),
            "all spelling features, scale 1.0, prior 4": dict(scale=1.0, keep=ALL_SPELLING, prior=4.0)}
    for prior, scale in ((8.0, 1.5), (8.0, 2.0), (16.0, 2.0), (16.0, 3.0), (32.0, 3.0)):
        cfgs[f"all spelling features, scale {scale}, prior {prior:g}"] = dict(scale=scale, keep=ALL_SPELLING, prior=prior)
    return cfgs


def apply(cfg: dict) -> None:
    preferences._SPELLING_PRIOR = cfg.get("prior", 4.0)   # configs without "prior" use the pre-shrinkage value
    preferences._SPELLING_SCALE = cfg["scale"]
    preferences._DISABLED_FEATURES = ALL_SPELLING - cfg["keep"]


PRODUCTION = (preferences._SPELLING_PRIOR, preferences._SPELLING_SCALE)   # restored after every run


def reset() -> None:
    preferences._SPELLING_PRIOR, preferences._SPELLING_SCALE = PRODUCTION
    preferences._DISABLED_FEATURES = set()


def mean_se(xs: list[float]) -> tuple[float, float]:
    return statistics.fmean(xs), (statistics.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0)


def rule_suite(world: R.World, trials: int, cfgs: dict) -> dict:
    personas = RB.build_personas(world)
    out = {c: {"dev": [], "test": [], "by_persona": {}} for c in cfgs}
    for label, p in personas.items():
        sex, members = p["sex"], p["members"]
        mem = set(members)
        for k in R.KS:
            for t in range(trials):
                rng = random.Random(f"spell|{label}|{k}|{t}")
                likes = rng.sample(members, k)
                cands = [n for n in world.universe[sex] if n not in likes]
                positives = mem - set(likes)
                for cname, cfg in cfgs.items():
                    apply(cfg)
                    ranked = R.rank_by(RB.score(world, sex, likes, [], cands), random.Random(f"r|{label}|{k}|{t}"))
                    m = RB.metrics(ranked, positives, p["base_rate"])
                    out[cname][RULE_SPLIT[label]].append(m)
                    out[cname]["by_persona"].setdefault(label, []).append(m)
        print(f"[spelling] rule persona done: {label}", flush=True)
    reset()
    return out


def list_suite(world: R.World, trials: int, cfgs: dict) -> dict:
    out = {c: [] for c in cfgs}
    for label, (sex, names) in world.personas.items():
        for k in R.KS:
            for t in range(trials):
                rng = random.Random(f"spelllist|{label}|{k}|{t}")
                likes = rng.sample(names, k)
                cands = [n for n in world.universe[sex] if n not in likes]
                positives = set(names) - set(likes)
                for cname, cfg in cfgs.items():
                    apply(cfg)
                    ranked = R.rank_by(RB.score(world, sex, likes, [], cands), random.Random(f"r|{label}|{k}|{t}"))
                    out[cname].append(R.metrics(ranked, positives & set(cands)))
        print(f"[spelling] list persona done: {label}", flush=True)
    reset()
    return out


def render(rule: dict, lst: dict, trials: int, list_cfgs: list[str]) -> str:
    L = ["# Spelling-feature evaluation\n",
         f"Generated by `api/eval/spelling_eval.py` ({time.strftime('%Y-%m-%d')}). Likes only, k ∈ {{2,3,5}}, {trials} trials per cell; "
         "± is the standard error. Rule personas are split: **dev** was used to choose the feature strength, **test** was not.\n",
         "## Rule personas (complete ground truth)\n",
         "| Config | Dev AUC | Dev P@10 | Test AUC | Test P@10 |", "|---|---|---|---|---|"]
    for c, v in rule.items():
        cells = []
        for split in ("dev", "test"):
            a = mean_se([m["auc"] for m in v[split]])
            p = mean_se([m["p@10"] for m in v[split]])
            cells += [f"{a[0]:.3f} ± {a[1]:.3f}", f"{p[0]:.3f} ± {p[1]:.3f}"]
        L.append(f"| {c} | " + " | ".join(cells) + " |")

    base = "no spelling features"
    L.append("\n### Paired change vs no spelling features (AUC)\n")
    L.append("| Config | Dev ΔAUC | Test ΔAUC |")
    L.append("|---|---|---|")
    for c, v in rule.items():
        if c == base:
            continue
        cells = []
        for split in ("dev", "test"):
            d = mean_se([a["auc"] - b["auc"] for a, b in zip(v[split], rule[base][split])])
            cells.append(f"{d[0]:+.4f} ± {d[1]:.4f}")
        L.append(f"| {c} | " + " | ".join(cells) + " |")

    L.append("\n### Per persona AUC\n")
    cols = [base, next(c for c in rule if c.startswith("all spelling features, scale 1.0"))]
    L.append("| Persona | Split | " + " | ".join(cols) + " | Δ |")
    L.append("|---|---|" + "---|" * (len(cols) + 1))
    for label, split in RULE_SPLIT.items():
        a, b = (mean_se([m["auc"] for m in rule[c]["by_persona"][label]])[0] for c in cols)
        L.append(f"| {label} | {split} | {a:.3f} | {b:.3f} | {b - a:+.3f} |")

    L.append("\n## Regression check: original list personas (16 hand-written tastes, mostly usage / culture based)\n")
    L.append("| Config | AUC | Hit@10 | Recall@50 |")
    L.append("|---|---|---|---|")
    for c in list_cfgs:
        v = lst[c]
        cells = [f"{mean_se([m[k] for m in v])[0]:.3f} ± {mean_se([m[k] for m in v])[1]:.3f}" for k in ("auc", "hit@10", "recall@50")]
        L.append(f"| {c} | " + " | ".join(cells) + " |")
    base_l = lst[base]
    L.append("\nPaired change vs no spelling features:\n")
    L.append("| Config | ΔAUC | ΔHit@10 |")
    L.append("|---|---|---|")
    for c in list_cfgs:
        if c == base:
            continue
        da = mean_se([a["auc"] - b["auc"] for a, b in zip(lst[c], base_l)])
        dh = mean_se([a["hit@10"] - b["hit@10"] for a, b in zip(lst[c], base_l)])
        L.append(f"| {c} | {da[0]:+.4f} ± {da[1]:.4f} | {dh[0]:+.4f} ± {dh[1]:.4f} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--sweep", choices=["strength", "prior"], default="strength")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    args.out = args.out or str(HERE / ("SPELLING.md" if args.sweep == "strength" else "SPELLING_PRIOR.md"))
    world = R.World("all")
    cfgs = configs() if args.sweep == "strength" else prior_sweep()
    rule = rule_suite(world, args.trials, cfgs)
    list_cfgs = (["no spelling features", "all spelling features, scale 0.5", "all spelling features, scale 1.0",
                  "all spelling features, scale 2.0", "without per-letter flags, scale 1.0",
                  "without per-letter flags, scale 1.5", "without per-letter flags, scale 2.0",
                  "without per-letter flags, scale 3.0"] if args.sweep == "strength" else list(cfgs))
    lst = list_suite(world, args.trials, {c: cfgs[c] for c in list_cfgs})
    Path(args.out).write_text(render(rule, lst, args.trials, list_cfgs))
    print(f"[spelling] wrote {args.out}")


if __name__ == "__main__":
    main()
