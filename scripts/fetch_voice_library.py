"""Fetches voice catalog from sissstudio Gujarati endpoint, saves MP3s & normalized 24kHz mono WAVs."""

from __future__ import annotations

import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


API_URL = "https://www.sissstudio.in/api/elevenlabs/voices?language=gujarati&q="
HEADERS = {
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9,gu;q=0.8",
    "referer": "https://www.sissstudio.in/voice-gen",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
    ),
}

# Verified spoken transcripts for the 12 Gujarati library voices
VERIFIED_GU_TRANSCRIPTS = {
    "WpKsBgE0IsxYU0Nt3HiW": ("gu_pure", "પવનમાં લહેરાતા ડાંગરના ખેતરો સોનેરી સમુદ્ર જેવા દેખાય છે.", "spiritual_storytelling_reels"),
    "ycAmoT2BAenOc0aBuuua": ("gu_pure", "એટલે ક્યારેક બધું બાજુ પર મૂકીને પોતાના માટે પણ થોડો સમય કાઢવો જોઈએ, કારણ કે જિંદગી માત્ર જીવવાની નથી, એને માણવાની પણ છે.", "social_media_reels"),
    "lqUar8eoQmBGnHALVUBD": ("gu_pure", "તમારા ઈ-લર્નિંગ કન્ટેન્ટને આપો નેચરલ, એક્સપ્રેસિવ અને એન્ગેજિંગ વોઇસ. દરેક લેસનને બનાવો વધુ ક્લિયર, મેમોરેબલ અને ઇમ્પેક્ટફુલ.", "documentary_educational"),
    "EeS3BjuyIhHYwSmblUu8": ("gu_pure", "વરસાદ રોકાયા પછી પણ પાંદડા પરથી ટપકતા ટીપા સંગીત રચે છે.", "calm_female_narration"),
    "v9ZPGDUUXnWEDCiJUQkk": ("gu_hi_mix", "અચ્છા અચ્છા તો તમારું યુપીઆઈ પેમેન્ટ ડેબિટ થઈ ગયું પણ સામે ક્રેડિટ નથી થયું? ઓકે સર, હું અભી કમ્પ્લેન્ટ રેઝ કરી દઉં છું.", "conversational_support"),
    "d2osXrwa36lUEkuaO4sP": ("gu_hi_mix", "बैंकिंग हो या टेलीकॉम, भरोसा પોતાની ભાષામાં बनता है. एक मर्दानी दोस्ताना गुजराती आवाज़ जो વાત को सीधा और सरल रखे.", "warm_male_mix"),
    "ePwGt0LoQwCKff7XLwbt": ("gu_hi_mix", "एक मीठी आवाज़ से रूटीन कॉल भी याद रह जाती है. દરેક कॉल पर थोड़ी सी गर्मजोशी और ब्रांड पर भरोसा अपने आप बनता है.", "sweet_female_mix"),
    "3L29IUUN61xcyvsKscMy": ("hi_only", "नौकरी गई है, हिम्मत नहीं गई. मैंने ज़िंदगी में ये बहुत बार देखा है, अगला दरवाज़ा अक्सर वहीं से खुलता है.", "mature_male_hindi"),
    "UHwU6ReRgTsCs68KHc6C": ("hi_only", "टेंशन मत लो भाई, सब बराबर हो जाएगा जोजो. एक काम करो, पहले जमी लो, फिर आराम से रास्ता निकालते हैं.", "friendly_male_hindi"),
    "1wX3DrX9Q7x2fkeiljyg": ("hi_only", "यंग आवाज़ का मतलब सिर्फ़ एनर्जी नहीं, मुश्किल कॉल पर भी मैं हल्का और आराम से बात करती हूँ तो ग्राहक रिलैक्स हो जाता है.", "young_female_hindi"),
    "NZhrkS77RQpyhxv2KBbr": ("hi_only", "आपका रिटर्न रजिस्टर हो गया है, कल सुबह कूरियर पाछू लेने आएगा. बस पैकेट तैयार रखना बाकी सब हम संभाल लेंगे.", "warm_female_hindi"),
    "bBX9H7So8de80VyvKd7E": ("hi_only", "गुजराती आंटी का प्यार ज़बरदस्ती जमाड़ने से शुरू होता है. मेरी आवाज़ में वही अपनापन है जो हर घर पहचानता है.", "character_aunty_hindi"),
}


def safe_slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return s[:48] or "voice"


def probe_duration(path: Path) -> float | None:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            text=True,
        ).strip()
        return round(float(out), 2) if out else None
    except Exception:
        return None


def to_mono_wav24k(src: Path, dst: Path) -> bool:
    dst.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "24000", str(dst)],
        capture_output=True,
        text=True,
    )
    return res.returncode == 0 and dst.exists()


def download_file(url: str, dest: Path) -> tuple[bool, str]:
    req = urllib.request.Request(url, headers={"user-agent": HEADERS["user-agent"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        dest.write_bytes(data)
        return True, f"ok ({len(data)} bytes)"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except Exception as exc:
        return False, str(exc)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    voices_dir = root / "voices"
    prev_gu = voices_dir / "previews" / "gu"
    prev_en = voices_dir / "previews" / "en"
    wav_gu = voices_dir / "wav" / "gu"
    wav_en = voices_dir / "wav" / "en"
    for d in (prev_gu, prev_en, wav_gu, wav_en):
        d.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(API_URL, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    voices = payload.get("voices", [])
    records = []
    ok_count = 0
    fail_count = 0

    for v in voices:
        vid = v["id"]
        name = v.get("name", vid)
        labels = v.get("labels", [])
        lang = "gu" if "gu" in labels else ("en" if "en" in labels else "other")
        p_dir = prev_gu if lang == "gu" else prev_en
        w_dir = wav_gu if lang == "gu" else wav_en
        slug = safe_slug(name)
        dest_mp3 = p_dir / f"{slug}__{vid}.mp3"
        dest_wav = w_dir / f"{slug}__{vid}.wav"
        preview_url = v.get("previewUrl", "")

        if preview_url:
            if dest_mp3.exists() and dest_mp3.stat().st_size > 1000:
                ok, msg = True, f"cached ({dest_mp3.stat().st_size} bytes)"
            else:
                ok, msg = download_file(preview_url, dest_mp3)
        else:
            ok, msg = False, "missing previewUrl"

        wav_ok = to_mono_wav24k(dest_mp3, dest_wav) if ok else False
        dur = probe_duration(dest_wav if wav_ok else dest_mp3) if ok else None
        if ok:
            ok_count += 1
        else:
            fail_count += 1

        entry = {
            "id": vid,
            "name": name,
            "language": lang,
            "category": v.get("category"),
            "ownerId": v.get("ownerId"),
            "labels": labels,
            "description": v.get("description", ""),
            "previewUrl": preview_url,
            "local_file": str(dest_mp3.relative_to(voices_dir)) if ok else None,
            "local_wav": str(dest_wav.relative_to(voices_dir)) if wav_ok else None,
            "duration_sec": dur,
            "download_status": msg,
        }
        if vid in VERIFIED_GU_TRANSCRIPTS:
            sl, tr, role = VERIFIED_GU_TRANSCRIPTS[vid]
            entry["verified_spoken_language"] = sl
            entry["verified_transcript"] = tr
            entry["recommended_role"] = role
        records.append(entry)

    catalog_path = voices_dir / "voices_catalog.json"
    catalog_path.write_text(
        json.dumps(
            {
                "source_api": API_URL,
                "total": len(records),
                "downloaded": ok_count,
                "failed": fail_count,
                "voices": records,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"Catalog updated: {catalog_path} ({ok_count}/{len(records)} voices, WAV normalized)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
