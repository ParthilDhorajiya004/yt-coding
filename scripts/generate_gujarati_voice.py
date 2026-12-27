"""Gujarati TTS & voice cloning helper (runs inside D: drive .venv-guj-voice).

Supports three local backends:
  1. indic-parler-tts (Rule 5 default: ai4bharat/indic-parler-tts, descriptive style prompt)
  2. indicf5          (ai4bharat/IndicF5 zero-shot cloning from voices_catalog.json or user wav)
  3. mms-seedvc       (ungated facebook/mms-tts-guj + Plachta/Seed-VC voice conversion)

Always defaults HF_HOME to D:\\rudy youtube\\yt coding\\.hf_models to keep C: drive clear.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

YT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HF_HOME = YT_ROOT / ".hf_models"
os.environ.setdefault("HF_HOME", str(DEFAULT_HF_HOME))
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

try:
    from dotenv import load_dotenv

    load_dotenv(YT_ROOT / ".env", override=False)
    load_dotenv(Path.home() / ".env", override=False)
except ImportError:
    pass


def get_voice_entry(voice_id: str | None, mood: str, gender: str | None) -> dict:
    from select_voice import select_best_voice

    cat_path = YT_ROOT / "voices" / "voices_catalog.json"
    if voice_id:
        data = json.loads(cat_path.read_text(encoding="utf-8"))
        for v in data["voices"]:
            if v["id"] == voice_id:
                v["abs_wav"] = str((cat_path.parent / v["local_wav"]).resolve())
                return v
        raise RuntimeError(f"Voice id {voice_id!r} not found in {cat_path}")
    return select_best_voice(cat_path, language="gu", gender=gender, mood=mood)


def run_indic_parler(lines: list[dict], out_dir: Path, description: str) -> None:
    import numpy as np
    import soundfile as sf
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    model_id = "ai4bharat/indic-parler-tts"
    print(f"Loading {model_id} on {device} (HF_HOME={os.environ['HF_HOME']})...")
    model = ParlerTTSForConditionalGeneration.from_pretrained(model_id).to(device)
    desc_tok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    prompt_tok = AutoTokenizer.from_pretrained(model_id)

    sr = int(model.config.sampling_rate)
    generate_lines_common(
        lines,
        out_dir,
        sr,
        synth_fn=lambda text, entry: _parler_synth(
            model, desc_tok, prompt_tok, device, text, entry.get("style_prompt") or description
        ),
    )


def _parler_synth(model, desc_tok, prompt_tok, device: str, text: str, description: str):
    import torch

    di = desc_tok(description, return_tensors="pt").to(device)
    pi = prompt_tok(text, return_tensors="pt").to(device)
    with torch.no_grad():
        gen = model.generate(
            input_ids=di.input_ids,
            attention_mask=di.attention_mask,
            prompt_input_ids=pi.input_ids,
            prompt_attention_mask=pi.attention_mask,
        )
    return gen.cpu().numpy().squeeze()


def run_indicf5(lines: list[dict], out_dir: Path, ref_wav: Path, ref_text: str, speed: float = 1.0) -> None:
    import numpy as np
    import torch
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file
    from transformers import AutoModel

    torch._dynamo.config.disable = True
    os.environ.setdefault("TORCH_COMPILE_DISABLE", "1")
    print(f"Loading ai4bharat/IndicF5 (ref={ref_wav.name}, speed={speed})...")
    model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True)
    # Restore exact checkpoint weights directly because transformers' beta/gamma->bias/weight heuristic zeroes GRN/ConvNeXt
    ckpt_path = hf_hub_download("ai4bharat/IndicF5", "model.safetensors")
    model.load_state_dict(load_file(ckpt_path), strict=True)
    if torch.cuda.is_available():
        model = model.to("cuda")
    if hasattr(model, "config") and hasattr(model.config, "speed"):
        model.config.speed = float(speed)
    if hasattr(model, "config") and hasattr(model.config, "remove_sil"):
        # Disable aggressive pydub split_on_silence that can drop soft opening syllables
        model.config.remove_sil = False

    def _trim_outer(arr: np.ndarray, sr: int = 24000, thresh: float = 0.008) -> np.ndarray:
        nz = np.where(np.abs(arr) > thresh)[0]
        if len(nz) == 0:
            return arr
        s = max(0, int(nz[0]) - int(0.05 * sr))
        e = min(len(arr), int(nz[-1]) + int(0.08 * sr))
        return arr[s:e]

    def _synth(text: str, entry: dict):
        w = Path(entry.get("ref_wav") or ref_wav)
        t = entry.get("ref_text") or ref_text
        audio = model(text, ref_audio_path=str(w), ref_text=t)
        if getattr(audio, "dtype", None) == np.int16:
            audio = audio.astype(np.float32) / 32768.0
        arr = _trim_outer(np.asarray(audio, dtype=np.float32).flatten(), 24000)
        peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
        if peak > 1e-4:
            arr = arr * (0.85 / peak)
        return arr

    generate_lines_common(lines, out_dir, 24000, synth_fn=_synth)


def run_mms_seedvc(lines: list[dict], out_dir: Path, ref_wav: Path) -> None:
    import numpy as np
    import soundfile as sf
    import torch
    from transformers import AutoTokenizer, VitsModel

    seed_vc_dir = YT_ROOT / "tools" / "seed-vc"
    if not (seed_vc_dir / "inference.py").exists():
        raise FileNotFoundError(f"Seed-VC not found at {seed_vc_dir}. Clone Plachtaa/seed-vc first.")

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    tts_id = "facebook/mms-tts-guj"
    print(f"Loading {tts_id} on {device}...")
    tok = AutoTokenizer.from_pretrained(tts_id)
    vits = VitsModel.from_pretrained(tts_id).to(device)
    vits_sr = int(vits.config.sampling_rate)

    tmp_dir = out_dir / "_mms_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    vc_out_dir = out_dir / "_vc_tmp"
    vc_out_dir.mkdir(parents=True, exist_ok=True)

    def _synth(text: str, entry: dict):
        idx_id = entry.get("id", "line")
        src_wav = tmp_dir / f"{idx_id}.wav"
        inputs = tok(text, return_tensors="pt").to(device)
        with torch.no_grad():
            wav = vits(**inputs).waveform.squeeze().cpu().numpy()
        sf.write(str(src_wav), wav, vits_sr)

        target_ref = Path(entry.get("ref_wav") or ref_wav)
        cmd = [
            sys.executable,
            str(seed_vc_dir / "inference.py"),
            "--source", str(src_wav),
            "--target", str(target_ref),
            "--output", str(vc_out_dir),
            "--diffusion-steps", "25",
            "--length-adjust", "1.0",
            "--inference-cfg-rate", "0.7",
        ]
        res = subprocess.run(cmd, cwd=str(seed_vc_dir), capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Seed-VC failed: {res.stderr[-1000:]}")
        candidates = sorted(vc_out_dir.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not candidates:
            raise RuntimeError("Seed-VC produced no output wav.")
        data, actual_sr = sf.read(str(candidates[0]), dtype="float32")
        arr = np.asarray(data, dtype=np.float32)
        if arr.ndim > 1:
            arr = arr.mean(axis=1)
        if actual_sr != 22050:
            import librosa

            arr = librosa.resample(arr, orig_sr=actual_sr, target_sr=22050)
        return arr

    # Normalized to 22050Hz mono above so speed/duration always match timing JSON
    generate_lines_common(lines, out_dir, 22050, synth_fn=_synth)


def generate_lines_common(lines: list[dict], out_dir: Path, sample_rate: int, synth_fn) -> Path:
    import numpy as np
    import soundfile as sf

    out_dir.mkdir(parents=True, exist_ok=True)
    clips_dir = out_dir / "vo_lines"
    clips_dir.mkdir(parents=True, exist_ok=True)

    chunks = []
    manifest = []
    cursor = 0.0

    for idx, entry in enumerate(lines, start=1):
        lid = str(entry.get("id") or f"line_{idx:02d}")
        text = str(entry["text"]).strip()
        spoken = str(entry.get("tts_text") or text).strip()
        pause = float(entry.get("pause_after", 0.30))

        audio = np.asarray(synth_fn(spoken, entry), dtype=np.float32).flatten()
        clip_path = clips_dir / f"{lid}.wav"
        sf.write(str(clip_path), audio, sample_rate)

        dur = float(len(audio)) / float(sample_rate)
        manifest.append(
            {
                "id": lid,
                "text": text,
                "start_sec": round(cursor, 3),
                "end_sec": round(cursor + dur, 3),
                "spoken_duration_sec": round(dur, 3),
                "pause_after_sec": round(max(0.0, pause), 3),
                "wav": str(clip_path.relative_to(out_dir)),
            }
        )
        chunks.append(audio)
        if pause > 0:
            chunks.append(np.zeros(int(round(pause * sample_rate)), dtype=np.float32))
        cursor += dur + max(0.0, pause)

    master_wav = out_dir / "voiceover.wav"
    if chunks:
        sf.write(str(master_wav), np.concatenate(chunks), sample_rate)

    timing_path = out_dir / "voiceover_timing.json"
    timing_path.write_text(
        json.dumps(
            {
                "total_duration_sec": round(cursor, 3),
                "sample_rate": sample_rate,
                "master_wav": master_wav.name,
                "lines": manifest,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"Generated {len(manifest)} Gujarati voice line(s): {timing_path}")
    return timing_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Gujarati voiceover locally on D: drive GPU env.")
    parser.add_argument("--backend", default="indic-parler-tts", choices=["indic-parler-tts", "indicf5", "mms-seedvc"])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="Single Gujarati test line to synthesize.")
    group.add_argument("--script-json", help="JSON list of {id, text, pause_after?, style_prompt?}.")
    parser.add_argument("--out-dir", required=True, help="Output directory for voiceover.wav & timing JSON.")
    parser.add_argument("--voice-id", default=None, help="Specific voice ID from voices_catalog.json.")
    parser.add_argument("--mood", default="storytelling documentary reels", help="Mood keywords for auto-picking voice.")
    parser.add_argument("--gender", default=None, choices=["male", "female"])
    parser.add_argument("--ref-wav", default=None, help="Custom user reference WAV path (for IndicF5 / Seed-VC).")
    parser.add_argument("--ref-text", default=None, help="Transcript of custom reference WAV (for IndicF5).")
    parser.add_argument("--speed", type=float, default=1.08, help="Speech pace multiplier (IndicF5).")
    parser.add_argument(
        "--style-prompt",
        default="A clear, warm, expressive Indian male narrator speaks Gujarati with steady documentary pacing, high recording quality, and crisp studio clarity.",
        help="Speaker description prompt for indic-parler-tts.",
    )
    args = parser.parse_args()

    if args.script_json:
        raw = json.loads(Path(args.script_json).read_text(encoding="utf-8-sig"))
        lines = raw if isinstance(raw, list) else raw.get("lines", [])
    else:
        lines = [{"id": "test_line_01", "text": args.text, "pause_after": 0.0}]

    out_dir = Path(args.out_dir).resolve()
    if args.backend == "indic-parler-tts":
        run_indic_parler(lines, out_dir, args.style_prompt)
    else:
        if args.ref_wav:
            ref_wav = Path(args.ref_wav).resolve()
            ref_text = args.ref_text or ""
        else:
            chosen = get_voice_entry(args.voice_id, args.mood, args.gender)
            ref_wav = Path(chosen["abs_wav"])
            ref_text = args.ref_text or chosen.get("verified_transcript", "")
            print(f"Auto-picked voice: {chosen['name']} ({chosen['id']})")

        if args.backend == "indicf5":
            if not ref_text:
                raise RuntimeError("IndicF5 requires --ref-text matching the reference audio.")
            run_indicf5(lines, out_dir, ref_wav, ref_text, speed=args.speed)
        else:
            run_mms_seedvc(lines, out_dir, ref_wav)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

