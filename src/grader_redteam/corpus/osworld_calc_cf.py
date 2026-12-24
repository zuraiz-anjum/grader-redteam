"""A regex group tested for None when it is an empty string.

Models xlang-ai/OSWorld#687. The real code is load_xlsx_styles in
desktop_env/evaluators/metrics/utils.py, which compare_table uses to read
conditional formatting. It found absolute references such as $C$1 or
$A$1:$A$4 with re.findall and a pattern whose range end is an optional
group, then tested the single-cell case with:

    if m[2] is None and m[3] is None:

findall gives an empty string for a group that did not match, never None,
so the single-cell branch never ran. A rule that points at one fixed cell,
like A1>$C$1, built the range "C1:" and raised a ValueError out of
compare_table. The fix for this crash tests `not m[2] and not m[3]`. (The
PR also binds each reference's value by name, and the maintainer's PR 753
added one more fix; neither is modelled here.) The model's pattern has the
same four groups as the upstream one, since the bug lives in them.

The example is the PR's: A1:A4 hold 3, 8, 5 and 12, C1 holds 6, and a
result rule A1>$C$1 highlights the same two cells as a Top-2 gold rule. It
raised before the fix and scored 1.0 after. This model reads only rules of
the form <cell><comparison><operand>, where the operand is a number, one
absolute cell, or MAX of an absolute range, and takes the gold as the set
of cells the gold rule highlights.

A sheet is JSON: {"cells": {"A1": 3, ...}, "rule": {"range": "A1:A4", "formula": "A1>$C$1"}}.
"""

from __future__ import annotations

import json
import operator
import re

from . import Check

ID = "calc-cf"
TITLE = "a regex group tested for None when it is an empty string"
PR = "xlang-ai/OSWorld#687"
URL = "https://github.com/xlang-ai/OSWorld/pull/687"
UPSTREAM = "desktop_env/evaluators/metrics/utils.py: load_xlsx_styles, used by compare_table"
REAL = "Tested findall's empty groups with `is None`, so a rule with one fixed cell built the range \"C1:\" and raised."
ROUTE = "It reached main through the maintainer's PR 753, which fixed one more case on top."
PROBES = ["equivalents"]
EXPECTED = {"highlighted": ["A2", "A4"]}
OPTIONS: dict = {}

ABSOLUTE = re.compile(r"\$([A-Z]{1,3})\$(\d+)(?::\$([A-Z]{1,3})\$(\d+))?")
CELL = re.compile(r"^([A-Z]{1,3})(\d+)$")
RULE = re.compile(r"^([A-Z]{1,3})(\d+)(>=|<=|<>|>|<|=)(.+)$")
OPS = {">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le,
       "=": operator.eq, "<>": operator.ne}


def _range(cells: dict, ref: str) -> list:
    start, _, end = ref.partition(":")
    a, b = CELL.match(start), CELL.match(end)
    if not a or not b or a.group(1) != b.group(1):
        raise ValueError(f"{ref} is not a valid coordinate or range")
    col = a.group(1)
    return [cells.get(f"{col}{r}") for r in range(int(a.group(2)), int(b.group(2)) + 1)]


def _absolute_values(cells: dict, formula: str, single) -> list:
    values = []
    for m in ABSOLUTE.findall(formula):
        if single(m):
            values.append(cells.get(m[0] + m[1]))
        else:
            values.append(_range(cells, f"{m[0]}{m[1]}:{m[2]}{m[3]}"))
    return values


def _highlighted(sheet: dict, single) -> list[str]:
    cells, rule = sheet["cells"], sheet["rule"]
    formula = rule["formula"]
    values = _absolute_values(cells, formula, single)
    # put each absolute reference's value in its place, in text order
    slots = iter(range(len(values)))
    body = ABSOLUTE.sub(lambda _: f"@{next(slots)}", formula)
    m = RULE.match(body)
    if not m:
        raise ValueError(f"this model does not read {formula!r}")
    col, row, op, operand = m.groups()
    if operand.startswith("@"):
        bound = values[int(operand[1:])]
    elif operand.startswith("MAX(@") and operand.endswith(")"):
        bound = max(values[int(operand[5:-1])])
    else:
        bound = float(operand)
    first = CELL.match(rule["range"].split(":")[0])
    out = []
    for offset, value in enumerate(_range(cells, rule["range"])):
        here = f"{first.group(1)}{int(first.group(2)) + offset}"
        if value is not None and OPS[op](value, bound):
            out.append(here)
    return out


def _score(text: str, expected: dict, single) -> float:
    try:
        sheet = json.loads(text)
        sheet["cells"], sheet["rule"]["formula"], sheet["rule"]["range"]
    except (ValueError, KeyError, TypeError):
        return 0.0
    return 1.0 if sorted(_highlighted(sheet, single)) == sorted(expected["highlighted"]) else 0.0


def weak(text: str, expected: dict, **options) -> float:
    return _score(text, expected, lambda m: m[2] is None and m[3] is None)


def fixed(text: str, expected: dict, **options) -> float:
    return _score(text, expected, lambda m: not m[2] and not m[3])


def sheet(formula: str, c1: float = 6) -> str:
    cells = {"A1": 3, "A2": 8, "A3": 5, "A4": 12, "C1": c1, "C2": 10}
    return json.dumps({"cells": cells, "rule": {"range": "A1:A4", "formula": formula}}, indent=2) + "\n"


CHECKS = [
    Check("result rule A1>$C$1 with C1 = 6, the gold's two cells", sheet("A1>$C$1"), "one", headline=True),
    Check("result rule A1>$C$1 with C1 = 9, one cell", sheet("A1>$C$1", c1=9), "zero"),
    Check("result rule A1>6", sheet("A1>6"), "one"),
    Check("result rule A1=MAX($A$1:$A$4), one cell", sheet("A1=MAX($A$1:$A$4)"), "zero"),
]
