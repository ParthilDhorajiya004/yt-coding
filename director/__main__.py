"""yt-coding auto-director CLI.

  python -m director check-env
  python -m director new --slug somnath-baan-stambh [--reference URL_OR_FILE] [--topic "..."]
  python -m director analyze --input URL_OR_FILE --out videos/<slug>/reference
  python -m director classify --video videos/<slug>            (reference -> archetype candidates)
  python -m director confirm --video videos/<slug> --archetype clay_diorama   (after visual check)
  python -m director decide --video videos/<slug>               (brief.json -> blueprint + shots)
  python -m director retime --video videos/<slug>               (after voiceover)
  python -m director build --video videos/<slug> [--preview] [--only b01_hook]
  python -m director assemble --video videos/<slug> [--music m.wav] [--whoosh w.wav]
  python -m director qa --video videos/<slug>
  python -m director library add --analysis A.json --label clay_diorama
  python -m director library self-test
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _p(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_new(a) -> None:
    slug = re.sub(r"[^a-z0-9-]+", "-", a.slug.lower()).strip("-")
    video = REPO / "videos" / f"{dt.date.today().isoformat()}_{slug}"
    for sub in ("reference", "research", "plan", "shots", "audio", "output"):
        (video / sub).mkdir(parents=True, exist_ok=True)
    tmpl = json.loads((REPO / "schemas" / "brief.example.json").read_text(encoding="utf-8"))
    tmpl["topic"] = a.topic or tmpl["topic"]
    bp = video / "research" / "brief.json"
    if not bp.exists():
        bp.write_text(json.dumps(tmpl, indent=2, ensure_ascii=False), encoding="utf-8")
    out = {"video": str(video)}
    if a.reference:
        from .analyze import analyze_input
        from .classify import classify
        an = analyze_input(a.reference, video / "reference")
        out["analysis"] = {"duration": an["meta"]["duration"], **an["pacing"], "cuts": None}
        out["style"] = classify(video / "reference" / "analysis.json", video / "research" / "style_report.json")
    _p(out)


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m director", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-env")
    s = sub.add_parser("new"); s.add_argument("--slug", required=True); s.add_argument("--reference"); s.add_argument("--topic")
    s = sub.add_parser("analyze"); s.add_argument("--input", required=True); s.add_argument("--out", required=True, type=Path)
    s = sub.add_parser("classify"); s.add_argument("--video", type=Path); s.add_argument("--analysis", type=Path)
    s = sub.add_parser("confirm"); s.add_argument("--video", required=True, type=Path); s.add_argument("--archetype", required=True)
    for name in ("decide", "retime", "qa"):
        s = sub.add_parser(name); s.add_argument("--video", required=True, type=Path)
    s = sub.add_parser("build"); s.add_argument("--video", required=True, type=Path)
    s.add_argument("--preview", action="store_true"); s.add_argument("--only", nargs="*"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("assemble"); s.add_argument("--video", required=True, type=Path)
    s.add_argument("--music", type=Path); s.add_argument("--whoosh", type=Path)
    s = sub.add_parser("library"); s.add_argument("action", choices=["add", "self-test"])
    s.add_argument("--analysis", type=Path); s.add_argument("--label")
    a = ap.parse_args()

    if a.cmd == "check-env":
        from .check_env import check
        _p(check())
    elif a.cmd == "new":
        cmd_new(a)
    elif a.cmd == "analyze":
        from .analyze import analyze_input
        r = analyze_input(a.input, a.out)
        _p({k: r[k] for k in ("meta", "pacing", "colour", "motion", "hook", "audio")})
    elif a.cmd == "classify":
        from .classify import classify
        ana = a.analysis or (a.video / "reference" / "analysis.json")
        out = (a.video / "research" / "style_report.json") if a.video else None
        _p(classify(ana, out))
    elif a.cmd == "confirm":
        from .classify import load_archetypes
        if a.archetype not in load_archetypes():
            sys.exit(f"unknown archetype; choose from {list(load_archetypes())}")
        p = a.video / "research" / "style_report.json"
        rep = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        rep["confirmed_archetype"] = a.archetype
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        _p({"confirmed_archetype": a.archetype})
    elif a.cmd == "decide":
        from .decide import decide
        bp = decide(a.video)
        _p({"archetype": bp["archetype"], "why": bp["why_archetype"],
            "beats": [(b["id"], b["recipe"], b["camera"]["move"], b["duration_sec"]) for b in bp["beats"]],
            "viral_precheck": bp["viral_precheck"]})
    elif a.cmd == "retime":
        from .retime import retime
        _p(retime(a.video))
    elif a.cmd == "build":
        from .build import build
        _p(build(a.video, preview=a.preview, only=a.only, force=a.force))
    elif a.cmd == "assemble":
        from .assemble import assemble
        _p(assemble(a.video, a.music, a.whoosh))
    elif a.cmd == "qa":
        from .qa import qa
        r = qa(a.video)
        _p(r)
        sys.exit(0 if r["passed"] else 3)
    elif a.cmd == "library":
        from .classify import self_test
        if a.action == "self-test":
            self_test()
        else:
            from .library import add
            _p(add(a.analysis, a.label))


if __name__ == "__main__":
    main()
