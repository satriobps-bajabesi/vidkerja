import asyncio
import json
import subprocess
import wave
from pathlib import Path

import edge_tts
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "data/config.json").read_text(encoding="utf-8"))
SCRIPT = json.loads((ROOT / "data/script.json").read_text(encoding="utf-8"))

SR = CONFIG["sample_rate"]
FPS = CONFIG["fps"]
TOTAL_FRAMES = CONFIG["total_frames"]
TOTAL_SAMPLES = int((TOTAL_FRAMES / FPS) * SR)

TEMP_DIR = ROOT / "build/audio/tmp"
OUT_WAV = ROOT / "build/audio/master.wav"


def decode_pcm(path: Path, atempo: float = 1.0) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path)]
    if atempo > 1.005:
        cmd += ["-filter:a", f"atempo={atempo:.3f}"]
    cmd += ["-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    res = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0


async def synth_tts(text: str, out_mp3: Path, cfg: dict) -> None:
    clean_text = text.replace("—", ", ").replace("...", ", ")
    for attempt in range(1, 4):
        try:
            comm = edge_tts.Communicate(
                clean_text,
                voice=cfg["voice"],
                rate=cfg["rate"],
                pitch=cfg["pitch"],
            )
            await comm.save(str(out_mp3))
            return
        except Exception as exc:
            if attempt == 3:
                raise
            print(f"[retry {attempt}/3] TTS gagal ({exc}), tunggu 2 dtk...")
            await asyncio.sleep(2)


def make_sfx(kind: str) -> np.ndarray:
    if kind == "click":
        t = np.linspace(0, 0.045, int(SR * 0.045), endpoint=False)
        freq = np.geomspace(1400, 160, len(t))
        sig = np.sign(np.sin(2 * np.pi * np.cumsum(freq) / SR))
        env = np.geomspace(1.0, 0.005, len(t))
        return (sig * env * 0.25).astype(np.float32)

    if kind == "pop":
        t = np.linspace(0, 0.08, int(SR * 0.08), endpoint=False)
        freq = np.geomspace(340, 690, len(t))
        sig = np.sin(2 * np.pi * np.cumsum(freq) / SR)
        env = np.geomspace(1.0, 0.01, len(t))
        return (sig * env * 0.16).astype(np.float32)

    if kind == "flip":
        t = np.linspace(0, 0.065, int(SR * 0.065), endpoint=False)
        freq = np.geomspace(420, 140, len(t))
        phase = np.cumsum(freq) / SR
        sig = 2.0 * np.abs(2.0 * (phase - np.floor(phase + 0.5))) - 1.0
        env = np.geomspace(1.0, 0.01, len(t))
        return (sig * env * 0.18).astype(np.float32)

    if kind == "thud":
        t = np.linspace(0, 0.22, int(SR * 0.22), endpoint=False)
        freq = np.geomspace(115, 38, len(t))
        sig = np.sin(2 * np.pi * np.cumsum(freq) / SR)
        env = np.geomspace(1.0, 0.004, len(t))
        return (sig * env * 0.34).astype(np.float32)

    raise ValueError(f"SFX tidak dikenal: {kind}")


def add_clip(mix: np.ndarray, clip: np.ndarray, start_sample: int, gain: float = 1.0) -> None:
    if start_sample >= len(mix) or clip.size == 0:
        return
    end = min(len(mix), start_sample + len(clip))
    mix[start_sample:end] += clip[: end - start_sample] * gain


async def main() -> None:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_WAV.parent.mkdir(parents=True, exist_ok=True)
    mix = np.zeros(TOTAL_SAMPLES, dtype=np.float32)

    # 1) Dialog 2 suara via edge-tts
    for cue in SCRIPT["cues"]:
        cue_id = cue["id"]
        spk = cue["speaker"]
        vcfg = CONFIG["voices"][spk]
        slot_sec = (cue["e"] - cue["s"]) / FPS
        mp3_path = TEMP_DIR / f"{cue_id}.mp3"

        print(f"[TTS] {cue_id} ({spk}): {cue['text']}")
        await synth_tts(cue["text"], mp3_path, vcfg)

        pcm = decode_pcm(mp3_path)
        dur = len(pcm) / SR
        if dur > slot_sec + 0.05:
            speed = min(dur / slot_sec, CONFIG["max_atempo"])
            print(f"  -> durasi {dur:.2f}s > slot {slot_sec:.2f}s, percepat {speed:.2f}x")
            pcm = decode_pcm(mp3_path, atempo=speed)

        add_clip(mix, pcm, int((cue["s"] / FPS) * SR), gain=vcfg["volume"])

    # 2) SFX prosedural (click, pop, flip, thud)
    for ev in SCRIPT["sfx_events"]:
        add_clip(mix, make_sfx(ev["type"]), int((ev["f"] / FPS) * SR))

    # 3) Dengung lampu neon tipis (Babak 3 — 1500 s.d. 1770)
    nh = CONFIG["neon_hum"]
    s0 = int((nh["start_frame"] / FPS) * SR)
    s1 = int((nh["end_frame"] / FPS) * SR)
    t = np.linspace(0, (s1 - s0) / SR, s1 - s0, endpoint=False)
    hum = (np.sin(2 * np.pi * 100 * t) * 0.6 + np.sin(2 * np.pi * 200 * t) * 0.3) * nh["gain"]
    add_clip(mix, hum.astype(np.float32), s0)

    # 4) Normalisasi puncak agar tidak pecah/clipping
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.95:
        mix *= 0.95 / peak

    pcm16 = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(OUT_WAV), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())

    print(f"Selesai -> {OUT_WAV} ({TOTAL_SAMPLES / SR:.1f}s)")


if __name__ == "__main__":
    asyncio.run(main())
