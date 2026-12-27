"""Auto-director: turn a researched brief into a production blueprint.

The agent does the creative R&D (facts, script lines, places) and writes research/brief.json.
This module makes every production decision with code, and records WHY for each one:
archetype, recipe per beat, camera move, overlays, durations, asset requests, and a viral
pre-check against director/data/viral_rules.json.

    python -m director decide --video videos/2026-12-28_somnath
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .classify import load_archetypes

DATA = Path(__file__).parent / "data"
REPO = Path(__file__).resolve().parents[1]
WORDS_PER_SEC = 2.43       # measured from the user's own Gujarati voiceover (final_vo timing)
PAUSE_SEC = 0.18           # measured pause_after between lines in the same voiceover
MEASURE_UNITS = {"m", "meter", "metre", "meters", "metres", "ft", "feet", "मीटर", "फीट", "મીટર", "ફૂટ"}  # heights only; distances become counters
QUESTION_MARKERS = ["?", "kyon", "kyun", "kaise", "why", "how", "kem", "kevi", "રહસ્ય", "रहस्य",
                    "क्यों", "कैसे", "કેમ", "કેવી", "mystery", "secret"]
DIRECTION_WORDS = {"south": (0.5, 0.92), "north": (0.5, 0.1), "east": (0.92, 0.5), "west": (0.08, 0.5),
                   "down": (0.5, 0.92), "up": (0.5, 0.1)}

# beat kind -> which recipe handles it, per archetype group
SUBJECT_KINDS = {"hook", "reveal", "mystery", "fact_number", "detail"}
LOCATION_KINDS = {"location", "route", "region"}
CROWD_KINDS = {"history_event", "crowd", "journey", "battle"}
ENGINEERING_KINDS = {"engineering", "comparison", "structure", "cutaway"}


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def estimate_seconds(text: str) -> float:
    words = max(1, len(text.split()))
    return round(words / WORDS_PER_SEC + PAUSE_SEC, 2)


def pick_archetype(brief: dict, video: Path) -> tuple[str, list[str]]:
    why = []
    if brief.get("archetype"):
        why.append(f"brief.archetype set explicitly to '{brief['archetype']}' (agent/visual decision wins).")
        return brief["archetype"], why
    sr = video / "research" / "style_report.json"
    if sr.exists():
        rep = _read(sr)
        if rep.get("confirmed_archetype"):
            why.append(f"reference confirmed visually as '{rep['confirmed_archetype']}'.")
            return rep["confirmed_archetype"], why
        why.append(f"reference classified as '{rep['pick']}' (confidence {rep['confidence']}, not yet visually confirmed).")
        return rep["pick"], why
    # topic-only: choose by what the beats need most
    kinds = [b.get("kind", "") for b in brief.get("beats", [])]
    score = {
        "map_infographic": sum(k in LOCATION_KINDS for k in kinds) * 1.5,
        "clay_diorama": sum(k in SUBJECT_KINDS for k in kinds) * 1.2 + 0.5,
        "stylized_3d_story": sum(k in CROWD_KINDS for k in kinds) * 1.3,
        "engineering_cutaway": sum(k in ENGINEERING_KINDS for k in kinds) * 1.5,
    }
    best = max(score, key=score.get)
    why.append(f"no reference: chose '{best}' because beat kinds score {score} (subject-heavy topics default to clay_diorama, the most common style among the references).")
    return best, why


HOOK_MAX_SEC = 3.0   # first_change_3s rule: the first visual change must land within 3 s


def split_long_hook(beats: list[dict]) -> tuple[list[dict], str | None]:
    """If the hook line runs longer than ~3 s, split it into two shots at a natural break so the
    first cut lands before 3 s (first_change_3s + hook_motion rules). The second half becomes a
    distinct 'reveal' shot (own still, own camera move) and takes over the hook's number."""
    if not beats or beats[0].get("kind") != "hook":
        return beats, None
    hook = beats[0]
    words = (hook.get("narration") or "").split()
    if estimate_seconds(hook.get("narration", "")) <= HOOK_MAX_SEC + 0.3 or len(words) < 6:
        return beats, None
    target = max(3, int((HOOK_MAX_SEC - 0.2) * WORDS_PER_SEC))
    cands = [i for i in range(max(2, target - 2), min(len(words) - 2, target + 2) + 1)
             if words[i - 1][-1:] in ",.?!…।" or words[i - 1].endswith("...")]
    k = cands[0] if cands else min(target, len(words) - 2)
    a = dict(hook, narration=" ".join(words[:k]), _pause=0.05)
    b = {"id": f"{hook.get('id', 'b01_hook')}b", "kind": "reveal", "narration": " ".join(words[k:]),
         "on_screen": None, "subject": hook.get("subject"),
         "subject_description": "wide establishing view of the setting: " + (hook.get("subject_description") or hook.get("subject") or ""),
         "place": hook.get("place")}
    for key in ("number", "direction", "direction_label"):
        if key in a:
            b[key] = a.pop(key)
    note = (f"first_change_3s/hook_motion: hook line ({estimate_seconds(hook['narration'])} s) split after "
            f"{k} words into {a.get('id')} + {b['id']} so the first cut lands before {HOOK_MAX_SEC} s.")
    return [a, b] + beats[1:], note


def recipe_for(kind: str, arche_key: str, arche: dict, has_place: bool) -> tuple[str, str, str]:
    """Return (recipe, look, reason)."""
    primary = arche["recipes"]["primary"]
    look = arche["recipes"]["look"]
    if kind in LOCATION_KINDS or (kind == "hook" and arche_key == "map_infographic"):
        mlook = "glow_dark" if arche_key in ("map_infographic", "engineering_cutaway") else "clay_white"
        return "map_shot", mlook, f"'{kind}' beat shows where something is -> code map (GeoJSON), look {mlook}."
    if kind in CROWD_KINDS:
        blook = "dark_cutaway" if arche_key == "engineering_cutaway" else "clay_white"
        return "blender_hero", blook, f"'{kind}' needs people moving -> Blender mannequin crowd (2.5D cannot animate figures)."
    if kind in ENGINEERING_KINDS:
        blook = "dark_cutaway" if arche_key == "engineering_cutaway" else "clay_white"
        return "blender_hero", blook, f"'{kind}' needs true 3D (cutaway/orbit/scale comparison) -> Blender."
    if kind == "cta":
        return primary, look, "CTA reuses the archetype's primary recipe so the last frame can loop to the first."
    if primary == "diorama_shot":
        return "diorama_shot", look, f"'{kind}' is a subject shot; archetype '{arche_key}' -> AI still + code 2.5D camera (no morphing)."
    if primary == "map_shot":
        return ("map_shot", look, f"map-led archetype; '{kind}' kept on the map.") if has_place else (
            "diorama_shot", "clay_white", f"'{kind}' has no place to show on a map -> diorama still.")
    return primary, look, f"archetype '{arche_key}' primary recipe for '{kind}'."


def caption_chunks(text: str, dur: float, max_words: int = 4) -> list[dict]:
    words = text.split()
    if not words:
        return []
    chunks = [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]
    total = sum(len(c) for c in chunks)
    t, out = 0.05, []
    usable = max(0.5, dur - 0.15)
    for c in chunks:
        d = usable * len(c) / total
        out.append({"type": "caption", "text": c, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out


def _fmt_number(n) -> str:
    try:
        n = float(n)
        return f"{int(n):,}" if n.is_integer() else f"{n:,}"
    except (TypeError, ValueError):
        return str(n)


def overlays_for(beat: dict, recipe: str, dur: float, anchors: list[dict], arche: dict) -> tuple[list[dict], list[str]]:
    ov, why = [], []
    main = anchors[0]["id"] if anchors else None
    kind = beat.get("kind", "")
    on = beat.get("on_screen")
    if kind == "hook" and on:
        ov.append({"type": "title", "text": on, "start": 0.0, "end": min(dur, 2.6)})
        why.append("hook: big title pop in the first frames (question_hook / hook_motion rules).")
    elif on and main:
        ov.append({"type": "callout", "anchor": main, "text": on, "start": 0.3, "end": dur - 0.2,
                   **({"font_size": 40} if recipe == "map_shot" else {})})
        why.append("on_screen text pinned to the subject as a callout (labels follow the 3D point).")
    num = beat.get("number")
    if num and main:
        unit = str(num.get("unit", "")).strip()
        if unit.lower() in MEASURE_UNITS and len(anchors) >= 2:
            ov.append({"type": "measure", "from_anchor": anchors[1]["id"], "to_anchor": main,
                       "text": f"{_fmt_number(num['value'])} {unit}", "start": 0.4, "end": dur - 0.2})
            why.append("number with a length unit -> measurement line between two anchors.")
        else:
            # in the hook the title owns the first ~2.5 s; the counter follows it (no collision, 2nd interrupt)
            c0 = min(2.4, max(0.3, dur - 2.0)) if kind == "hook" and on else 0.3
            ov.append({"type": "counter", "anchor": main, "from": 0, "to": num["value"],
                       "suffix": f" {unit}" if unit else "", "start": c0, "end": min(dur - 0.2, c0 + 2.6)})
            why.append("number -> rolling counter (number_on_screen_early rule)"
                       + ("; sequenced after the hook title." if c0 > 0.3 else "."))
    if beat.get("direction") and main:
        to = DIRECTION_WORDS.get(str(beat["direction"]).lower())
        if to:
            ov.append({"type": "arrow", "from_anchor": main, "to": list(to), "text": beat.get("direction_label", ""),
                       "start": 0.6, "end": dur - 0.2})
            why.append(f"direction '{beat['direction']}' -> glowing arrow.")
    if kind in ("mystery", "reveal", "hook") and main and "scan_ring" in arche["overlays"]:
        ov.append({"type": "scan_ring", "anchor": main, "start": 0.2, "end": min(dur - 0.2, 3.5)})
        why.append("mystery/reveal -> holographic scan ring on the subject.")
    ov.extend(caption_chunks(beat.get("narration", ""), dur))
    why.append("captions on every beat (captions_always rule); timings re-fitted to the real voice by `retime`.")
    return ov, why


def anchors_for(beat: dict, recipe: str, places: dict) -> list[dict]:
    if beat.get("anchors"):
        return beat["anchors"]
    if recipe == "map_shot":
        pid = beat.get("place")
        out = []
        for p in ([pid] if pid else []) + beat.get("extra_places", []):
            if p in places:
                out.append({"id": p, "geo": [places[p]["lon"], places[p]["lat"]]})
        return out
    if recipe == "diorama_shot":
        return [{"id": "subject", "uv": [0.5, 0.38], "review": True},
                {"id": "base", "uv": [0.5, 0.72], "review": True}]
    # blender_hero named landmarks (see recipes/blender_hero scene_info.json)
    return [{"id": "top", "landmark": "spire_top"}, {"id": "base", "landmark": "base"},
            {"id": "gate", "landmark": "gate"}]


def still_prompt(beat: dict, look: str, brief: dict) -> str:
    style = {
        "clay_white": "white clay miniature diorama, matte off-white surfaces, soft overcast daylight, pale blue water, "
                      "tilt-shift miniature feel, faceless matte blue mannequin figures for scale, clean premium museum-model look",
        "realistic": "highly detailed realistic architectural diorama, natural stone textures, soft daylight, "
                     "faceless matte blue mannequin figures for scale, cinematic depth",
    }.get(look, "clean premium 3D diorama")
    subject = beat.get("subject_description") or beat.get("subject") or brief.get("topic", "")
    return (f"{subject}. {style}. Vertical 9:16 composition, subject centred in the upper-middle third, "
            f"slightly elevated three-quarter view, empty margins top and bottom for captions. "
            f"Absolutely no text, letters, numbers, logos or watermarks.")


def viral_precheck(blueprint: dict) -> dict:
    beats = blueprint["beats"]
    total = sum(b["duration_sec"] for b in beats)
    hook = beats[0] if beats else {}
    hook_text = (hook.get("narration", "") + " " + (hook.get("on_screen") or "")).lower()
    first_num = None
    t = 0.0
    for b in beats:
        for o in b["overlays"]:
            if o["type"] in ("counter", "measure") or re.search(r"\d", o.get("text", "") or ""):
                first_num = round(t + o.get("start", 0), 2) if first_num is None else first_num
        t += b["duration_sec"]
    cams = [b["camera"]["move"] for b in beats]
    checks = {
        "duration_band": 40 <= total <= 110,
        "question_hook": any(m in hook_text for m in QUESTION_MARKERS),
        "number_on_screen_early": first_num is not None and first_num <= 4.0,
        "comment_cta": bool(beats) and beats[-1].get("kind") == "cta",
        "no_repeat_camera": all(a != b for a, b in zip(cams, cams[1:])),
        "captions_always": all(any(o["type"] in ("caption", "callout", "title") for o in b["overlays"]) for b in beats),
        "strong_hook_camera": bool(beats) and beats[0]["camera"]["strength"] >= 0.8,
    }
    rules = {r["id"]: r for r in _read(DATA / "viral_rules.json")["rules"]}
    fixes = [rules[k]["fix"] if k in rules else "Open with a strong (>=0.8) camera move." for k, ok in checks.items() if not ok]
    return {"estimated_duration_sec": round(total, 2), "first_number_sec": first_num,
            "checks": checks, "score": f"{sum(checks.values())}/{len(checks)}", "fixes": fixes}


def decide(video: Path) -> dict:
    brief = _read(video / "research" / "brief.json")
    archetypes = load_archetypes()
    arche_key, arche_why = pick_archetype(brief, video)
    arche = archetypes[arche_key]
    places = {p["id"]: p for p in brief.get("places", [])}
    palette = arche["camera_palette"]
    beats_out, assets, script_lines = [], [], []
    last_move, pal_i = None, 0
    lo, hi = arche["beat_sec"]
    auto_fixes = []
    beats_in = [dict(b) for b in brief["beats"]]
    if beats_in and beats_in[0].get("kind") == "hook" and not beats_in[0].get("number"):
        donor = next((b for b in beats_in[1:] if b.get("number")), None)
        if donor:
            beats_in[0]["number"] = dict(donor["number"])
            auto_fixes.append(f"number_on_screen_early: copied {donor['number']} from {donor.get('id')} into the hook as a counter.")
    beats_in, split_note = split_long_hook(beats_in)
    if split_note:
        auto_fixes.append(split_note)
    for idx, beat in enumerate(beats_in):
        kind = beat.get("kind", "detail")
        bid = beat.get("id") or f"b{idx + 1:02d}_{kind}"
        recipe, look, r_why = recipe_for(kind, arche_key, arche, bool(beat.get("place")))
        if beat.get("recipe"):
            recipe, r_why = beat["recipe"], f"recipe forced by brief: {beat['recipe']}"
        dur = max(estimate_seconds(beat.get("narration", "")), lo * 0.8)
        dur_why = f"{len(beat.get('narration','').split())} words / {WORDS_PER_SEC} w/s + pause; archetype beat band {lo}-{hi}s."
        if dur > hi * 1.5:
            dur_why += " Long beat: consider splitting into two shots."
        # camera
        if kind == "hook":
            move, strength = ("push_in" if last_move != "push_in" else "crane_up"), 1.0
        elif kind == "cta":
            move, strength = "pull_out", 0.6
        else:
            move = palette[pal_i % len(palette)]
            pal_i += 1
            if move == last_move:
                move = palette[pal_i % len(palette)]
                pal_i += 1
            strength = 0.6
        last_move = move
        anchors = anchors_for(beat, recipe, places)
        overlays, o_why = overlays_for(beat, recipe, dur, anchors, arche)
        params: dict = {"look": look}
        if recipe == "map_shot":
            geo = Path(brief.get("geojson") or (REPO / "assets" / "data" / "india_states.geojson"))
            if not geo.is_absolute():
                geo = (video / geo).resolve()
            params.update({"geojson": os.path.relpath(geo, video / "shots" / bid).replace(os.sep, "/"),
                           "focus": brief.get("map_focus", []),
                           "highlight": beat.get("highlight", brief.get("map_highlight", [])),
                           "pins": [{"geo": a["geo"], "start": 0.3} for a in anchors if "geo" in a]})
        elif recipe == "diorama_shot":
            params.update({"image": "still.png", "depth": "depth.png"})
            if idx <= 1:
                params["parallax"] = 2.0   # hook shots: maximum safe parallax budget for motion
            assets.append({"beat": bid, "type": "ai_still", "file": f"shots/{bid}/still.png",
                           "prompt": still_prompt(beat, look, brief),
                           "freevideo_http": {"kind": "image", "aspect": "9:16",
                                              "prompt": still_prompt(beat, look, brief)}})
        elif recipe == "blender_hero":
            params.update({"subject": beat.get("blender_subject", "blockout"),
                           "crowd": beat.get("crowd", {"count": 24} if kind in CROWD_KINDS else {"count": 8})})
            if beat.get("subject_image"):
                params["subject_image"] = beat["subject_image"]
        shot = {"id": bid, "recipe": recipe, "duration_sec": round(dur, 2), "fps": 30, "width": 1080,
                "height": 1920, "camera": {"move": move, "strength": strength, "ease": "inOutSine"},
                "params": params, "anchors": anchors, "overlays": overlays,
                "style": {**arche["palette"], "font": brief.get("font", "Noto Sans Gujarati")}}
        _write(video / "shots" / bid / "shot.json", shot)
        beats_out.append({**{k: beat.get(k) for k in ("kind", "narration", "on_screen")}, "id": bid,
                          "recipe": recipe, "look": look, "duration_sec": round(dur, 2),
                          "camera": shot["camera"], "overlays": overlays,
                          "why": {"recipe": r_why, "duration": dur_why, "overlays": o_why,
                                  "camera": f"rotating archetype palette {palette}; never repeat consecutively"}})
        script_lines.append({"id": bid, "text": beat.get("narration", ""),
                             "pause_after": beat.get("_pause", PAUSE_SEC)})
    bp = {"topic": brief.get("topic"), "language": brief.get("language", "gu"),
          "platform": brief.get("platform", "instagram"), "archetype": arche_key,
          "archetype_name": arche["name"], "why_archetype": arche_why,
          "evidence": arche["evidence"], "auto_fixes": auto_fixes, "beats": beats_out}
    bp["viral_precheck"] = viral_precheck(bp)
    _write(video / "plan" / "blueprint.json", bp)
    _write(video / "audio" / "script_lines.json", script_lines)
    _write(video / "plan" / "asset_requests.json", assets)
    md = ["# Asset requests (the only AI step)", "",
          "Generate each still locally (FreeVideo -> Images, 9:16), save it to the given path, then run `python -m director build`.", ""]
    for a in assets:
        md += [f"## {a['beat']} -> `{a['file']}`", "", "```", a["prompt"], "```", ""]
    (video / "plan" / "asset_requests.md").write_text("\n".join(md), encoding="utf-8")
    return bp
