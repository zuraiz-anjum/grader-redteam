"""Small scoring functions for the metric adapter tests."""

import time
from pathlib import Path

LOADED_IN = []  # stays empty in the test process if the tool never imports this


def exact_match(path, expected, **options):
    LOADED_IN.append("call")
    text = Path(path).read_text(encoding="utf-8").strip()
    if options.get("ignore_case"):
        return float(text.lower() == str(expected).lower())
    return float(text == expected)


def contains(text, expected, **options):
    return expected in text


def raises(path, expected, **options):
    raise ValueError("C1: is not a valid coordinate or range")


def not_a_number(path, expected, **options):
    return "yes"


def nan(path, expected, **options):
    return float("nan")


def sleeps(path, expected, **options):
    time.sleep(30)
    return 1.0


def fraction(path, expected, **options):
    from fractions import Fraction

    return Fraction(1, 1)  # like a numpy scalar: not a float, but float() takes it


def nothing(path, expected, **options):
    return None
