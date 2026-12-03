"""Compute the Harbor reward from pytest outcomes (stdlib only).

Reward rules (organizer guide):
  * any regression (pass_to_pass) test not passing -> 0.0
  * all feature (fail_to_pass) tests passing        -> 1.0
  * otherwise                                       -> share of feature tests passing
"""

import json
import sys

outcomes_path, f2p_path, p2p_path, reward_path = sys.argv[1:5]

with open(outcomes_path) as fh:
    outcomes = json.load(fh)
with open(f2p_path) as fh:
    f2p = json.load(fh)
with open(p2p_path) as fh:
    p2p = json.load(fh)

regressions = [t for t in p2p if outcomes.get(t) != "passed"]
passed = [t for t in f2p if outcomes.get(t) == "passed"]

if regressions:
    reward = 0.0
elif len(passed) == len(f2p):
    reward = 1.0
else:
    reward = len(passed) / len(f2p)

print(f"feature tests passed: {len(passed)}/{len(f2p)}")
print(f"regression tests failing: {len(regressions)}/{len(p2p)}")
for t in regressions[:20]:
    print(f"  REGRESSION {t} -> {outcomes.get(t, 'missing')}")
for t in f2p:
    if outcomes.get(t) != "passed":
        print(f"  FEATURE-FAIL {t} -> {outcomes.get(t, 'missing')}")
print(f"reward: {reward}")

with open(reward_path, "w") as fh:
    fh.write(f"{reward}\n")
