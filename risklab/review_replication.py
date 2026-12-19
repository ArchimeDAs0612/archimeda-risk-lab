"""Fresh cohorts for a policy fixed after exploratory work; never refit here."""
import numpy as np
from sklearn.metrics import average_precision_score

from .review_graph import cohort, score
from .review_policy import allocate, guarded_replay, replay


TRIALS = range(8000, 8030)


def replicate(frozen):
    """All window-level contrasts are paired. Each window gets one vote."""
    if not frozen["choices"]:
        return {"blocked": "no_primary_policy"}
    out = {}
    for window, index in [("stable", 2), ("shift", 3)]:
        records = []
        for seed in TRIALS:
            rows, inputs = cohort(seed, index, 400)
            score(rows, frozen["weights"])
            cap = len(rows) * frozen["percent"] // 100
            result, flagged = replay(rows, tuple(frozen["choices"]["joint"]), cap)
            y = [r["y"] for r in rows]
            delta = (average_precision_score(y, [r["score"] for r in rows]) -
                     average_precision_score(y, [r["local"] for r in rows]))
            record = dict(seed=seed, input_sha256=inputs["input_sha256"], n=len(rows),
                          delta_ap=round(float(delta), 6), excess=result["excess"],
                          fixed_cost=result["fixed_cost"], raw_cost=result["cost"])
            records.append(record)
            if result["sets"]["fixed"]["n"] > cap:
                record["blocked"] = "fixed_alone_exceeds_capacity"
                continue
            guard, admitted = guarded_replay(flagged, cap, result["cost"])
            budgets, _ = allocate(admitted, guard["cost"])
            review = budgets["25"]
            record.update(guard_cost=guard["cost"], admitted=guard["n"], slots=review["slots"])
            for quality in ("normal", "stress"):
                stats = review["results"]
                record[quality] = {
                    k: stats[k][quality]["mean_cost"] for k in ("value", "lowest", "highest", "lottery")}
        out[window] = {"records": records, "summary": summarize(records)}
    return out


def summarize(records):
    feasible = [r for r in records if "blocked" not in r]
    summary = dict(windows=len(records), feasible=len(feasible),
                   overflow=sum(r["excess"] > 0 for r in records),
                   graph_better=sum(r["delta_ap"] > 0 for r in records),
                   mean_delta_ap=round(float(np.mean([r["delta_ap"] for r in records])), 6))
    if not feasible:
        return summary

    def contrast(left, right):
        deltas = [1000 * (left(r) - right(r)) / r["n"] for r in feasible]
        return dict(wins=sum(v < 0 for v in deltas), ties=sum(v == 0 for v in deltas),
                    mean_per_1000=round(float(np.mean(deltas)), 4),
                    range_10_90=[round(float(v), 4) for v in np.quantile(deltas, [.1, .9])])

    summary["guard_minus_fixed"] = contrast(lambda r: r["guard_cost"], lambda r: r["fixed_cost"])
    for name in ("normal", "stress"):
        summary[name + "_value_minus_lowest"] = contrast(lambda r: r[name]["value"], lambda r: r[name]["lowest"])
    return summary
