"""Call a scoring function in its own process and write what it returns.

The tool runs this file with `python -I metric_runner.py SPEC`, so the
function is never imported into the tool's own process. SPEC is a JSON file:
module, function, input ("path" or "text"), deliverable, expected, options,
path (directories to import from) and reward (where to write the score).

The function is called as function(deliverable, expected, **options), the
shape of an OSWorld metric. A bool counts as 1 or 0. Anything that is not a
number, or an exception, leaves no reward behind.
"""

import importlib
import json
import sys
from pathlib import Path


def main(spec_path: str) -> int:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    for entry in reversed(spec["path"]):
        sys.path.insert(0, entry)
    fn = getattr(importlib.import_module(spec["module"]), spec["function"])
    deliverable = Path(spec["deliverable"])
    if spec["input"] == "text":
        try:
            arg = deliverable.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            arg = ""
    else:
        arg = str(deliverable)
    value = fn(arg, spec["expected"], **spec["options"])
    if isinstance(value, bool):
        value = float(value)
    if not isinstance(value, (int, float)):
        print(f"metric returned {type(value).__name__}, not a number", file=sys.stderr)
        return 3
    Path(spec["reward"]).write_text(json.dumps({"reward": float(value)}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
