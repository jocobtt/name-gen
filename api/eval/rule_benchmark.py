"""Rule-based taste benchmark: personas with *complete* ground truth.

The list-based personas in personas.py only name ~20 members, so any other name that fits the taste is
counted as a miss, and "near-miss" rejections can accidentally be genuine fits. Here a taste is a
rule (a conjunction of clauses) over the whole name universe, so every name is definitively a member
or not, and a true near-miss is a non-member that breaks exactly one clause.

Some rules are expressible by the model's own features (syllables, endings, usage arc); others are
not (double letters, "contains k/z/x", vowel-start as a class), so the benchmark isn't only measuring
the model against its own feature set.

Usage (from api/):  uv run python eval/rule_benchmark.py [--trials 20]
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

import numpy as np  # noqa: E402

import preferences  # noqa: E402
import run_eval as R  # noqa: E402
from constraints import count_syllables  # noqa: E402
from preferences import usage_arc  # noqa: E402

VOWELS = "aeiou"


def info(name: str, row: dict | None) -> dict:
    low = name.lower()
    return {
        "syl": count_syllables(name), "last": low[-1], "first": low[0], "len": len(low),
        "arc": usage_arc(row), "c70": (row or {}).get("c70", 0.0), "letters": set(low),
        "double": any(a == b for a, b in zip(low, low[1:])),
    }


# label -> (sex, clauses); a clause is (description, predicate over info())
RULES: dict[str, tuple[str, list[tuple[str, callable]]]] = {
    "melodic girls": ("F", [("3+ syllables", lambda i: i["syl"] >= 3), ("ends in a/e/i/y", lambda i: i["last"] in "aeiy")]),
    "crisp girls": ("F", [("1-2 syllables", lambda i: i["syl"] <= 2), ("ends in a consonant", lambda i: i["last"] not in "aeiouy"),
                          ("5 letters or fewer", lambda i: i["len"] <= 5)]),
    "revival girls": ("F", [("usage arc is revival", lambda i: i["arc"] == "revival"), ("2+ syllables", lambda i: i["syl"] >= 2)]),
    "double-letter girls": ("F", [("has a double letter", lambda i: i["double"])]),
    "vowel-start girls": ("F", [("starts with a vowel", lambda i: i["first"] in VOWELS), ("2+ syllables", lambda i: i["syl"] >= 2)]),
    "k/z/x girls": ("F", [("contains k, z or x", lambda i: bool(i["letters"] & set("kzx")))]),
    "n-ending boys": ("M", [("ends in n", lambda i: i["last"] == "n"), ("1-2 syllables", lambda i: i["syl"] <= 2)]),
    "o-name boys": ("M", [("contains o", lambda i: "o" in i["letters"]), ("exactly 2 syllables", lambda i: i["syl"] == 2)]),
    "rooted long boys": ("M", [("3+ syllables", lambda i: i["syl"] >= 3), ("well used in the 1970s", lambda i: i["c70"] >= 100)]),
    "novel short boys": ("M", [("not in use in early 1970s", lambda i: i["arc"] == "novel"), ("6 letters or fewer", lambda i: i["len"] <= 6)]),
    "vowel-start boys": ("M", [("starts with a vowel", lambda i: i["first"] in VOWELS), ("2+ syllables", lambda i: i["syl"] >= 2)]),
    "double-letter boys": ("M", [("has a double letter", lambda i: i["double"])]),
    "k/z/x boys": ("M", [("contains k, z or x", lambda i: bool(i["letters"] & set("kzx")))]),
}

SETTINGS = ("clean likes", "+ 3 random rejects", "+ 3 near-miss rejects")
CONFIGS = {
    "rejects ignored": dict(_NB_REJECT_WEIGHT=0.0, _KNN_REJECT_WEIGHT=0.0, _NB_REJECT_PRIOR=4.0),
    "current (discounted)": dict(_NB_REJECT_WEIGHT=0.25, _KNN_REJECT_WEIGHT=0.5, _NB_REJECT_PRIOR=12.0),
    "full-strength": dict(_NB_REJECT_WEIGHT=1.0, _KNN_REJECT_WEIGHT=1.0, _NB_REJECT_PRIOR=4.0),
}
CURRENT = dict(CONFIGS["current (discounted)"])


def build_personas(world: R.World) -> dict:
    out = {}
    for label, (sex, clauses) in RULES.items():
        rows = world.rows[sex]
        infos = {n: info(n, rows.get(n)) for n in world.universe[sex]}
        passed = {n: [pred(i) for _, pred in clauses] for n, i in infos.items()}
        members = [n for n, p in passed.items() if all(p)]
        near = [n for n, p in passed.items() if len(p) >= 2 and sum(not x for x in p) == 1]
        nonmembers = [n for n, p in passed.items() if not all(p)]
        base = len(members) / len(infos)
        out[label] = dict(sex=sex, members=members, near=near, nonmembers=nonmembers, base_rate=base,
                          universe=len(infos), clauses=[d for d, _ in clauses])
        print(f"[rules] {label:20} members {len(members):4} ({base:5.1%})  near-misses {len(near)}", flush=True)
    return out


def metrics(ranked: list[str], members: set[str], base_rate: float) -> dict[str, float]:
    hits = [i for i, n in enumerate(ranked) if n in members]
    n_pos, n_neg = len(hits), len(ranked) - len(hits)
    below = sum((len(ranked) - 1 - i) - (n_pos - 1 - j) for j, i in enumerate(hits))   # negatives below each member
    p10 = sum(1 for n in ranked[:10] if n in members) / 10
    return {"auc": below / (n_pos * n_neg), "hit@10": float(any(i < 10 for i in hits)), "p@10": p10, "lift@10": p10 / base_rate}


def score(world: R.World, sex: str, likes: list[str], rejects: list[str], cands: list[str]) -> dict[str, float]:
    m = R.make_model(world, sex, likes, rejects)
    return {n: (1 - preferences._NB_SHARE) * m._knn(n)[0] + preferences._NB_SHARE * m._naive_bayes(n) for n in cands}


def run(world: R.World, personas: dict, trials: int) -> dict:
    # res[setting][method] -> list of metric dicts (aligned across methods = paired trials)
    methods = ["random", "popularity", *CONFIGS]
    res = {s: {m: [] for m in methods} for s in SETTINGS}
    by_persona: dict = {}
    t0, done = time.time(), 0
    for label, p in personas.items():
        sex, members, rows = p["sex"], p["members"], world.rows[p["sex"]]
        mem = set(members)
        for k in R.KS:
            if len(members) < k + 10:
                continue
            for t in range(trials):
                rng = random.Random(f"rule|{label}|{k}|{t}")
                likes = rng.sample(members, k)
                for setting in SETTINGS:
                    if setting == "+ 3 near-miss rejects" and len(p["near"]) < 3:
                        continue
                    rej = [] if setting == "clean likes" else rng.sample(p["near"] if "near" in setting else p["nonmembers"], R.N_REJECTS)
                    cands = [n for n in world.universe[sex] if n not in set(likes) | set(rej)]
                    positives = mem - set(likes)
                    rk = lambda sc: R.rank_by(sc, random.Random(f"rank|{label}|{k}|{t}"))   # same tie-breaks per method
                    res[setting]["random"].append(metrics(rk({n: random.Random(f"{n}{t}").random() for n in cands}), positives, p["base_rate"]))
                    res[setting]["popularity"].append(metrics(rk({n: rows[n]["total_count"] for n in cands}), positives, p["base_rate"]))
                    for cname, cfg in CONFIGS.items():
                        for key, val in cfg.items():
                            setattr(preferences, key, val)
                        m = metrics(rk(score(world, sex, likes, rej, cands)), positives, p["base_rate"])
                        res[setting][cname].append(m)
                        if cname == "current (discounted)":
                            by_persona.setdefault((label, setting), []).append(m)
                done += 1
                if done % 100 == 0:
                    print(f"[rules] {done} trial groups ({time.time() - t0:.0f}s)", flush=True)
    for key, val in CURRENT.items():
        setattr(preferences, key, val)
    return {"res": res, "by_persona": by_persona}


def mean_se(xs: list[float]) -> tuple[float, float]:
    return statistics.fmean(xs), (statistics.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0)


def paired(a: list[dict], b: list[dict], key: str) -> tuple[float, float]:
    return mean_se([x[key] - y[key] for x, y in zip(a, b)])


def render(personas: dict, out: dict, trials: int) -> str:
    L = ["# Rule-based benchmark results\n",
         f"Generated by `api/eval/rule_benchmark.py` ({time.strftime('%Y-%m-%d')}). Ground truth is complete: every name in the "
         f"candidate universe is a member of the taste or not. {len(personas)} rule personas × k ∈ {{2,3,5}} × {trials} trials. "
         "± is the standard error across trials. All methods in a table are scored on the *same* trials, so differences are paired.\n",
         "## Personas\n", "| Persona | Rule | Members | Base rate | Near-misses |", "|---|---|---|---|---|"]
    for label, p in personas.items():
        L.append(f"| {label} | {' AND '.join(p['clauses'])} | {len(p['members'])} | {p['base_rate']:.1%} | {len(p['near']) or 'n/a (single clause)'} |")
    L.append("\nPersonas with a single clause have no near-misses, so the near-miss setting covers fewer personas and its absolute numbers are not comparable to the other settings; compare methods *within* a setting.")
    L.append("\n*Lift@10* = precision of the top 10 divided by the base rate (1.0 = no better than picking at random).\n")

    for setting in SETTINGS:
        L.append(f"## {setting}\n")
        L.append("| Method | AUC | Hit@10 | Precision@10 | Lift@10 |")
        L.append("|---|---|---|---|---|")
        for method, rs in out["res"][setting].items():
            if not rs:
                continue
            cells = [f"{mean_se([r[k] for r in rs])[0]:.3f} ± {mean_se([r[k] for r in rs])[1]:.3f}" for k in ("auc", "hit@10", "p@10", "lift@10")]
            L.append(f"| {method} | " + " | ".join(cells) + " |")
        L.append("")
        if setting != "clean likes":
            r = out["res"][setting]
            L.append("Paired differences (positive = first is better):\n")
            L.append("| Comparison | ΔAUC | ΔPrecision@10 |")
            L.append("|---|---|---|")
            for a, b in (("current (discounted)", "rejects ignored"), ("current (discounted)", "full-strength"), ("full-strength", "rejects ignored")):
                da, sa = paired(r[a], r[b], "auc")
                dp, sp = paired(r[a], r[b], "p@10")
                L.append(f"| {a} − {b} | {da:+.4f} ± {sa:.4f} | {dp:+.4f} ± {sp:.4f} |")
            L.append("")

    L.append("## Per persona: current model, AUC\n")
    L.append("| Persona | " + " | ".join(SETTINGS) + " |")
    L.append("|---|" + "---|" * len(SETTINGS))
    for label in personas:
        cells = []
        for s in SETTINGS:
            rs = out["by_persona"].get((label, s))
            cells.append(f"{mean_se([r['auc'] for r in rs])[0]:.3f}" if rs else "n/a")
        L.append(f"| {label} | " + " | ".join(cells) + " |")
    L.append("\n## Caveats\n")
    L.append("- Rules are still invented by me, and real parents' tastes are fuzzier, inconsistent and multi-dimensional.")
    L.append("- Rules built from attributes the model already encodes (syllables, endings, usage arc) are partly self-referential; the double-letter, k/z/x and vowel-start personas are the fairer probes.")
    L.append("- Rejections here are exact: a non-member is never a genuine fit. Real rejections are noisier.")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--out", default=str(HERE / "RULE_RESULTS.md"))
    args = ap.parse_args()
    world = R.World("all")
    personas = build_personas(world)
    out = run(world, personas, args.trials)
    Path(args.out).write_text(render(personas, out, args.trials))
    print(f"[rules] wrote {args.out}")


if __name__ == "__main__":
    main()
