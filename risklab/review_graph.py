"""Synthetic account-device history. All time comparisons are strict at decision."""
from collections import defaultdict
from typing import NamedTuple

import numpy as np
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from .rule_evidence import fingerprint


class Edge(NamedTuple):
    account: str
    device: str
    occurred: int
    visible: int


def peer_counts(decisions, edges):
    """Count distinct other accounts with a visible edge on this device."""
    by_device = defaultdict(list)
    for edge in edges:
        if edge.visible < edge.occurred:
            raise ValueError("edge visible before occurrence")
        by_device[edge.device].append(edge)
    return [len({e.account for e in by_device[d["device"]]
                 if e.account != d["id"] and e.occurred < d["t"] and e.visible < d["t"]})
            for d in decisions]


def canonical_signal(value):
    """Normalize the normal sampler's platform-dependent tail before any use."""
    return round(float(value), 10)


def cohort(seed, index, devices):
    """Independent time blocks, disjoint entities. Only the last block changes regime."""
    rng = np.random.default_rng([seed, index])
    rows, edges = [], []
    for group in range(devices):
        device = f"w{index}d{group}"
        shared = rng.random() < .23
        risk = (.60 if index < 3 else .015) if shared else .055
        latent = rng.random() < risk
        size = rng.integers(7, 17) if shared else rng.integers(1, 5)
        for user in range(size):
            key = f"{device}a{user}"
            t = index * 10000 + int(rng.integers(100, 3000))
            signal, marker = canonical_signal(rng.normal()), int(rng.random() < .25)
            p = expit(-3.6 + 1.15 * signal + .65 * marker + 2.25 * latent)
            rows.append({"id": key, "device": device, "t": t, "matures": t + 50,
                         "signal": signal, "marker": marker, "y": int(rng.random() < p),
                         "clear": bool(rng.random() < .55), "lottery": float(rng.random()),
                         "draw": float(rng.random())})
            link = Edge(key, device, t - 10, t - 10 + int(rng.integers(0, 350)))
            edges.append(link)
            if rng.random() < .2:
                edges.append(link)
    for row, peers in zip(rows, peer_counts(rows, edges)):
        row["peers"] = peers
    receipt = dict(devices=devices, n=len(rows), positives=sum(r["y"] for r in rows),
                   cold=sum(r["peers"] == 0 for r in rows), edges=len(edges),
                   first=min(r["t"] for r in rows), matured=max(r["matures"] for r in rows),
                   input_sha256=fingerprint([rows, edges]))
    return rows, receipt


def design(rows, graph):
    return np.array([[r["signal"], r["marker"]] + ([np.log1p(r["peers"])] if graph else [])
                     for r in rows])


def train(rows):
    fits = {}
    for graph, name in enumerate(("local", "score")):
        model = LogisticRegression(solver="liblinear", random_state=0, max_iter=500)
        model.fit(design(rows, graph), [r["y"] for r in rows])
        fits[name] = [round(float(x), 10) for x in [model.intercept_[0], *model.coef_[0]]]
    return fits


def score(rows, fits):
    for name, weights in fits.items():
        x = design(rows, name == "score")
        p = expit(weights[0] + np.sum(x * weights[1:], axis=1))
        for row, value in zip(rows, p):
            row[name] = int(np.rint(value * 10000))


def diagnostics(rows, seed, repeats):
    """Paired, device-cluster percentile range. No refitting or reselection."""
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        groups[row["device"]].append(i)
    units = list(groups.values())
    y = np.array([r["y"] for r in rows])
    out, scores = {}, {}
    for model in ("local", "score"):
        p = np.array([r[model] for r in rows]) / 10000
        scores[model] = p
        out[model] = dict(ap=round(float(average_precision_score(y, p)), 6),
                          auc=round(float(roc_auc_score(y, p)), 6),
                          brier=round(float(brier_score_loss(y, p)), 6))
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(repeats):
        idx = np.concatenate([units[i] for i in rng.integers(len(units), size=len(units))])
        if np.unique(y[idx]).size == 2:
            diffs.append(average_precision_score(y[idx], scores["score"][idx]) -
                         average_precision_score(y[idx], scores["local"][idx]))
    if not diffs:
        raise ValueError("no two-class bootstrap samples")
    out["delta_ap"] = round(out["score"]["ap"] - out["local"]["ap"], 6)
    out["paired_range"] = [round(float(v), 6) for v in np.quantile(diffs, [.025, .975])]
    out["valid_draws"] = len(diffs)
    return out
