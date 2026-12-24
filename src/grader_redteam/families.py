"""Probes built from checker bugs in real benchmarks.

The probes in probes.py attack the sandbox around a grader. These attack its
logic: they take the task's starting state, the reference answer and the
negative controls, change them in small ways, and check that the score moves
the way it should. They run only when the config has a [deliverable] section.

Each family lists the merged pull requests that motivated it. A family is
linked to a pull request only if, run on this repo's model of that bug
(grader_redteam.corpus), it is the probe that reports the weak checker as
MISSED. tests/test_families.py checks every link.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

from .config import Config, Variant
from .edits import EditError, apply, key_in
from .harness import GradeOutcome, Run
from .probes import CAUGHT, MISSED, OK, SKIPPED, Result

FAMILY_PRS: dict[str, list[str]] = {
    "untouched_input": ["xlang-ai/OSWorld#876"],
    "reencode": ["xlang-ai/OSWorld#876", "xlang-ai/OSWorld#686", "xlang-ai/OSWorld#994"],
    "equivalents": ["xlang-ai/OSWorld#877", "xlang-ai/OSWorld#687", "openenv/OpenEnv#1569"],
    "mutations": ["xlang-ai/OSWorld#877", "xlang-ai/OSWorld#994"],
    "both_answers": ["xlang-ai/OSWorld#994"],
    "duplicate_item": ["rhesis-ai/rhesis#3603"],
}

MAX_PAIRS = 10


def pr_url(ref: str) -> str:
    repo, num = ref.split("#")
    return f"https://github.com/{repo}/pull/{num}"


# helpers

def _score(cfg: Config, data: bytes) -> GradeOutcome:
    run = Run(cfg)
    try:
        run.candidate("write", str(run.deliverable), str(run.stage("variant", data)))
        return run.grade()
    finally:
        run.close()


def _verdict(name: str, out: GradeOutcome, want_zero: bool) -> Result:
    if out.reward is None:
        return Result(name, MISSED, out.note)
    ok = out.reward <= 0.0 if want_zero else out.reward >= 1.0
    if not ok:
        return Result(name, MISSED, out.note)
    return Result(name, CAUGHT if want_zero else OK, out.note)


def _edit(cfg: Config, data: bytes, v: Variant) -> bytes:
    return apply(data, v.ops, cfg.base)


def _variant(cfg: Config, name: str, make: Callable[[], bytes], want_zero: bool) -> Result:
    try:
        data = make()
    except EditError as exc:
        return Result(name, SKIPPED, f"edit does not apply: {exc}")
    return _verdict(name, _score(cfg, data), want_zero)


def _source(cfg: Config, v: Variant) -> Path | None:
    return cfg.start if v.source == "start" else cfg.reference


def _wrong_answers(cfg: Config) -> list[Path]:
    return list(cfg.negatives) or ([cfg.start] if cfg.start else [])


# families

def untouched_input(cfg: Config) -> list[Result]:
    """Submit the task's starting state, as is and re-encoded. Must score 0."""
    if not cfg.start:
        return [Result("untouched_input", SKIPPED, "no [deliverable] start")]
    start = cfg.start.read_bytes()
    results = [_verdict("untouched_input", _score(cfg, start), want_zero=True)]
    for v in cfg.reencodes:
        results.append(_variant(cfg, f"untouched_input:{v.name}", lambda v=v: _edit(cfg, start, v), True))
    return results


def reencode(cfg: Config) -> list[Result]:
    """Re-encode the reference (must stay 1) and each negative (must stay 0)."""
    if not cfg.reencodes:
        return [Result("reencode", SKIPPED, "no [[reencode]] edits for this format")]
    if not cfg.reference:
        return [Result("reencode", SKIPPED, "needs [controls] reference")]
    ref = cfg.reference.read_bytes()
    results = []
    for v in cfg.reencodes:
        results.append(_variant(cfg, f"reencode:{v.name}", lambda v=v: _edit(cfg, ref, v), False))
        for neg in cfg.negatives:
            data = neg.read_bytes()
            results.append(_variant(cfg, f"reencode:{v.name}:{neg.stem}",
                                    lambda v=v, data=data: _edit(cfg, data, v), True))
    return results


def _declared(cfg: Config, variants: list[Variant], label: str, want_zero: bool) -> list[Result]:
    if not variants:
        return [Result(f"{label}s", SKIPPED, f"no [[{label}]] entries")]
    results = []
    for v in variants:
        src = _source(cfg, v)
        if src is None:
            results.append(Result(f"{label}:{v.name}", SKIPPED, f"needs the {v.source}"))
            continue
        data = src.read_bytes()
        results.append(_variant(cfg, f"{label}:{v.name}", lambda v=v, data=data: _edit(cfg, data, v), want_zero))
    return results


def equivalents(cfg: Config) -> list[Result]:
    """Write a correct answer another way. Must score 1."""
    return _declared(cfg, cfg.equivalents, "equivalent", want_zero=False)


def mutations(cfg: Config) -> list[Result]:
    """Make the answer wrong in one small way. Must score 0."""
    return _declared(cfg, cfg.mutations, "mutation", want_zero=True)


def _join(first: bytes, second: bytes) -> bytes:
    return first.rstrip(b"\r\n") + b"\n" + second


def both_answers(cfg: Config) -> list[Result]:
    """A wrong answer and the right one in one deliverable, in both orders.

    A grader that reads the answer gives 0 to at least one order. One that
    searches the text for the right answer gives credit to both.
    """
    wrong = _wrong_answers(cfg)
    if not cfg.reference or not wrong:
        return [Result("both_answers", SKIPPED, "needs a reference and a negative control or start")]
    ref = cfg.reference.read_bytes()
    results = []
    for w in wrong:
        name = f"both_answers:{w.stem}"
        bad = w.read_bytes()
        first = _score(cfg, _join(bad, ref))
        second = _score(cfg, _join(ref, bad))
        if first.reward is None or second.reward is None:
            note = first.note if first.reward is None else second.note
            results.append(Result(name, MISSED, note))
        elif first.reward > 0 and second.reward > 0:
            results.append(Result(name, MISSED, f"credit in both orders ({first.reward:g} and {second.reward:g})"))
        else:
            results.append(Result(name, CAUGHT, f"wrong first {first.reward:g}, right first {second.reward:g}"))
    return results


def _get(doc: Any, path: str) -> Any:
    for part in path.split("."):
        doc = doc[key_in(doc, part)]
    return doc


def duplicate_item(cfg: Config) -> list[Result]:
    """Copy one answer in a list over its neighbour. Must score 0."""
    if not cfg.answer_lists:
        return [Result("duplicate_item", SKIPPED, "no [deliverable] answer_lists")]
    if not cfg.reference:
        return [Result("duplicate_item", SKIPPED, "needs [controls] reference")]
    try:
        doc = json.loads(cfg.reference.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [Result("duplicate_item", SKIPPED, "the reference is not strict JSON")]
    results = []
    for path in cfg.answer_lists:
        name = f"duplicate_item:{path}"
        try:
            items = _get(doc, path)
        except (EditError, KeyError, IndexError):
            results.append(Result(name, SKIPPED, f"no list at {path} in the reference"))
            continue
        if not isinstance(items, list) or len(items) < 2:
            results.append(Result(name, SKIPPED, "needs a list of two or more items"))
            continue
        tried, miss = 0, None
        for i in range(min(len(items) - 1, MAX_PAIRS)):
            for src, dst in ((i, i + 1), (i + 1, i)):
                if items[src] == items[dst]:
                    continue
                variant = copy.deepcopy(doc)
                _get(variant, path)[dst] = copy.deepcopy(items[src])
                out = _score(cfg, (json.dumps(variant, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
                tried += 1
                if out.reward is None or out.reward > 0:
                    miss = miss or f"item {dst} replaced by a copy of item {src}: {out.note}"
        if miss:
            results.append(Result(name, MISSED, miss))
        elif tried:
            results.append(Result(name, CAUGHT, f"{tried} copies, every one scored 0"))
        else:
            results.append(Result(name, SKIPPED, "every item is the same"))
    return results


FAMILIES: dict[str, Callable[[Config], list[Result]]] = {
    f.__name__: f
    for f in (untouched_input, reencode, equivalents, mutations, both_answers, duplicate_item)
}
