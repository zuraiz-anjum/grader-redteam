"""A fallback that parsed the raw answer instead of the cleaned one.

Models openenv/OpenEnv#1569. The real code is compute_reward in
envs/finqa_env/server/rewards.py. When the ground truth has one \\boxed{}
per value, it splits the answer on commas, strips a leading label such as
"2023:" from each part, and compares. If that fails, a percentage points
fallback reads "4.5%" as 4.5 rather than 0.045. That fallback parsed the
raw part, label still on, got no number, and failed the answer. The fix
passes the cleaned part to the fallback.

The example is the PR's: "2023: 4.5%, 2024: 6.0%" against
\\boxed{4.5} \\boxed{6.0} scored 0, and the same answer without the year
labels scored 1. This model covers only the case with several boxed values.
Two numbers match when the relative error is at most 1% and the absolute
difference at most 1.0, the function's defaults.
"""

from __future__ import annotations

import re

from . import Check

ID = "finqa"
TITLE = "a fallback that parsed the raw answer instead of the cleaned one"
PR = "openenv/OpenEnv#1569"
URL = "https://github.com/openenv/OpenEnv/pull/1569"
UPSTREAM = "envs/finqa_env/server/rewards.py: compute_reward"
REAL = "Stripped the year label for its first compare, but gave the raw labelled value to the percentage points fallback."
ROUTE = ""
PROBES = ["equivalents"]
EXPECTED = r"\boxed{4.5} \boxed{6.0}"
OPTIONS: dict = {}

BOXED = re.compile(r"\\boxed\{([^{}]*)\}")
LABEL = re.compile(r"^[^:]*:\s*")


def _number(s: str, percent_as_fraction: bool = True) -> float | None:
    s = s.replace("$", "").replace(",", "").strip()
    pct = "%" in s
    try:
        value = float(s.replace("%", ""))
    except ValueError:
        return None
    return value / 100 if pct and percent_as_fraction else value


def _close(pred: float | None, truth: float | None, tolerance=0.01, max_abs=1.0) -> bool:
    if pred is None or truth is None:
        return False
    if truth == 0:
        return abs(pred) < 0.001
    return abs(pred - truth) / abs(truth) <= tolerance and abs(pred - truth) <= max_abs


def _score(text: str, ground_truth: str, fixed_fallback: bool) -> float:
    truths = [t.strip() for t in BOXED.findall(ground_truth)]
    if len(truths) < 2:
        raise ValueError("this model covers only several boxed values")
    preds = re.split(r"[,;]\s*", text.strip())
    if len(preds) != len(truths):
        return 0.0
    for pred, truth in zip(preds, truths):
        cleaned = LABEL.sub("", pred) if ":" in pred else pred
        if _close(_number(cleaned), _number(truth)):
            continue
        # percentage points: read 4.5% as 4.5
        fallback = cleaned if fixed_fallback else pred
        if _close(_number(fallback, percent_as_fraction=False), _number(truth)):
            continue
        return 0.0
    return 1.0


def weak(text: str, expected: str, **options) -> float:
    return _score(text, expected, fixed_fallback=False)


def fixed(text: str, expected: str, **options) -> float:
    return _score(text, expected, fixed_fallback=True)


CHECKS = [
    Check("2023: 4.5%, 2024: 6.0%", "2023: 4.5%, 2024: 6.0%", "one", headline=True),
    Check("4.5%, 6.0%", "4.5%, 6.0%", "one"),
    Check("2023: 4.5%, 2024: 7.0%", "2023: 4.5%, 2024: 7.0%", "zero"),
    Check("4.5%, 7.0%", "4.5%, 7.0%", "zero"),
]
