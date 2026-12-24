"""Contrast measured with the alpha channel in it.

Models xlang-ai/OSWorld#876. The real check is
check_contrast_increase_and_structure_sim in
desktop_env/evaluators/metrics/gimp.py, with its helper calculate_contrast,
for task gimp/f723c744 ("boost the contrast"). It passed a result whose
contrast was higher than the original's, and it took that contrast as the
standard deviation over every channel of the picture, alpha included. An
opaque export adds a channel of 255s, which raises that number with the
colours unchanged. The fix measures the picture as RGB.

The PR measured the task's own picture: 53.1 as RGB, 59.6 for the same
pixels saved as RGBA, 54.7 for contrast x0.85 saved as RGBA, so the
untouched picture and the lower-contrast copy both scored 1.0 once they had
alpha. This model uses a small synthetic picture instead, so its numbers are
its own. The structure half of the real check (SSIM of at least 0.65 on RGB)
is left out; it converts to RGB first, so the alpha never reached it. Here a
result with a different pixel count scores 0.

A picture is JSON: {"mode": "RGB" or "RGBA", "pixels": [[r, g, b(, a)], ...]}.
"""

from __future__ import annotations

import json
import statistics

from . import Check

ID = "gimp-contrast"
TITLE = "contrast measured with the alpha channel in it"
PR = "xlang-ai/OSWorld#876"
URL = "https://github.com/xlang-ai/OSWorld/pull/876"
UPSTREAM = "desktop_env/evaluators/metrics/gimp.py: calculate_contrast, called by check_contrast_increase_and_structure_sim"
REAL = "Took the standard deviation over every channel, alpha included, and passed any result whose value beat the original's."
ROUTE = ""
PROBES = ["untouched_input", "reencode"]
OPTIONS: dict = {}

SIDE = 8


def make_original() -> dict:
    """An 8x8 RGB picture: a ramp, the ramp turned, and the ramp reversed."""
    ramp = [round(40 + i * (215 - 40) / (SIDE - 1)) for i in range(SIDE)]
    pixels = [[ramp[x], ramp[y], ramp[SIDE - 1 - x]] for y in range(SIDE) for x in range(SIDE)]
    return {"mode": "RGB", "pixels": pixels}


def enhance(picture: dict, factor: float) -> dict:
    """Scale each colour away from the mean grey, like an image editor's contrast slider."""
    grey = [(299 * p[0] + 587 * p[1] + 114 * p[2]) / 1000 for p in picture["pixels"]]
    mean = int(sum(grey) / len(grey) + 0.5)
    pixels = [[min(255, max(0, round(mean + factor * (v - mean)))) for v in p[:3]] for p in picture["pixels"]]
    return {"mode": "RGB", "pixels": pixels}


def with_alpha(picture: dict) -> dict:
    """The same colours saved with an opaque alpha channel."""
    return {"mode": "RGBA", "pixels": [list(p[:3]) + [255] for p in picture["pixels"]]}


def dump(picture: dict) -> str:
    return json.dumps(picture, separators=(",", ":")) + "\n"


def _load(text: str) -> dict | None:
    try:
        pic = json.loads(text)
        pixels = pic["pixels"]
        if not all(isinstance(v, (int, float)) for p in pixels for v in p):
            return None
        return pic
    except (ValueError, KeyError, TypeError):
        return None


def contrast(picture: dict, rgb_only: bool) -> float:
    values = [v for p in picture["pixels"] for v in (p[:3] if rgb_only else p)]
    return statistics.pstdev(values)


def _score(text: str, original: dict, rgb_only: bool) -> float:
    result = _load(text)
    if result is None or len(result["pixels"]) != len(original["pixels"]):
        return 0.0
    return 1.0 if contrast(original, rgb_only) < contrast(result, rgb_only) else 0.0


def weak(text: str, expected: dict, **options) -> float:
    return _score(text, expected, rgb_only=False)


def fixed(text: str, expected: dict, **options) -> float:
    return _score(text, expected, rgb_only=True)


EXPECTED = make_original()
_orig = EXPECTED

CHECKS = [
    Check("untouched picture, saved with alpha", dump(with_alpha(_orig)), "zero", headline=True),
    Check("contrast x0.85, saved with alpha", dump(with_alpha(enhance(_orig, 0.85))), "zero"),
    Check("contrast x0.85, saved as RGB", dump(enhance(_orig, 0.85)), "zero"),
    Check("untouched picture, saved as RGB", dump(_orig), "zero"),
    Check("contrast x1.3, saved as RGB", dump(enhance(_orig, 1.3)), "one"),
    Check("contrast x1.3, saved with alpha", dump(with_alpha(enhance(_orig, 1.3))), "one"),
]
