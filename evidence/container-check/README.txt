The whole pipeline run inside its container, from a fresh clone of this repository (commit 7de8740), TFACTORY_LLM_MODE=replay, no API key.
Command (PowerShell on Windows with Docker Desktop):  scripts\docker-run.ps1 all
  = tfactory prepare + tfactory run --count 5 + tfactory report, each executed in the `tfactory` image (python:3.12-slim, Linux),
    which starts the task and test containers on the host's Docker daemon through the mounted socket.
Result: exit 0 after 1576 s. The run built the same five tasks and discarded the same two candidates as the committed run; every task folder
(12 files each) is byte-identical to the committed one (line endings ignored), test_lists.json, offline.json and mutation.json are identical,
and the run summary (fail_to_pass, pass_to_pass, nop, oracle, mutation score, diversity) is identical. 0 USD spent.
Full log: container-run.log ("[replay]" lines are steps whose repair prompt quoted pytest output that
differs between machines, answered with the response recorded for the same step).
Limits: tested with Docker Desktop (WSL2) on Windows 11 as the host. The pipeline code itself ran on Linux inside the container, but it
has not been run on a native Linux host or on macOS; scripts/docker-run.sh is the same recipe for those and is untested.
