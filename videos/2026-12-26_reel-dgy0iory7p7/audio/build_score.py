"""Dynamic voice-timed 120 BPM devotional-cinematic score, scene ambience & ducked mix.

Reads audio/final_vo/voiceover_timing.json so every temple reveal, riser, bronze bell strike,
coastal surf swell (Harsiddhi), mountain wind sweep (Pavagadh), and dhol impact locks
to the exact cut frame. Outputs EBU-R128 normalized stems into shots/hf/assets/audio/.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SAMPLE_RATE = 48000
BPM = 120.0
BEAT_SEC = 60.0 / BPM  # 0.500s


def lowpass_1pole(signal: np.ndarray, cutoff_hz: float, sr: int) -> np.ndarray:
    rc = 1.0 / (2.0 * np.pi * cutoff_hz)
    dt = 1.0 / sr
    alpha = dt / (rc + dt)
    out = np.empty_like(signal)
    prev = 0.0
    for i in range(len(signal)):
        prev = prev + alpha * (signal[i] - prev)
        out[i] = prev
    return out


def build_tanpura_pad(n_samples: int, t: np.ndarray, dur_sec: float, ambaji_start: float) -> np.ndarray:
    freqs_l = [73.42, 110.00, 146.83, 185.00, 220.00]
    freqs_r = [73.55, 109.85, 147.02, 184.70, 220.30]
    amps = [0.34, 0.24, 0.22, 0.10, 0.10]

    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)
    for fl, fr, amp in zip(freqs_l, freqs_r, amps):
        left += amp * (0.75 * np.sin(2 * np.pi * fl * t) + 0.25 * np.sin(4 * np.pi * fl * t))
        right += amp * (0.75 * np.sin(2 * np.pi * fr * t) + 0.25 * np.sin(4 * np.pi * fr * t))

    lfo = 0.86 + 0.14 * np.sin(2 * np.pi * 0.18 * t)
    finale_boost = np.where(t >= ambaji_start - 4.0, 1.0 + 0.25 * np.clip((t - (ambaji_start - 4.0)) / 5.0, 0.0, 1.0), 1.0)
    env = np.minimum(1.0, t / 0.35) * np.minimum(1.0, (dur_sec - t) / 1.0)

    left = lowpass_1pole(left, 520.0, SAMPLE_RATE) * lfo * finale_boost * env * 0.36
    right = lowpass_1pole(right, 520.0, SAMPLE_RATE) * lfo * finale_boost * env * 0.36
    return np.column_stack([left, right])


def add_drum_hit(buf: np.ndarray, hit_time: float, kind: str, gain: float) -> None:
    start_idx = int(round(hit_time * SAMPLE_RATE))
    if start_idx >= len(buf):
        return
    rng = np.random.default_rng(int(hit_time * 1000) + hash(kind) % 10000)

    if kind == "kick":
        n = min(int(0.28 * SAMPLE_RATE), len(buf) - start_idx)
        lt = np.arange(n) / SAMPLE_RATE
        freq = 45.0 + 95.0 * np.exp(-lt / 0.035)
        phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        wave = np.sin(phase) * np.exp(-lt / 0.095) * np.minimum(1.0, lt / 0.004)
        buf[start_idx : start_idx + n, 0] += wave * gain
        buf[start_idx : start_idx + n, 1] += wave * gain
    elif kind == "rim":
        n = min(int(0.11 * SAMPLE_RATE), len(buf) - start_idx)
        lt = np.arange(n) / SAMPLE_RATE
        tone = np.sin(2 * np.pi * 240.0 * lt) * 0.5 + np.sin(2 * np.pi * 415.0 * lt) * 0.3
        noise = lowpass_1pole(rng.normal(0, 1, n), 1800.0, SAMPLE_RATE) * 0.35
        wave = (tone + noise) * np.exp(-lt / 0.028) * np.minimum(1.0, lt / 0.002)
        buf[start_idx : start_idx + n, 0] += wave * gain * 0.92
        buf[start_idx : start_idx + n, 1] += wave * gain * 1.05
    elif kind == "shaker":
        n = min(int(0.06 * SAMPLE_RATE), len(buf) - start_idx)
        lt = np.arange(n) / SAMPLE_RATE
        raw = rng.normal(0, 1, n)
        hp = raw - lowpass_1pole(raw, 4200.0, SAMPLE_RATE)
        wave = hp * np.exp(-lt / 0.016) * np.minimum(1.0, lt / 0.003)
        pan_l = 0.8 if (int(round(hit_time * 4)) % 2 == 0) else 1.1
        pan_r = 1.1 if (int(round(hit_time * 4)) % 2 == 0) else 0.8
        buf[start_idx : start_idx + n, 0] += wave * gain * pan_l
        buf[start_idx : start_idx + n, 1] += wave * gain * pan_r


def build_percussion(n_samples: int, dur_sec: float, first_cut: float) -> np.ndarray:
    buf = np.zeros((n_samples, 2), dtype=np.float64)
    total_beats = int(dur_sec / BEAT_SEC)
    for b in range(total_beats):
        bt = b * BEAT_SEC
        if bt >= dur_sec - 0.55:
            break
        bar_beat = b % 4
        if bar_beat == 0:
            add_drum_hit(buf, bt, "kick", 0.58)
        elif bar_beat == 2:
            add_drum_hit(buf, bt, "kick", 0.45)
            if bt + 0.375 < dur_sec - 0.55:
                add_drum_hit(buf, bt + 0.375, "kick", 0.30)
        if bar_beat in (1, 3):
            add_drum_hit(buf, bt, "rim", 0.22)
        if bt >= first_cut:
            add_drum_hit(buf, bt, "shaker", 0.055)
            if bt + 0.25 < dur_sec - 0.55:
                add_drum_hit(buf, bt + 0.25, "shaker", 0.04)
    return buf


def build_sfx(n_samples: int, lines: list[dict]) -> np.ndarray:
    buf = np.zeros((n_samples, 2), dtype=np.float64)
    rng = np.random.default_rng(20261227)

    for idx, line in enumerate(lines):
        cut_t = float(line["start_sec"])
        lid = str(line["id"])
        # 1. Filtered whoosh riser into every reveal cut
        if cut_t > 0.5:
            riser_dur = 0.38
            s_idx = max(0, int(round((cut_t - riser_dur) * SAMPLE_RATE)))
            n = min(int(riser_dur * SAMPLE_RATE), n_samples - s_idx)
            lt = np.arange(n) / SAMPLE_RATE
            prog = lt / riser_dur
            swept = lowpass_1pole(rng.normal(0, 1, n), 1400.0, SAMPLE_RATE) * (prog ** 2.1)
            whoosh = swept * np.minimum(1.0, (riser_dur - lt) / 0.015) * 0.22
            buf[s_idx : s_idx + n, 0] += whoosh * 0.9
            buf[s_idx : s_idx + n, 1] += whoosh * 1.1

        # 2. Sub-impact + authentic sacred temple bronze ghanta resonance on cut beat
        hit_idx = int(round(cut_t * SAMPLE_RATE))
        if hit_idx < n_samples:
            dur = 1.65 if lid in ("01_hook", "07_ambaji") else 1.05
            n = min(int(dur * SAMPLE_RATE), n_samples - hit_idx)
            lt = np.arange(n) / SAMPLE_RATE

            sub_f = 44.0 + 82.0 * np.exp(-lt / 0.045)
            sub_p = 2.0 * np.pi * np.cumsum(sub_f) / SAMPLE_RATE
            sub = np.sin(sub_p) * np.exp(-lt / 0.18) * np.minimum(1.0, lt / 0.004)

            base_f = 440.0 if lid == "07_ambaji" else (329.63 if lid == "01_hook" else 293.66)
            bell = (
                0.52 * np.sin(2 * np.pi * base_f * lt) * np.exp(-lt / 0.65)
                + 0.28 * np.sin(2 * np.pi * (base_f * 2.0) * lt) * np.exp(-lt / 0.35)
                + 0.14 * np.sin(2 * np.pi * (base_f * 2.756) * lt) * np.exp(-lt / 0.22)
            ) * np.minimum(1.0, lt / 0.006)

            g_sub = 0.50 if lid in ("01_hook", "07_ambaji") else 0.32
            g_bell = 0.22 if lid in ("01_hook", "07_ambaji") else 0.13
            buf[hit_idx : hit_idx + n, 0] += sub * g_sub + bell * g_bell
            buf[hit_idx : hit_idx + n, 1] += sub * g_sub + bell * g_bell * 0.94

        # 3. Environmental ambience bed under Harsiddhi (coastal waves) & Pavagadh (mountain breeze)
        if lid in ("05_harsiddhi", "06_pavagadh"):
            s_idx = int(round(cut_t * SAMPLE_RATE))
            e_idx = min(n_samples, int(round((float(line["end_sec"]) + float(line["pause_after_sec"])) * SAMPLE_RATE)))
            n = max(0, e_idx - s_idx)
            if n > 0:
                lt = np.arange(n) / SAMPLE_RATE
                raw = rng.normal(0, 1, n)
                env = np.minimum(1.0, lt / 0.6) * np.minimum(1.0, (n / SAMPLE_RATE - lt) / 0.6)
                if lid == "05_harsiddhi":
                    surf = lowpass_1pole(raw, 420.0, SAMPLE_RATE) * (0.55 + 0.45 * np.sin(2 * np.pi * 0.28 * lt))
                    amb = surf * env * 0.14
                else:
                    wind = lowpass_1pole(raw, 680.0, SAMPLE_RATE) * (0.60 + 0.40 * np.sin(2 * np.pi * 0.22 * lt + 1.1))
                    amb = wind * env * 0.11
                buf[s_idx:e_idx, 0] += amb * 0.95
                buf[s_idx:e_idx, 1] += amb * 1.05

    return buf


def soft_limit(audio: np.ndarray, drive: float = 1.15) -> np.ndarray:
    return np.tanh(audio * drive) / np.tanh(drive)


def _run_ffmpeg(args: list[str]) -> None:
    res = subprocess.run(["ffmpeg", "-y", *args], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {res.stderr[-800:]}")


def main() -> int:
    out_dir = Path(__file__).resolve().parent
    timing_path = out_dir / "final_vo" / "voiceover_timing.json"
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    dur_sec = float(timing["total_duration_sec"])
    lines = timing["lines"]

    n_samples = int(round(dur_sec * SAMPLE_RATE))
    t = np.arange(n_samples, dtype=np.float64) / SAMPLE_RATE
    first_cut = float(lines[1]["start_sec"]) if len(lines) > 1 else 3.9
    ambaji_start = next((float(l["start_sec"]) for l in lines if l["id"] == "07_ambaji"), dur_sec * 0.72)

    pad = build_tanpura_pad(n_samples, t, dur_sec, ambaji_start)
    perc = build_percussion(n_samples, dur_sec, first_cut)
    bgm = soft_limit(pad + perc, drive=1.05) * 0.70
    sfx = soft_limit(build_sfx(n_samples, lines), drive=1.05) * 0.85

    sf.write(str(out_dir / "bgm_bed.wav"), bgm.astype(np.float32), SAMPLE_RATE)
    sf.write(str(out_dir / "sfx_cuts.wav"), sfx.astype(np.float32), SAMPLE_RATE)

    raw_score = soft_limit(bgm * 0.78 + sfx * 0.85, drive=1.08)
    sf.write(str(out_dir / "score_raw.wav"), raw_score.astype(np.float32), SAMPLE_RATE)

    # Upsample & polish voiceover (highpass 85Hz + warm 3kHz clarity + gentle compression), padded cleanly to exact reel dur
    vo_in = out_dir / "final_vo" / "voiceover.wav"
    vo_clean = out_dir / "voice_48k.wav"
    _run_ffmpeg([
        "-i", str(vo_in),
        "-af", f"aresample=48000,pan=stereo|c0=c0|c1=c0,highpass=f=85,equalizer=f=3000:width_type=q:w=1.1:g=2.2,alimiter=limit=-1.5dB,apad=whole_dur={dur_sec:.3f}",
        "-t", f"{dur_sec:.3f}",
        str(vo_clean),
    ])

    # Sidechain-duck the devotional score cleanly under Kaanha's voice, pad to exact duration, then EBU-R128 normalize to -14 LUFS
    score_ducked = out_dir / "score_ducked.wav"
    _run_ffmpeg([
        "-i", str(out_dir / "score_raw.wav"),
        "-i", str(vo_clean),
        "-filter_complex", f"[0:a]volume=0.52[m];[1:a]asplit=2[vo_sc][vo_ref];[m][vo_sc]sidechaincompress=threshold=0.025:ratio=6:attack=25:release=260:makeup=1[duck];[duck]alimiter=limit=-2.0dB,apad=whole_dur={dur_sec:.3f}[out];[vo_ref]anullsink",
        "-map", "[out]",
        "-t", f"{dur_sec:.3f}",
        str(score_ducked),
    ])

    final_mix = out_dir / "final_mix.wav"
    _run_ffmpeg([
        "-i", str(vo_clean),
        "-i", str(score_ducked),
        "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14.0:TP=-1.0:LRA=8.0[mix]",
        "-map", "[mix]",
        "-ar", "48000",
        str(final_mix),
    ])

    # Copy normalized audio tracks into HyperFrames assets/audio
    hf_audio = out_dir.parent / "shots" / "hf" / "assets" / "audio"
    hf_audio.mkdir(parents=True, exist_ok=True)
    shutil.copy2(vo_clean, hf_audio / "voice_48k.wav")
    shutil.copy2(score_ducked, hf_audio / "score_ducked.wav")
    shutil.copy2(final_mix, hf_audio / "final_mix.wav")

    meta = {
        "sample_rate": SAMPLE_RATE,
        "duration_sec": dur_sec,
        "bpm": BPM,
        "cut_times_sec": [float(l["start_sec"]) for l in lines],
        "files": ["bgm_bed.wav", "sfx_cuts.wav", "score_raw.wav", "voice_48k.wav", "score_ducked.wav", "final_mix.wav"],
    }
    (out_dir / "audio_manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Synthesized synced score & -14 LUFS ducked mix ({dur_sec:.3f}s) -> {hf_audio}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
