"""Fit every shot to the real voiceover (run after the voice step, before rendering).

Reads audio/voiceover_timing.json (written by scripts/generate_gujarati_voice.py: lines with
id, start_sec, shot_duration_sec) and rewrites shots/<id>/shot.json durations and overlay
timings, so picture length always equals voice length. This is the fix for the old pipeline,
whose 42 s video dropped the last 15 s of a 57 s voiceover.
"""
from __future__ import annotations

import json
from pathlib import Path

from .decide import caption_chunks


def _read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def voice_segments(timing: dict) -> dict[str, float]:
    lines = timing["lines"]
    total = float(timing.get("total_duration_sec") or 0)
    seg = {}
    for i, l in enumerate(lines):
        if i + 1 < len(lines):
            seg[l["id"]] = round(float(lines[i + 1]["start_sec"]) - float(l["start_sec"]), 3)
        else:
            end = total or float(l.get("end_sec", 0)) + float(l.get("pause_after_sec", 0))
            seg[l["id"]] = round(max(end - float(l["start_sec"]), float(l.get("shot_duration_sec", 0) or 0)), 3)
    return seg


def retime(video: Path) -> dict:
    timing = _read(video / "audio" / "voiceover_timing.json")
    bp_path = video / "plan" / "blueprint.json"
    bp = _read(bp_path)
    seg = voice_segments(timing)
    missing = [b["id"] for b in bp["beats"] if b["id"] not in seg]
    if missing:
        raise SystemExit(f"voiceover_timing.json has no line for beats {missing}; "
                         f"generate the voice from audio/script_lines.json so ids match.")
    report = []
    for b in bp["beats"]:
        sp = video / "shots" / b["id"] / "shot.json"
        shot = _read(sp)
        old, new = float(shot["duration_sec"]), seg[b["id"]]
        k = new / old if old else 1.0
        kept = []
        for o in shot["overlays"]:
            if o["type"] == "caption":
                continue
            o = dict(o)
            o["start"] = round(o.get("start", 0) * k, 3)
            o["end"] = round(min(o.get("end", old) * k, new - 0.05), 3)
            kept.append(o)
        kept.extend(caption_chunks(b.get("narration") or "", new))
        shot["duration_sec"], shot["overlays"] = new, kept
        sp.write_text(json.dumps(shot, indent=2, ensure_ascii=False), encoding="utf-8")
        b["duration_sec"], b["overlays"] = new, kept
        report.append({"id": b["id"], "planned": old, "voice": new})
    bp["voice_total_sec"] = round(sum(seg.values()), 3)
    bp_path.write_text(json.dumps(bp, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"voice_total_sec": bp["voice_total_sec"], "beats": report}
