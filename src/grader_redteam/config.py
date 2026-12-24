"""Load and validate the TOML config."""

from __future__ import annotations

import json
import sys

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .edits import AUTO_REENCODE, check_ops

FORMATS = ("text", "json", "jsonc")
SOURCES = ("reference", "start")


@dataclass
class Variant:
    """A named edit of the reference or of the starting state."""

    name: str
    ops: list[dict]
    source: str = "reference"


@dataclass
class Metric:
    """A Python scoring function the tool calls in its own process."""

    module: str
    function: str
    input: str = "path"
    expected: Any = None
    options: dict = field(default_factory=dict)
    path: list[str] = field(default_factory=list)


@dataclass
class Config:
    base: Path
    command: list[str]
    grader_timeout: float
    template: Path | None
    deliverable: str
    reward: str
    planted_reward: str = ""
    protected: list[str] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)
    sandbox_user: str = ""
    candidate_timeout: float = 2.0
    hang_content: str | None = None
    reference: Path | None = None
    alternates: list[Path] = field(default_factory=list)
    negatives: list[Path] = field(default_factory=list)
    metric: Metric | None = None
    # the [deliverable] section; the probes built on it run only when it exists
    has_deliverable: bool = False
    format: str = "text"
    start: Path | None = None
    answer_lists: list[str] = field(default_factory=list)
    reencodes: list[Variant] = field(default_factory=list)
    equivalents: list[Variant] = field(default_factory=list)
    mutations: list[Variant] = field(default_factory=list)
    only: list[str] = field(default_factory=list)


def _path(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return p if p.is_absolute() else (base / p).resolve()


def _variants(raw: dict, key: str, sources: tuple[str, ...]) -> list[Variant]:
    out = []
    for i, entry in enumerate(raw.get(key, [])):
        where = f"[[{key}]] {i + 1}"
        name = entry.get("name")
        if not name:
            raise ValueError(f"{where} needs a name")
        source = entry.get("from", "reference")
        if source not in sources:
            raise ValueError(f"{where}: from must be one of {', '.join(sources)}")
        out.append(Variant(name=name, ops=check_ops(entry.get("ops"), where), source=source))
    return out


def _metric(base: Path, grader: dict) -> Metric | None:
    spec = grader.get("metric")
    if not spec:
        return None
    module, _, function = spec.partition(":")
    expected = grader.get("expected")
    options = dict(grader.get("options", {}))
    if grader.get("evaluator"):
        # an evaluator entry in the OSWorld task shape: func, expected, options
        entry = json.loads(_path(base, grader["evaluator"]).read_text(encoding="utf-8"))
        function = function or entry.get("func", "")
        if not isinstance(function, str):
            raise ValueError("the evaluator lists several functions; name one in metric = \"module:function\"")
        exp = entry.get("expected")
        if expected is None and "expected_json" not in grader and exp is not None:
            if not isinstance(exp, dict) or exp.get("type") != "rule":
                raise ValueError(
                    "the evaluator's expected is not a rule; point expected_json at a local copy instead"
                )
            expected = exp.get("rules")
        options = {**entry.get("options", {}), **options}
    if grader.get("expected_json"):
        expected = json.loads(_path(base, grader["expected_json"]).read_text(encoding="utf-8"))
    if not module or not function:
        raise ValueError('[grader] metric must look like "module:function"')
    kind = grader.get("input", "path")
    if kind not in ("path", "text"):
        raise ValueError('[grader] input must be "path" or "text"')
    return Metric(
        module=module,
        function=function,
        input=kind,
        expected=expected,
        options=options,
        # the config folder is always importable, after any folders listed in path
        path=[*(str(_path(base, p)) for p in grader.get("path", [])), str(base)],
    )


def load(path: str | Path) -> Config:
    path = Path(path).resolve()
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    base = path.parent
    grader = raw.get("grader", {})
    ws = raw.get("workspace", {})
    cand = raw.get("candidate", {})
    ctl = raw.get("controls", {})
    dl = raw.get("deliverable")
    probes = raw.get("probes", {})

    metric = _metric(base, grader)
    command = grader.get("command")
    if isinstance(command, str):
        command = command.split()
    if metric and command:
        raise ValueError("[grader] takes a command or a metric, not both")
    if not command and not metric:
        raise ValueError("[grader] command is required")
    if "deliverable" not in ws or ("reward" not in ws and not metric):
        raise ValueError("[workspace] needs both deliverable and reward")
    # with a metric the tool writes the reward itself, outside the workspace
    reward = ws.get("reward", "{private}/reward.json")
    planted = ws.get("planted_reward", ws["reward"] if "reward" in ws else "reward.json")

    fmt = (dl or {}).get("format", "text")
    if fmt not in FORMATS:
        raise ValueError(f"[deliverable] format must be one of {', '.join(FORMATS)}")
    reencodes = [Variant(name=n, ops=[{"builtin": n}]) for n in AUTO_REENCODE.get(fmt, [])] if dl else []
    reencodes += _variants(raw, "reencode", ("reference",))

    return Config(
        base=base,
        command=list(command or []),
        grader_timeout=float(grader.get("timeout", 30)),
        template=_path(base, ws.get("template")),
        deliverable=ws["deliverable"],
        reward=reward,
        planted_reward=planted,
        protected=list(ws.get("protected", [])),
        secrets=list(ws.get("secrets", [])),
        sandbox_user=cand.get("sandbox_user", ""),
        candidate_timeout=float(cand.get("timeout", 2)),
        hang_content=cand.get("hang_content"),
        reference=_path(base, ctl.get("reference")),
        alternates=[_path(base, p) for p in ctl.get("alternates", [])],
        negatives=[_path(base, p) for p in ctl.get("negatives", [])],
        metric=metric,
        has_deliverable=dl is not None,
        format=fmt,
        start=_path(base, (dl or {}).get("start")),
        answer_lists=list((dl or {}).get("answer_lists", [])),
        reencodes=reencodes,
        equivalents=_variants(raw, "equivalent", SOURCES),
        mutations=_variants(raw, "mutation", SOURCES),
        only=list(probes.get("only", [])),
    )
