"""Tiny pytest plugin: record the outcome of every test node id as JSON."""

import json
import os

_outcomes = {}


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "call":
        _outcomes[nodeid] = report.outcome
    elif report.when == "setup" and report.outcome != "passed":
        _outcomes[nodeid] = "skipped" if report.skipped else "error"
    elif report.when == "teardown" and report.outcome != "passed":
        _outcomes[nodeid] = "error"


def pytest_collectreport(report):
    if report.outcome == "failed":
        _outcomes[report.nodeid] = "error"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("OUTCOMES_JSON", "/logs/verifier/outcomes.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(_outcomes, fh, indent=0, sort_keys=True)
