#!/usr/bin/env python3
"""
Render video training HMC & MAGIC Skechers (1080x1920 @ 30fps).

Perbaikan utama:
- Default single-voice konsisten per karakter (mengirim satu kalimat `vo_text` utuh ke voice ID)
  agar timbre suara tidak melompat-lompat di tengah kalimat saat menyebut istilah bahasa Inggris
- Tetap mendukung mode lama bilingual per potongan lewat flag `--bilingual-split`
- PRONUNCIATION_MAP khusus audio TTS tanpa mengubah teks subtitle (`casual` tetap "kasual")
- Normalisasi loudness akhir (`loudnorm`), jeda napas natural, & efek transisi whoosh halus (--no-sfx)
- Flag Chromium aman untuk runner Ubuntu GitHub Actions (`--no-sandbox`, `--disable-dev-shm-usage`)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import edge_tts
except ImportError:
    sys.exit("Error: paket 'edge-tts' belum terpasang. Jalankan: pip install edge-tts")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit("Error: paket 'playwright' belum terpasang. Jalankan: pip install playwright && playwright install chromium")


DEFAULT_VOICE_PROFILE = {
    "label": "BILLY",
    "voice": "id-ID-ArdiNeural",
    "fallback_voice": "id-ID-ArdiNeural",
    "en_voice": "en-US-AndrewNeural",
    "en_fallback_voice": "en-US-GuyNeural",
    "rate": "+3%",
    "en_rate": "-2%",
    "pitch": "+0Hz",
    "volume": "+0%",
}

MALE_EN_FALLBACKS = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-DavisNeural", "en-GB-RyanNeural"]
FEMALE_EN_FALLBACKS = ["en-US-AvaNeural", "en-US-JennyNeural", "en-US-AriaNeural", "en-GB-SoniaNeural"]

EN_TERM_REGEX = re.compile(
    r"(Handling Multiple Customers|Meet and Greet|Get Customer|Re-engage|Disengage|Engage|Skechers|HMC|MAGIC|customers|customer|running|casual|fitting|Close|Inform|Ask)",
    flags=re.IGNORECASE,
)

# Perbaikan pelafalan khusus audio TTS (tidak mengubah teks subtitle).
# Urutan penting: pola majemuk (Re-engage/Disengage, Customers) harus di atas pola dasar.
# `casual` sengaja dibiarkan agar dibaca "kasual".
PRONUNCIATION_MAP = [
    (re.compile(r"\bHMC\b"), "ha em ce"),
    (re.compile(r"\bSiap Pak\b"), "Siap, Pak"),
    (re.compile(r"\bRe-engage\b", re.IGNORECASE), "ri-en-gej"),
    (re.compile(r"\bDisengage\b", re.IGNORECASE), "dis-en-gej"),
    (re.compile(r"\bEngage\b", re.IGNORECASE), "en-gej"),
    (re.compile(r"\bCustomers\b", re.IGNORECASE), "kastemers"),
    (re.compile(r"\bCustomer\b", re.IGNORECASE), "kastemer"),
    (re.compile(r"\bClose\b", re.IGNORECASE), "klous"),
    # Contoh opsional bila ingin menyesuaikan aksen merek:
    # (re.compile(r"\bSkechers\b", re.IGNORECASE), "Skecers"),
]


def apply_pronunciation_hints(text: str) -> str:
    out = text
    for pattern, repl in PRONUNCIATION_MAP:
        out = pattern.sub(repl, out)
    return out


def clean_word(w: str) -> str:
    return re.sub(r"[^a-zA-Z0-9-]", "", w).lower()


def get_highlight_color(highlights: dict, raw_word: str) -> str:
    key = clean_word(raw_word)
    if not key or not highlights:
        return ""
    for k, color in highlights.items():
        if clean_word(k) == key:
            return str(color)
    return ""


def is_female_profile(profile: dict) -> bool:
    hint = " ".join([
        str(profile.get("voice", "")),
        str(profile.get("en_voice", "")),
        str(profile.get("label", "")),
    ]).lower()
    return any(tok in hint for tok in ("gadis", "ava", "jenny", "aria", "sonia", "woman", "female"))


def normalize_rate_pitch(val: str, default: str) -> str:
    s = str(val or default).strip()
    if re.match(r"^[+-]\d+(%|Hz)$", s):
        return s
    if re.match(r"^\d+(%|Hz)$", s):
        return "+" + s
    return default


def run_cmd(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        check=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=capture,
    )


def get_media_duration_ms(path: Path) -> int:
    res = run_cmd(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture=True,
    )
    return max(0, int(round(float(res.stdout.strip()) * 1000)))


def auto_split_bilingual(vo_text: str) -> list[dict]:
    """Pemisah ID/EN otomatis bila mode `--bilingual-split` diaktifkan."""
    parts: list[dict] = []
    pos = 0
    for m in EN_TERM_REGEX.finditer(vo_text):
        before = vo_text[pos:m.start()].strip()
        if before:
            parts.append({"lang": "id", "text": before, "display": before})
        term = m.group(0)
        tts_term = "H. M. C." if term.upper() == "HMC" else ("Magic" if term.upper() == "MAGIC" else term)
        parts.append({"lang": "en", "text": tts_term, "display": term})
        pos = m.end()
    tail = vo_text[pos:].strip()
    if tail:
        parts.append({"lang": "id", "text": tail, "display": tail})
    return parts or [{"lang": "id", "text": vo_text, "display": vo_text}]


def build_voice_candidates(profile: dict, lang: str) -> list[str]:
    candidates: list[str] = []
    if lang == "en":
        for v in [
            profile.get("en_voice"),
            profile.get("en_fallback_voice"),
            *(FEMALE_EN_FALLBACKS if is_female_profile(profile) else MALE_EN_FALLBACKS),
            profile.get("voice"),
            profile.get("fallback_voice"),
        ]:
            if v and v not in candidates:
                candidates.append(str(v))
    else:
        for v in [
            profile.get("voice", "id-ID-ArdiNeural"),
            profile.get("fallback_voice", "id-ID-ArdiNeural"),
            "id-ID-ArdiNeural",
        ]:
            if v and v not in candidates:
                candidates.append(str(v))
    return candidates


async def _synth_once(text: str, voice: str, rate: str, pitch: str, volume: str, out_mp3: Path) -> None:
    comm = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        volume=volume,
    )
    await comm.save(str(out_mp3))


async def synthesize_part(text: str, profile: dict, lang: str, out_mp3: Path) -> str:
    voices_to_try = build_voice_candidates(profile, lang)
    rate = normalize_rate_pitch(
        profile.get("en_rate", "-2%") if lang == "en" else profile.get("rate", "+3%"),
        "-2%" if lang == "en" else "+3%",
    )
    pitch = normalize_rate_pitch(
        profile.get("en_pitch", profile.get("pitch", "+0Hz")) if lang == "en" else profile.get("pitch", "+0Hz"),
        "+0Hz",
    )
    volume = normalize_rate_pitch(
        profile.get("en_volume", profile.get("volume", "+0%")) if lang == "en" else profile.get("volume", "+0%"),
        "+0%",
    )

    last_err = None
    for v in voices_to_try:
        for attempt in range(1, 3):
            try:
                await _synth_once(text, v, rate, pitch, volume, out_mp3)
                if out_mp3.exists() and out_mp3.stat().st_size > 200:
                    return v
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(0.5 * attempt)
    raise RuntimeError(f"TTS gagal ({lang}) untuk teks '{text[:40]}...': {last_err}")


def detect_mean_volume_db(wav_path: Path) -> float | None:
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(wav_path), "-af", "volumedetect", "-f", "null", "-"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", res.stderr or "")
    return float(m.group(1)) if m else None


def prepare_part_wav(src_mp3: Path, dst_wav: Path, sample_rate: int = 48000, trim: bool = True) -> None:
    raw_wav = dst_wav.with_name(dst_wav.stem + "_raw.wav")
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(src_mp3),
        "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
        str(raw_wav),
    ])

    work_wav = raw_wav
    if trim:
        trimmed_wav = dst_wav.with_name(dst_wav.stem + "_trim.wav")
        try:
            run_cmd([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_wav),
                "-af", (
                    "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.025,"
                    "areverse,"
                    "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.035,"
                    "areverse"
                ),
                "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
                str(trimmed_wav),
            ])
            if trimmed_wav.exists() and get_media_duration_ms(trimmed_wav) >= 90:
                work_wav = trimmed_wav
        except subprocess.CalledProcessError:
            work_wav = raw_wav

    mean_db = detect_mean_volume_db(work_wav)
    gain_db = 0.0
    if mean_db is not None and -50.0 < mean_db < -3.0:
        gain_db = max(-6.0, min(6.0, -20.0 - mean_db))

    af = f"volume={gain_db:.2f}dB,alimiter=limit=0.95,afade=t=in:st=0:d=0.012,areverse,afade=t=in:st=0:d=0.012,areverse"
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(work_wav),
        "-af", af,
        "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
        str(dst_wav),
    ])

    for tmp_f in (raw_wav, dst_wav.with_name(dst_wav.stem + "_trim.wav")):
        if tmp_f.exists():
            tmp_f.unlink()


def compute_part_gap_ms(part: dict, next_part: dict | None) -> int:
    if next_part is None:
        return 0
    if "gap_after_ms" in part:
        return max(0, int(part["gap_after_ms"]))
    txt = str(part.get("text", "")).strip()
    if txt.endswith((".", "!", "?")):
        return 115
    if txt.endswith((",", ";", ":")):
        return 55
    return 18


def make_silence_wav(duration_ms: int, dst_wav: Path, sample_rate: int = 48000) -> None:
    sec = max(0.01, duration_ms / 1000.0)
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"anullsrc=r={sample_rate}:cl=stereo",
        "-t", f"{sec:.3f}",
        "-c:a", "pcm_s16le",
        str(dst_wav),
    ])


def make_whoosh_wav(duration_ms: int, dst_wav: Path, sample_rate: int = 48000) -> None:
    sec = max(0.25, duration_ms / 1000.0)
    fade_out_st = max(0.05, sec * 0.50)
    fade_out_d = max(0.05, sec - fade_out_st)
    af = (
        f"highpass=f=240,lowpass=f=1750,"
        f"afade=t=in:st=0:d={sec*0.42:.3f},"
        f"afade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f},"
        f"volume=0.055"
    )
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"anoisesrc=d={sec:.3f}:c=pink:r={sample_rate}:a=0.6",
        "-af", af,
        "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
        str(dst_wav),
    ])


def build_word_timings(text: str, start_ms: int, end_ms: int, highlights: dict) -> list[dict]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    weights = []
    for w in words:
        base = max(2.0, float(len(clean_word(w))))
        if w.endswith((".", "!", "?")):
            base += 2.6
        elif w.endswith((",", ":", ";")):
            base += 1.4
        weights.append(base)
    total_w = sum(weights)
    span = max(80, end_ms - start_ms)

    out = []
    cur = float(start_ms)
    for w, wt in zip(words, weights):
        dur = span * (wt / total_w)
        out.append({
            "text": w,
            "start_ms": int(round(cur)),
            "end_ms": int(round(cur + dur)),
            "highlight": get_highlight_color(highlights, w),
        })
        cur += dur
    out[-1]["end_ms"] = end_ms
    return out


def extract_segments(sc: dict, is_last_scene: bool, scene_pause: int, outro_pad: int) -> list[dict]:
    segs = sc.get("segments")
    if isinstance(segs, list) and len(segs) > 0:
        return segs
    vo_text = str(sc.get("vo_text", "")).strip()
    if not vo_text:
        return []
    return [{
        "speaker": "host",
        "vo_text": vo_text,
        "tts_parts": auto_split_bilingual(vo_text),
        "pause_after_ms": outro_pad if is_last_scene else scene_pause,
    }]


def concat_wavs(wav_list: list[Path], out_wav: Path, work_dir: Path, tag: str) -> None:
    if len(wav_list) == 1:
        shutil.copy(wav_list[0], out_wav)
        return
    concat_txt = work_dir / f"concat_{tag}.txt"
    with concat_txt.open("w", encoding="utf-8") as f:
        for p in wav_list:
            safe_p = str(p).replace("'", "'\\''")
            f.write(f"file '{safe_p}'\n")
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c:a", "pcm_s16le", str(out_wav),
    ])


async def build_audio_and_timeline_async(
    timeline: dict,
    work_dir: Path,
    use_sfx: bool,
    bilingual_split: bool = False,
) -> tuple[dict, Path]:
    meta = timeline.setdefault("meta", {})
    voices = timeline.get("voices", {})
    default_pause = int(meta.get("default_pause_ms", 360))
    scene_pause = int(meta.get("scene_pause_ms", 500))
    outro_pad = int(meta.get("outro_pad_ms", 1200))

    audio_parts: list[Path] = []
    transition_marks_ms: list[int] = []
    cursor_ms = 0
    lines_out: list[dict] = []
    prev_location = None
    prev_scene_id = None

    scenes = timeline.get("scenes", [])
    if not scenes:
        raise ValueError("Timeline JSON tidak memiliki daftar 'scenes'.")

    mode_label = "bilingual split (ID+EN)" if bilingual_split else "single-voice konsisten per karakter"
    print(f"Generating TTS [{mode_label}] ({len(scenes)} scenes)...")

    for s_idx, sc in enumerate(scenes):
        is_last_scene = s_idx == len(scenes) - 1
        sc_id = sc.get("id", f"scene_{s_idx+1:02d}")
        sc["id"] = sc_id
        sc_start = cursor_ms
        sc["prev_scene_id"] = prev_scene_id
        sc["prev_location"] = prev_location

        if (
            prev_location is not None
            and sc.get("location") != prev_location
            and sc.get("transition") in ("slide_left", "slide_right")
        ):
            transition_marks_ms.append(sc_start)

        raw_segments = extract_segments(sc, is_last_scene, scene_pause, outro_pad)
        timed_segments = []
        highlights = sc.get("highlights", {})

        for g_idx, seg in enumerate(raw_segments):
            is_last_seg = g_idx == len(raw_segments) - 1
            spk_id = seg.get("speaker", "host")
            profile = voices.get(spk_id, DEFAULT_VOICE_PROFILE)
            vo_text = str(seg.get("vo_text", "")).strip()

            if bilingual_split:
                tts_parts = seg.get("tts_parts")
                if not (isinstance(tts_parts, list) and len(tts_parts) > 0):
                    if not vo_text:
                        continue
                    tts_parts = auto_split_bilingual(vo_text)
            else:
                if not vo_text:
                    raw_parts = seg.get("tts_parts") or []
                    vo_text = " ".join(str(p.get("display", p.get("text", ""))).strip() for p in raw_parts).strip()
                if not vo_text:
                    continue
                tts_parts = [{
                    "lang": "id",
                    "text": apply_pronunciation_hints(vo_text),
                    "display": vo_text,
                }]

            seg_start = cursor_ms
            seg_wavs: list[Path] = []
            seg_words: list[dict] = []
            display_chunks: list[str] = []
            used_voices: list[str] = []

            for p_idx, part in enumerate(tts_parts):
                lang = str(part.get("lang", "id")).lower()
                if lang not in ("id", "en"):
                    lang = "id"
                p_text = str(part.get("text", "")).strip()
                p_disp = str(part.get("display", p_text)).strip()
                if not p_text:
                    continue

                mp3_path = work_dir / f"{sc_id}_{g_idx:02d}_p{p_idx:02d}.mp3"
                wav_path = work_dir / f"{sc_id}_{g_idx:02d}_p{p_idx:02d}.wav"

                v_used = await synthesize_part(p_text, profile, lang, mp3_path)
                if v_used not in used_voices:
                    used_voices.append(v_used)

                prepare_part_wav(mp3_path, wav_path, trim=True)
                dur_ms = max(80, get_media_duration_ms(wav_path))

                p_start = cursor_ms
                p_end = cursor_ms + dur_ms
                cursor_ms = p_end

                if p_disp:
                    seg_words.extend(build_word_timings(p_disp, p_start, p_end, highlights))
                    display_chunks.append(p_disp)
                seg_wavs.append(wav_path)

                next_part = tts_parts[p_idx + 1] if p_idx + 1 < len(tts_parts) else None
                gap_ms = compute_part_gap_ms(part, next_part)
                if gap_ms > 0:
                    gap_wav = work_dir / f"{sc_id}_{g_idx:02d}_p{p_idx:02d}_gap.wav"
                    make_silence_wav(gap_ms, gap_wav)
                    seg_wavs.append(gap_wav)
                    cursor_ms += gap_ms

            if not seg_wavs:
                continue

            seg_end = cursor_ms
            seg_out_wav = work_dir / f"{sc_id}_{g_idx:02d}.wav"
            concat_wavs(seg_wavs, seg_out_wav, work_dir, f"{sc_id}_{g_idx:02d}")
            audio_parts.append(seg_out_wav)

            final_vo = " ".join(display_chunks) if display_chunks else vo_text
            seg_out = dict(seg)
            seg_out.update({
                "speaker": spk_id,
                "speaker_label": profile.get("label", spk_id.upper()),
                "vo_text": final_vo,
                "start_ms": seg_start,
                "end_ms": seg_end,
                "voice_used": " + ".join(used_voices),
                "words": seg_words,
            })
            timed_segments.append(seg_out)
            lines_out.append({
                "scene_id": sc_id,
                "speaker": spk_id,
                "speaker_label": profile.get("label", spk_id.upper()),
                "start_ms": seg_start,
                "end_ms": seg_end,
                "text": final_vo,
                "words": seg_words,
            })

            print(f"  [{sc_id}#{g_idx+1}] {spk_id:11s} ({' + '.join(used_voices)}): {(seg_end - seg_start)/1000:.2f}s")

            if "pause_after_ms" in seg:
                pad_ms = int(seg["pause_after_ms"])
            elif is_last_seg:
                pad_ms = outro_pad if is_last_scene else scene_pause
            else:
                pad_ms = default_pause

            if pad_ms > 0:
                sil_path = work_dir / f"{sc_id}_{g_idx:02d}_pad.wav"
                make_silence_wav(pad_ms, sil_path)
                audio_parts.append(sil_path)
                cursor_ms += pad_ms

        sc["segments"] = timed_segments
        sc["start_ms"] = sc_start
        sc["end_ms"] = cursor_ms
        prev_location = sc.get("location")
        prev_scene_id = sc_id

    meta["total_ms"] = cursor_ms
    timeline["lines"] = lines_out
    timeline["subtitles"] = lines_out

    raw_voice_wav = work_dir / "voice_raw.wav"
    concat_wavs(audio_parts, raw_voice_wav, work_dir, "all_voice")

    norm_voice_wav = work_dir / "voice_norm.wav"
    try:
        run_cmd([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(raw_voice_wav),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(norm_voice_wav),
        ])
    except subprocess.CalledProcessError:
        shutil.copy(raw_voice_wav, norm_voice_wav)

    final_audio_wav = work_dir / "final_audio.wav"
    if use_sfx and transition_marks_ms:
        try:
            whoosh_wav = work_dir / "whoosh.wav"
            make_whoosh_wav(440, whoosh_wav)

            inputs = ["-i", str(norm_voice_wav)]
            filter_parts = []
            mix_labels = ["[0:a]"]
            for idx, mark_ms in enumerate(transition_marks_ms, start=1):
                inputs.extend(["-i", str(whoosh_wav)])
                delay = max(0, mark_ms - 80)
                lbl = f"[sfx{idx}]"
                filter_parts.append(f"[{idx}:a]adelay={delay}|{delay}{lbl}")
                mix_labels.append(lbl)

            total_in = len(mix_labels)
            filter_parts.append(
                f"{''.join(mix_labels)}amix=inputs={total_in}:duration=first:dropout_transition=0:normalize=0[aout]"
            )
            run_cmd([
                "ffmpeg", "-y", "-v", "error",
                *inputs,
                "-filter_complex", ";".join(filter_parts),
                "-map", "[aout]",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(final_audio_wav),
            ])
            print(f"Added {len(transition_marks_ms)} subtle transition whoosh SFX.")
        except Exception as exc:
            print(f"Warning: SFX skipped ({exc}), lanjut dengan audio vokal bersih.")
            shutil.copy(norm_voice_wav, final_audio_wav)
    else:
        shutil.copy(norm_voice_wav, final_audio_wav)

    return timeline, final_audio_wav


def render_video(
    timeline: dict,
    template_path: Path,
    audio_wav: Path,
    out_mp4: Path,
    fps: int,
    width: int,
    height: int,
) -> None:
    total_ms = int(timeline["meta"]["total_ms"])
    total_frames = int(round((total_ms / 1000.0) * fps))
    print(f"Rendering {total_frames} frames ({width}x{height} @ {fps}fps, durasi {total_ms/1000:.1f}s)...")

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-f", "image2pipe", "-vcodec", "png", "-r", str(fps), "-i", "-",
        "-i", str(audio_wav),
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    ff = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu-sandbox"],
            )
            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            page = context.new_page()
            page.on("pageerror", lambda err: print(f"[Browser JS Error] {err}", file=sys.stderr))
            page.goto(template_path.resolve().as_uri(), wait_until="load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.evaluate("data => window.initTimeline(data)", timeline)

            step_ms = 1000.0 / fps
            for i in range(total_frames):
                if ff.poll() is not None:
                    raise RuntimeError(f"ffmpeg berhenti lebih awal dengan exit code {ff.returncode}")
                ms = min(total_ms, int(round(i * step_ms)))
                page.evaluate("ms => window.renderAtTime(ms)", ms)
                png_bytes = page.screenshot(type="png")
                ff.stdin.write(png_bytes)

                if (i + 1) % (fps * 10) == 0 or (i + 1) == total_frames:
                    pct = (i + 1) / total_frames * 100.0
                    print(f"  Progress: {i+1}/{total_frames} ({pct:.1f}%)")

            browser.close()
    finally:
        if ff.stdin and not ff.stdin.closed:
            ff.stdin.close()
        ret = ff.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg gagal dengan exit code {ret}")

    print(f"Selesai! Video tersimpan di: {out_mp4}")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Render HMC & MAGIC Skechers Video")
    ap.add_argument("--timeline", default="hmc_skechers_timeline.json")
    ap.add_argument("--template", default="hmc_skechers_template.html")
    ap.add_argument("--output", default="hmc_skechers_30fps.mp4")
    ap.add_argument("--fps", type=int, default=None, help="Override FPS (default: baca meta.fps atau 30)")
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--no-sfx", action="store_true", help="Matikan efek suara transisi whoosh")
    ap.add_argument("--bilingual-split", action="store_true", help="Aktifkan mode lama pemisah voice ID/EN per kata")
    args, unknown = ap.parse_known_args()
    if unknown:
        print(f"Info: mengabaikan argumen tambahan tidak dikenal: {unknown}")
    return args


def main() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("Error: ffmpeg/ffprobe tidak ditemukan di PATH.")

    args = parse_args()
    timeline_path = Path(args.timeline)
    template_path = Path(args.template)
    out_mp4 = Path(args.output)

    if not timeline_path.exists():
        sys.exit(f"Error: file timeline tidak ditemukan: {timeline_path}")
    if not template_path.exists():
        sys.exit(f"Error: file template tidak ditemukan: {template_path}")

    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    meta = timeline.setdefault("meta", {})
    fps = int(args.fps or meta.get("fps") or 30)
    width = int(args.width or meta.get("width") or 1080)
    height = int(args.height or meta.get("height") or 1920)
    meta["fps"], meta["width"], meta["height"] = fps, width, height

    with tempfile.TemporaryDirectory(prefix="hmc_render_") as tmp:
        work_dir = Path(tmp)
        timeline, final_audio = asyncio.run(
            build_audio_and_timeline_async(
                timeline,
                work_dir,
                use_sfx=not args.no_sfx,
                bilingual_split=args.bilingual_split,
            )
        )
        render_video(timeline, template_path, final_audio, out_mp4, fps, width, height)


if __name__ == "__main__":
    main()
