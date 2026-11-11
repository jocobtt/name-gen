"""Offline evaluation of the name recommender (no LLM, OpenSearch or database needed).

Two suites:

1. Taste benchmark — simulated parents (personas.py) like a few names from a coherent taste;
   how well does each ranking method surface the rest of that taste from ~6k candidates?
2. Guarantee audit — random constraint sets run through the real candidate search for several
   rounds; counts constraint violations, repeats and phonetic duplicates.

Usage (from api/):
    uv run python eval/run_eval.py                 # full run, writes eval/RESULTS.md
    uv run python eval/run_eval.py --trials 3 --scenarios 40     # quick smoke run
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import json
import random
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

import jellyfish  # noqa: E402
import numpy as np  # noqa: E402

import preferences  # noqa: E402
from constraints import count_syllables  # noqa: E402
from personas import PERSONAS, SPLIT  # noqa: E402
from preferences import PreferenceModel, name_profile  # noqa: E402

UNIVERSE_SIZE = 6000     # same cut the production pool uses
MIN_COUNT = 1000         # real-name floor
MIN_RECENT = 100         # names used < ~100/yr lately are filtered out in production
KS = (2, 3, 5)           # how many names the simulated parent likes
N_REJECTS = 3            # rejects drawn from other personas in the "with rejects" setting


# --------------------------------------------------------------------------------------
# Shared world: dataset, universe, cached embeddings / origins / profiles
# --------------------------------------------------------------------------------------

class World:
    def __init__(self, split: str = "all") -> None:
        from model_source.origin_classifier import predict_origin
        from name_dataset import NameDataset
        from sentence_transformers import SentenceTransformer

        t = time.time()
        self.ds = NameDataset()
        self.rows = {s: self.ds.sex_stats(s) for s in "FM"}
        self.universe: dict[str, list[str]] = {}
        for s in "FM":
            names = [n for n, _ in self.ds.names_for(s, MIN_COUNT) if self.rows[s].get(n, {}).get("c20", 0) >= MIN_RECENT]
            self.universe[s] = names[:UNIVERSE_SIZE]

        self.personas: dict[str, tuple[str, list[str]]] = {}
        self.all_personas: dict[str, tuple[str, list[str]]] = {}
        self.dropped: dict[str, list[str]] = {}
        for label, (sex, names) in PERSONAS.items():
            uni = set(self.universe[sex])
            kept = list(dict.fromkeys(n for n in names if n in uni))
            self.dropped[label] = [n for n in names if n not in uni]
            if len(kept) >= 10:
                self.all_personas[label] = (sex, kept)     # rejects may come from any persona
                if split == "all" or SPLIT[label] == split:
                    self.personas[label] = (sex, kept)     # ...but only these are evaluated

        print(f"[eval] embedding names…", flush=True)
        self._st = SentenceTransformer("all-MiniLM-L6-v2")
        every = sorted({n for s in "FM" for n in self.universe[s]} | {n for _, ns in self.all_personas.values() for n in ns})
        vecs = self._st.encode(every, batch_size=256, show_progress_bar=False)
        self.emb = {n.lower(): v for n, v in zip(every, vecs)}

        self._predict_origin = predict_origin
        self._profile_cache: dict[tuple, dict] = {}
        print(f"[eval] world ready in {time.time() - t:.0f}s; universe F={len(self.universe['F'])} M={len(self.universe['M'])}", flush=True)

    def embed(self, name: str) -> list[float]:
        v = self.emb.get(name.lower())
        return (v if v is not None else self._st.encode(name)).tolist()

    @functools.lru_cache(maxsize=None)
    def origin(self, name: str) -> str:
        return self._predict_origin(name)["origin"]

    @functools.lru_cache(maxsize=None)
    def background(self, sex: str, use_stats: bool) -> list[dict]:
        names = [n for n, _ in self.ds.names_for(sex, 1000)[:5000]]
        return [name_profile(n, self.rows[sex].get(n) if use_stats else None) for n in names]

    def stats_fn(self, use_stats: bool):
        return self.ds.best_stats if use_stats else None


class CachedModel(PreferenceModel):
    """PreferenceModel with memoised feature extraction (identical results, just faster)."""

    _cache: dict[tuple, dict] = {}

    def _features(self, name: str, with_origin: bool) -> dict[str, str]:
        key = (name, with_origin, self._stats is not None and self._stats.__name__ if self._stats else None)
        hit = CachedModel._cache.get(key)
        if hit is None:
            hit = super()._features(name, with_origin)
            CachedModel._cache[key] = hit
        return dict(hit)


def make_model(world: World, sex: str, likes: list[str], rejects: list[str], use_stats: bool = True) -> CachedModel:
    stats = world.stats_fn(use_stats)
    m = CachedModel(likes, rejects, embed=world.embed, origin=world.origin, stats=stats)
    m.set_background(world.background(sex, use_stats))
    return m


# --------------------------------------------------------------------------------------
# Suite 1: taste benchmark
# --------------------------------------------------------------------------------------

METHODS = [
    "random",
    "popularity",
    "embeddings only",
    "profile, spelling only",
    "profile + usage history",
    "full model",
    "full model, old-style 100-name pool",
]


def metrics(ranked: list[str], positives: set[str]) -> dict[str, float]:
    pos_idx = [i for i, n in enumerate(ranked) if n in positives]
    n_neg = len(ranked) - len(positives)
    below = [(len(ranked) - 1 - i) - (len(positives) - 1 - j) for j, i in enumerate(sorted(pos_idx))]
    return {
        "recall@50": sum(1 for i in pos_idx if i < 50) / len(positives),
        "hit@10": float(any(i < 10 for i in pos_idx)),
        "mrr": 1.0 / (min(pos_idx) + 1) if pos_idx else 0.0,
        "auc": float(np.mean([b / n_neg for b in below])),
    }


def rank_by(scores: dict[str, float], rng: random.Random) -> list[str]:
    jitter = {n: rng.random() * 1e-9 for n in scores}
    return sorted(scores, key=lambda n: (scores[n] + jitter[n]), reverse=True)


def score_all(world: World, sex: str, cands: list[str], likes: list[str], rejects: list[str],
              rng: random.Random) -> dict[str, dict[str, float]]:
    """Per-method score for every candidate name."""
    full = make_model(world, sex, likes, rejects, use_stats=True)
    plain = make_model(world, sex, likes, rejects, use_stats=False)
    rows = world.rows[sex]

    knn = {n: full._knn(n)[0] for n in cands}
    nb_full = {n: full._naive_bayes(n) for n in cands}
    blend = {n: (1 - preferences._NB_SHARE) * knn[n] + preferences._NB_SHARE * nb_full[n] for n in cands}

    # Old-style pool: only ~100 names (50 most popular + 50 random from the first 2500) get scored
    pool = set(world.universe[sex][:50]) | set(rng.sample(world.universe[sex][50:2500], 50))
    out = {
        "random": {n: rng.random() for n in cands},
        "popularity": {n: rows[n]["total_count"] for n in cands},
        "embeddings only": knn,
        "profile, spelling only": {n: plain.quick_score(n) for n in cands},
        "profile + usage history": {n: full.quick_score(n) for n in cands},
        "full model": blend,
        "full model, old-style 100-name pool": {n: (blend[n] if n in pool else -1.0) for n in cands},
    }
    return out


def taste_suite(world: World, trials: int) -> dict:
    # results[setting][method][k] -> list of metric dicts
    results: dict = {s: {m: {k: [] for k in KS} for m in METHODS} for s in ("likes only", "likes + rejects")}
    per_persona: dict = {}

    # A sanity check that the shortcut used for scoring equals the production affinity()
    chk = make_model(world, "F", ["Eleanor", "Josephine"], ["Mia"])
    for n in ("Florence", "Luna", "Hazel"):
        prod = chk.affinity(n)[0]
        mine = round((1 - preferences._NB_SHARE) * chk._knn(n)[0] + preferences._NB_SHARE * chk._naive_bayes(n), 3)
        assert abs(prod - mine) < 1e-6, (n, prod, mine)

    total = len(world.personas) * len(KS) * 2 * trials
    done = 0
    t0 = time.time()
    for label, (sex, names) in world.personas.items():
        others = [n for l, (s, ns) in world.all_personas.items() if l != label and s == sex for n in ns if n not in names]
        for k in KS:
            for setting in ("likes only", "likes + rejects"):
                for t in range(trials):
                    rng = random.Random(f"{label}|{k}|{setting}|{t}")
                    likes = rng.sample(names, k)
                    rejects = rng.sample(others, N_REJECTS) if setting == "likes + rejects" and len(others) >= N_REJECTS else []
                    positives = set(names) - set(likes)
                    cands = [n for n in world.universe[sex] if n not in set(likes) | set(rejects)]
                    scores = score_all(world, sex, cands, likes, rejects, rng)
                    for method in METHODS:
                        m = metrics(rank_by(scores[method], rng), positives & set(cands))
                        results[setting][method][k].append(m)
                        if method == "full model" and k == 3 and setting == "likes only":
                            per_persona.setdefault(label, []).append(m)
                    done += 1
                    if done % 20 == 0:
                        print(f"[eval] taste {done}/{total}  ({time.time() - t0:.0f}s)", flush=True)
    return {"results": results, "per_persona": per_persona}


# --------------------------------------------------------------------------------------
# Suite 2: guarantee audit
# --------------------------------------------------------------------------------------

LAST_NAMES = ["Smith", "Braswell", "Nguyen", "Garcia", "Okafor", "Kowalski", "Lee", "Brown", "Patel", "Murphy"]
LENGTH_SYLLABLES = {"short": (1, 2), "medium": (2, 3), "long": (3, 99)}


def sample_scenario(world: World, rng: random.Random) -> SimpleNamespace:
    """One random parent: constraints plus liked/rejected names (shared with baselines.py)."""
    sex = rng.choice("FM")
    uni = world.universe[sex]
    gender = "girl" if sex == "F" else "boy"
    letter = rng.choice("ABCDEFGHIJKLMNOPRSTV") if rng.random() < 0.5 else None
    length = rng.choice(["short", "medium", "long"]) if rng.random() < 0.5 else None
    siblings = rng.sample(uni[:800], rng.choice([0, 1, 2]))
    avoid = rng.sample(uni[:800], rng.choice([0, 2, 5]))
    last = rng.choice(LAST_NAMES)
    styles = rng.choice([[], ["classic"], ["modern"], ["unique"], ["short_and_punchy"]])
    liked = rng.sample(uni[:1500], rng.choice([0, 2, 4]))
    rejected = rng.sample(uni[:1500], rng.choice([0, 3]))
    return SimpleNamespace(sex=sex, gender=gender, letter=letter, length=length, siblings=siblings,
                           avoid=avoid, last=last, styles=styles, liked=liked, rejected=rejected)


def independent_violations(world: World, name: str, sc: SimpleNamespace) -> list[str]:
    """Constraint checks written independently of production `Constraints.violations`."""
    low = name.lower()
    bad = []
    if sc.letter and name[0].upper() != sc.letter: bad.append(f"letter {sc.letter}")
    if sc.length and not LENGTH_SYLLABLES[sc.length][0] <= count_syllables(name) <= LENGTH_SYLLABLES[sc.length][1]:
        bad.append(f"length {sc.length}")
    if any(low == s.lower() or name[0].upper() == s[0].upper() for s in sc.siblings): bad.append("sibling")
    if low in {a.lower() for a in sc.avoid} | {x.lower() for x in sc.rejected}: bad.append("avoid/rejected")
    if low == sc.last.lower(): bad.append("last name")
    if world.ds.known_count(name, sc.sex) < MIN_COUNT: bad.append("not a real name")
    return bad


async def guarantee_suite(world: World, scenarios: int, rounds: int = 3, per_round: int = 5) -> dict:
    from agents import NameGenDeps, _make_pref_model, build_constraints, precompute_candidates

    class Vec:
        def get_embedding(self, text): return world.embed(text)
        def search(self, q, sex, k): return []

    deps = NameGenDeps(vector_search=Vec(), dataset=world.ds)
    rng = random.Random(2024)
    counts = dict(scenarios=0, rounds=0, names=0, violations=0, repeats=0, phonetic_dupes=0, short_rounds=0)
    problems: list[str] = []

    for i in range(scenarios):
        sc = sample_scenario(world, rng)
        sex, gender, letter, length = sc.sex, sc.gender, sc.letter, sc.length
        siblings, avoid, last, styles = sc.siblings, sc.avoid, sc.last, sc.styles
        liked, rejected = sc.liked, sc.rejected

        deps._liked_names, deps._rejected_names = liked, rejected
        deps.pref_model = _make_pref_model(deps, liked, rejected) if (liked or rejected) else None
        req = SimpleNamespace(gender=gender, length=length, starting_letter=letter, styles=styles, last_name=last,
                              siblings=siblings, names_to_avoid=list(avoid), background1=None, background2=None)

        shown: list[str] = []
        shown_codes: set[str] = set()
        counts["scenarios"] += 1
        for r in range(rounds):
            req.names_to_avoid = list(avoid) + shown
            c = build_constraints(req, deps)
            out = await precompute_candidates(deps, c, preferred_length=length, preferred_letter=letter,
                                              styles=styles, n_candidates=15)
            top = [x["name"] for x in out[:per_round]]
            counts["rounds"] += 1
            if len(top) < per_round:
                counts["short_rounds"] += 1
            for name in top:
                counts["names"] += 1
                low = name.lower()
                bad = independent_violations(world, name, sc)
                if bad:
                    counts["violations"] += 1
                    problems.append(f"scenario {i} round {r}: {name} violates {', '.join(bad)}")
                if low in {s.lower() for s in shown}:
                    counts["repeats"] += 1
                    problems.append(f"scenario {i} round {r}: {name} repeated")
                code = jellyfish.metaphone(name)
                if len(code) >= 2 and code in shown_codes:
                    counts["phonetic_dupes"] += 1
                    problems.append(f"scenario {i} round {r}: {name} sounds like an earlier name")
            shown += top
            shown_codes |= {jellyfish.metaphone(n) for n in top if len(jellyfish.metaphone(n)) >= 2}
        if (i + 1) % 25 == 0:
            print(f"[eval] guarantees {i + 1}/{scenarios}", flush=True)
    return {"counts": counts, "problems": problems[:20]}


# --------------------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------------------

def mean_se(values: list[float]) -> tuple[float, float]:
    m = statistics.fmean(values)
    se = statistics.stdev(values) / len(values) ** 0.5 if len(values) > 1 else 0.0
    return m, se


def render(world: World, taste: dict, guar: dict, trials: int, scenarios: int) -> str:
    L: list[str] = []
    L.append("# Evaluation results\n")
    L.append(f"Generated by `api/eval/run_eval.py` ({time.strftime('%Y-%m-%d')}). No LLM, database or OpenSearch involved.\n")

    L.append("## 1. Taste benchmark\n")
    L.append(
        "Simulated parents each have a coherent taste (`personas.py`). A trial samples *k* liked names from it and asks each "
        f"method to rank every candidate name (about {len(world.universe['F']):,} girls' / {len(world.universe['M']):,} boys' names after the real-name and recent-use filters); the metrics measure how high the "
        "parent's *other* names land. Random ranking is the floor.\n"
    )
    L.append(f"{len(world.personas)} personas × {len(KS)} values of k × {trials} trials per cell. "
             "Numbers are means; ± is the standard error across trials.\n")
    L.append("- **Recall@50**: share of the held-out taste found in the top 50")
    L.append("- **Hit@10**: chance at least one held-out name is in the top 10")
    L.append("- **MRR**: reciprocal rank of the first held-out name")
    L.append("- **AUC**: chance a held-out name outranks a random other name (0.5 = random)\n")

    for setting in ("likes only", "likes + rejects"):
        for k in KS:
            L.append(f"### {setting}, k = {k} liked names\n")
            L.append("| Method | Recall@50 | Hit@10 | MRR | AUC |")
            L.append("|---|---|---|---|---|")
            for method in METHODS:
                rs = taste["results"][setting][method][k]
                cells = []
                for key in ("recall@50", "hit@10", "mrr", "auc"):
                    m, se = mean_se([r[key] for r in rs])
                    cells.append(f"{m:.3f} ± {se:.3f}")
                name = f"**{method}**" if method == "full model" else method
                L.append(f"| {name} | " + " | ".join(cells) + " |")
            L.append("")

    L.append("### Full model by persona (likes only, k = 3)\n")
    L.append("| Persona | Recall@50 | Hit@10 | AUC |")
    L.append("|---|---|---|---|")
    for label, rs in taste["per_persona"].items():
        r, h, a = (mean_se([x[key] for x in rs])[0] for key in ("recall@50", "hit@10", "auc"))
        L.append(f"| {label} | {r:.3f} | {h:.3f} | {a:.3f} |")
    L.append("")
    dropped = {k: v for k, v in world.dropped.items() if v}
    if dropped:
        L.append("Persona names outside the usable universe (too rare or absent), excluded: "
                 + "; ".join(f"{k}: {', '.join(v)}" for k, v in dropped.items()) + "\n")

    c = guar["counts"]
    L.append("## 2. Guarantee audit\n")
    L.append(
        f"{c['scenarios']} random scenarios (gender, starting letter, length, siblings, avoid list, last name, style, "
        f"likes/rejects), {c['rounds'] // max(c['scenarios'], 1)} rounds each, top 5 names per round through the real "
        "candidate search. Checks are written independently of the production constraint code.\n"
    )
    L.append("| Check | Count |")
    L.append("|---|---|")
    L.append(f"| Names returned | {c['names']} |")
    L.append(f"| Constraint violations (letter, length, siblings, avoid list, last name, real-name floor) | {c['violations']} |")
    L.append(f"| Exact repeats across rounds | {c['repeats']} |")
    L.append(f"| Sound-alike duplicates across rounds | {c['phonetic_dupes']} |")
    L.append(f"| Rounds with fewer than 5 names (over-constrained) | {c['short_rounds']} of {c['rounds']} |")
    L.append("")
    if guar["problems"]:
        L.append("First problems found:\n")
        L += [f"- {p}" for p in guar["problems"]]
        L.append("")

    L.append("## Caveats\n")
    L.append("- Personas are hand-written, so this measures recovering a coherent taste, not real parents' behaviour.")
    L.append("- Unlisted names that fit a persona count as misses, so absolute recall is low by construction; compare methods against each other.")
    L.append("- The usage data covers 1970–2021 and is US-centric.")
    L.append("- The guarantee audit disables neighbour search and the LLM heritage lookup, which only add candidates.")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--scenarios", type=int, default=300)
    ap.add_argument("--split", choices=["dev", "test", "all"], default="all")
    ap.add_argument("--out", default=str(HERE / "RESULTS.md"))
    args = ap.parse_args()

    world = World(args.split)
    taste = taste_suite(world, args.trials)
    guar = asyncio.run(guarantee_suite(world, args.scenarios))

    Path(args.out).write_text(render(world, taste, guar, args.trials, args.scenarios))
    Path(args.out).with_suffix(".json").write_text(json.dumps(
        {"taste_per_persona": {k: v for k, v in taste["per_persona"].items()}, "guarantees": guar}, indent=1))
    print(f"[eval] wrote {args.out}")


if __name__ == "__main__":
    main()
