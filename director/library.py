"""Grow the labelled reference library so classification and rules improve over time."""
from __future__ import annotations

import json
from pathlib import Path

from .classify import load_archetypes

LIB = Path(__file__).parent / "data" / "reference_library.json"


def add(analysis: Path, label: str) -> dict:
    if label not in load_archetypes():
        raise SystemExit(f"unknown label; choose from {list(load_archetypes())}")
    r = json.loads(Path(analysis).read_text(encoding="utf-8"))
    lib = json.loads(LIB.read_text(encoding="utf-8"))
    post = r.get("post", {})
    rid = (post.get("url") or r["source"]).rstrip("/").split("/")[-1]
    lib["reels"] = [x for x in lib["reels"] if x["id"] != rid]
    lib["reels"].append({
        "id": rid, "label": label, "url": post.get("url"), "account": post.get("channel"),
        "likes": post.get("likes"), "duration": round(r["meta"]["duration"], 2),
        "caption": (post.get("caption") or "")[:200],
        "pacing": {k: r["pacing"][k] for k in ("cut_count", "shot_median_sec", "cuts_per_10s")},
        "colour": r["colour"], "motion": r["motion"], "hook": r["hook"], "audio": r.get("audio", {})})
    LIB.write_text(json.dumps(lib, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"added": rid, "label": label, "library_size": len(lib["reels"])}
