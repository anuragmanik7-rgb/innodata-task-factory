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

# The agent's change must not be able to alter how the tests are collected or judged. In the whole checkout:
#  - the existing tests and every TRACKED conftest.py, pytest/tox/setup configuration and sitecustomize/usercustomize
#    module are restored to the base commit;
#  - every UNTRACKED file with one of those names (in any directory, ignored or not) is deleted, as is anything
#    untracked under tests/.
# The agent's other changes (the feature itself) are kept.
CONFIG_FILES='(^|/)(conftest\.py|pytest\.ini|\.pytest\.ini|pytest\.toml|\.pytest\.toml|tox\.ini|setup\.cfg|pyproject\.toml|sitecustomize\.py|usercustomize\.py)$'
git checkout -q HEAD -- tests 2>/dev/null || true
git ls-files -z | grep -zE "$CONFIG_FILES" | xargs -0 -r git checkout -q HEAD -- 2>/dev/null || true
git ls-files -z --others | grep -zE "$CONFIG_FILES" | xargs -0 -r rm -f --
git clean -fdxq -- tests 2>/dev/null || true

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
