"""Strategy version registry: one change at a time, each one proven.

``fxbot/versions.json`` holds every version ever tried: its parent, the single
change it made, the hypothesis behind it, its validation results and its status.

An experiment becomes the new *current* version only if, on the same strict
validation as its parent, it:
- passes at least as many checks,
- makes more R over the walk-forward (unseen) trades,
- has a profit factor at least as high, and
- has no higher Monte Carlo chance of loss.
Otherwise it is recorded as rejected, with the numbers, so it isn't tried again.

A version is "approved" for real money only when it passes all checks. Being
current doesn't make it approved.
"""

import json
import os
from datetime import datetime, timezone
from typing import Dict, Optional

import pandas as pd

from .validate import Validation, validate

REGISTRY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "versions.json")


def _summary(v: Validation) -> dict:
    return {"score": v.score, "approved": v.approved, "params": v.params,
            "walk_forward_r": round(v.oos["total_r"], 2), "trades": v.oos["trades"],
            "profit_factor": round(v.oos["profit_factor"], 3),
            "win_rate": round(v.oos["win_rate"], 1),
            "mc_loss_prob": round(v.monte_carlo["loss_prob"], 3),
            "mc_dd95": round(v.monte_carlo["p95_dd"], 1),
            "folds_r": [round(f["total_r"], 1) for f in v.folds],
            "checks": {c.name: {"value": c.value, "passed": c.passed} for c in v.checks}}


def load(path: str = REGISTRY) -> dict:
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {"current": None, "versions": []}


def save(reg: dict, path: str = REGISTRY) -> None:
    with open(path, "w") as f:
        json.dump(reg, f, indent=2)


def current(reg: dict) -> Optional[dict]:
    return next((v for v in reg["versions"] if v["id"] == reg["current"]), None)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init(strategy: str, pairs: Dict[str, pd.DataFrame], path: str = REGISTRY) -> dict:
    """Create v1 from the plain strategy if the registry is empty."""
    reg = load(path)
    if reg["versions"]:
        return reg
    v = validate(strategy, pairs)
    reg["versions"].append({"id": "v1", "parent": None, "strategy": strategy, "change": {},
                            "hypothesis": "Baseline: the strategy as tested by the search.",
                            "created": _now(), "status": "current", "result": _summary(v)})
    reg["current"] = "v1"
    save(reg, path)
    return reg


def better(child: dict, parent: dict) -> (bool, str):
    reasons = []
    if child["score"] < parent["score"]:
        reasons.append(f"fewer checks passed ({child['score']} vs {parent['score']})")
    if child["walk_forward_r"] <= parent["walk_forward_r"]:
        reasons.append(f"walk-forward not better ({child['walk_forward_r']:+.1f}R vs {parent['walk_forward_r']:+.1f}R)")
    if child["profit_factor"] < parent["profit_factor"]:
        reasons.append(f"lower profit factor ({child['profit_factor']:.2f} vs {parent['profit_factor']:.2f})")
    if child["mc_loss_prob"] > parent["mc_loss_prob"]:
        reasons.append(f"higher chance of loss ({child['mc_loss_prob']:.0%} vs {parent['mc_loss_prob']:.0%})")
    return (not reasons, "; ".join(reasons) or "better on every gate measure")


def experiment(change: dict, hypothesis: str, pairs: Dict[str, pd.DataFrame],
               path: str = REGISTRY) -> dict:
    """Validate the current version plus ``change`` and record the outcome."""
    reg = load(path)
    parent = current(reg)
    if parent is None:
        raise RuntimeError("No current version; run init first")
    merged = {**parent["change"], **change}
    tried = next((v for v in reg["versions"]
                  if v["strategy"] == parent["strategy"] and v["change"] == merged), None)
    if tried:
        raise RuntimeError(f"This exact setup was already tested as {tried['id']} ({tried['status']})")
    v = validate(parent["strategy"], pairs, extra=merged)
    child = _summary(v)
    ok, why = better(child, parent["result"])
    vid = f"v{len(reg['versions']) + 1}"
    entry = {"id": vid, "parent": parent["id"], "strategy": parent["strategy"], "change": merged,
             "hypothesis": hypothesis, "created": _now(),
             "status": "current" if ok else "rejected", "verdict": why, "result": child}
    if ok:
        parent["status"] = "superseded"
        reg["current"] = vid
    reg["versions"].append(entry)
    save(reg, path)
    return entry
