"""Build master audio (7 suara edge-tts, tanpa overlap chorus, BGM ducking, SFX & timeline lip-sync)."""
from __future__ import annotations

import asyncio
import json
import math
import re
import shutil
import struct
import subprocess
import wave
from pathlib import Path

from engine.sfx_gen import SR, _save_wav, build_sfx_bank, generate_bgm, synth_sfx


def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def apply_pronunciation(text: str, pron_rules: list[dict]) -> str:
    """Ganti kata khusus hanya untuk pelafalan TTS (longest-match-first)."""
    result = text
    sorted_rules = sorted(pron_rules, key=lambda r: len(r["match"]), reverse=True)
    for rule in sorted_rules:
        term = rule["match"]
        rep = rule["replace"]
        if term.startswith("@"):
            pattern = re.compile(re.escape(term))
        else:
            pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])")
        result = pattern.sub(rep, result)
    return result


def read_wav_mono(path: Path) -> list[float]:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError(f"Expected 16-bit PCM WAV at {path}, got sample width {sw}")
    count = len(raw) // 2
    vals = struct.unpack(f"<{count}h", raw)
    if ch > 1:
        vals = vals[::ch]
    samples = [v / 32768.0 for v in vals]
    if sr != SR and samples:
        ratio = sr / SR
        new_len = max(1, int(len(samples) / ratio))
        samples = [samples[min(len(samples) - 1, int(i * ratio))] for i in range(new_len)]
    return samples


def trim_silence(samples: list[float], thresh: float = 0.012, pad_ms: int = 45) -> list[float]:
    if not samples:
        return samples
    start = 0
    end = len(samples) - 1
    while start < end and abs(samples[start]) < thresh:
        start += 1
    while end > start and abs(samples[end]) < thresh:
        end -= 1
    pad = int((pad_ms / 1000.0) * SR)
    return samples[max(0, start - pad): min(len(samples), end + pad)]


def synth_dummy_voice(text: str, speaker_idx: int) -> list[float]:
    """Fallback sintetis khusus mode --skip-tts (uji visual & QA offline)."""
    words = max(1, len(text.split()))
    dur_s = max(1.1, min(4.2, words * 0.24))
    n = int(dur_s * SR)
    base_f = 165.0 + (speaker_idx % 7) * 32.0
    out = []
    for i in range(n):
        t = i / SR
        syl = 0.5 + 0.5 * math.sin(2 * math.pi * 4.2 * t)
        env = min(1.0, t / 0.03) * min(1.0, (dur_s - t) / 0.06)
        out.append(math.sin(2 * math.pi * (base_f + 18 * math.sin(6 * t)) * t) * syl * env * 0.25)
    return out


async def _edge_tts_save(text: str, voice: str, rate: str, pitch: str, volume: str, out_mp3: Path) -> None:
    import edge_tts

    last_err = None
    for attempt in range(3):
        try:
            communicate = edge_tts.Communicate(
                text=text, voice=voice, rate=rate, pitch=pitch, volume=volume
            )
            await communicate.save(str(out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 200:
                return
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Gagal edge-tts untuk '{text[:40]}...': {last_err}")


def _mp3_to_filtered_wav(mp3_path: Path, wav_path: Path, ffmpeg_filter: str) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg tidak ditemukan di PATH.")
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(mp3_path),
        "-af", ffmpeg_filter,
        "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(cmd, check=True)


def split_subtitle_chunks(text: str, max_chars: int = 38) -> list[str]:
    words = text.split()
    chunks = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            chunks.append(cur)
            cur = w
    if cur:
        chunks.append(cur)
    return chunks


def build_audio_and_timeline(
    project_root: Path,
    fps: int = 24,
    skip_tts: bool = False,
) -> dict:
    script = load_json(project_root / "script.json")
    voices = load_json(project_root / "voices.json")["characters"]
    pron_rules = load_json(project_root / "pronunciation.json")["rules"]

    build_dir = project_root / "build"
    tts_dir = build_dir / "tts_cache"
    sfx_dir = build_dir / "sfx"
    build_dir.mkdir(parents=True, exist_ok=True)
    tts_dir.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    sfx_bank = build_sfx_bank(sfx_dir)
    speaker_order = list(voices.keys())

    default_pause_ms = script.get("audio", {}).get("default_pause_ms", 260)
    scene_gap_ms = script.get("audio", {}).get("scene_transition_ms", 340)
    ending_hold_ms = script.get("audio", {}).get("ending_hold_ms", 1400)

    dialogue_events = []
    scene_records = []
    sfx_events = []
    cursor_samples = int(0.28 * SR)

    for sc_idx, scene in enumerate(script["scenes"]):
        sc_start_s = 0.0 if sc_idx == 0 else (cursor_samples / SR)
        sc_lines_out = []

        for sfx_item in scene.get("sfx", []):
            sfx_t = sc_start_s + (sfx_item.get("offset_ms", 0) / 1000.0)
            sfx_events.append((int(sfx_t * SR), sfx_item["type"], float(sfx_item.get("volume", 0.5))))

        for ln_idx, line in enumerate(scene.get("lines", [])):
            speaker = line["speaker"]
            if speaker not in voices:
                raise KeyError(f"Speaker '{speaker}' tidak ada di voices.json")
            profile = voices[speaker]
            display_text = line["text"]
            tts_text = apply_pronunciation(display_text, pron_rules)

            mp3_file = tts_dir / f"{scene['id']}_l{ln_idx:02d}_{speaker}.mp3"
            wav_file = tts_dir / f"{scene['id']}_l{ln_idx:02d}_{speaker}.wav"

            if skip_tts:
                samples = synth_dummy_voice(tts_text, speaker_order.index(speaker))
                _save_wav(wav_file, samples, SR)
            else:
                asyncio.run(
                    _edge_tts_save(
                        tts_text,
                        profile["voice"],
                        profile["rate"],
                        profile["pitch"],
                        profile["volume"],
                        mp3_file,
                    )
                )
                _mp3_to_filtered_wav(mp3_file, wav_file, profile["ffmpeg_filter"])
                samples = trim_silence(read_wav_mono(wav_file))

            fade_n = min(int(0.012 * SR), len(samples) // 2)
            for k in range(fade_n):
                g = k / max(1, fade_n)
                samples[k] *= g
                samples[-1 - k] *= g

            ln_start_s = cursor_samples / SR
            ln_dur_s = len(samples) / SR
            ln_end_s = ln_start_s + ln_dur_s

            chunks = split_subtitle_chunks(display_text, max_chars=38)
            total_chars = max(1, sum(len(c) for c in chunks))
            chunk_cursor = ln_start_s
            subtitle_chunks = []
            for ch_txt in chunks:
                ch_dur = ln_dur_s * (len(ch_txt) / total_chars)
                subtitle_chunks.append({
                    "text": ch_txt,
                    "start_s": round(chunk_cursor, 4),
                    "end_s": round(chunk_cursor + ch_dur, 4),
                })
                chunk_cursor += ch_dur

            ln_meta = {
                "scene_id": scene["id"],
                "speaker": speaker,
                "speaker_label": profile["label"],
                "mood": line.get("mood", "neutral"),
                "display_text": display_text,
                "tts_text": tts_text,
                "start_s": round(ln_start_s, 4),
                "end_s": round(ln_end_s, 4),
                "duration_s": round(ln_dur_s, 4),
                "chunks": subtitle_chunks,
            }
            sc_lines_out.append(ln_meta)
            dialogue_events.append((cursor_samples, samples, speaker, ln_meta))

            pause_ms = int(line.get("pause_after_ms", default_pause_ms))
            cursor_samples += len(samples) + int((pause_ms / 1000.0) * SR)

        cursor_samples += int((scene_gap_ms / 1000.0) * SR)
        if sc_idx == len(script["scenes"]) - 1:
            cursor_samples += int((ending_hold_ms / 1000.0) * SR)

        sc_end_s = cursor_samples / SR
        scene_records.append({
            "id": scene["id"],
            "index": sc_idx,
            "title": scene["title"],
            "background": scene["background"],
            "camera": scene.get("camera", {}),
            "props": scene.get("props", []),
            "characters": scene.get("characters", []),
            "insert": scene.get("insert"),
            "start_s": round(sc_start_s, 4),
            "end_s": round(sc_end_s, 4),
            "duration_s": round(sc_end_s - sc_start_s, 4),
            "lines": sc_lines_out,
        })

    total_samples = cursor_samples
    total_duration_s = total_samples / SR
    dialogue_bus = [0.0] * total_samples
    speech_active = [False] * total_samples

    for st_samp, samps, _spk, _meta in dialogue_events:
        end_samp = min(total_samples, st_samp + len(samps))
        for i in range(end_samp - st_samp):
            dialogue_bus[st_samp + i] += samps[i]
            speech_active[st_samp + i] = True

    bgm_cfg = script.get("bgm", {})
    master = list(dialogue_bus)
    if bgm_cfg.get("enabled", True):
        bgm_raw = generate_bgm(total_duration_s, int(bgm_cfg.get("tempo_bpm", 116)), SR)
        base_v = float(bgm_cfg.get("base_volume", 0.14))
        duck_v = float(bgm_cfg.get("duck_volume", 0.045))
        gain = base_v
        alpha_down = 0.0018
        alpha_up = 0.0005
        bgm_limit = min(total_samples, len(bgm_raw))
        for i in range(bgm_limit):
            target = duck_v if speech_active[i] else base_v
            if target < gain:
                gain += alpha_down * (target - gain)
            else:
                gain += alpha_up * (target - gain)
            master[i] += bgm_raw[i] * gain

    sfx_cache = {}
    for st_samp, sfx_type, vol in sfx_events:
        if sfx_type not in sfx_cache:
            sfx_cache[sfx_type] = read_wav_mono(sfx_bank[sfx_type]) if sfx_type in sfx_bank else synth_sfx(sfx_type, SR)
        s_data = sfx_cache[sfx_type]
        end_samp = min(total_samples, st_samp + len(s_data))
        for i in range(max(0, end_samp - st_samp)):
            master[st_samp + i] += s_data[i] * vol * 0.55

    peak = max((abs(x) for x in master), default=0.0)
    if peak > 0.94:
        norm_g = 0.92 / peak
        master = [x * norm_g for x in master]

    master_wav = build_dir / "master_audio.wav"
    _save_wav(master_wav, master, SR)

    total_frames = max(1, int(math.ceil(total_duration_s * fps)))
    samples_per_frame = SR / fps
    mouth_env = []
    for fr in range(total_frames):
        s0 = int(fr * samples_per_frame)
        s1 = min(total_samples, int((fr + 1) * samples_per_frame))
        if s1 <= s0:
            mouth_env.append(0.0)
            continue
        sq = 0.0
        for idx in range(s0, s1):
            v = dialogue_bus[idx]
            sq += v * v
        rms = math.sqrt(sq / (s1 - s0))
        mouth_env.append(round(min(1.0, rms * 5.2), 3))

    timeline = {
        "title": script["title"],
        "slug": script["slug"],
        "watermark": script.get("watermark", "@bajabesi"),
        "width": script["resolution"]["width"],
        "height": script["resolution"]["height"],
        "fps": fps,
        "duration_s": round(total_duration_s, 4),
        "total_frames": total_frames,
        "master_audio": "build/master_audio.wav",
        "audio_peak": round(max((abs(x) for x in master), default=0.0), 4),
        "scenes": scene_records,
        "mouth_env": mouth_env,
        "sfx_count": len(sfx_events),
    }

    with open(build_dir / "timeline.json", "w", encoding="utf-8") as f:
        json.dump(timeline, f, indent=2, ensure_ascii=False)

    return timeline
