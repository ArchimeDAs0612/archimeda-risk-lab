"""Independent event-set checks for the synthetic review experiment.

Only the selection cohort belongs in validate_optimum. Once the policy is
frozen, audit can also check its actual coverage on a later cohort.
"""
import hashlib
import json


def _integer(value, name, maximum=None):
    # bool compares equal to 0 or 1 but is not a valid count or label here.
    if type(value) is not int or value < 0 or (maximum is not None and value > maximum):
        raise ValueError(f"invalid {name}")


def _candidate(pair):
    if not isinstance(pair, tuple) or len(pair) != 2:
        raise ValueError("expected (cut, degree)")
    _integer(pair[0], "cut", 10000)
    _integer(pair[1], "degree")


def _index(rows):
    if not isinstance(rows, list):
        raise ValueError("expected a list of events")
    fixed, positives, signals = set(), set(), {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("expected an event dictionary")
        event = row.get("id")
        if not isinstance(event, str) or not event.strip() or event in signals:
            raise ValueError("expected unique nonblank event IDs")
        _integer(row.get("local"), "local", 10000)
        _integer(row.get("score"), "score", 10000)
        _integer(row.get("peers"), "peers")
        _integer(row.get("y"), "y", 1)
        if row["local"] >= 3000:
            fixed.add(event)
        if row["y"] == 1:
            positives.add(event)
        signals[event] = row["score"], row["peers"]
    return fixed, positives, signals


def _adjustable(signals, cut, degree):
    return {event for event, (score, peers) in signals.items()
            if score >= cut and peers >= degree}


def audit(rows: list[dict], cut: int, degree: int) -> dict:
    """Recount unique events and fingerprint their membership, including empty sets."""
    _candidate((cut, degree))
    fixed, positives, signals = _index(rows)
    adjustable = _adjustable(signals, cut, degree)

    def summarize(ids):
        payload = json.dumps(sorted(ids), separators=(",", ":")).encode()
        return {
            "n": len(ids),
            "positives": len(ids & positives),
            "negatives": len(ids - positives),
            "ids_sha256": hashlib.sha256(payload).hexdigest(),
        }

    return {
        "fixed": summarize(fixed),
        "adjustable": summarize(adjustable),
        "overlap": summarize(fixed & adjustable),
        "union": summarize(fixed | adjustable),
    }


def validate_optimum(rows: list[dict], grid: list[tuple[int, int]], capacity: int,
                     chosen: tuple[int, int]) -> bool:
    """Verify the exact constrained winner on selection data or raise ValueError.

    A slot is occupied once per event, even when both rules fire. Each missed
    positive costs six units and each reviewed negative costs one unit.
    """
    _integer(capacity, "capacity")
    _candidate(chosen)
    fixed, positives, signals = _index(rows)
    if not signals or not isinstance(grid, list) or not grid:
        raise ValueError("selection requires events and a nonempty grid")

    seen = set()
    feasible = {}
    for pair in grid:
        _candidate(pair)
        if pair in seen:
            raise ValueError("duplicate candidate")
        seen.add(pair)
        cut, degree = pair
        reviewed = fixed | _adjustable(signals, cut, degree)
        if len(reviewed) <= capacity:
            loss = 6 * len(positives - reviewed) + len(reviewed - positives)
            feasible[pair] = (loss, len(reviewed), -cut, -degree)

    if not feasible:
        raise ValueError("no feasible candidate")
    winner = min(feasible, key=feasible.get)
    if chosen != winner:
        raise ValueError(f"expected {winner}, got {chosen}")
    return True
