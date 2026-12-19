"""Budgeted rule selection and retrospective, fixed-slot second opinions."""
import numpy as np

from . import review_oracle
from .rule_evidence import fingerprint

GRID = [(c, d) for c in (*range(800, 4201, 200), 10000) for d in (0, 1, 3, 5, 8)]
RATES = {True: (.96, .92), False: (.67, .68)}  # sensitivity, specificity
BUDGETS = (10, 25, 50)
METHODS = ("lottery", "highest", "lowest", "value")


def vectors(rows):
    return tuple(np.array([r[k] for r in rows]) for k in ("local", "score", "peers", "y"))


def masks(data, pair):
    local, graph, peers, _ = data
    fixed = local >= 3000
    extra = (graph >= pair[0]) & (peers >= pair[1])
    return dict(fixed=fixed, adjustable=extra, overlap=fixed & extra, union=fixed | extra)


def cost(mask, y):
    return int(6 * (~mask & (y == 1)).sum() + (mask & (y == 0)).sum())


def select(rows, capacity):
    """Choose adjustable thresholds with and without the incumbent rule."""
    data = vectors(rows)
    frontier = []
    for pair in GRID:
        flags = masks(data, pair)
        frontier.append(dict(cut=pair[0], degree=pair[1],
                             solo_n=int(flags["adjustable"].sum()), solo_cost=cost(flags["adjustable"], data[3]),
                             union_n=int(flags["union"].sum()), union_cost=cost(flags["union"], data[3])))

    def winner(scope):
        feasible = [r for r in frontier if r[scope + "_n"] <= capacity]
        if not feasible:
            raise ValueError("no feasible candidate")
        top = min(feasible, key=lambda r: (r[scope + "_cost"], r[scope + "_n"], -r["cut"], -r["degree"]))
        return top["cut"], top["degree"]

    chosen = {"solo": winner("solo"), "joint": winner("union")}
    review_oracle.validate_optimum(rows, GRID, capacity, chosen["joint"])
    return chosen, frontier


def replay(rows, pair, capacity):
    data = vectors(rows)
    flags = masks(data, pair)
    y = data[3]
    counts = {}
    for name, mask in flags.items():
        ids = [rows[i]["id"] for i in np.flatnonzero(mask)]
        counts[name] = dict(n=len(ids), positives=int(y[mask].sum()), negatives=int(len(ids) - y[mask].sum()),
                            ids_sha256=fingerprint(sorted(ids)))
    if counts != review_oracle.audit(rows, *pair):
        raise ValueError("independent replay disagrees")
    missed = int(y.sum()) - counts["union"]["positives"]
    receipt = dict(sets=counts, cost=cost(flags["union"], y), missed=missed,
                   fixed_cost=cost(flags["fixed"], y), excess=max(0, counts["union"]["n"] - capacity))
    return receipt, [rows[i] for i in np.flatnonzero(flags["union"])]


def expected_value(row):
    p = row["score"] / 10000
    sensitivity, specificity = RATES[row["clear"]]
    return (1 - p) * specificity - 6 * p * (1 - sensitivity)


def schedule(flagged, method, k):
    """Pure allocator. No access to ground truth or to reviewer outcomes."""
    keys = {"lottery": lambda r: r["lottery"], "highest": lambda r: -r["score"],
            "lowest": lambda r: r["score"], "value": lambda r: -expected_value(r)}
    if type(k) is not int or not 0 <= k <= len(flagged):
        raise ValueError("invalid review budget")
    return sorted(r["id"] for r in sorted(flagged, key=lambda r: (keys[method](r), r["id"]))[:k])


def settle(batch, original_cost, stress):
    """Only clear flagged items. Under stress, trusted evidence becomes unreliable."""
    rescued = leaked = 0
    conditional = float(original_cost)
    for row in batch:
        sensitivity, specificity = RATES[row["clear"] and not stress]
        conditional += 6 * (1 - sensitivity) if row["y"] else -specificity
        released = row["draw"] >= (sensitivity if row["y"] else 1 - specificity)
        rescued += int(released and not row["y"])
        leaked += int(released and row["y"])
    return dict(rescued=rescued, leaked=leaked, mean_cost=round(conditional, 4),
                cost=original_cost - rescued + 6 * leaked)


def allocate(flagged, original_cost):
    lookup = {r["id"]: r for r in flagged}
    if len(lookup) != len(flagged):
        raise ValueError("duplicate flagged item")
    public = [{k: r[k] for k in ("id", "lottery", "clear", "score")} for r in flagged]
    budgets = {}
    for fraction in BUDGETS:
        k = len(public) * fraction // 100
        results = {}
        for method in METHODS:
            ids = schedule(public, method, k)
            batch = [lookup[i] for i in ids]
            results[method] = dict(ids_sha256=fingerprint(ids), normal=settle(batch, original_cost, False),
                                   stress=settle(batch, original_cost, True))
        budgets[str(fraction)] = dict(slots=k, results=results)
    primary = schedule(public, "value", budgets["25"]["slots"])
    return budgets, primary


def admit(flagged, capacity):
    """Exploratory batch guard. Reserve the fixed rule and rank only incremental IDs."""
    fixed = [r for r in flagged if r["local"] >= 3000]
    if len(fixed) > capacity:
        raise ValueError("fixed rule alone exceeds capacity")
    additional = sorted((r for r in flagged if r["local"] < 3000),
                        key=lambda r: (-r["score"], r["id"]))
    return fixed + additional[:capacity - len(fixed)]


def guarded_replay(flagged, capacity, original_cost):
    chosen = admit(flagged, capacity)
    ids = {r["id"] for r in chosen}
    discarded = [r for r in flagged if r["id"] not in ids]
    missed = sum(r["y"] for r in discarded)
    cleared = len(discarded) - missed
    receipt = dict(n=len(chosen), ids_sha256=fingerprint(sorted(ids)),
                   additional_misses=missed, cleared_negatives=cleared,
                   cost=original_cost + 6 * missed - cleared)
    return receipt, chosen
