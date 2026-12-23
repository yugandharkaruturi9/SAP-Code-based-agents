# SPDX-License-Identifier: Apache-2.0
"""Offline, deterministic incident triage using a JSON diagnostic fixture."""
from __future__ import annotations
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any, Protocol


class DiagnosticTool(Protocol):
    """Adapter boundary; implementations must only collect read-only observations."""
    def observe(self) -> dict[str, Any]: ...


class FixtureTool:
    def __init__(self, path: Path):
        self.path = path

    def observe(self) -> dict[str, Any]:
        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid JSON constant: {value}")
        data = json.loads(self.path.read_text(encoding="utf-8"), parse_constant=reject_constant)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        return data


def timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be ISO-8601 text")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("timestamp requires an explicit timezone")
    return result


def triage(tool: DiagnosticTool, as_of: datetime, max_age_seconds: int = 120,
           max_lag_seconds: int = 60) -> dict[str, Any]:
    """Collect evidence, classify conservatively, propose human review; never act."""
    if type(max_age_seconds) is not int or max_age_seconds <= 0:
        raise ValueError("max age must be a positive integer")
    if type(max_lag_seconds) is not int or max_lag_seconds < 0:
        raise ValueError("max lag must be a non-negative integer")
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of requires an explicit timezone")
    data = tool.observe()
    age = (as_of - timestamp(data.get("observed_at"))).total_seconds()
    evidence = []
    def add(field: str, observed: Any, status: str, reason: str) -> None:
        evidence.append({"field": field, "observed": observed, "status": status,
                         "reason": reason})
    add("observation_age_seconds", age,
        "pass" if 0 <= age <= max_age_seconds else "unknown",
        "Within freshness window" if 0 <= age <= max_age_seconds
        else "Stale or future-dated observation; collect fresh diagnostics")

    for field, expected in [
        ("quorum", True),
        ("fencing_ready", True),
        ("role_consistent", True),
        ("primary_reachable", True),
    ]:
        value = data.get(field)
        good = type(value) is bool and value is expected
        bad = type(value) is bool and value is not expected
        add(field, value, "pass" if good else "concern" if bad else "unknown",
            "Expected state observed" if good else "Unexpected state; investigate"
            if bad else "Missing or invalid boolean observation")

    state = data.get("replication_state")
    known = state in ("IN_SYNC", "DEGRADED", "DISCONNECTED")
    add("replication_state", state, "pass" if state == "IN_SYNC" else
        "concern" if known else "unknown",
        "Synthetic replication is in sync" if state == "IN_SYNC" else
        "Replication is not in sync" if known else "Replication state unrecognized or unavailable")
    lag = data.get("lag_seconds")
    valid = type(lag) is int and lag >= 0
    add("lag_seconds", lag, "pass" if valid and lag <= max_lag_seconds else
        "concern" if valid else "unknown",
        "Within configured threshold" if valid and lag <= max_lag_seconds else
        "Exceeds configured threshold" if valid else "Missing or invalid non-negative integer lag")

    statuses = {item["status"] for item in evidence}
    if "unknown" in statuses:
        decision = "INSUFFICIENT_EVIDENCE"
        recommendation = "Collect fresh and complete diagnostics before deciding."
    elif "concern" in statuses:
        decision = "INVESTIGATE"
        recommendation = "Escalate to the on-call operator; investigate listed concerns."
    else:
        decision = "HEALTHY_OBSERVED"
        recommendation = "Continue monitoring; this snapshot does not authorize any action."
    return {"schema_version": 1, "decision": decision, "recommendation": recommendation,
            "thresholds": {"max_age_seconds": max_age_seconds, "max_lag_seconds": max_lag_seconds},
            "evidence": evidence, "approval_gate": {"mode": "advisory_only",
                "human_review_required_before_any_change": True, "execution_allowed": False},
            "disclaimer": "Offline prototype; no production diagnostics or failover performed."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--as-of", required=True, help="ISO-8601 reference time with timezone")
    parser.add_argument("--max-age-seconds", type=int, default=120)
    parser.add_argument("--max-lag-seconds", type=int, default=60)
    args = parser.parse_args(argv)
    try:
        result = triage(FixtureTool(args.fixture), timestamp(args.as_of),
                        args.max_age_seconds, args.max_lag_seconds)
    except (OSError, ValueError, OverflowError) as exc:
        print(json.dumps({"decision": "INVALID_INPUT", "error": str(exc),
                          "approval_gate": {"execution_allowed": False}}))
        return 3
    print(json.dumps(result, indent=2))
    return 0 if result["decision"] == "HEALTHY_OBSERVED" else 2


if __name__ == "__main__":
    sys.exit(main())
