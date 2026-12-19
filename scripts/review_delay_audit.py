"""Independent replay and delayed-label sensitivity. Read only, JSON on stdout."""
import argparse
from contextlib import closing
import hashlib
from itertools import combinations, product
import json
from math import comb, exp, log1p
from pathlib import Path
import sqlite3

import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits


GRID = tuple(product([*range(800, 4201, 200), 10000], [0, 1, 3, 5, 8]))
WINDOWS = ("train", "select", "stable", "shift")
SNAPSHOT = Path(__file__).resolve().parents[1] / "artifacts/rc1/review-study/result.json"
AS_OF = 13000
LAG = 50
MAX_EXTRA = 3000  # All select labels are pending by this point.


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sigmoid(x):
    return 1 / (1 + exp(-x))


def reconstruct(seed, w):
    """Use the published random tape specification, without importing Lab helpers."""
    rng = np.random.default_rng([seed, w])
    rows, edges = [], []
    for i in range((650, 380, 400, 400)[w]):
        device = f"w{w}d{i}"
        big = rng.uniform() < .23
        rate = .055
        if big:
            rate = .015 if w == 3 else .60
        latent = int(rng.uniform() < rate)
        n = int(rng.integers(7, 17) if big else rng.integers(1, 5))
        for j in range(n):
            key = f"{device}a{j}"
            t = int(rng.integers(100, 3000)) + w * 10000
            x = round(float(rng.standard_normal()), 10)
            marker, label, quality, lottery, review = rng.random(5).tolist()
            m = int(marker < .25)
            y = int(label < sigmoid(1.15*x + .65*m + 2.25*latent - 3.6))
            rows.append({"id": key, "device": device, "t": t, "matures": t+LAG, "signal": x,
                         "marker": m, "y": y, "clear": quality < .55, "lottery": lottery,
                         "draw": review})
            edge = (key, device, t-10, t-10+int(rng.integers(350)))
            edges.extend([edge] * (1 + int(rng.uniform() < .20)))
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE events(id TEXT PRIMARY KEY, device TEXT, t INT)")
        db.execute("CREATE TABLE links(id TEXT, device TEXT, start INT, available INT)")
        db.executemany("INSERT INTO events VALUES(:id,:device,:t)", rows)
        db.executemany("INSERT INTO links VALUES(?,?,?,?)", edges)
        counts = dict(db.execute("""
            SELECT a.id, count(DISTINCT b.id) FROM events a LEFT JOIN links b
            ON a.device=b.device AND a.id<>b.id AND b.start<a.t AND b.available<a.t
            GROUP BY a.id"""))
    for r in rows:
        r["peers"] = counts[r["id"]]
    return rows, digest([rows, edges])


def fit(training):
    result = {}
    for k in (2, 3):
        x = [[r["signal"], r["marker"], log1p(r["peers"])][:k] for r in training]
        lr = LogisticRegression(solver="liblinear", random_state=0, max_iter=500)
        lr.fit(x, [r["y"] for r in training])
        result["local" if k == 2 else "score"] = [
            round(float(v), 10) for v in (lr.intercept_[0], *lr.coef_[0])]
    return result


class Window:
    def __init__(self, rows, models):
        def predict(r, weights):
            features = (1, r["signal"], r["marker"], log1p(r["peers"]))
            return round(10000 * sigmoid(sum(a*b for a, b in zip(features, weights))))
        self.scores = {r["id"]: (predict(r, models["score"]), r["peers"]) for r in rows}
        self.fixed = {r["id"] for r in rows if predict(r, models["local"]) >= 3000}
        self.positive = {r["id"] for r in rows if r["y"]}
        self.capacity = 15 * len(rows) // 100

    def flagged(self, pair):
        cut, degree = pair
        return {k for k, (s, p) in self.scores.items() if s >= cut and p >= degree}

    def replay(self, pair):
        extra = self.flagged(pair) - self.fixed
        union = self.fixed | extra
        check(len(self.fixed) <= self.capacity, "incumbent exceeds capacity")
        top = sorted(extra, key=lambda k: (-self.scores[k][0], k))[:self.capacity-len(self.fixed)]
        admitted = self.fixed.union(top)

        def summarize(ids):
            return {"n": len(ids), "cost": loss(ids, self.positive),
                    "false_positive": len(ids-self.positive), "missed": len(self.positive-ids),
                    "ids_sha256": digest(sorted(ids))}
        return {"raw": summarize(union), "guard": summarize(admitted), "capacity": self.capacity}


def loss(ids, positive):
    return len(ids - positive) + 6 * len(positive - ids)


def tie(pair, ids):
    return len(ids), -pair[0], -pair[1]


def winner(options, positive):
    check(bool(options), "no feasible policy")
    return min(options, key=lambda p: (loss(options[p], positive), tie(p, options[p])))


def frontier(window, stored):
    """Recompute both loss columns using membership sets, not NumPy masks."""
    feasible, table = {}, []
    for pair in GRID:
        solo = window.flagged(pair)
        union = solo | window.fixed
        table.append({"cut": pair[0], "degree": pair[1], "solo_n": len(solo),
                      "solo_cost": loss(solo, window.positive), "union_n": len(union),
                      "union_cost": loss(union, window.positive)})
        if len(union) <= window.capacity:
            feasible[pair] = union
    check(table == stored["frontier"], "selection grid mismatch")
    check(window.capacity == stored["capacity"], "capacity mismatch")
    return feasible


def possible_rivals(options, observed, pending):
    """Worst relative gap over all completions, against the zero-fill winner."""
    check(not observed & pending, "inconsistent labels")
    w = winner(options, observed)
    for p, ids in options.items():
        if p == w:
            continue
        # Only rival-exclusive unknowns can help the rival over w.
        completion = observed | ((ids-options[w]) & pending)
        if (loss(ids, completion), tie(p, ids)) < (loss(options[w], completion), tie(w, options[w])):
            return True
    return False


def minimum_delay(options, positive):
    """Exact smallest hidden-positive set that changes the zero-fill winner."""
    w = winner(options, positive)
    base = loss(options[w], positive)
    challengers = []
    for p, ids in options.items():
        if p == w:
            continue
        gap = loss(ids, positive) - base
        wins_tie = tie(p, ids) < tie(w, options[w])
        need = (gap + 6) // 7 if wins_tie else gap // 7 + 1
        favorable = (options[w] - ids) & positive
        if need <= len(favorable):
            challengers.append((need, gap, tie(p, ids), p, sorted(favorable)))
    if not challengers:
        return None
    k, gap, _, rival, pool = min(challengers)
    # For the minimum k, all k must favor the same rival. Deduplicate overlaps.
    pools = [ids for need, _, _, _, ids in challengers if need == k]
    check(sum(comb(len(ids), k) for ids in pools) <= 500000, "enumeration budget exceeded")
    flips = {subset for ids in pools for subset in combinations(ids, k)}
    return {"k": k, "rival": list(rival), "gap": gap, "pool": len(pool), "witness": pool[:k],
            "flip_sets": len(flips), "uniform_sets": comb(len(positive), k)}


def first_ambiguous(scenario_at, limit=MAX_EXTRA):
    """Pending sets grow with lag. Non-unique winners remain non-unique."""
    lo, hi = -1, limit
    if not scenario_at(hi)["possible_change"]:
        return None
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if scenario_at(mid)["possible_change"]:
            hi = mid
        else:
            lo = mid
    return {"extra": hi, "previous": scenario_at(lo) if lo >= 0 else None,
            "current": scenario_at(hi)}


def pending_at(rows, extra):
    return {r["id"] for r in rows if r["matures"] + extra > AS_OF}


def first_switch(rows, options, positive, scenario_at):
    """Scan changes in zero-filled positives. The selected pair may switch back."""
    target = winner(options, positive)
    # A label available at equality first becomes pending one tick later.
    # Evaluate all simultaneous expirations together, including pending at zero.
    events = {0}
    events.update(AS_OF - r["matures"] + 1 for r in rows if r["id"] in positive)
    for extra in sorted(d for d in events if 0 <= d <= MAX_EXTRA):
        seen = positive - pending_at(rows, extra)
        if winner(options, seen) != target:
            return {"extra": extra, "previous": scenario_at(extra-1) if extra else None,
                    "current": scenario_at(extra)}
    return None


def run_one(stored):
    seed = stored["seed"]
    stamps, data = {}, {}
    for i, name in enumerate(WINDOWS):
        rows, stamp = reconstruct(seed, i)
        check(stamp == stored["inputs"][name]["input_sha256"], f"input mismatch {seed} {name}")
        stamps[name], data[name] = stamp, rows
    weights = fit(data["train"])
    for name, values in weights.items():
        old = stored["frozen"]["weights"][name]
        check(len(old) == len(values) and all(round(abs(a-b), 7) == 0 for a, b in zip(values, old)),
              "fit mismatch")
    contract = stored["frozen"]
    check((contract["fixed"], contract["percent"], contract["false_negative_cost"],
           contract["false_positive_cost"]) == (3000, 15, 6, 1), "unexpected cost or capacity")
    check(max(r["matures"] for r in data["train"]) < min(r["t"] for r in data["select"]),
          "train labels not yet available")
    check(max(r["t"] for r in data["select"]) <= AS_OF < min(r["t"] for r in data["stable"]),
          "as-of must include all selection decisions and no evaluation decisions")
    selection = Window(data["select"], weights)
    positive = selection.positive
    options = frontier(selection, stored["selection"]["15"])
    chosen = winner(options, positive)
    check(list(chosen) == stored["frozen"]["choices"]["joint"], "winner mismatch")
    bound = minimum_delay(options, positive)
    check(bound is not None, "no tipping point in this cohort")
    ids = bound["witness"]

    def scenario(unknown):
        seen = positive - unknown
        p = winner(options, seen)
        return {"pending": len(unknown), "late_positive": len(positive & unknown), "pair": list(p),
                "possible_change": possible_rivals(options, seen, unknown), "n": len(options[p]),
                "full_cost": loss(options[p], positive)}

    def scenario_at(extra):
        return scenario(pending_at(data["select"], extra))

    delays = {str(extra): scenario_at(extra) for extra in (0, 100, 300, 600, 1200)}
    boundary = first_ambiguous(scenario_at)
    switch = first_switch(data["select"], options, positive, scenario_at)
    if switch:
        check(boundary is not None and boundary["extra"] <= switch["extra"],
              "winner changed while certified")
    before, after = scenario(set(ids[:-1])), scenario(set(ids))
    alt = tuple(after["pair"])
    check(tuple(before["pair"]) == chosen and alt != chosen, "invalid witness")
    bound["evidence"] = [{"id": k, "score": selection.scores[k][0], "peers": selection.scores[k][1],
                          "incumbent": k in selection.fixed, "mature_positive": k in positive,
                          "hit_before": k in options[chosen], "hit_after": k in options[alt]} for k in ids]
    bound["costs_if_missing_zero"] = [
        {"late": k, "original": loss(options[chosen], positive-set(ids[:k])),
         "alternative": loss(options[alt], positive-set(ids[:k]))} for k in range(len(ids)+1)]
    windows = {}
    for name in ("stable", "shift"):
        window = Window(data[name], weights)
        base = window.replay(chosen)
        saved = stored["windows"][name]["joint"]
        for label, prior, cost in (("raw", saved["sets"]["union"], saved["cost"]),
                                   ("guard", saved["guard"], saved["guard"]["cost"])):
            x = base[label]
            check((x["n"], x["cost"], x["ids_sha256"]) == (prior["n"], cost, prior["ids_sha256"]),
                  "out of time replay mismatch")
        changed = window.replay(alt)
        windows[name] = {"mature": base, "delayed": changed,
                         "same_guard_ids": base["guard"]["ids_sha256"] == changed["guard"]["ids_sha256"]}
    return {"seed": seed, "inputs": stamps, "fits": weights, "capacity": selection.capacity,
            "accounts": len(selection.scores), "positives": len(positive), "grid": len(GRID),
            "feasible": len(options), "mature": scenario(set()), "common_extra_delay": delays,
            "first_ambiguous": boundary, "first_switch": switch, "minimum": bound,
            "one_fewer": before, "delayed": after, "late_windows": windows}


def analyze(path):
    """Only read the fixed study in this checkout, never an arbitrary CLI path."""
    check(path.absolute() == SNAPSHOT, "expected the bundled review snapshot")
    check(SNAPSHOT.resolve(strict=True) == SNAPSHOT and SNAPSHOT.is_file(),
          "expected a regular snapshot without symbolic links")
    raw = SNAPSHOT.read_bytes()
    data = json.loads(raw)
    check(data["protocol"] == "synthetic-review-v1" and [r["seed"] for r in data["runs"]] == [317, 318, 319],
          "unexpected benchmark")
    with threadpool_limits(limits=1):
        return {"snapshot_sha256": hashlib.sha256(raw).hexdigest(), "as_of": AS_OF,
                "baseline_lag": LAG, "unknown_rule": "count as zero, retain all decisions",
                "results": [run_one(run) for run in data["runs"]]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="artifacts/rc1/review-study/result.json in this checkout")
    print(json.dumps(analyze(parser.parse_args().snapshot), indent=2, allow_nan=False))
