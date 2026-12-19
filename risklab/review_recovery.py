"""One authorized synthetic review batch. No external queue or account actions."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from .rule_evidence import fingerprint


METHODS = ("status_only", "dedupe_only", "verified")
RECOVER = ("repeat", "lost_ack", "lost_local_receipt", "damaged_file")
REFUSE = ("changed_policy", "changed_ids", "changed_version",
          "receiver_receipt_mismatch", "receiver_payload_mismatch")
BATCH = "review-1"


def _validate(request):
    if not isinstance(request, dict) or set(request) != {"ids", "policy", "window"}:
        raise ValueError("expected ids, policy and window")
    ids, policy = request["ids"], request["policy"]
    if not isinstance(ids, list) or not all(isinstance(x, str) and x.strip() for x in ids):
        raise ValueError("ids must be an ordered list of nonempty strings")
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate review id")
    if not isinstance(request["window"], str) or not request["window"].strip():
        raise ValueError("missing window")
    if not isinstance(policy, dict) or set(policy) != {"cut", "degree"}:
        raise ValueError("expected a score cut and a degree threshold")
    if any(type(value) is not int for value in policy.values()):
        raise ValueError("thresholds must be integers")


def _payload(request, version=1):
    return json.dumps({"version": version, "request": request},
                      sort_keys=True, separators=(",", ":")).encode()


def _receipt(key, payload):
    # A check against accidental corruption, not a signature.
    return fingerprint([key, payload.decode()]).encode()


def _atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)


class Receiver:
    """Each committed row represents one enqueued batch, keyed at the receiver."""

    def __init__(self, database):
        self.database = database
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS queue "
                       "(key TEXT PRIMARY KEY, payload BLOB NOT NULL, receipt BLOB NOT NULL)")

    def send(self, key, payload, lose_ack=False):
        expected = _receipt(key, payload)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO queue VALUES (?, ?, ?) ON CONFLICT(key) DO NOTHING",
                       (key, payload, expected))
            saved = db.execute("SELECT payload, receipt FROM queue WHERE key=?", (key,)).fetchone()
            if saved != (payload, expected):
                raise ValueError("existing delivery conflicts with request")
        # The transaction has already committed and the connection is closed.
        if lose_ack:
            raise TimeoutError("response lost after commit")
        return expected

    def rows(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute("SELECT key, payload, receipt FROM queue ORDER BY key").fetchall()


def _save(root, payload, receipt):
    _atomic(root / "batch.json", payload)
    _atomic(root / "done", receipt)


def _files(root):
    return tuple(p.read_bytes() if p.exists() else None
                 for p in (root / "batch.json", root / "done"))


def _resume(method, root, receiver, payload):
    if method == "verified":
        # A restart authorizes reconciliation only. Never enqueue on ambiguity.
        receipt = _receipt(BATCH, payload)
        if receiver.rows() != [(BATCH, payload, receipt)]:
            return "blocked"
        if _files(root) == (payload, receipt):
            return "verified"
        _save(root, payload, receipt)
        return "repaired"
    if (root / "done").exists():
        return "skipped"
    key = BATCH if method == "dedupe_only" else "retry-2"
    _save(root, payload, receiver.send(key, payload))
    return "retried"


def _inject(case, root, request):
    if case == "lost_local_receipt":
        (root / "done").unlink()
    elif case == "damaged_file":
        (root / "batch.json").write_bytes(b"{}")
    elif case == "changed_policy":
        policy = dict(request["policy"], cut=request["policy"]["cut"] + 1)
        return _payload(dict(request, policy=policy))
    elif case == "changed_ids":
        ids = request["ids"]
        return _payload(dict(request, ids=ids[1:] if ids else ["new"]))
    elif case == "changed_version":
        return _payload(request, version=2)
    elif case in ("receiver_receipt_mismatch", "receiver_payload_mismatch"):
        with closing(sqlite3.connect(root / "queue.db")) as db, db:
            if case == "receiver_receipt_mismatch":
                db.execute("UPDATE queue SET receipt=?", (b"invalid",))
            else:
                db.execute("UPDATE queue SET payload=?", (b"{}",))
    return _payload(request)


def _trial(root, method, case, request):
    original = _payload(request)
    receiver = Receiver(root / "queue.db")
    try:
        _save(root, original, receiver.send(BATCH, original, lose_ack=case == "lost_ack"))
    except TimeoutError:
        if case != "lost_ack":
            raise
    if receiver.rows() != [(BATCH, original, _receipt(BATCH, original))]:
        raise RuntimeError("initial dispatch not committed")
    target = _inject(case, root, request)
    before = receiver.rows(), _files(root)
    # Reopen from durable state. Measure the result separately from the action.
    receiver = Receiver(root / "queue.db")
    action = _resume(method, root, receiver, target)
    after, files = receiver.rows(), _files(root)
    receipt = _receipt(BATCH, target)
    intact = after == [(BATCH, target, receipt)] and files == (target, receipt)
    blocked = action == "blocked"
    passed = (blocked and before == (after, files)) if case in REFUSE else (not blocked and intact)
    return dict(action=action, effects=len(after), matches_request=intact, passed=passed)


def run_trials(request: dict) -> dict:
    """Run matched fault injections on isolated local copies of one authorized batch."""
    _validate(request)
    trials = {}
    for case in RECOVER + REFUSE:
        trials[case] = {}
        for method in METHODS:
            with TemporaryDirectory() as root:
                trials[case][method] = _trial(Path(root), method, case, request)
    summary = {}
    for method in METHODS:
        rows = [trial[method] for trial in trials.values()]
        summary[method] = dict(
            passed=sum(row["passed"] for row in rows), total=len(rows),
            duplicate_cases=sum(row["effects"] > 1 for row in rows),
            false_successes=sum(not row["passed"] and row["action"] != "blocked" for row in rows),
        )
    return dict(input_sha256=fingerprint(request), items=len(request["ids"]),
                summary=summary, trials=trials)
