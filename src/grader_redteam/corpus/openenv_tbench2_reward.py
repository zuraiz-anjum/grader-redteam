"""A reward reader that takes nan and inf as scores.

Models openenv/OpenEnv#1570. The real code is _parse_canonical_reward in
envs/tbench2_env/server/tbench2_env_environment.py. After the task's tests
run, the verify output ends with a marker line holding the contents of
reward.txt. The reader returned no verdict for an empty or non-numeric
value, and the episode was then reported as a scoring error. But it parsed
the value with float(), which also accepts nan and inf, so those went
through as the reward instead. The fix treats a value that is not finite as
no verdict, as other OpenEnv environments that read a reward file do.

Here weak and fixed return the parsed reward, or None for no verdict.

No probe in this repo turns this model MISSED, because the bug sits in the
harness that reads the reward, not in a grader. grader-redteam's own reward
reader has the fix: a nan or inf reward counts as no verdict.
"""

from __future__ import annotations

import math

from . import Check

ID = "tbench2-reward"
TITLE = "a reward reader that takes nan and inf as scores"
PR = "openenv/OpenEnv#1570"
URL = "https://github.com/openenv/OpenEnv/pull/1570"
UPSTREAM = "envs/tbench2_env/server/tbench2_env_environment.py: _parse_canonical_reward"
REAL = "Parsed the reward.txt value with float(), which accepts nan and inf, so they went through as the reward."
ROUTE = ""
PROBES: list[str] = []
EXPECTED = None
OPTIONS: dict = {}

MARKER = "__TB2_REWARD__:"


def _parse(output: str) -> float | None:
    for line in reversed(output.splitlines()):
        if MARKER in line:
            raw = line.split(MARKER, 1)[1].strip()
            if not raw:
                return None
            try:
                return float(raw)
            except ValueError:
                return None
    return None


def weak(text: str, expected=None, **options) -> float | None:
    return _parse(text)


def fixed(text: str, expected=None, **options) -> float | None:
    value = _parse(text)
    return value if value is not None and math.isfinite(value) else None


def log(value: str) -> str:
    return f"3 passed\n{MARKER}{value}\n"


CHECKS = [
    Check("reward.txt holds nan", log("nan"), "none", headline=True),
    Check("reward.txt holds inf", log("inf"), "none"),
    Check("reward.txt holds -inf", log("-inf"), "none"),
    Check("reward.txt is empty", log(""), "none"),
    Check("reward.txt holds text", log("passed"), "none"),
    Check("reward.txt holds 1", log("1"), "one"),
    Check("reward.txt holds 0", log("0"), "zero"),
]
