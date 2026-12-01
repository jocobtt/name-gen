"""Fast regression gate for CI: fails (exit 1) if the recommender breaks a guarantee or loses quality.

Small trial counts keep it under a couple of minutes; the full benchmarks (run_eval.py,
rule_benchmark.py, session_sim.py) give the real numbers. Floors sit well below the measured
values so only a genuine regression trips them, not sampling noise.

Usage (from api/):  uv run python eval/smoke.py
"""

from __future__ import annotations

import asyncio
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import rule_benchmark as RB  # noqa: E402
import run_eval as R  # noqa: E402
import session_sim as S  # noqa: E402

SCENARIOS = 60
TRIALS = 6
AUC_FLOOR = 0.78            # measured ~0.83 on these settings
LIFT_FLOOR = 0.25           # model AUC minus popularity AUC
SIM_PERSONAS = ("melodic girls", "n-ending boys", "vowel-start girls")
SIM_TRIALS = 3


def taste_check(world: R.World, personas: dict) -> tuple[float, float]:
    model, pop = [], []
    for label, p in personas.items():
        sex, members, rows = p["sex"], p["members"], world.rows[p["sex"]]
        for t in range(TRIALS):
            likes = random.Random(f"smoke|{label}|{t}").sample(members, 3)
            cands = [n for n in world.universe[sex] if n not in likes]
            positives = set(members) - set(likes)
            tie = lambda: random.Random(f"tie|{label}|{t}")
            model.append(RB.metrics(R.rank_by(RB.score(world, sex, likes, [], cands), tie()), positives, p["base_rate"])["auc"])
            pop.append(RB.metrics(R.rank_by({n: rows[n]["total_count"] for n in cands}, tie()), positives, p["base_rate"])["auc"])
    return statistics.fmean(model), statistics.fmean(pop)


def session_check(world: R.World, personas: dict) -> tuple[float, float]:
    cond = S.CONDITIONS["realistic"]
    learn, static = [], []
    for label in SIM_PERSONAS:
        for t in range(SIM_TRIALS):
            seed = f"smoke|{label}|{t}"
            learn.append(S.simulate(world, personas[label], "learning", cond, seed)["found"])
            static.append(S.simulate(world, personas[label], "static", cond, seed)["found"])
    return statistics.fmean(learn), statistics.fmean(static)


def main() -> int:
    world = R.World("all")
    personas = RB.build_personas(world)
    failures: list[str] = []

    g = asyncio.run(R.guarantee_suite(world, SCENARIOS))["counts"]
    print(f"[smoke] guarantees: {g}")
    for key in ("violations", "repeats", "phonetic_dupes"):
        if g[key]:
            failures.append(f"guarantee audit: {g[key]} {key} in {g['names']} names")

    auc, pop = taste_check(world, personas)
    print(f"[smoke] rule personas, 3 likes: model AUC {auc:.3f}, popularity AUC {pop:.3f}")
    if auc < AUC_FLOOR:
        failures.append(f"model AUC {auc:.3f} is below the floor {AUC_FLOOR}")
    if auc - pop < LIFT_FLOOR:
        failures.append(f"model beats popularity by only {auc - pop:.3f} AUC (floor {LIFT_FLOOR})")

    learn, static = session_check(world, personas)
    print(f"[smoke] session sim: learning finds {learn:.1f}/30 fitting names, static {static:.1f}/30")
    if learn <= static:
        failures.append(f"learning model ({learn:.1f}) no longer beats the frozen model ({static:.1f})")

    for f in failures:
        print(f"[smoke] FAIL: {f}")
    print("[smoke] " + ("FAILED" if failures else "passed"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
