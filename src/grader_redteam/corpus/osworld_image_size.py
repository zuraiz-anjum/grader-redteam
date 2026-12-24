"""A flag test that Python groups the wrong way.

Models xlang-ai/OSWorld#686. The real check is check_image_size in
desktop_env/evaluators/metrics/gimp.py. It had this condition:

    if ignore_transparent and img.mode in ('RGBA', 'LA') or 'transparency' in img.info:

Python groups the `and` first, so any image with a transparent colour key
was measured by its opaque pixels, even when the rule did not ask for that.
The fix adds one pair of parentheses around the `or`.

The numbers are the PR's: a 128x128 indexed PNG whose border uses the
transparent index, with a 64x64 opaque square in the middle, failed a
128x128 rule and passed a 64x64 one. Task multi_apps/42f4d1c7 asks for a
128x128 resize and does not set the flag, so a correct resize saved that
way could score 0.

An image is JSON: {"mode", "size": [w, h], "info": {...}, "opaque_box":
[left, top, right, bottom]}, where "transparency" in info stands for a
transparent colour key and opaque_box for the box of pixels that are not
transparent.
"""

from __future__ import annotations

import json

from . import Check

ID = "image-size"
TITLE = "a flag test that Python groups the wrong way"
PR = "xlang-ai/OSWorld#686"
URL = "https://github.com/xlang-ai/OSWorld/pull/686"
UPSTREAM = "desktop_env/evaluators/metrics/gimp.py: check_image_size"
REAL = "Cropped any image with a transparent colour key to its opaque pixels, flag or no flag, because `and` binds before `or`."
ROUTE = "Merged inside the maintainer's combined merge of four pull requests (their PR 796); the commit is unchanged."
PROBES = ["reencode"]
EXPECTED = {"height": 128, "width": 128}
OPTIONS: dict = {}


def _load(text: str) -> dict | None:
    try:
        img = json.loads(text)
        w, h = img["size"]
        left, top, right, bottom = img["opaque_box"]
        img["info"] = dict(img.get("info", {}))
        img["mode"] = str(img["mode"])
        return img
    except (ValueError, KeyError, TypeError):
        return None


def _matches(width: int, height: int, rule: dict) -> float:
    ok = rule.get("height", height) == height and rule.get("width", width) == width
    return 1.0 if ok else 0.0


def _visible_size(img: dict) -> tuple[int, int]:
    left, top, right, bottom = img["opaque_box"]
    return right - left, bottom - top


def weak(text: str, expected: dict, **options) -> float:
    img = _load(text)
    if img is None:
        return 0.0
    ignore_transparent = expected.get("ignore_transparent", False)
    if ignore_transparent and img["mode"] in ("RGBA", "LA") or "transparency" in img["info"]:
        return _matches(*_visible_size(img), expected)
    return _matches(*img["size"], expected)


def fixed(text: str, expected: dict, **options) -> float:
    img = _load(text)
    if img is None:
        return 0.0
    ignore_transparent = expected.get("ignore_transparent", False)
    if ignore_transparent and (img["mode"] in ("RGBA", "LA") or "transparency" in img["info"]):
        return _matches(*_visible_size(img), expected)
    return _matches(*img["size"], expected)


def image(mode: str, size: int, keyed: bool, box: list[int]) -> str:
    img = {"mode": mode, "size": [size, size], "info": {"transparency": 0} if keyed else {}, "opaque_box": box}
    return json.dumps(img, indent=2) + "\n"


_INDEXED = image("P", 128, True, [32, 32, 96, 96])
_RGBA = image("RGBA", 128, False, [32, 32, 96, 96])

CHECKS = [
    Check("128x128 indexed PNG with a transparent border, rule 128x128", _INDEXED, "one", headline=True),
    Check("the same image, rule 64x64", _INDEXED, "zero", expected={"height": 64, "width": 64}),
    Check("128x128 RGBA with a transparent border, rule 128x128", _RGBA, "one"),
    Check("the indexed image, rule 64x64 with ignore_transparent",
          _INDEXED, "one", expected={"height": 64, "width": 64, "ignore_transparent": True}),
]
