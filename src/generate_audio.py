import asyncio
import json
import os
import subprocess
from pathlib import Path

import edge_tts
import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = ROOT / "data" / "script.json"
BUILD_DIR = ROOT / "build"
SEG_DIR = BUILD_DIR / "segments"
SAMPLE_RATE = 44100


def fmt_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def get_wav_duration(path: Path) -> float:
    data, sr = sf.read(str(path))
    return len(data) / float(sr)


def synth_ambience_and_sfx(total_sec: float, timeline: list[dict]) -> np.ndarray:
    n = int(total_sec * SAMPLE_RATE)
    rng = np.random.default_rng(42)
    # Angin pagi lembut (filtered pink-ish noise)
    noise = rng.normal(0.0, 1.0, n)
    b, a = butter(3, 420 / (SAMPLE_RATE / 2), btype="low")
    breeze = lfilter(b, a, noise)
    env = 0.65 + 0.35 * np.sin(2 * np.pi * 0.11 * np.arange(n) / SAMPLE_RATE)
    mix = breeze * env * 0.032

    # Efek transisi X-ray (whoosh lembut)
    for seg in timeline:
        if seg["mode"] == "xray_rush":
            t0 = int(max(0, seg["start_sec"] - 0.15) * SAMPLE_RATE)
            dur = int(0.8 * SAMPLE_RATE)
            t = np.linspace(0, 1, dur)
            whoosh = np.sin(2 * np.pi * (140 + 480 * t) * t) * np.sin(np.pi * t) * 0.055
            end = min(n, t0 + dur)
            mix[t0:end] += whoosh[: end - t0]

        # Efek kaca diletakkan di meja kayu saat penutup
        if seg["mode"] == "closing_wide":
            t0 = int(min(total_sec - 0.8, seg["start_sec"] + 0.4) * SAMPLE_RATE)
            dur = int(0.35 * SAMPLE_RATE)
            t = np.arange(dur) / SAMPLE_RATE
            clink = (
                np.sin(2 * np.pi * 1680 * t) * np.exp(-24 * t) * 0.09
                + np.sin(2 * np.pi * 2410 * t) * np.exp(-32 * t) * 0.045
                + np.sin(2 * np.pi * 180 * t) * np.exp(-40 * t) * 0.11
            )
            end = min(n, t0 + dur)
            mix[t0:end] += clink[: end - t0]

    return np.clip(mix, -0.95, 0.95).astype(np.float32)


from gtts import gTTS


async def save_tts_with_fallback(
    text: str,
    mp3_path: Path,
    primary_voice: str,
    rate: str,
    pitch: str,
) -> None:
    voices = [primary_voice]
    if primary_voice != "id-ID-GadisNeural":
        voices.append("id-ID-GadisNeural")

    last_err = None
    for voice in voices:
        for attempt in range(1, 4):
            try:
                comm = edge_tts.Communicate(
                    text=text, voice=voice, rate=rate, pitch=pitch
                )
                await comm.save(str(mp3_path))
                if mp3_path.exists() and mp3_path.stat().st_size > 1000:
                    print(f"[TTS] OK pakai edge-tts ({voice}, percobaan {attempt})")
                    return
            except Exception as exc:
                last_err = exc
                print(f"[TTS] Gagal {voice} (#{attempt}): {exc}")
                await asyncio.sleep(2.0 * attempt)

    # Cadangan terakhir jika seluruh IP runner diblokir Microsoft Edge TTS
    print(f"[TTS] Fallback ke gTTS karena edge-tts gagal: {last_err}")
    gTTS(text=text, lang="id").save(str(mp3_path))


async def generate_tts_segments(config: dict) -> list[dict]:
    SEG_DIR.mkdir(parents=True, exist_ok=True)
    fps = int(config["fps"])
    cursor = 0.35
    timeline = []

    for idx, scene in enumerate(config["scenes"]):
        mp3_path = SEG_DIR / f"{idx:02d}_{scene['id']}.mp3"
        wav_path = SEG_DIR / f"{idx:02d}_{scene['id']}.wav"

        await save_tts_with_fallback(
            text=scene["text"],
            mp3_path=mp3_path,
            primary_voice=config["voice"],
            rate=config.get("rate", "+0%"),
            pitch=config.get("pitch", "+0Hz"),
        )

        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mp3_path),
                "-ar", str(SAMPLE_RATE), "-ac", "1", str(wav_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        dur = get_wav_duration(wav_path)
        start_sec = cursor
        end_sec = start_sec + dur
        pause = float(scene.get("pause_after", 0.4))
        scene_end_sec = end_sec + pause

        timeline.append({
            "index": idx,
            "id": scene["id"],
            "mode": scene["mode"],
            "text": scene["text"],
            "caption": scene["caption"],
            "wav": str(wav_path),
            "start_sec": round(start_sec, 4),
            "end_sec": round(end_sec, 4),
            "scene_end_sec": round(scene_end_sec, 4),
            "start_frame": int(round(start_sec * fps)) + 1,
            "end_frame": int(round(scene_end_sec * fps)),
        })
        cursor = scene_end_sec

    if timeline:
        timeline[0]["start_frame"] = 1
        for i in range(1, len(timeline)):
            timeline[i]["start_frame"] = timeline[i - 1]["end_frame"] + 1

    return timeline


def write_srt(timeline: list[dict], path: Path) -> None:
    lines = []
    for i, seg in enumerate(timeline, start=1):
        lines.append(str(i))
        lines.append(f"{fmt_srt_time(seg['start_sec'])} --> {fmt_srt_time(seg['end_sec'])}")
        # Pecah kalimat jadi baris pendek yang nyaman di layar HP 9:16
        words = seg["text"].split()
        chunks = [" ".join(words[j : j + 6]) for j in range(0, len(words), 6)]
        lines.append("\n".join(chunks[:3]) if len(chunks) > 3 else "\n".join(chunks))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    config = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    fps = int(config["fps"])

    timeline = asyncio.run(generate_tts_segments(config))
    total_sec = timeline[-1]["scene_end_sec"]
    total_frames = timeline[-1]["end_frame"]

    # Campur VO + ambience/SFX
    track = synth_ambience_and_sfx(total_sec, timeline)
    for seg in timeline:
        vo, _ = sf.read(seg["wav"])
        if vo.ndim > 1:
            vo = vo.mean(axis=1)
        start_idx = int(round(seg["start_sec"] * SAMPLE_RATE))
        end_idx = min(len(track), start_idx + len(vo))
        track[start_idx:end_idx] += vo[: end_idx - start_idx].astype(np.float32) * 0.92

    peak = float(np.max(np.abs(track))) or 1.0
    if peak > 0.95:
        track *= 0.95 / peak

    out_wav = BUILD_DIR / "narration_mix.wav"
    sf.write(str(out_wav), track, SAMPLE_RATE)

    srt_path = BUILD_DIR / "subs.srt"
    write_srt(timeline, srt_path)

    timeline_json = {
        "title": config["title"],
        "creator": config["creator"],
        "fps": fps,
        "total_sec": round(total_sec, 4),
        "total_frames": total_frames,
        "scenes": timeline,
    }
    (BUILD_DIR / "timeline.json").write_text(
        json.dumps(timeline_json, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"OK audio: {total_sec:.2f}s | total_frames={total_frames}")


if __name__ == "__main__":
    main()
