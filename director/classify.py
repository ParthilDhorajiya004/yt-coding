"""Which production archetype does a reference reel belong to?

Nearest-centroid on measured features, calibrated on the labelled reference library
(director/data/reference_library.json). It returns ranked candidates with distances; the agent
must confirm the top pick by looking at contact_sheet.jpg (the visual check in the skill), because
12 calibration reels are not enough to trust numbers alone.

    python -m director classify --analysis videos/x/reference/analysis.json
    python -m director classify --self-test      # leave-one-out accuracy on the library
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

DATA = Path(__file__).parent / "data"

FEATURES = [
    ("colour", "brightness"),
    ("colour", "saturation"),
    ("colour", "white_ratio"),
    ("colour", "dark_ratio"),
    ("colour", "colourfulness"),
    ("colour", "cool_ratio"),
    ("motion", "motion_mean"),
    ("pacing", "cuts_per_10s"),
]


def _vec(rec: dict) -> np.ndarray:
    v = []
    for grp, key in FEATURES:
        x = float(rec[grp][key])
        if key == "cuts_per_10s":
            x = math.log1p(x)
        v.append(x)
    return np.array(v)


def load_library() -> list[dict]:
    return json.loads((DATA / "reference_library.json").read_text(encoding="utf-8"))["reels"]


def load_archetypes() -> dict:
    return json.loads((DATA / "archetypes.json").read_text(encoding="utf-8"))


def _fit(lib: list[dict]):
    X = np.stack([_vec(r) for r in lib])
    mu, sd = X.mean(0), X.std(0) + 1e-6
    Z = (X - mu) / sd
    labels = sorted({r["label"] for r in lib})
    cents = {l: Z[[i for i, r in enumerate(lib) if r["label"] == l]].mean(0) for l in labels}
    return mu, sd, cents


def classify_record(rec: dict, lib: list[dict] | None = None) -> list[dict]:
    lib = lib if lib is not None else load_library()
    mu, sd, cents = _fit(lib)
    z = (_vec(rec) - mu) / sd
    ranked = sorted(((float(np.linalg.norm(z - c)), l) for l, c in cents.items()))
    # nearest single reels, for explanation
    near = sorted(((float(np.linalg.norm(z - (_vec(r) - mu) / sd)), r["id"], r["label"]) for r in lib))[:3]
    return [{"archetype": l, "distance": round(d, 3)} for d, l in ranked], [
        {"id": i, "label": l, "distance": round(d, 3)} for d, i, l in near]


def classify(analysis_path: Path, out: Path | None = None) -> dict:
    rec = json.loads(Path(analysis_path).read_text(encoding="utf-8"))
    ranked, near = classify_record(rec)
    arche = load_archetypes()
    top = ranked[0]["archetype"]
    margin = ranked[1]["distance"] - ranked[0]["distance"] if len(ranked) > 1 else 99
    report = {
        "analysis": str(analysis_path),
        "ranked": ranked,
        "nearest_reference_reels": near,
        "pick": top,
        "confidence": "high" if margin > 0.8 else "medium" if margin > 0.3 else "low",
        "needs_visual_confirmation": True,
        "visual_checklist": arche[top]["visual_signature"],
        "self_test": self_test(quiet=True),
    }
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def self_test(quiet: bool = False) -> dict:
    lib = load_library()
    hits, rows = 0, []
    for i, r in enumerate(lib):
        rest = lib[:i] + lib[i + 1:]
        if not any(x["label"] == r["label"] for x in rest):
            rows.append({"id": r["id"], "label": r["label"], "pred": None, "note": "only example of its class"})
            continue
        ranked, _ = classify_record(r, rest)
        ok = ranked[0]["archetype"] == r["label"]
        hits += ok
        rows.append({"id": r["id"], "label": r["label"], "pred": ranked[0]["archetype"], "ok": ok})
    tested = sum(1 for x in rows if x.get("pred"))
    res = {"leave_one_out_accuracy": round(hits / max(tested, 1), 3), "tested": tested, "rows": rows}
    if not quiet:
        print(json.dumps(res, indent=2))
    return {"leave_one_out_accuracy": res["leave_one_out_accuracy"], "tested": tested}
