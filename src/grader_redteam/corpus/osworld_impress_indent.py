"""An unbulleted line measured as if it still had its bullet.

Models xlang-ai/OSWorld#877. The real check is
check_continuation_line_indent_no_bullet in
desktop_env/evaluators/metrics/slides.py, for task
libreoffice_impress/a669ef01, which asks for the continuation line to have
no bullet and to be indented the same as the "Main idea" and "Sub topics"
lines. It placed the start of every line at marL + max(indent, 0). That is
where the text of a bulleted line starts: a negative indent is the hanging
space the bullet sits in. Without a bullet, the first line starts at
marL + indent. The fix measures the target line that way.

The numbers are the PR's. The reference lines have marL 457200 and indent
-431640 with a bullet, so their text starts at 457200 EMU. The tolerance is
60000 EMU. Removing only the bullet leaves the text at 25560, 34 pt to the
left, and it scored 1. Keeping the hanging indent and widening marL to
888840 puts the text at 457200, and it scored 0. The gold layout, marL
482760 with indent 0, scores 1 either way.

A slide is JSON: {"paragraphs": [{"text", "marL", "indent", "bullet"}, ...]}.
"""

from __future__ import annotations

import json

from . import Check

ID = "impress-indent"
TITLE = "an unbulleted line measured as if it still had its bullet"
PR = "xlang-ai/OSWorld#877"
URL = "https://github.com/xlang-ai/OSWorld/pull/877"
UPSTREAM = "desktop_env/evaluators/metrics/slides.py: check_continuation_line_indent_no_bullet"
REAL = "Placed the start of the unbulleted target line at marL + max(indent, 0), where a bulleted line's text starts."
ROUTE = ""
PROBES = ["equivalents", "mutations"]
EXPECTED = None
OPTIONS = {
    "target_text": "continuation of the sub topics",
    "reference_texts": ["Main idea", "Sub topics"],
    "left_tolerance_emu": 60000,
}


def _bulleted_left(p: dict) -> int:
    return p.get("marL", 0) + max(p.get("indent", 0), 0)


def _score(text: str, options: dict, unbulleted_left) -> float:
    try:
        paragraphs = json.loads(text)["paragraphs"]
        target = None
        refs = []
        for p in paragraphs:
            if p["text"].strip() == options["target_text"]:
                target = p
            elif p["text"].strip() in options["reference_texts"]:
                refs.append(_bulleted_left(p))
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0.0
    if target is None or not refs or target.get("bullet"):
        return 0.0
    left = unbulleted_left(target)
    return 1.0 if any(abs(left - r) <= options["left_tolerance_emu"] for r in refs) else 0.0


def weak(text: str, expected=None, **options) -> float:
    return _score(text, options, _bulleted_left)


def fixed(text: str, expected=None, **options) -> float:
    return _score(text, options, lambda p: p.get("marL", 0) + p.get("indent", 0))


def slide(mar_l: int, indent: int, bullet: bool) -> str:
    paragraphs = [
        {"text": "Main idea", "marL": 457200, "indent": -431640, "bullet": True},
        {"text": "Sub topics", "marL": 457200, "indent": -431640, "bullet": True},
        {"text": "continuation of the sub topics", "marL": mar_l, "indent": indent, "bullet": bullet},
    ]
    return json.dumps({"paragraphs": paragraphs}, indent=2) + "\n"


CHECKS = [
    Check("bullet removed, hanging indent left in place", slide(457200, -431640, False), "zero", headline=True),
    Check("hanging indent kept, marL widened to 888840", slide(888840, -431640, False), "one"),
    Check("gold layout, marL 482760, indent 0", slide(482760, 0, False), "one"),
    Check("bullet still there", slide(457200, -431640, True), "zero"),
]
