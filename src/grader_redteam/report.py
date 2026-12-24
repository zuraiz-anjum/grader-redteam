"""The machine-readable report."""

from __future__ import annotations

from . import __version__
from .probes import CAUGHT, MISSED, OK, SKIPPED

SCHEMA = 1


def build(results, config: str) -> dict:
    counts = {s: sum(r.status == s for r in results) for s in (CAUGHT, OK, MISSED, SKIPPED)}
    return {
        "tool": "grader-redteam",
        "version": __version__,
        "schema": SCHEMA,
        "config": config,
        "results": [
            {
                "name": r.name,
                "family": r.family,
                "status": r.status,
                "detail": r.detail,
                "motivated_by": [_link(ref) for ref in r.motivated_by],
            }
            for r in results
        ],
        "summary": {"checks": len(results), **{k.lower(): v for k, v in counts.items()}},
    }


def _link(ref: str) -> dict:
    repo, num = ref.split("#")
    return {"pr": ref, "url": f"https://github.com/{repo}/pull/{num}"}
