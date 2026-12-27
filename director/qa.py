"""Measure the rendered reel with the SAME analyzer used on the references and check it
against director/data/viral_rules.json + the blueprint pre-check.

    python -m director qa --video videos/x
"""
from __future__ import annotations

import json
from pathlib import Path

from .analyze import analyze
from .classify import load_archetypes


def qa(video: Path) -> dict:
    final = video / "output" / "final.mp4"
    if not final.exists():
        raise SystemExit(f"{final} not found; run assemble first")
    bp = json.loads((video / "plan" / "blueprint.json").read_text(encoding="utf-8"))
    an = analyze(final, video / "output" / "qa")
    lo, hi = load_archetypes()[bp["archetype"]]["beat_sec"]
    dur = an["meta"]["duration"]
    first_change = an["hook"]["first_cut_sec"]
    beat0 = bp["beats"][0]["duration_sec"] if bp["beats"] else dur
    lufs = an["audio"].get("integrated_lufs")
    shot_med = sorted(b["duration_sec"] for b in bp["beats"])[len(bp["beats"]) // 2] if bp["beats"] else dur
    checks = {
        "format_1080x1920": an["meta"]["width"] == 1080 and an["meta"]["height"] == 1920,
        "duration_band": 40 <= dur <= 110,
        "hook_motion": an["hook"]["hook_motion"] >= 0.08,
        "first_change_3s": (first_change is not None and first_change <= 3.0) or beat0 <= 3.0
                           or an["hook"]["hook_motion"] >= 0.1,
        "loudness": lufs is not None and -15.0 <= lufs <= -13.0,
        "shot_length_band": lo * 0.7 <= shot_med <= hi * 1.4,
        "voice_sync": abs(dur - bp.get("voice_total_sec", dur)) <= 0.15,
    }
    pre = bp.get("viral_precheck", {}).get("checks", {})
    report = {"video": str(final), "measured": {"duration_sec": round(dur, 2),
              "hook_motion": an["hook"]["hook_motion"], "first_change_sec": first_change,
              "integrated_lufs": lufs, "shot_median_sec": shot_med},
              "render_checks": checks, "plan_checks": pre,
              "passed": all(checks.values()) and all(pre.values()),
              "contact_sheet": str(video / "output" / "qa" / "contact_sheet.jpg"),
              "next": "Look at the contact sheet: subject never covered by text, labels on their points, no artefacts."}
    (video / "output" / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
