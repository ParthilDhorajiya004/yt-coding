"""Generate HyperFrames root index.html and all sub-compositions locked to voiceover_timing.json.

Enforces clean 9:16 Reels safe zones (x: 120..888, y: 288..1248), zero giant dark cards over
3D Cycles temple architecture, and hard-killed safe-zone Gujarati captions synced to Kaanha.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

HF_DIR = Path(__file__).resolve().parent
PROJ_DIR = HF_DIR.parent.parent
TIMING_PATH = PROJ_DIR / "audio" / "final_vo" / "voiceover_timing.json"

PLATE_MAP = {
    "01_hook":      ("hook",      "shot_01_hook.mp4"),
    "02_madh":      ("madh",      "shot_02_madh.mp4"),
    "03_khodal":    ("khodal",    "shot_03_khodal.mp4"),
    "04_bahuchar":  ("bahuchar",  "shot_04_bahuchar.mp4"),
    "05_harsiddhi": ("harsiddhi", "shot_05_harsiddhi.mp4"),
    "06_pavagadh":  ("pavagadh",  "shot_06_pavagadh.mp4"),
    "07_ambaji":    ("ambaji",    "shot_07_ambaji.mp4"),
    "08_cta":       ("outro",     "shot_08_cta.mp4"),
}

# Hand-tuned punchy 2-5 word Gujarati caption chunks per shot with optional accent words
CAPTION_CHUNKS = {
    "01_hook": [
        ("ગુજરાતનાં <hl>૬ શક્તિધામ</hl>", ""),
        ("જ્યાં આજે પણ જીવંત છે", "એક <hl>અદભુત રહસ્ય!</hl>"),
    ],
    "02_madh": [
        ("આ યાદીમાં <hl>નંબર ૬</hl>", "કચ્છનું માતાનો મઢ"),
        ("<hl>૧૮૧૯ અને ૨૦૦૧ના</hl>", "ભયાનક ભૂકંપ પછી પણ"),
        ("મા આશાપુરાનું ધામ", "<hl>અડગ ઊભું રહ્યું!</hl>"),
    ],
    "03_khodal": [
        ("<hl>નંબર ૫</hl> • ખોડલધામ", "કાગવડ, રાજકોટ"),
        ("૨૦૧૭માં <hl>૩.૫ લાખ+</hl> ભક્તોએ", "એકસાથે રાષ્ટ્રગાન ગાયું"),
        ("અને રચ્યો ઐતિહાસિક", "<hl>ગિનિસ વર્લ્ડ રેકોર્ડ!</hl>"),
    ],
    "04_bahuchar": [
        ("<hl>નંબર ૪</hl> • બહુચરાજી ધામ", "<hl>૧૭૮૩માં</hl> બંધાયેલું પરિસર"),
        ("જ્યાં થાય છે <hl>૩ મંદિર</hl> અને", "<hl>સ્ફટિક બાલા યંત્રનાં</hl> દર્શન!"),
    ],
    "05_harsiddhi": [
        ("<hl>નંબર ૩</hl> • કોયલા ડુંગર", "પોરબંદર દરિયાકાંઠો"),
        ("સમુદ્રનાં વહાણોની રક્ષા માટે", "માતાજી <hl>તળેટીમાં પધાર્યા!</hl>"),
    ],
    "06_pavagadh": [
        ("<hl>નંબર ૨</hl> • પાવાગઢ", "<hl>૨,૩૭૪ પગથિયાં</hl> ઉપર મહાકાળી"),
        ("<hl>૨૦૨૨માં ~૫૦૦ વર્ષ</hl> પછી", "ફરી લહેરાઈ દિવ્ય ધજા!"),
    ],
    "07_ambaji": [
        ("<hl>નંબર ૧</hl> • અંબાજી શક્તિપીઠ", "અહીં કોઈ મૂર્તિ નહીં..."),
        ("માત્ર <hl>શ્રી વિસો યંત્ર</hl> અને", "<hl>૩૫૮ સુવર્ણ કળશની</hl> પૂજા!"),
    ],
    "08_cta": [
        ("તમારી કુળદેવીનું ધામ કયું?", "<hl>કમેન્ટમાં નામ જરૂર લખજો!</hl>"),
    ],
}


def _strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s)


def _fmt_html(s: str) -> str:
    return s.replace("<hl>", '<span class="hl">').replace("</hl>", "</span>")


def _write_scene_comp(comp_id: str, line: dict, plate_file: str) -> None:
    dur = float(line["shot_duration_sec"])
    lid = str(line["id"])
    rank = str(line["rank"])
    title_gu = str(line["title_gu"])
    sub_gu = str(line["subtitle_gu"])

    if lid == "01_hook":
        hud_html = f"""
    <div id="{comp_id}-hud" class="clip" data-start="0" data-duration="{max(0.5, dur - 0.1):.3f}">
      <div id="{comp_id}-kicker">ગુજરાત • ૬ પવિત્ર શક્તિધામ</div>
      <h1 id="{comp_id}-title">{title_gu}</h1>
      <svg id="{comp_id}-rule" viewBox="0 0 420 8" fill="none">
        <path id="{comp_id}-rule-path" d="M2 4 L418 4" stroke="#F59E0B" stroke-width="5" stroke-linecap="round" pathLength="100" />
      </svg>
      <div id="{comp_id}-sub">{sub_gu}</div>
    </div>"""
        # Keep Frame 0 instantly readable (thumbnail rule!)
        anim_js = f"""
    tl.fromTo("#{comp_id}-kicker", {{ opacity: 1, y: 0 }}, {{ opacity: 1, y: 0, duration: 0.2 }}, 0)
      .to("#{comp_id}-rule-path", {{ strokeDashoffset: 0, duration: 0.65, ease: "power2.out", autoRound: false }}, 0.1)
      .fromTo("#{comp_id}-sub", {{ opacity: 0, y: 12 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }}, 0.25)
      .to("#{comp_id}-hud", {{ opacity: 0, duration: 0.22, ease: "power2.in" }}, {max(0.4, dur - 0.28):.3f});"""
        extra_css = f"""
    #{comp_id}-hud {{
      position: absolute;
      left: 120px;
      top: 296px;
      width: 750px;
    }}
    #{comp_id}-kicker {{
      display: inline-block;
      padding: 8px 20px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.68);
      border: 1.5px solid rgba(251, 191, 36, 0.72);
      color: #FCD34D;
      font-size: 28px;
      font-weight: 700;
    }}
    #{comp_id}-title {{
      margin-top: 16px;
      font-size: 72px;
      line-height: 1.15;
      font-weight: 800;
      color: #FFFDF7;
      text-shadow: 0 6px 24px rgba(0, 0, 0, 0.85);
    }}
    #{comp_id}-rule {{
      margin-top: 12px;
      width: 420px;
      height: 8px;
      display: block;
    }}
    #{comp_id}-rule-path {{
      stroke-dasharray: 100 120;
      stroke-dashoffset: 105;
    }}
    #{comp_id}-sub {{
      margin-top: 10px;
      font-size: 32px;
      font-weight: 600;
      color: #FDE68A;
      text-shadow: 0 4px 16px rgba(0, 0, 0, 0.85);
    }}"""
    elif lid == "08_cta":
        hud_html = f"""
    <div id="{comp_id}-hud" class="clip" data-start="0.1" data-duration="{max(0.5, dur - 0.15):.3f}">
      <div id="{comp_id}-badge">જય માતાજી</div>
      <div id="{comp_id}-title">ગુજરાતના ૬ શક્તિધામ</div>
      <div id="{comp_id}-sub">શેર &amp; સેવ કરો • ગુજરાત યાત્રા</div>
    </div>"""
        anim_js = f"""
    tl.fromTo("#{comp_id}-hud", {{ opacity: 0, scale: 0.94, y: 18 }}, {{ opacity: 1, scale: 1, y: 0, duration: 0.35, ease: "back.out(1.4)" }}, 0.1);"""
        extra_css = f"""
    #{comp_id}-hud {{
      position: absolute;
      left: 120px;
      top: 300px;
      width: 540px;
      padding: 20px 24px;
      border-radius: 22px;
      background: rgba(10, 14, 24, 0.70);
      border: 1.5px solid rgba(251, 191, 36, 0.55);
      text-align: left;
    }}
    #{comp_id}-badge {{
      display: inline-block;
      padding: 5px 16px;
      border-radius: 999px;
      background: linear-gradient(135deg, #F59E0B, #B45309);
      color: #090D16;
      font-size: 28px;
      font-weight: 800;
    }}
    #{comp_id}-title {{
      margin-top: 10px;
      font-size: 46px;
      font-weight: 800;
      color: #FFFDF7;
      line-height: 1.2;
    }}
    #{comp_id}-sub {{
      margin-top: 6px;
      font-size: 28px;
      font-weight: 600;
      color: #FCD34D;
    }}"""
    else:
        hud_html = f"""
    <div id="{comp_id}-pill" class="clip" data-start="0.08" data-duration="{max(0.5, dur - 0.14):.3f}">
      <div id="{comp_id}-rank">{rank}</div>
      <div id="{comp_id}-meta">
        <div id="{comp_id}-name">{title_gu}</div>
        <div id="{comp_id}-sub">{sub_gu}</div>
      </div>
    </div>"""
        anim_js = f"""
    tl.fromTo("#{comp_id}-pill", {{ opacity: 0, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.32, ease: "power3.out" }}, 0.08)
      .to("#{comp_id}-pill", {{ opacity: 0, duration: 0.22, ease: "power2.in" }}, {max(0.5, dur - 0.28):.3f});"""
        extra_css = f"""
    #{comp_id}-pill {{
      position: absolute;
      left: 120px;
      top: 294px;
      max-width: 460px;
      display: flex;
      align-items: center;
      gap: 14px;
      padding: 10px 18px 10px 10px;
      border-radius: 20px;
      background: rgba(10, 12, 20, 0.56);
      border: 1.5px solid rgba(251, 191, 36, 0.52);
    }}
    #{comp_id}-rank {{
      min-width: 68px;
      height: 68px;
      padding: 0 10px;
      border-radius: 14px;
      background: linear-gradient(135deg, #FBBF24, #B45309);
      color: #090D16;
      font-size: 36px;
      font-weight: 900;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    #{comp_id}-meta {{
      display: flex;
      flex-direction: column;
      gap: 2px;
    }}
    #{comp_id}-name {{
      font-size: 32px;
      font-weight: 800;
      line-height: 1.18;
      color: #FFFDF7;
      text-shadow: 0 3px 12px rgba(0, 0, 0, 0.8);
    }}
    #{comp_id}-sub {{
      font-size: 28px;
      font-weight: 600;
      color: #FDE68A;
    }}"""

    html = f"""<template>
  <style>
    @font-face {{
      font-family: "NotoGujarati";
      src: url("assets/fonts/NotoSansGujarati-Regular.ttf") format("truetype");
      font-weight: 100 900;
      font-style: normal;
    }}
    #root {{
      position: absolute;
      inset: 0;
      font-family: "NotoGujarati", sans-serif;
      color: #FFFDF7;
      overflow: hidden;
    }}
    #{comp_id}-plate {{
      position: absolute;
      left: 0;
      top: 0;
      width: 1080px;
      height: 1920px;
      object-fit: cover;
    }}
    #{comp_id}-vignette {{
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(8, 10, 16, 0.36) 0%, rgba(8, 10, 16, 0.0) 28%, rgba(8, 10, 16, 0.0) 64%, rgba(8, 10, 16, 0.42) 100%);
      pointer-events: none;
    }}{extra_css}
  </style>
  <div id="root" data-composition-id="{comp_id}" data-width="1080" data-height="1920">
    <video id="{comp_id}-plate" class="clip" src="assets/plates/{plate_file}" muted playsinline data-start="0" data-duration="{dur:.3f}"></video>
    <div id="{comp_id}-vignette" data-layout-ignore="true"></div>{hud_html}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});{anim_js}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["{comp_id}"] = tl;
  </script>
</template>
"""
    (HF_DIR / "compositions" / f"{comp_id}.html").write_text(html, encoding="utf-8")


def _write_captions_comp(lines: list[dict], total_dur: float) -> None:
    blocks = []
    tweens = []
    cap_idx = 0
    for line in lines:
        lid = str(line["id"])
        s0 = float(line["start_sec"]) + 0.08
        e0 = float(line["end_sec"])
        chunks = CAPTION_CHUNKS[lid]
        weights = [max(1, len(_strip_tags(a + b))) for a, b in chunks]
        total_w = float(sum(weights))
        cur = s0
        span = max(0.4, e0 - s0)

        for idx, ((l1, l2), w) in enumerate(zip(chunks, weights)):
            cid = f"cap-{cap_idx:02d}"
            cap_idx += 1
            cdur = span * (w / total_w)
            cend = e0 if idx == len(chunks) - 1 else round(cur + cdur, 3)
            actual_dur = round(max(0.25, cend - cur), 3)
            line2_html = f'<div class="cap-line">{_fmt_html(l2)}</div>' if l2 else ""
            blocks.append(
                f'    <div id="{cid}" class="cap-group clip" data-start="{cur:.3f}" data-duration="{actual_dur:.3f}">\n'
                f'      <div class="cap-pill">\n'
                f'        <div class="cap-line">{_fmt_html(l1)}</div>\n'
                f'        {line2_html}\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(
                f'    tl.fromTo("#{cid} .cap-pill", {{ opacity: 0, y: 12 }}, {{ opacity: 1, y: 0, duration: 0.16, ease: "power2.out" }}, {cur:.3f})\n'
                f'      .to("#{cid} .cap-pill", {{ opacity: 0, duration: 0.12, ease: "power2.in" }}, {max(cur + 0.1, cur + actual_dur - 0.12):.3f})\n'
                f'      .set("#{cid} .cap-pill", {{ opacity: 0, visibility: "hidden" }}, {cur + actual_dur:.3f});'
            )
            cur = cend

    html = f"""<template>
  <style>
    @font-face {{
      font-family: "NotoGujarati";
      src: url("assets/fonts/NotoSansGujarati-Regular.ttf") format("truetype");
      font-weight: 100 900;
      font-style: normal;
    }}
    #root {{
      position: absolute;
      inset: 0;
      font-family: "NotoGujarati", sans-serif;
      overflow: visible;
    }}
    .cap-group {{
      position: absolute;
      left: 120px;
      top: 1126px;
      width: 760px;
      display: flex;
      justify-content: center;
      text-align: center;
      overflow: visible;
    }}
    .cap-pill {{
      display: inline-flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
      padding: 10px 24px;
      border-radius: 18px;
      background: rgba(10, 12, 20, 0.62);
      border: 1.2px solid rgba(251, 191, 36, 0.34);
      box-shadow: 0 8px 28px rgba(0, 0, 0, 0.55);
      opacity: 0;
    }}
    .cap-line {{
      font-size: 36px;
      font-weight: 800;
      line-height: 1.24;
      color: #FFFDF7;
      text-shadow: 0 2px 10px rgba(0, 0, 0, 0.9);
    }}
    .hl {{
      color: #FBBF24;
    }}
  </style>
  <div id="root" data-composition-id="captions" data-width="1080" data-height="1920">
{chr(10).join(blocks)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(tweens)}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["captions"] = tl;
  </script>
</template>
"""
    (HF_DIR / "compositions" / "captions.html").write_text(html, encoding="utf-8")


def main() -> int:
    timing = json.loads(TIMING_PATH.read_text(encoding="utf-8"))
    total_dur = float(timing["total_duration_sec"])
    lines = timing["lines"]

    comp_hosts = []
    for line in lines:
        lid = str(line["id"])
        comp_id, plate_file = PLATE_MAP[lid]
        _write_scene_comp(comp_id, line, plate_file)
        comp_hosts.append(
            f'    <div id="{comp_id}" data-composition-id="{comp_id}" data-composition-src="compositions/{comp_id}.html" '
            f'data-start="{float(line["start_sec"]):.3f}" data-duration="{float(line["shot_duration_sec"]):.3f}" '
            f'data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920"></div>'
        )

    _write_captions_comp(lines, total_dur)

    index_html = f"""<!doctype html>
<html lang="gu">
<head>
  <meta charset="UTF-8" />
  <title>ગુજરાતના ૬ શક્તિધામ</title>
  <script src="node_modules/gsap/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #080a10; }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="main"
    data-start="0"
    data-duration="{total_dur:.3f}"
    data-width="1080"
    data-height="1920"
    data-fps="24"
  >
{chr(10).join(comp_hosts)}
    <div
      id="captions"
      data-composition-id="captions"
      data-composition-src="compositions/captions.html"
      data-start="0"
      data-duration="{total_dur:.3f}"
      data-track-index="2"
      data-track-kind="captions"
      data-width="1080"
      data-height="1920"
    ></div>

    <audio
      id="voice"
      class="clip"
      src="assets/audio/voice_48k.wav"
      data-start="0"
      data-duration="{total_dur:.3f}"
      data-volume="1"
      data-track-index="3"
    ></audio>
    <audio
      id="score"
      class="clip"
      src="assets/audio/score_ducked.wav"
      data-start="0"
      data-duration="{total_dur:.3f}"
      data-volume="1"
      data-track-index="4"
    ></audio>
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    window.__timelines["main"] = gsap.timeline({{ paused: true }});
  </script>
</body>
</html>
"""
    (HF_DIR / "index.html").write_text(index_html, encoding="utf-8")
    print(f"Built HyperFrames project ({total_dur:.3f}s, 24fps) at {HF_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

