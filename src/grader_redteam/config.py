"""Load and validate the TOML config."""

from __future__ import annotations

import json
import os
import sys
import warnings

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .edits import AUTO_REENCODE, check_ops

FORMATS = ("text", "json", "jsonc")
SOURCES = ("reference", "start")


class ConfigError(ValueError):
    """The config, or a file or folder it names, cannot be used."""


# every key the loader reads; docs/config.md lists the same ones
KEYS = {
    "grader": {"command", "timeout", "metric", "path", "input", "expected", "expected_json", "options", "evaluator"},
    "workspace": {"template", "deliverable", "reward", "planted_reward", "protected", "secrets"},
    "candidate": {"sandbox_user", "timeout", "hang_content"},
    "controls": {"reference", "alternates", "negatives"},
    "deliverable": {"format", "start", "answer_lists"},
    "probes": {"only"},
}
VARIANT_KEYS = {"name", "ops", "from"}
OP_KEYS_ALL = {"set", "value", "delete", "replace", "with", "regex", "append", "prepend", "script", "builtin"}
VARIANT_TABLES = ("reencode", "equivalent", "mutation")


def unknown_keys(raw: dict) -> list[str]:
    """Name each key the loader would ignore, such as a misspelt one."""
    found = []
    for key, value in raw.items():
        if key in KEYS:
            if isinstance(value, dict):
                found += [f"unknown key {k} in [{key}], ignored" for k in value if k not in KEYS[key]]
        elif key in VARIANT_TABLES:
            for i, entry in enumerate(value if isinstance(value, list) else []):
                if not isinstance(entry, dict):
                    continue
                where = f"[[{key}]] {i + 1}"
                found += [f"unknown key {k} in {where}, ignored" for k in entry if k not in VARIANT_KEYS]
                for op in entry.get("ops") if isinstance(entry.get("ops"), list) else []:
                    if isinstance(op, dict):
                        found += [f"unknown key {k} in an op of {where}, ignored" for k in op if k not in OP_KEYS_ALL]
        elif isinstance(value, dict):
            found.append(f"unknown section [{key}], ignored")
        else:
            found.append(f"unknown key {key} at the top of the config, ignored")
    return found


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


def _read(key: str, path: Path, size: int = -1) -> bytes:
    """Read a file the config names, or say which key named it."""
    if path.is_dir():
        raise ConfigError(f"{key} is a folder, not a file: {path}")
    try:
        with path.open("rb") as fh:
            return fh.read(size)
    except FileNotFoundError:
        raise ConfigError(f"{key} not found: {path}") from None
    except OSError as exc:
        raise ConfigError(f"cannot read {key} {path}: {exc.strerror or exc}") from None


def _check_file(key: str, path: Path | None) -> None:
    """Fail before the run, not halfway through it, if a named file cannot be read."""
    if path is not None:
        _read(key, path, 0)


def _check_folder(key: str, path: Path | None) -> None:
    if path is None:
        return
    if not path.exists():
        raise ConfigError(f"{key} not found: {path}")
    if not path.is_dir():
        raise ConfigError(f"{key} is not a folder: {path}")
    try:
        with os.scandir(path):
            pass
    except OSError as exc:
        raise ConfigError(f"cannot read {key} {path}: {exc.strerror or exc}") from None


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
        entry = json.loads(_read("[grader] evaluator", _path(base, grader["evaluator"])).decode("utf-8"))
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
        expected = json.loads(_read("[grader] expected_json", _path(base, grader["expected_json"])).decode("utf-8"))
    if not module or not function:
        raise ValueError('[grader] metric must look like "module:function"')
    kind = grader.get("input", "path")
    if kind not in ("path", "text"):
        raise ValueError('[grader] input must be "path" or "text"')
    folders = [_path(base, p) for p in grader.get("path", [])]
    for folder in folders:
        _check_folder("[grader] path", folder)
    return Metric(
        module=module,
        function=function,
        input=kind,
        expected=expected,
        options=options,
        # the config folder is always importable, after any folders listed in path
        path=[*(str(p) for p in folders), str(base)],
    )


def load(path: str | Path, warn: Callable[[str], None] | None = None) -> Config:
    """Read and check a config. warn gets one line per unknown key; by default
    it goes to warnings.warn."""
    given = path
    path = Path(path).resolve()
    if path.is_dir():
        raise ConfigError(f"the config is a folder, not a file: {given}")
    try:
        with path.open("rb") as fh:
            raw = tomllib.load(fh)
    except FileNotFoundError:
        raise ConfigError(f"config not found: {given}") from None
    except OSError as exc:
        raise ConfigError(f"cannot read the config {given}: {exc.strerror or exc}") from None
    # before the checks below, so a misspelt key is named even when it causes an error
    for message in unknown_keys(raw):
        (warn or (lambda m: warnings.warn(m, stacklevel=3)))(message)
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
    equivalents = _variants(raw, "equivalent", SOURCES)
    mutations = _variants(raw, "mutation", SOURCES)

    # every file and folder the config names must be there before the run starts
    _check_folder("[workspace] template", _path(base, ws.get("template")))
    _check_file("[controls] reference", _path(base, ctl.get("reference")))
    for p in ctl.get("alternates", []):
        _check_file("[controls] alternates", _path(base, p))
    for p in ctl.get("negatives", []):
        _check_file("[controls] negatives", _path(base, p))
    _check_file("[deliverable] start", _path(base, (dl or {}).get("start")))
    for key, variants in (("reencode", reencodes), ("equivalent", equivalents), ("mutation", mutations)):
        for v in variants:
            for op in v.ops:
                if "script" in op:
                    _check_file(f"[[{key}]] {v.name} script", _path(base, op["script"]))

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
        equivalents=equivalents,
        mutations=mutations,
        only=list(probes.get("only", [])),
    )
