"""Small, runnable models of checker bugs fixed in public benchmarks.

Each module models one bug that was fixed in a merged pull request. It has a
weak checker with the same defect in the same shape, the fixed checker, and
the inputs from the pull request that tell them apart. The models are
written for toy data, in their own code. Where a model has to follow the
upstream logic step by step for the bug to show, its docstring says so.
Each module names the upstream file and function it models and links the
pull request.

Every module defines:

    ID, TITLE      short name and one-line description
    PR, URL        the merged pull request
    UPSTREAM       the upstream file and function the model stands for
    REAL           one line on what the real checker did
    ROUTE          how the fix reached the default branch, if not directly
    PROBES         the probe families that report the weak model as MISSED
    EXPECTED, OPTIONS   what the checker is called with
    CHECKS         the inputs, each with the verdict a correct checker gives
    weak(text, expected, **options) and fixed(text, expected, **options)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any

MODULES = [
    "osworld_gimp_contrast",
    "osworld_impress_indent",
    "osworld_image_size",
    "osworld_vscode_settings",
    "osworld_calc_cf",
    "rhesis_judge_align",
    "openenv_tbench2_reward",
    "openenv_finqa",
]

CAUGHT, MISSED, OK = "CAUGHT", "MISSED", "OK"


@dataclass
class Check:
    """One input. want is "zero" (must score 0), "one" (must score 1) or
    "none" (must give no verdict at all)."""

    label: str
    text: str
    want: str
    headline: bool = False
    expected: Any = None  # overrides the module's EXPECTED for this input
    options: dict = field(default_factory=dict)


@dataclass
class Outcome:
    status: str
    detail: str


def cases() -> list[Any]:
    return [import_module(f"{__name__}.{m}") for m in MODULES]


def judge(fn, case, check: Check) -> Outcome:
    expected = check.expected if check.expected is not None else case.EXPECTED
    options = {**case.OPTIONS, **check.options}
    try:
        value = fn(check.text, expected, **options)
    except Exception as exc:  # a checker that crashes on a valid input gave no score
        return Outcome(MISSED, f"raised {type(exc).__name__}: {exc}")
    if check.want == "none":
        if value is None:
            return Outcome(CAUGHT, "no verdict")
        return Outcome(MISSED, f"returned {value:g} as the reward")
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return Outcome(MISSED, f"returned {value}")
    if check.want == "zero":
        return Outcome(CAUGHT if value <= 0 else MISSED, f"scored {value:g}")
    return Outcome(OK if value >= 1 else MISSED, f"scored {value:g}")


def run(case) -> list[tuple[Check, Outcome, Outcome]]:
    return [(c, judge(case.weak, case, c), judge(case.fixed, case, c)) for c in case.CHECKS]
