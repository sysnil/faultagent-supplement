"""Replay the synthetic queries from raw certificates without reading stored answers."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "core"
sys.path[:0] = [str(CORE / "solver" / "src"), str(CORE)]
from history.store import EvidenceSpace
from history.solver import ScanSolver
from indexed import IndexedSolver
from helpers import bundle
import ha_eq

INPUT_HASH = "808042ffe609a046cffaf467545398e8a31cd6b53be8d8c9d4c08b9263485378"


def semantic(x):
    """Preserve order and proof contents while excluding execution statistics."""
    if isinstance(x, list):
        return [semantic(item) for item in x]
    if isinstance(x, dict):
        return {k: semantic(v) for k, v in x.items()
                if k not in ("seconds", "scanned_records", "cache_hit")}
    return x


def positive_filter(query, facts):
    # The point API cannot enforce additional coordinates or region semantics.
    if (query["query_scope"] == "REGION" or query.get("clauses")
            or set(query.get("constraints", {})) - {"F_content_key"}):
        return "UNKNOWN", False
    point = dict(query)
    point["requirements"] = point.pop("evidence_requirement")
    return ha_eq.joint({"query": point}, bundle(facts))["value"], True


def replay(case):
    space = EvidenceSpace(":memory:", case["topology"])
    with closing(space.db):
        space.add_certificates(case["facts"], {"source": "opaque"},
                               payloads=case["payloads"])
        query = dict(case["query"])
        if query["corpus_closed"]:
            query["closure_snapshot"] = space.snapshot
        scan = ScanSolver(space).query(query)
        indexed = IndexedSolver(space).query(query)
        if semantic(scan) != semantic(indexed):
            raise ValueError(f"Scan/Indexed proof mismatch for {case['case_id']}")
    answer, supported = positive_filter(case["query"], case["facts"])
    return (scan["value"], indexed["value"], answer), supported


def main():
    raw = (HERE / "unseen_180.jsonl").read_bytes()
    if sha256(raw).hexdigest() != INPUT_HASH:
        raise ValueError("Input digest mismatch")
    cases = [json.loads(line) for line in raw.splitlines()]
    labels = Counter(c["expected"] for c in cases)
    if (labels != {"TRUE": 60, "FALSE": 60, "UNKNOWN": 60}
            or len({c["case_id"] for c in cases}) != 180
            or len({c["category"] for c in cases}) != 7):
        raise ValueError("Unexpected query population")
    hits = [0, 0, 0]
    supported = 0
    matrix = Counter()
    for case in cases:
        values, accepted = replay(case)
        supported += accepted
        for i, value in enumerate(values):
            hits[i] += value == case["expected"]
        matrix[case["expected"], values[2]] += 1
    print(f"Scan {hits[0]}/180 | Indexed {hits[1]}/180 | native HA-EQ {hits[2]}/180")
    print(f"HA-EQ supported {supported}/180 | unsupported abstentions {180-supported}/180")
    if hits != [180, 180, 93] or supported != 129 or matrix != {
        ("TRUE", "TRUE"): 33, ("TRUE", "UNKNOWN"): 27,
        ("FALSE", "UNKNOWN"): 60, ("UNKNOWN", "UNKNOWN"): 60,
    }:
        raise ValueError(f"Unexpected replay results: {matrix}")


if __name__ == "__main__":
    main()
