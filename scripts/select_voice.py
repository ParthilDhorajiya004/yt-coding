"""Auto-selects the best voice from voices/voices_catalog.json based on video mood/labels."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def score_voice(voice: dict, language: str, gender: str | None, keywords: list[str]) -> float:
    if voice.get("language") != language or not voice.get("local_wav"):
        return -1.0

    score = 10.0
    labels = [x.lower() for x in voice.get("labels", [])]
    text_blob = " ".join(
        [
            voice.get("name", ""),
            voice.get("description", ""),
            voice.get("recommended_role", ""),
            *labels,
        ]
    ).lower()

    if gender:
        g = gender.lower()
        if g in labels:
            score += 8.0
        elif g in ("male", "female") and ("male" in labels or "female" in labels):
            score -= 5.0

    # Slight boost when preview itself speaks native Gujarati if Gujarati is requested
    if language == "gu":
        sp_lang = voice.get("verified_spoken_language", "")
        if sp_lang == "gu_pure":
            score += 4.0
        elif sp_lang == "gu_hi_mix":
            score += 1.5

    for kw in keywords:
        k = kw.strip().lower()
        if not k:
            continue
        if k in labels:
            score += 5.0
        elif k in text_blob:
            score += 3.0

    return score


def select_best_voice(
    catalog_path: Path,
    language: str = "gu",
    gender: str | None = None,
    mood: str = "",
) -> dict:
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    voices = data.get("voices", [])
    keywords = [w for w in mood.replace(",", " ").split() if w]
    ranked = sorted(
        voices,
        key=lambda v: score_voice(v, language, gender, keywords),
        reverse=True,
    )
    if not ranked or score_voice(ranked[0], language, gender, keywords) < 0:
        raise RuntimeError(f"No matching voice found in {catalog_path} for language={language!r}")
    best = dict(ranked[0])
    best["score"] = score_voice(best, language, gender, keywords)
    best["abs_wav"] = str((catalog_path.parent / best["local_wav"]).resolve())
    return best


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-pick best voice reference from voices_catalog.json.")
    parser.add_argument("--catalog", default=str(Path(__file__).resolve().parent.parent / "voices" / "voices_catalog.json"))
    parser.add_argument("--lang", default="gu", choices=["gu", "en"])
    parser.add_argument("--gender", default=None, choices=["male", "female"])
    parser.add_argument("--mood", default="", help="Keywords e.g. 'spiritual storytelling reels educational calm'")
    parser.add_argument("--list", action="store_true", help="List all matching voices ranked by score")
    args = parser.parse_args()

    cat_path = Path(args.catalog).resolve()
    data = json.loads(cat_path.read_text(encoding="utf-8"))
    keywords = [w for w in args.mood.replace(",", " ").split() if w]

    if args.list:
        ranked = sorted(
            [v for v in data["voices"] if v.get("language") == args.lang],
            key=lambda v: score_voice(v, args.lang, args.gender, keywords),
            reverse=True,
        )
        for v in ranked:
            s = score_voice(v, args.lang, args.gender, keywords)
            print(f"[{s:5.1f}] {v['id']} | {v['name']} | labels={v['labels']} | spoken={v.get('verified_spoken_language')} | wav={v.get('local_wav')}")
        return 0

    best = select_best_voice(cat_path, args.lang, args.gender, args.mood)
    print(json.dumps(best, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

