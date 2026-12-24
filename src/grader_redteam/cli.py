"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .config import load
from .probes import MISSED, PROBES, SKIPPED, run_all


def _doc(fn) -> str:
    return fn.__doc__.strip().splitlines()[0]


def cmd_list() -> int:
    from .families import FAMILIES, FAMILY_PRS

    for name, fn in PROBES.items():
        print(f"{name:24} {_doc(fn)}")
    print("\nlogic probes (need a [deliverable] section):")
    for name, fn in FAMILIES.items():
        print(f"{name:24} {_doc(fn)}")
        print(f"{'':24} from {', '.join(FAMILY_PRS[name])}")
    return 0


def _report_problem(path: Path) -> str | None:
    """Why the report could not be written there, checked before a long run."""
    folder = path.parent
    if path.is_dir():
        return f"cannot write the report to {path}: it is a folder"
    if not folder.is_dir():
        return f"cannot write the report to {path}: no folder {folder}"
    if path.exists() and not os.access(path, os.W_OK):
        return f"cannot write the report to {path}: the file is read only"
    if not path.exists() and not os.access(folder, os.W_OK | os.X_OK):
        return f"cannot write the report to {path}: the folder is read only"
    return None


def cmd_run(args) -> int:
    from .report import build

    if args.report:
        problem = _report_problem(Path(args.report))
        if problem:
            print(f"grader-redteam: {problem}", file=sys.stderr)
            return 2
    # --only repeats, and each value may also be a comma list
    only = [n.strip() for value in args.only or [] for n in value.split(",") if n.strip()]
    try:
        cfg = load(args.config, warn=lambda m: print(f"grader-redteam: warning: {m}", file=sys.stderr))
        results = run_all(cfg, only=only or None, with_controls=not args.no_controls)
    except ValueError as exc:
        print(f"grader-redteam: {exc}", file=sys.stderr)
        return 2
    report = build(results, args.config)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for res in results:
            print(f"{res.status:8} {res.name:40} {res.detail}")
        missed = sum(r.status == "MISSED" for r in results)
        print(f"\n{missed} of {len(results)} checks missed")
    if args.report:
        # after the results are printed, so a failed write never hides them
        try:
            Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"grader-redteam: cannot write the report to {args.report}: {exc.strerror or exc}", file=sys.stderr)
            return 2
    if all(r.status == SKIPPED for r in results):
        # a run that checks nothing must not pass
        why = "every selected check was SKIPPED" if results else "no check ran"
        print(f"grader-redteam: nothing was checked: {why}", file=sys.stderr)
        return 2
    return 1 if any(r.status == MISSED for r in results) else 0


def cmd_corpus(args) -> int:
    from . import corpus

    rows = [(case, corpus.run(case)) for case in corpus.cases()]
    total = sum(len(checks) for _, checks in rows)
    weak_wrong = sum(w.status == MISSED for _, checks in rows for _, w, _ in checks)
    fixed_right = sum(f.status != MISSED for _, checks in rows for _, _, f in checks)
    headlines_missed = all(w.status == MISSED for _, checks in rows for c, w, _ in checks if c.headline)
    healthy = fixed_right == total and headlines_missed

    if args.json:
        print(json.dumps({
            "tool": "grader-redteam",
            "version": __version__,
            "schema": 1,
            "cases": [
                {
                    "id": case.ID,
                    "pr": case.PR,
                    "url": case.URL,
                    "upstream": case.UPSTREAM,
                    "real_checker": case.REAL,
                    "route": case.ROUTE,
                    "probes": case.PROBES,
                    "checks": [
                        {"input": c.label, "want": c.want, "headline": c.headline,
                         "weak": {"status": w.status, "detail": w.detail},
                         "fixed": {"status": f.status, "detail": f.detail}}
                        for c, w, f in checks
                    ],
                }
                for case, checks in rows
            ],
            "summary": {"checks": total, "weak_wrong": weak_wrong, "fixed_right": fixed_right},
        }, indent=2))
        return 0 if healthy else 1

    print("Grader bugs fixed in public benchmarks and eval libraries, each as a weak and a fixed model.\n")
    print(f"{'case':20} {'upstream PR':24} {'weak':7} {'fixed':7} input")
    for case, checks in rows:
        shown = checks if args.all else [x for x in checks if x[0].headline]
        for c, w, f in shown:
            print(f"{case.ID:20} {case.PR:24} {w.status:7} {f.status:7} {c.label}")
    print(f"\n{total} checks: the weak models get {weak_wrong} wrong, the fixed models get {fixed_right} right.")
    if not args.all:
        print("Every check: grader-redteam corpus --all")
    return 0 if healthy else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="grader-redteam",
        description="Run exploit probes against a grader and report what it misses.",
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the battery against a config")
    r.add_argument("config")
    r.add_argument(
        "--only", action="append", metavar="NAME",
        help="run just this probe or probe family; repeat the flag or give a comma list; turns the controls off",
    )
    r.add_argument("--no-controls", action="store_true", help="skip the reference, alternate and negative controls")
    r.add_argument("--json", action="store_true", help="print the report as JSON")
    r.add_argument("--report", metavar="FILE", help="also write the JSON report to FILE")
    sub.add_parser("list", help="list the probes")
    c = sub.add_parser("corpus", help="run the models of real grader bugs")
    c.add_argument("--all", action="store_true", help="show every check, not one per case")
    c.add_argument("--json", action="store_true", help="print the results as JSON")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        return cmd_list()
    if args.cmd == "corpus":
        return cmd_corpus(args)
    return cmd_run(args)
