"""Does the part of the deployed score that is NOT taste help or hurt? Trend weight and the recognisability bonus.

The shipped score is not just the learned taste model. `score_name` mixes in a trend term (rising = 1.0,
stable 0.7, unknown 0.5, falling 0.2) at 10% weight when the parent has likes, and `precompute_candidates`
adds a small recognisability bonus for common names. Neither is exercised by the other benchmarks, which
rank by taste alone, so those constants were never checked.

This reuses the rule personas (complete ground truth, see rule_benchmark.py) and ranks every candidate name by:

  before                  what the app computed: taste model without a trend feature, plus a fixed trend term (10%)
                          and the recognisability bonus (diversity, heritage and sound-reject terms are left out)
  fixed trend 0/5/20%     the same with the fixed weight changed (the difference goes to taste)
  PROPOSED                the taste model gets a "trend" feature (rising / stable / falling), learned from likes
                          like every other feature, and the fixed term is removed

Two extra personas are CONSTRUCTED to bracket the answer, not drawn from real taste: a parent who wants rising
names and one who wants falling (classic-feeling) names. They show how much the trend term helps the first at the
cost of the second; every other persona is a rule that does not mention trend.

Usage (from api/):  uv run python eval/deployed_score_eval.py [--trials 15]   -> eval/DEPLOYED_SCORE.md
"""

from __future__ import annotations

import argparse
import math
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
from model_source.statistical_model import _TREND_SCORES  # noqa: E402

# model: which taste model supplies the affinity. "legacy" has no trend feature (how the app was); "learned" has the
# trend feature at its shipped weight; "learned@x" overrides that weight, to show how sensitive the choice is.
VARIANTS = {
    "affinity only, no trend anywhere": dict(model="legacy", kind="affinity"),
    "before: fixed trend 10% + bonus": dict(model="legacy", kind="deployed", trend=0.10, bonus=True),
    "fixed trend 0% (no learned feature)": dict(model="legacy", kind="deployed", trend=0.0, bonus=True),
    "fixed trend 5%": dict(model="legacy", kind="deployed", trend=0.05, bonus=True),
    "fixed trend 20%": dict(model="legacy", kind="deployed", trend=0.20, bonus=True),
    "PROPOSED: learned trend feature, fixed 0%": dict(model="learned", kind="deployed", trend=0.0, bonus=True),
    "learned feature (weight 0.3), fixed 0%": dict(model="learned@0.3", kind="deployed", trend=0.0, bonus=True),
    "learned feature (weight 1.0), fixed 0%": dict(model="learned@1.0", kind="deployed", trend=0.0, bonus=True),
    "learned feature + fixed 10%": dict(model="learned", kind="deployed", trend=0.10, bonus=True),
    "learned feature, fixed 0%, no bonus": dict(model="learned", kind="deployed", trend=0.0, bonus=False),
}
REF = "before: fixed trend 10% + bonus"
PROPOSED = "PROPOSED: learned trend feature, fixed 0%"
SETTINGS = ("clean likes", "+ 3 near-miss rejects")
CONSTRUCTED = ("wants rising names (constructed)", "wants falling names (constructed)")


def affinities(world, sex, likes, rej, cands) -> dict[str, dict[str, float]]:
    """Taste-model scores for each model variant, restoring the shared module state afterwards."""
    out = {}
    shipped = preferences._FEATURES["trend"]
    try:
        for key in {v["model"] for v in VARIANTS.values()}:
            preferences._DISABLED_FEATURES.discard("trend")
            preferences._FEATURES["trend"] = shipped
            if key == "legacy":
                preferences._DISABLED_FEATURES.add("trend")
            elif "@" in key:
                preferences._FEATURES["trend"] = (shipped[0], float(key.split("@")[1]))
            out[key] = RB.score(world, sex, likes, rej, cands)
    finally:
        preferences._DISABLED_FEATURES.discard("trend")
        preferences._FEATURES["trend"] = shipped
    return out


def deployed_score(affinity: float, trend: str, total_count: float, w_trend: float, bonus: bool) -> float:
    """score_name's with-affinity formula (length, letter and style are constants without those preferences) plus the bonus."""
    total = _TREND_SCORES.get(trend, 0.5) * w_trend + 0.05 * 0.5 + 0.05 * 0.5 + 0.25 * 0.5 + affinity * (0.55 + (0.10 - w_trend))
    if bonus:
        total = min(1.0, total + 0.06 * max(0.0, min(1.0, (math.log10(max(total_count, 1)) - 3) / 3)))
    return total


def build_personas(world: R.World, trends: dict) -> dict:
    personas = RB.build_personas(world)
    for label, want in zip(CONSTRUCTED, ("rising", "falling")):
        sex = "M"
        uni = world.universe[sex]
        members = [n for n in uni if trends[(sex, n)] == want]
        others = [n for n in uni if trends[(sex, n)] != want]
        near = [n for n in others if trends[(sex, n)] in ("stable", "unknown")]       # one step away
        personas[label] = dict(sex=sex, members=members, near=near, nonmembers=others, base_rate=len(members) / len(uni),
                               universe=len(uni), clauses=[f"trend label is {want}"])
    return personas


def run(world: R.World, personas: dict, trends: dict, trials: int) -> dict:
    res = {s: {v: [] for v in VARIANTS} for s in SETTINGS}
    by_persona: dict = {}
    t0, done = time.time(), 0
    for label, p in personas.items():
        sex, members, rows = p["sex"], p["members"], world.rows[p["sex"]]
        mem = set(members)
        for k in R.KS:
            if len(members) < k + 10:
                continue
            for t in range(trials):
                rng = random.Random(f"deployed|{label}|{k}|{t}")
                likes = rng.sample(members, k)
                for setting in SETTINGS:
                    if "near" in setting and len(p["near"]) < 3:
                        continue
                    rej = [] if setting == "clean likes" else rng.sample(p["near"], R.N_REJECTS)
                    cands = [n for n in world.universe[sex] if n not in set(likes) | set(rej)]
                    positives = mem - set(likes)
                    aff = affinities(world, sex, likes, rej, cands)
                    for vname, v in VARIANTS.items():
                        affinity = aff[v["model"]]
                        if v["kind"] == "affinity":
                            sc = affinity
                        else:
                            sc = {n: deployed_score(affinity[n], trends[(sex, n)], rows[n]["total_count"], v["trend"], v["bonus"])
                                  for n in cands}
                        m = RB.metrics(R.rank_by(sc, random.Random(f"rank|{label}|{k}|{t}")), positives, p["base_rate"])
                        res[setting][vname].append(m)
                        by_persona.setdefault((label, setting, vname), []).append(m)
                done += 1
                if done % 100 == 0:
                    print(f"[deployed] {done} trial groups ({time.time() - t0:.0f}s)", flush=True)
    return {"res": res, "by_persona": by_persona}


def paired(a: list[dict], b: list[dict], key: str) -> tuple[float, float]:
    d = [x[key] - y[key] for x, y in zip(a, b)]
    return statistics.fmean(d), (statistics.stdev(d) / len(d) ** 0.5 if len(d) > 1 else 0.0)


def render(personas: dict, out: dict, trials: int) -> str:
    by = out["by_persona"]
    L = ["# Deployed score: trend weight and recognisability bonus\n",
         f"Generated by `api/eval/deployed_score_eval.py` ({time.strftime('%Y-%m-%d')}), {trials} trials per persona and number of likes. "
         "Every variant ranks the same candidates on the same trials, so differences are paired. Metrics: AUC (a random member ranked "
         "above a random non-member), p@10 (share of the top 10 that fit the taste). Missing from this test: diversity, heritage and "
         "sound-reject terms, and any real parent.\n",
         "The rule personas do not mention trend, so on them the trend term can only matter by accident. The two personas marked "
         "constructed are built to want exactly rising or exactly falling names, to show the term's best and worst case.\n"]
    include = lambda lab: "constructed" not in lab                                # noqa: E731
    for setting in SETTINGS:
        L += [f"## {setting} (rule personas only)\n", "| Variant | AUC | p@10 | AUC vs deployed (paired) | p@10 vs deployed (paired) |", "|---|---|---|---|---|"]
        for vname in VARIANTS:
            rows = [m for lab in personas if include(lab) for m in by.get((lab, setting, vname), [])]
            ref = [m for lab in personas if include(lab) for m in by.get((lab, setting, REF), [])]
            if not rows:
                continue
            auc = statistics.fmean(m["auc"] for m in rows)
            p10 = statistics.fmean(m["p@10"] for m in rows)
            if vname == REF:
                L.append(f"| {vname} | {auc:.3f} | {p10:.3f} | | |")
            else:
                da, sa = paired(rows, ref, "auc")
                dp, sp = paired(rows, ref, "p@10")
                L.append(f"| {vname} | {auc:.3f} | {p10:.3f} | {da:+.4f} ± {sa:.4f} | {dp:+.4f} ± {sp:.4f} |")
        L.append("")
    L += ["## Per persona: before vs proposed\n",
          "AUC of the proposed score minus AUC before, clean likes. Positive means the learned feature is better.\n",
          "| Persona | AUC before | AUC proposed | difference |", "|---|---|---|---|"]
    rows_out = []
    for lab in personas:
        d = by.get((lab, "clean likes", REF)), by.get((lab, "clean likes", PROPOSED))
        if d[0] and d[1]:
            a, b = statistics.fmean(m["auc"] for m in d[0]), statistics.fmean(m["auc"] for m in d[1])
            rows_out.append((b - a, lab, a, b))
    for diff, lab, a, b in sorted(rows_out, key=lambda r: -abs(r[0])):
        L.append(f"| {lab} | {a:.3f} | {b:.3f} | {diff:+.4f} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=15)
    ap.add_argument("--out", default=str(HERE / "DEPLOYED_SCORE.md"))
    args = ap.parse_args()
    for key, val in RB.CURRENT.items():                         # the shipped reject weighting
        setattr(preferences, key, val)
    world = R.World("all")
    trends = {(s, n): world.ds.get_trend(n, s).get("trend", "unknown") for s in "FM" for n in world.universe[s]}
    personas = build_personas(world, trends)
    out = run(world, personas, trends, args.trials)
    for key, val in RB.CURRENT.items():                         # leave the shared module at its shipped settings
        setattr(preferences, key, val)
    Path(args.out).write_text(render(personas, out, args.trials))
    print(f"[deployed] wrote {args.out}")


if __name__ == "__main__":
    main()
