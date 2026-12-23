# Offline SAP HANA HA incident triage

**AI-assisted prototype prepared for repository owner's review.** This isolated
extension is not part of the original SAP CodeJam exercises, not a claim that the
repository owner authored the upstream code or this AI-generated prototype, and
not a production deployment. The upstream project is
[SAP-samples/codejam-code-based-agents](https://github.com/SAP-samples/codejam-code-based-agents),
distributed under the existing Apache-2.0 license. The upstream source and
attribution remain unchanged; the new extension is also Apache-2.0 (see the
repository's LICENSE).

## Problem and workflow

An HA incident investigation can start with inconsistent or incomplete telemetry.
This example demonstrates a small, offline agent-style workflow with explicit
evidence and conservative decisions:

```text
JSON fixture --> read-only DiagnosticTool --> normalize/check facts
             --> classify and recommend --> advisory-only review gate
```

The tool boundary is a Python Protocol; an independent adapter can supply
normalized observations for a future integration. The provided adapter reads only
local JSON. The decision stage is deterministic, not an LLM. No SAP service,
LangGraph runtime, Joule agent, HANA instance, or Pacemaker cluster was used or
tested. No action executor is implemented: the review gate always reports
`execution_allowed: false`, including on healthy results.

### Synthetic fields

| Field | Example | Meaning in this prototype |
| --- | --- | --- |
| observed_at | UTC ISO-8601 timestamp | snapshot freshness |
| quorum | true | declared quorum health |
| fencing_ready | true | declared fencing readiness |
| role_consistent | true | declared role consistency |
| primary_reachable | true | declared primary reachability |
| replication_state | IN_SYNC | normalized state (IN_SYNC, DEGRADED, DISCONNECTED) |
| lag_seconds | 8 | declared non-negative integer lag |

These are an illustrative normalized schema, not the native output of any SAP or
SUSE command. Missing, invalid, stale and future-dated facts fail closed to review.
If any concern is detected and every fact is valid, the outcome is INVESTIGATE.
HEALTHY_OBSERVED means only that the fixture met the configured checks at its
reference time; it cannot prove availability or failover readiness. The defaults
(120 seconds freshness, 60 seconds lag) are illustrative, not production limits
or SLA requirements.

## Run it

From this extension directory, Python 3.12 (standard library only):

```sh
python3 triage.py fixtures/healthy.json --as-of 2026-01-01T00:01:00Z
python3 triage.py fixtures/incident.json --as-of 2026-01-01T00:01:00Z
python3 triage.py fixtures/healthy.json --as-of 2026-01-01T00:03:00Z
python3 -m unittest -v
```

The first command prints HEALTHY_OBSERVED (exit 0); incident prints INVESTIGATE
(exit 2); stale prints INSUFFICIENT_EVIDENCE (exit 2); invalid input prints
INVALID_INPUT (exit 3). All are synthetic. The CLI accepts configurable
`--max-lag-seconds` and `--max-age-seconds`.

## Local test evidence

Executed using Python 3.12.16. Nine unittest cases passed: healthy and incident
CLI cases, stale/future observations, missing and invalid values, lag threshold
boundary, invalid threshold, malformed JSON and missing timestamp. The fixtures
and reproducible tests are included. No other verification or production
outcomes are claimed.

## Suggested owner review steps

- Reproduce the commands and independently verify recommendations.
- Evaluate the schema against your actual monitoring contract (use synthetic
  or appropriately redacted records, not production credentials or data).
- Document personal design decisions, revisions, and independently obtained
  test results separately. Any future integration must first address access,
  trust, freshness, cluster-specific policies and safe operational governance.

Do not use this prototype to direct or automate production failover. It does not
supply fencing, cluster quorum validation, authenticated monitoring, authorization,
audit storage, or an execution path.
