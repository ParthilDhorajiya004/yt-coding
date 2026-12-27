"""Voice-led final assembly: picture length == voice length, -14 LUFS, optional ducked music.

    python -m director assemble --video videos/x [--music bgm.wav] [--whoosh whoosh.wav]
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .ffmpeg_util import ffmpeg, probe
from .retime import voice_segments

FPS = 30


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg failed:\n{' '.join(cmd)}\n{r.stderr[-1500:]}")


def assemble(video: Path, music: Path | None = None, whoosh: Path | None = None,
             music_db: float = -18.0) -> dict:
    bp = json.loads((video / "plan" / "blueprint.json").read_text(encoding="utf-8"))
    timing = json.loads((video / "audio" / "voiceover_timing.json").read_text(encoding="utf-8"))
    voice = video / "audio" / timing.get("master_wav", "voiceover.wav")
    if not voice.exists():
        voice = video / "audio" / "voiceover.wav"
    seg = voice_segments(timing)
    work = video / "output" / "_segments"
    work.mkdir(parents=True, exist_ok=True)
    listing, cut_times, t = [], [], 0.0
    for b in bp["beats"]:
        sdir = video / "shots" / b["id"]
        clip = next((p for p in (sdir / "shot.mp4", sdir / "plate.mp4") if p.exists()), None)
        if clip is None:
            raise SystemExit(f"missing render for {b['id']} (expected {sdir/'shot.mp4'})")
        dur = seg[b["id"]]
        frames = max(1, round(dur * FPS))
        out = work / f"{b['id']}.mp4"
        # normalise size/fps, then trim or freeze-extend to the exact frame count
        _run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(clip), "-an", "-vf",
              f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps={FPS},"
              f"tpad=stop_mode=clone:stop_duration={dur + 1:.3f},trim=end_frame={frames},setpts=PTS-STARTPTS",
              "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", str(out)])
        listing.append(f"file '{out.resolve().as_posix()}'")
        cut_times.append(round(t, 3))
        t += frames / FPS
    lst = work / "list.txt"
    lst.write_text("\n".join(listing), encoding="utf-8")
    picture = work / "picture.mp4"
    _run([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(picture)])

    inputs = ["-i", str(picture), "-i", str(voice)]
    filt = ["[1:a]aresample=48000,aformat=channel_layouts=stereo[vo]"]
    mix = "[vo]"
    n = 2
    if whoosh and whoosh.exists():
        inputs += ["-i", str(whoosh)]
        parts = []
        for i, ct in enumerate(cut_times[1:]):
            ms = max(0, int(ct * 1000) - 120)
            parts.append(f"[{n}:a]adelay={ms}|{ms},volume=0.5[w{i}]")
        if parts:
            filt += parts
            filt.append("".join(f"[w{i}]" for i in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0[wh]")
            filt.append(f"{mix}[wh]amix=inputs=2:normalize=0[vw]")
            mix = "[vw]"
        n += 1
    if music and music.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        filt.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_db}dB[mu]")
        filt.append(f"{mix}asplit=2[sc][dry]")
        filt.append("[mu][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[duck]")
        filt.append("[dry][duck]amix=inputs=2:normalize=0[mx]")
        mix = "[mx]"
    filt.append(f"{mix}loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    final = video / "output" / "final.mp4"
    _run([ffmpeg(), "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
          "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
          "-shortest", "-movflags", "+faststart", str(final)])
    pv, pa = probe(str(picture))["duration"], probe(str(voice))["duration"]
    pf = probe(str(final))["duration"]
    ok = abs(pv - pa) <= 2.0 / FPS + 0.05
    res = {"final": str(final), "picture_sec": round(pv, 3), "voice_sec": round(pa, 3),
           "final_sec": round(pf, 3), "in_sync": ok, "cut_times": cut_times}
    if not ok:
        raise SystemExit(f"picture {pv:.2f}s != voice {pa:.2f}s; run `python -m director retime` and re-render. {res}")
    return res
