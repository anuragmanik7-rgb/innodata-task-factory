#!/bin/bash
# Runs in the verifier container: a clean checkout of the base commit at /app.
# The agent's changes arrive as /tmp/agent.patch. Writes /logs/verifier/reward.txt.

mkdir -p /logs/verifier
cd /app

if [ -s /tmp/agent.patch ]; then
    if ! git apply --whitespace=nowarn /tmp/agent.patch; then
        echo "agent patch does not apply to the base commit"
        echo 0.0 > /logs/verifier/reward.txt
        exit 0
    fi
fi

# The agent's change must not be able to alter how the tests are collected or judged:
# the existing tests, every conftest.py and the pytest configuration are restored from the base commit.
git checkout -q HEAD -- tests 2>/dev/null || true
git ls-files | grep -E '(^|/)(conftest\.py|pytest\.ini|tox\.ini|setup\.cfg|pyproject\.toml)$' \
    | xargs -r git checkout -q HEAD -- 2>/dev/null || true
git clean -fdq -- tests 2>/dev/null || true

# Feature tests are added only at verification time.
cp -r /tests/feature/. /app/

OUTCOMES_JSON=/logs/verifier/outcomes.json PYTHONPATH=/tests \
    python -m pytest -p outcome_plugin -q --no-header -p no:cacheprovider \
    --maxfail=1000000 --continue-on-collection-errors tests > /logs/verifier/pytest.log 2>&1
tail -n 5 /logs/verifier/pytest.log

if [ ! -s /logs/verifier/outcomes.json ]; then
    echo "pytest produced no outcomes (environment crash)"
    exit 1
fi

python /tests/grade.py /logs/verifier/outcomes.json \
    /tests/fail_to_pass.json /tests/pass_to_pass.json /logs/verifier/reward.txt
