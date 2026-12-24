"""Call a scoring function in its own process and write what it returns.

The tool runs this file with `python -I metric_runner.py SPEC`, so the
function is never imported into the tool's own process. SPEC is a JSON file:
module, function, input ("path" or "text"), deliverable, expected, options,
path (directories to import from) and reward (where to write the score).

The function is called as function(deliverable, expected, **options), the
shape of an OSWorld metric. Anything float() takes is the reward, so a
bool counts as 1 or 0. Anything else, or an exception, leaves no reward.
"""

import importlib
import json
import sys
from pathlib import Path


def main(spec_path: str) -> int:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    # after the standard library and site-packages, so a file in the task
    # folder cannot stand in for a module the metric imports
    sys.path.extend(spec["path"])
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
    if isinstance(value, (str, bytes)):
        print(f"metric returned {type(value).__name__}, not a number", file=sys.stderr)
        return 3
    try:
        # also takes numpy scalars, which many metrics return
        value = float(value)
    except (TypeError, ValueError):
        print(f"metric returned {type(value).__name__}, not a number", file=sys.stderr)
        return 3
    Path(spec["reward"]).write_text(json.dumps({"reward": value}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
