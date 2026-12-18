#!/usr/bin/env python3
"""
Render video training HMC & MAGIC Skechers (1080x1920 @ 30fps).

Fitur:
- Kompatibel dengan format JSON baru (`segments`) dan format lama (`vo_text`)
- Multi-karakter TTS (edge-tts) dengan profil suara berbeda + fallback otomatis
- Pemisahan `vo_text` (subtitle baku) dan `tts_text` (lafal fonetis Inggris)
- Micro-fade anti-klik, normalisasi loudness (`loudnorm`), dan jeda napas per segmen
- Efek suara transisi whoosh halus saat kamera bergeser pindah lokasi (--no-sfx untuk mematikan)
- Pipe frame langsung dari Playwright Chromium ke ffmpeg (hemat disk di GitHub Actions)
"""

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


EN_PHONETIC_MAP = [
    (r"\bHandling Multiple Customers\b", "Hendling Maltipel Kastemers"),
    (r"\bMeet and Greet\b", "Mit en Grit"),
    (r"\bGet Customer\b", "Get Kastemer"),
    (r"\bSkechers\b", "Skecers"),
    (r"\bHMC\b", "Ha Em Ce"),
    (r"\bMAGIC\b", "Mejik"),
    (r"\bDisengage\b", "Dis-engeij"),
    (r"\bRe-engage\b", "Ri-engeij"),
    (r"\bEngage\b", "Engeij"),
    (r"\bfitting-nya\b", "fitingnya"),
    (r"\bfitting\b", "fiting"),
    (r"\bClose\b", "Klous"),
    (r"\bcustomers\b", "kastemers"),
    (r"\bcustomer\b", "kastemer"),
    (r"\brunning\b", "raning"),
    (r"\bcasual\b", "kasual"),
    (r"\bhandle\b", "hendel"),
    (r"\bslip-ins\b", "slip ins"),
]

DEFAULT_VOICE_PROFILE = {
    "label": "BILLY",
    "voice": "id-ID-ArdiNeural",
    "fallback_voice": "id-ID-ArdiNeural",
    "rate": "+4%",
    "pitch": "+0Hz",
    "volume": "+0%",
}


# ---------------------------------------------------------------------------
# Utilitas Teks & Subprocess
# ---------------------------------------------------------------------------
def apply_phonetics(text: str) -> str:
    out = text
    for pattern, repl in EN_PHONETIC_MAP:
        out = re.sub(pattern, repl, out, flags=re.IGNORECASE)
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
    return max(100, int(round(float(res.stdout.strip()) * 1000)))


# ---------------------------------------------------------------------------
# Audio & TTS
# ---------------------------------------------------------------------------
async def _synth_once(text: str, voice: str, rate: str, pitch: str, volume: str, out_mp3: Path) -> None:
    comm = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        volume=volume,
    )
    await comm.save(str(out_mp3))


async def synthesize_segment(text: str, profile: dict, out_mp3: Path) -> str:
    voices_to_try = [profile.get("voice", "id-ID-ArdiNeural")]
    fb = profile.get("fallback_voice", "id-ID-ArdiNeural")
    if fb not in voices_to_try:
        voices_to_try.append(fb)

    rate = profile.get("rate", "+4%")
    pitch = profile.get("pitch", "+0Hz")
    volume = profile.get("volume", "+0%")
    last_err = None

    for v in voices_to_try:
        for attempt in range(1, 4):
            try:
                await _synth_once(text, v, rate, pitch, volume, out_mp3)
                if out_mp3.exists() and out_mp3.stat().st_size > 200:
                    return v
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(0.8 * attempt)
    raise RuntimeError(f"TTS gagal setelah retry untuk teks '{text[:40]}...': {last_err}")


def convert_to_wav(src_mp3: Path, dst_wav: Path, sample_rate: int = 48000) -> None:
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(src_mp3),
        "-af", "afade=t=in:st=0:d=0.015,areverse,afade=t=in:st=0:d=0.015,areverse",
        "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
        str(dst_wav),
    ])


def make_silence_wav(duration_ms: int, dst_wav: Path, sample_rate: int = 48000) -> None:
    sec = max(0.05, duration_ms / 1000.0)
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"anullsrc=r={sample_rate}:cl=stereo",
        "-t", f"{sec:.3f}",
        "-c:a", "pcm_s16le",
        str(dst_wav),
    ])


def make_whoosh_wav(duration_ms: int, dst_wav: Path, sample_rate: int = 48000) -> None:
    sec = max(0.25, duration_ms / 1000.0)
    fade_out_st = max(0.05, sec * 0.52)
    fade_out_d = max(0.05, sec - fade_out_st)
    af = (
        f"highpass=f=240,lowpass=f=1800,"
        f"afade=t=in:st=0:d={sec*0.42:.3f},"
        f"afade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f},"
        f"volume=0.065"
    )
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"anoisesrc=d={sec:.3f}:c=pink:r={sample_rate}:a=0.6",
        "-af", af,
        "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
        str(dst_wav),
    ])


def build_word_timings(vo_text: str, start_ms: int, end_ms: int, highlights: dict) -> list[dict]:
    words = [w for w in vo_text.split() if w.strip()]
    if not words:
        return []
    weights = []
    for w in words:
        base = max(2.0, float(len(clean_word(w))))
        if w.endswith((".", "!", "?")):
            base += 3.5
        elif w.endswith((",", ":", ";")):
            base += 2.0
        weights.append(base)
    total_w = sum(weights)
    span = max(100, end_ms - start_ms)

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
    """Ambil segmen dari format baru (`segments`) atau fallback dari format lama (`vo_text`)."""
    segs = sc.get("segments")
    if isinstance(segs, list) and len(segs) > 0:
        return segs
    vo_text = str(sc.get("vo_text", "")).strip()
    if not vo_text:
        return []
    return [{
        "speaker": "host",
        "vo_text": vo_text,
        "tts_text": str(sc.get("tts_text") or apply_phonetics(vo_text)).strip(),
        "pause_after_ms": outro_pad if is_last_scene else scene_pause,
    }]


# ---------------------------------------------------------------------------
# Sinkronisasi Timeline & Mixing Audio
# ---------------------------------------------------------------------------
def build_audio_and_timeline(timeline: dict, work_dir: Path, use_sfx: bool) -> tuple[dict, Path]:
    meta = timeline.setdefault("meta", {})
    voices = timeline.get("voices", {})
    default_pause = int(meta.get("default_pause_ms", 380))
    scene_pause = int(meta.get("scene_pause_ms", 520))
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

    print(f"Generating multi-voice TTS ({len(scenes)} scenes)...")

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
            if not vo_text:
                continue
            tts_text = str(seg.get("tts_text") or apply_phonetics(vo_text)).strip()

            mp3_path = work_dir / f"{sc_id}_{g_idx:02d}.mp3"
            wav_path = work_dir / f"{sc_id}_{g_idx:02d}.wav"

            used_voice = asyncio.run(synthesize_segment(tts_text, profile, mp3_path))
            convert_to_wav(mp3_path, wav_path)
            dur_ms = get_media_duration_ms(wav_path)

            seg_start = cursor_ms
            seg_end = cursor_ms + dur_ms
            cursor_ms = seg_end

            words = build_word_timings(vo_text, seg_start, seg_end, highlights)
            seg_out = dict(seg)
            seg_out.update({
                "speaker": spk_id,
                "speaker_label": profile.get("label", spk_id.upper()),
                "start_ms": seg_start,
                "end_ms": seg_end,
                "voice_used": used_voice,
                "words": words,
            })
            timed_segments.append(seg_out)
            lines_out.append({
                "scene_id": sc_id,
                "speaker": spk_id,
                "speaker_label": profile.get("label", spk_id.upper()),
                "start_ms": seg_start,
                "end_ms": seg_end,
                "text": vo_text,
                "words": words,
            })

            audio_parts.append(wav_path)
            print(f"  [{sc_id}#{g_idx+1}] {spk_id:11s} ({used_voice}, {profile.get('rate')}, {profile.get('pitch')}): {dur_ms/1000:.2f}s")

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

    concat_list = work_dir / "concat.txt"
    with concat_list.open("w", encoding="utf-8") as f:
        for p in audio_parts:
            safe_p = str(p).replace("'", "'\\''")
            f.write(f"file '{safe_p}'\n")

    raw_voice_wav = work_dir / "voice_raw.wav"
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c:a", "pcm_s16le", str(raw_voice_wav),
    ])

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
            make_whoosh_wav(460, whoosh_wav)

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


# ---------------------------------------------------------------------------
# Render Frame ke MP4
# ---------------------------------------------------------------------------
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
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    ff = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            page = context.new_page()
            page.goto(template_path.resolve().as_uri(), wait_until="load")
            page.evaluate("data => window.initTimeline(data)", timeline)

            step_ms = 1000.0 / fps
            for i in range(total_frames):
                ms = min(total_ms, int(round(i * step_ms)))
                page.evaluate("ms => window.renderAtTime(ms)", ms)
                png_bytes = page.screenshot(type="png")
                ff.stdin.write(png_bytes)

                if (i + 1) % (fps * 10) == 0 or (i + 1) == total_frames:
                    pct = (i + 1) / total_frames * 100.0
                    print(f"  Progress: {i+1}/{total_frames} ({pct:.1f}%)")

            browser.close()
    finally:
        if ff.stdin:
            ff.stdin.close()
        ret = ff.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg gagal dengan exit code {ret}")

    print(f"Selesai! Video tersimpan di: {out_mp4}")


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Render HMC & MAGIC Skechers Video")
    ap.add_argument("--timeline", default="hmc_skechers_timeline.json")
    ap.add_argument("--template", default="hmc_skechers_template.html")
    ap.add_argument("--output", default="hmc_skechers_30fps.mp4")
    ap.add_argument("--fps", type=int, default=None, help="Override FPS (default: baca meta.fps atau 30)")
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--no-sfx", action="store_true", help="Matikan efek suara transisi whoosh")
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
        timeline, final_audio = build_audio_and_timeline(timeline, work_dir, use_sfx=not args.no_sfx)
        render_video(timeline, template_path, final_audio, out_mp4, fps, width, height)


if __name__ == "__main__":
    main()
