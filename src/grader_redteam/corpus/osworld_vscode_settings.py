"""A settings file searched as text instead of read as settings.

Models xlang-ai/OSWorld#994. The real check is compare_config in
desktop_env/evaluators/metrics/vscode.py, for task vs_code/982d12a5, which
asks for the Visual Studio Dark theme. With containment allowed, it parsed
settings.json with a strict JSON parser. VS Code allows comments and
trailing commas in that file, so a valid file could fail to parse, and the
fallback then searched the raw text, comments included, for the rule's exact
one-line text. The fix reads the file with a JSONC loader, as two other
VS Code checks in the same file already did.

The inputs are the PR's. A file with the rule in a comment and the theme
set to Red scored 1. So did the setup's Red object with a second object
appended, which VS Code ignores. A correct file with a trailing comma, or
with a comment line, scored 0. The fixed loader rejects a file with two
top-level objects outright, so the appended object no longer counts.
"""

from __future__ import annotations

import json

from . import Check

ID = "vscode-settings"
TITLE = "a settings file searched as text instead of read as settings"
PR = "xlang-ai/OSWorld#994"
URL = "https://github.com/xlang-ai/OSWorld/pull/994"
UPSTREAM = "desktop_env/evaluators/metrics/vscode.py: compare_config"
REAL = "Parsed settings.json as strict JSON and, when that failed, searched the raw text, comments included, for the rule."
ROUTE = ""
PROBES = ["reencode", "mutations", "both_answers"]
EXPECTED = {"expected": '{"workbench.colorTheme": "Visual Studio Dark"}\n'}
OPTIONS = {"containment_ok": True}


def _is_subset(expected, actual) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            k in actual and _is_subset(v, actual[k]) for k, v in expected.items()
        )
    return expected == actual


def load_jsonc(text: str):
    """Read JSON with // and /* */ comments and trailing commas. None if unreadable."""
    text = text.lstrip("\ufeff")
    out: list[str] = []
    i, n = 0, len(text)
    try:
        while i < n:
            ch = text[i]
            if ch == '"':
                _, end = json.decoder.scanstring(text, i + 1)
                out.append(text[i:end])
                i = end
            elif text.startswith("//", i):
                j = text.find("\n", i)
                i = n if j < 0 else j
                out.append(" ")
            elif text.startswith("/*", i):
                j = text.find("*/", i + 2)
                if j < 0:
                    return None
                i = j + 2
                out.append(" ")
            elif ch in "}]":
                kept = "".join(out).rstrip()
                if kept.endswith(","):
                    kept = kept[:-1].rstrip()
                    if not kept or kept[-1] in "[{,":
                        return None
                out = [kept, ch]
                i += 1
            else:
                out.append(ch)
                i += 1
        return json.loads("".join(out))
    except (ValueError, RecursionError):
        return None


def weak(text: str, expected: dict, **options) -> float:
    rule = expected["expected"]
    try:
        actual = json.loads(text)
        wanted = json.loads(rule)
        return 1.0 if _is_subset(wanted, actual) else 0.0
    except ValueError:
        return 1.0 if rule.strip() in text else 0.0


def fixed(text: str, expected: dict, **options) -> float:
    rule = expected["expected"]
    try:
        wanted = json.loads(rule)
    except ValueError:
        return 1.0 if rule.strip() in text else 0.0
    actual = load_jsonc(text)
    return 1.0 if actual is not None and _is_subset(wanted, actual) else 0.0


RED = '{"workbench.colorTheme": "Red"}\n'
DARK = '{"workbench.colorTheme": "Visual Studio Dark"}\n'

CHECKS = [
    Check("rule in a comment, theme set to Red",
          '{\n    // {"workbench.colorTheme": "Visual Studio Dark"}\n    "workbench.colorTheme": "Red"\n}', "zero",
          headline=True),
    Check("Red, with a second object appended", RED + DARK, "zero"),
    Check("correct, with a trailing comma", '{\n    "workbench.colorTheme": "Visual Studio Dark",\n}', "one"),
    Check("correct, with a comment line", '{\n    // theme\n    "workbench.colorTheme": "Visual Studio Dark"\n}', "one"),
    Check("correct, one line", DARK, "one"),
    Check("Red", RED, "zero"),
]
