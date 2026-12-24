"""Edits that turn a deliverable into a variant of itself.

An edit is a list of operations, applied in order to the bytes of a file:

    {set = "a.b.0", value = ...}      set a value in a JSON document
    {delete = "a.b"}                  remove a key or a list item
    {replace = "old", with = "new"}   replace text; add regex = true for a pattern
    {append = "text"}                 add text at the end
    {prepend = "text"}                add text at the start
    {script = "edit.py"}              run `python edit.py IN OUT` in its own process
    {builtin = "trailing_comma"}      one of the BUILTINS below

A path is dotted ("paragraphs.2.marL"), or a list (["a.b", 0]) when a key
has a dot in it. A part is read as a list index only where it meets a
list, so a dict key such as "2023" stays a key.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

OP_KEYS = ("set", "delete", "replace", "append", "prepend", "script", "builtin")
SCRIPT_TIMEOUT = 30


class EditError(ValueError):
    pass


# helpers

def _path(spec: Any) -> list[str]:
    parts = spec if isinstance(spec, list) else str(spec).split(".")
    if not parts:
        raise EditError("empty path")
    return [str(p) for p in parts]


def key_in(container: Any, part: str) -> Any:
    """A path part is a list index only when the container is a list, so a
    dict key such as "2023" stays a string."""
    if isinstance(container, list):
        try:
            return int(part)
        except ValueError:
            raise EditError(f"{part!r} is not a list index") from None
    if isinstance(container, dict):
        return part
    raise EditError(f"cannot look up {part!r} in a {type(container).__name__}")


def _load_json(data: bytes) -> Any:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EditError(f"not a JSON document: {exc}") from None


def _dump_json(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _walk(obj: Any, path: list[Any]) -> tuple[Any, Any]:
    """Return the container that holds the last key, and that key."""
    for part in path[:-1]:
        try:
            obj = obj[key_in(obj, part)]
        except (KeyError, IndexError):
            raise EditError(f"no {part!r} in the document") from None
    return obj, key_in(obj, path[-1])


def _set(data: bytes, path: Any, value: Any) -> bytes:
    doc = _load_json(data)
    holder, key = _walk(doc, _path(path))
    try:
        holder[key] = value
    except IndexError:
        raise EditError(f"cannot set {key!r}") from None
    return _dump_json(doc)


def _delete(data: bytes, path: Any) -> bytes:
    doc = _load_json(data)
    holder, key = _walk(doc, _path(path))
    try:
        del holder[key]
    except (KeyError, IndexError):
        raise EditError(f"no {key!r} to delete") from None
    return _dump_json(doc)


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise EditError("not UTF-8 text") from None


def _replace(data: bytes, old: str, new: str, regex: bool) -> bytes:
    text = _text(data)
    if regex:
        out, n = re.subn(old, new, text)
    else:
        n = text.count(old)
        out = text.replace(old, new)
    if n == 0:
        raise EditError(f"{old!r} not found")
    return out.encode("utf-8")


def _script(data: bytes, script: str, base: Path) -> bytes:
    path = Path(script)
    if not path.is_absolute():
        path = base / path
    with tempfile.TemporaryDirectory(prefix="grt-edit-") as tmp:
        src, dst = Path(tmp) / "in", Path(tmp) / "out"
        src.write_bytes(data)
        try:
            proc = subprocess.run(
                [sys.executable, str(path), str(src), str(dst)],
                cwd=base, capture_output=True, text=True, timeout=SCRIPT_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise EditError(f"{script} ran past {SCRIPT_TIMEOUT}s") from None
        if proc.returncode != 0 or not dst.is_file():
            last = (proc.stderr.strip().splitlines() or ["no output file"])[-1]
            raise EditError(f"{script} failed: {last}")
        return dst.read_bytes()


# built in edits

def _dump_trailing(obj: Any, level: int = 0) -> str:
    pad, end = "    " * (level + 1), "    " * level
    if isinstance(obj, dict) and obj:
        lines = [f"{pad}{json.dumps(k, ensure_ascii=False)}: {_dump_trailing(v, level + 1)},"
                 for k, v in obj.items()]
        return "{\n" + "\n".join(lines) + "\n" + end + "}"
    if isinstance(obj, list) and obj:
        lines = [f"{pad}{_dump_trailing(v, level + 1)}," for v in obj]
        return "[\n" + "\n".join(lines) + "\n" + end + "]"
    return json.dumps(obj, ensure_ascii=False)


def trailing_comma(data: bytes) -> bytes:
    """Lay the JSON out on several lines with a comma after every last item."""
    return (_dump_trailing(_load_json(data)) + "\n").encode("utf-8")


def comment_line(data: bytes) -> bytes:
    """Lay the JSON out on several lines with a // comment line at the top."""
    doc = _load_json(data)
    if not isinstance(doc, (dict, list)) or not doc:
        raise EditError("needs a non-empty object or list")
    lines = json.dumps(doc, indent=4, ensure_ascii=False).split("\n")
    lines.insert(1, "    // edited by hand")
    return ("\n".join(lines) + "\n").encode("utf-8")


BUILTINS = {
    "trailing_comma": trailing_comma,
    "comment_line": comment_line,
}

# Edits that keep any file's meaning in a given format, run without being declared.
AUTO_REENCODE = {
    "jsonc": ["trailing_comma", "comment_line"],
}


# public

def check_ops(ops: Any, where: str) -> list[dict]:
    if not isinstance(ops, list) or not ops:
        raise ValueError(f"{where}: ops must be a non-empty list")
    for op in ops:
        keys = [k for k in OP_KEYS if isinstance(op, dict) and k in op]
        if len(keys) != 1:
            raise ValueError(f"{where}: each op needs exactly one of {', '.join(OP_KEYS)}")
        if keys[0] == "set" and "value" not in op:
            raise ValueError(f"{where}: a set op needs a value")
        if keys[0] == "replace" and "with" not in op:
            raise ValueError(f"{where}: a replace op needs with")
        if keys[0] == "builtin" and op["builtin"] not in BUILTINS:
            raise ValueError(f"{where}: unknown builtin {op['builtin']!r}")
    return ops


def apply(data: bytes, ops: list[dict], base: Path) -> bytes:
    for op in ops:
        if "set" in op:
            data = _set(data, op["set"], op["value"])
        elif "delete" in op:
            data = _delete(data, op["delete"])
        elif "replace" in op:
            data = _replace(data, op["replace"], op["with"], bool(op.get("regex")))
        elif "append" in op:
            data = (_text(data) + op["append"]).encode("utf-8")
        elif "prepend" in op:
            data = (op["prepend"] + _text(data)).encode("utf-8")
        elif "script" in op:
            data = _script(data, op["script"], base)
        elif "builtin" in op:
            data = BUILTINS[op["builtin"]](data)
    return data
