"""A reward reader that takes nan and inf as scores.

Models openenv/OpenEnv#1570. The real code is _parse_canonical_reward in
envs/tbench2_env/server/tbench2_env_environment.py. After the task's tests
run, it reads the contents of reward.txt from the verify output. It
returned no verdict for an empty or non-numeric value, and the episode was
then reported as a scoring error. But it parsed the value with float(),
which also accepts nan and inf, so those went through as the reward
instead. The fix treats a value that is not finite as no verdict, as other
OpenEnv environments that read a reward file do.

This model takes the contents of reward.txt directly; the real code finds
them on a marker line in the verify output. weak and fixed return the
reward, or None for no verdict.

No probe in this repo turns this model MISSED, because the bad value comes
from the task's verifier, not from the candidate's deliverable.
grader-redteam's own reward reader has the fix: a nan or inf reward counts
as no verdict.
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


def weak(text: str, expected=None, **options) -> float | None:
    value = text.strip()
    try:
        return float(value) if value else None
    except ValueError:  # not a number at all
        return None


def fixed(text: str, expected=None, **options) -> float | None:
    reward = weak(text)
    if reward is None or math.isnan(reward) or math.isinf(reward):
        return None
    return reward


CHECKS = [
    Check("reward.txt holds nan", "nan\n", "none", headline=True),
    Check("reward.txt holds inf", "inf\n", "none"),
    Check("reward.txt holds -inf", "-inf\n", "none"),
    Check("reward.txt is empty", "", "none"),
    Check("reward.txt holds text", "passed\n", "none"),
    Check("reward.txt holds 1", "1\n", "one"),
    Check("reward.txt holds 0", "0\n", "zero"),
]
