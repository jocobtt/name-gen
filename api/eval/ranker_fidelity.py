"""How closely does the replay's rebuilt ranker match what the app really ranked?

The replay can only rebuild the taste part of the app's score from history (likes and rejects). The
deployed score also has style, length and letter terms and small bonuses. If the two disagree a lot,
"the rebuilt model beats the app" does not mean "this change would beat the app", so the replay and
promotion gate take the logged deployed score as their reference (replay.DEPLOYED), and this report
says how far the rebuilt model is from it.

Usage (from api/):  uv run python eval/ranker_fidelity.py [--db URL]
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import replay as RP  # noqa: E402


def agreement(deployed: list[tuple[str, float]], rebuilt: dict[str, float], n: int) -> tuple[int, float]:
    """(how many of the deployed top-n the rebuilt ranker also puts in its top-n, Spearman rank correlation).

    `deployed` is the candidate set in the app's order with its logged scores. Correlation is NaN when
    either side is constant.
    """
    from scipy.stats import spearmanr

    names = [a for a, _ in deployed]
    order = {a: i for i, a in enumerate(names)}
    top_rebuilt = sorted(names, key=lambda a: (-rebuilt[a], order[a]))[:n]
    overlap = len(set(names[:n]) & set(top_rebuilt))
    a, b = [s for _, s in deployed], [rebuilt[x] for x in names]
    rho = float("nan") if len(set(a)) < 2 or len(set(b)) < 2 else float(spearmanr(a, b).statistic)
    return overlap, rho


def summarize(rows: list[dict]) -> dict:
    """rows: warm (bool, the parent had reacted before the batch), overlap, n, rho."""
    warm = [r for r in rows if r["warm"]]
    rhos = [r["rho"] for r in warm if r["rho"] == r["rho"]]
    return {"with taste signal": {"batches": len(warm),
                                  "top_n_overlap": statistics.fmean(r["overlap"] / r["n"] for r in warm) if warm else float("nan"),
                                  "spearman": statistics.fmean(rhos) if rhos else float("nan")},
            # no history to rebuild from: the rebuilt model has no opinion, so agreement would be meaningless
            "cold start (not comparable)": {"batches": len(rows) - len(warm), "top_n_overlap": float("nan"), "spearman": float("nan")}}


def render(s: dict) -> str:
    L = ["# Rebuilt ranker vs the deployed ranker\n",
         "Share of the app's shown-size top set that the replay's rebuilt taste model also picks, and rank correlation over the candidate set.\n",
         "| Batches | Count | Top-n overlap | Spearman |", "|---|---|---|---|"]
    for label, v in s.items():
        if v["top_n_overlap"] != v["top_n_overlap"]:
            L.append(f"| {label} | {v['batches']} | n/a | n/a |")
            continue
        L.append(f"| {label} | {v['batches']} | {v['top_n_overlap']:.0%} | {v['spearman']:.2f} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    args = ap.parse_args()
    from sqlmodel import create_engine

    import db as app_db
    import offpolicy as OP
    import run_eval as R

    engine = create_engine(args.db) if args.db else app_db.engine
    batches, events, sex = OP.load_batches(engine)
    if not batches:
        sys.exit("No batches with a logged candidate set found.")
    rebuilt = RP.build_rankers(R.World())[RP.TASTE_ONLY]
    rows = []
    for b in batches:
        likes, rejects = RP.state_at(events.get(b.session_id, []), b.shown_at)
        names = [a for a, _ in b.candidates]
        overlap, rho = agreement(b.candidates, rebuilt(likes, rejects, sex.get(b.session_id, "F"), names), b.n)
        rows.append({"warm": bool(likes or rejects), "overlap": overlap, "n": b.n, "rho": rho})
    print(render(summarize(rows)))


if __name__ == "__main__":
    main()
