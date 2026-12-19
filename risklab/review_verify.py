"""Recompute the review study and check a saved result and its rendered page."""
import argparse
import json

from .review_report import render
from .review_study import experiment
from .rule_evidence import fingerprint
from .study_contracts import workspace_path


def _compare(expected, actual, path=()):
    """Compare the full JSON tree, including types, order of runs and vector sizes."""
    location = ".".join(map(str, path)) or "root"
    if type(expected) is not type(actual):
        raise ValueError(f"type mismatch at {location}")
    if isinstance(expected, dict):
        if expected.keys() != actual.keys():
            raise ValueError(f"field mismatch at {location}")
        for key, value in expected.items():
            _compare(value, actual[key], path + (key,))
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            raise ValueError(f"length mismatch at {location}")
        for index, value in enumerate(expected):
            _compare(value, actual[index], path + (index,))
    elif len(path) == 6 and path[0] == "runs" and path[2:4] == ("frozen", "weights"):
        # Match the existing seven-place liblinear check, only for fitted floats.
        if round(abs(expected - actual), 7) != 0:
            raise ValueError(f"coefficient mismatch at {location}")
    elif len(path) == 3 and path[0] == "runs" and path[2] == "freeze_sha256":
        # Each digest binds that platform's own weights and is checked below.
        return
    elif expected != actual:
        raise ValueError(f"value mismatch at {location}")


def verify_snapshot(fresh, saved):
    _compare(fresh, saved)
    for snapshot in (fresh, saved):
        for run in snapshot["runs"]:
            inputs = run["inputs"]
            digest = fingerprint([run["frozen"], inputs["train"], inputs["select"]])
            if digest != run["freeze_sha256"]:
                raise ValueError(f"invalid freeze digest for seed {run['seed']}")


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def verify_directory(directory, fresh):
    result = workspace_path(directory / "result.json")
    page = workspace_path(directory / "index.html")
    saved = json.loads(result.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    verify_snapshot(fresh, saved)
    if render(saved).encode("utf-8") != page.read_bytes():
        raise ValueError("HTML does not match the verified result")
    return fingerprint(saved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", help="study directory containing result.json and index.html")
    directory = workspace_path(parser.parse_args().directory)
    digest = verify_directory(directory, experiment())
    print(json.dumps({"verified": True, "results_sha256": digest}))


if __name__ == "__main__":
    main()
