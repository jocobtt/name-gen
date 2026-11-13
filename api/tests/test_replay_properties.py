"""Randomised property tests for the replay: invariants that must hold for any log, not just hand-built ones."""
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import replay as RP  # noqa: E402

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
ACTIONS = ["like", "unlike", "reject", "unreject", "reject_reason", "rate"]
NAMES = [f"N{i}" for i in range(8)]


def random_events(rng, n=40):
    return [(T0 + timedelta(seconds=rng.randint(0, 100)), i, rng.choice(ACTIONS), rng.choice(NAMES + [None]))
            for i in range(n)]       # unique ids give a total order, as in the database


def test_auc_bounds_symmetry_and_monotone_invariance():
    for seed in range(300):
        rng = random.Random(seed)
        names = [f"n{i}" for i in range(rng.randint(2, 10))]
        scores = {n: rng.choice([0.0, 0.5, rng.random()]) for n in names}          # includes ties
        k = rng.randint(1, len(names) - 1)
        pos, neg = set(names[:k]), set(names[k:])
        auc = RP.pairwise_auc(scores, pos, neg)
        assert 0 <= auc <= 1
        assert abs(auc + RP.pairwise_auc(scores, neg, pos) - 1) < 1e-12             # swapping classes flips it
        assert RP.pairwise_auc({n: 3 * s + 7 for n, s in scores.items()}, pos, neg) == auc   # only order matters
        assert RP.pairwise_auc({n: 1.0 for n in names}, pos, neg) == 0.5            # no information = chance


def test_state_and_reactions_do_not_depend_on_row_order():
    for seed in range(200):
        rng = random.Random(seed)
        events = random_events(rng)
        when = T0 + timedelta(seconds=rng.randint(0, 100))
        shuffled = events[:]
        rng.shuffle(shuffled)
        assert RP.state_at(events, when) == RP.state_at(shuffled, when)
        assert RP.reactions_after(events, when) == RP.reactions_after(shuffled, when)


def test_no_leakage_between_past_and_future():
    for seed in range(200):
        rng = random.Random(seed)
        events = random_events(rng)
        when = T0 + timedelta(seconds=rng.randint(1, 99))
        past = [e for e in events if e[0] < when]
        future = [e for e in events if e[0] >= when]
        assert RP.state_at(events, when) == RP.state_at(past, when)                  # future never shapes the model input
        assert RP.reactions_after(events, when) == RP.reactions_after(future, when)  # past never shapes the label
        likes, rejects = RP.state_at(events, when)
        assert len(likes) == len(set(likes)) and len(rejects) == len(set(rejects))


def random_session(rng, sid):
    s = RP.SessionLog(sid, "F")
    clock = T0
    s.events.append((clock, 0, "like", "seed"))
    for b in range(rng.randint(1, 4)):
        clock += timedelta(minutes=1)
        names = [f"{sid}b{b}n{k}" for k in range(rng.randint(2, 8))]
        s.batches.append(RP.Batch(f"{sid}b{b}", clock, [(n, r, rng.random()) for r, n in enumerate(names)]))
        for n in names:
            clock += timedelta(seconds=1)
            if rng.random() < 0.8:
                s.events.append((clock, len(s.events), rng.choice(["like", "reject"]), n))
    return s


def test_evaluate_invariants_on_random_logs():
    for seed in range(150):
        rng = random.Random(seed)
        sessions = [random_session(rng, f"s{i}") for i in range(rng.randint(1, 6))]
        liked = lambda s: {e[3] for e in s.events if e[2] == "like"}     # noqa: E731
        truth = {n for s in sessions for n in liked(s)}

        def oracle(l, r, sex, names):
            return {n: float(n in truth) for n in names}

        def anti(l, r, sex, names):
            return {n: float(n not in truth) for n in names}

        out = RP.evaluate(sessions, {"oracle": oracle, "anti": anti})
        st = out["stats"]
        assert st["batches_eligible"] + st["skipped_cold_start"] + st["skipped_no_contrast"] == st["batches_total"]
        for per in out["per_session"].values():
            assert per["oracle"] == 1.0 and per["anti"] == 0.0               # anti = 1 - oracle
            assert 0 <= per["as shown (logged score)"] <= 1

        for s in sessions:                                                    # shuffling shown order changes nothing
            for b in s.batches:
                rng.shuffle(b.names)
        again = RP.evaluate(sessions, {"oracle": oracle, "anti": anti})
        assert {k: v["oracle"] for k, v in again["per_session"].items()} == {k: v["oracle"] for k, v in out["per_session"].items()}


def test_rankers_only_see_names_that_were_shown_and_state_from_before_the_batch():
    for seed in range(60):
        rng = random.Random(seed)
        sessions = [random_session(rng, "s0")]
        seen = []

        def spy(l, r, sex, names):
            seen.append((set(l) | set(r), set(names)))
            return {n: 0.0 for n in names}

        RP.evaluate(sessions, {"spy": spy})
        shown = {n for b in sessions[0].batches for n, _r, _s in b.names}
        for state, names in seen:
            assert names <= shown
            assert not (state & names)          # a name being ranked has not already been reacted to
