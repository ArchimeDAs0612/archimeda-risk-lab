"""Frozen model -> constrained policy -> fixed-slot reviews -> verified handoff."""
import argparse
import json

from threadpoolctl import threadpool_limits

from .review_graph import cohort, diagnostics, score, train
from .review_policy import RATES, allocate, guarded_replay, replay, select
from .review_recovery import run_trials
from .review_replication import replicate
from .rule_evidence import fingerprint
from .study_contracts import workspace_path


SEEDS = (317, 318, 319)
WINDOWS = {"train": 650, "select": 380, "stable": 400, "shift": 400}
PRIMARY = 15
REPEATS = 200


def constraints(rows):
    fixed = sum(r["local"] >= 3000 for r in rows)
    table = {}
    for percent in (12, PRIMARY, 18, 24):
        capacity = len(rows) * percent // 100
        entry = dict(capacity=capacity, fixed=fixed)
        if fixed > capacity:
            entry["blocked"] = "fixed_alone_exceeds_capacity"
        else:
            chosen, frontier = select(rows, capacity)
            entry["choices"] = {k: list(pair) for k, pair in chosen.items()}
            for k, pair in chosen.items():
                receipt, batch = replay(rows, pair, capacity)
                entry[k] = dict(n=len(batch), cost=receipt["cost"], excess=receipt["excess"])
            if percent == PRIMARY:
                entry["frontier"] = frontier
        table[str(percent)] = entry
    return table


def fit_and_freeze(training, selection):
    weights = train(training)
    score(selection, weights)
    table = constraints(selection)
    chosen = table[str(PRIMARY)].get("choices")
    frozen = dict(weights=weights, choices=chosen, percent=PRIMARY, fixed=3000,
                  false_negative_cost=6, false_positive_cost=1)
    return frozen, table


def evaluate(rows, frozen, seed, repeats):
    score(rows, frozen["weights"])
    capacity = len(rows) * frozen["percent"] // 100
    result = dict(capacity=capacity, diagnostics=diagnostics(rows, seed, repeats))
    ids = []
    if frozen["choices"] is None:
        result["blocked"] = "no_feasible_selection"
        return result, ids
    for key, pair in frozen["choices"].items():
        receipt, flagged = replay(rows, tuple(pair), capacity)
        result[key] = receipt
        if receipt["sets"]["fixed"]["n"] > capacity:
            result["blocked"] = "fixed_alone_exceeds_capacity"
            continue
        guard, admitted = guarded_replay(flagged, capacity, receipt["cost"])
        receipt["guard"] = guard
        if key == "joint":
            result["budgets"], ids = allocate(admitted, guard["cost"])
    return result, ids


def run_seed(seed, primary=False):
    cohorts, inputs = {}, {}
    previous = -1
    for i, (name, devices) in enumerate(WINDOWS.items()):
        rows, receipt = cohort(seed, i, devices)
        if receipt["first"] <= previous:
            raise ValueError("previous labels have not matured")
        previous = receipt["matured"]
        cohorts[name], inputs[name] = rows, receipt
    frozen, table = fit_and_freeze(cohorts["train"], cohorts["select"])
    out = dict(seed=seed, inputs=inputs, frozen=frozen, selection=table, windows={},
               freeze_sha256=fingerprint([frozen, inputs["train"], inputs["select"]]))
    for i, name in enumerate(("stable", "shift")):
        result, ids = evaluate(cohorts[name], frozen, [seed, 100 + i], REPEATS)
        out["windows"][name] = result
        if primary and name == "stable" and ids:
            cut, degree = frozen["choices"]["joint"]
            request = dict(policy=dict(cut=cut, degree=degree), ids=ids, window=name)
            out["recovery"] = run_trials(request)
            out["recovery"]["ids_sha256"] = fingerprint(ids)
    return out


def experiment():
    with threadpool_limits(limits=1):
        runs = [run_seed(seed, seed == SEEDS[0]) for seed in SEEDS]
        return dict(protocol="synthetic-review-v1", primary_seed=SEEDS[0],
                    device_bootstrap=REPEATS, rates={"clear": list(RATES[True]), "other": list(RATES[False])},
                    runs=runs, replication=replicate(runs[0]["frozen"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--html")
    args = parser.parse_args()
    path = workspace_path(args.out)
    html = workspace_path(args.html) if args.html else None
    if path.suffix != ".json" or (html and html.suffix != ".html"):
        parser.error("expected .json and optional .html")
    result = experiment()
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if html:
        from .review_report import render
        html.parent.mkdir(parents=True, exist_ok=True)
        html.write_text(render(result), encoding="utf-8")
    print(json.dumps({"protocol": result["protocol"], "results_sha256": fingerprint(result)}))


if __name__ == "__main__":
    main()
