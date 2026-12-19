import asyncio
import inspect
import json
import math
import re
import struct
import subprocess
from pathlib import Path

import edge_tts
from playwright.sync_api import sync_playwright

OUT_DIR = Path("build")
AUDIO_DIR = OUT_DIR / "audio"
WAV_DIR = OUT_DIR / "wav"


async def generate_tts_and_timings(items):
    sig = inspect.signature(edge_tts.Communicate.__init__)
    supports_boundary = "boundary" in sig.parameters

    for i, item in enumerate(items, 1):
        print(f"[TTS {i}/{len(items)}] {item['sp_key']}: {item['text'][:48]}...", flush=True)
        kwargs = dict(
            text=item["vo_text"],
            voice=item["voice"],
            rate=item["rate"],
            pitch=item["pitch"],
        )
        if supports_boundary:
            kwargs["boundary"] = "WordBoundary"

        comm = edge_tts.Communicate(**kwargs)
        word_events = []
        audio_bytes = bytearray()

        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_bytes.extend(chunk["data"])
            elif ctype == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                word_events.append({
                    "word": chunk.get("text", ""),
                    "start": start,
                    "end": start + max(dur, 0.05),
                })

        item["audio_path"].write_bytes(bytes(audio_bytes))
        item["word_events"] = word_events


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def compute_rms_envelope(audio_path: Path, fps: int, target_frames: int):
    sr = 8000
    cmd = [
        "ffmpeg", "-v", "error",
        "-i", str(audio_path),
        "-f", "s16le", "-ac", "1", "-ar", str(sr),
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    raw = res.stdout
    n_samples = len(raw) // 2
    samples = struct.unpack(f"<{n_samples}h", raw[:n_samples * 2]) if n_samples > 0 else ()

    spf = max(1, sr // fps)
    rms_vals = []
    for f in range(target_frames):
        s0 = f * spf
        s1 = min(n_samples, s0 + spf)
        if s0 >= n_samples or s1 <= s0:
            rms_vals.append(0.0)
        else:
            chunk = samples[s0:s1]
            mean_sq = sum(x * x for x in chunk) / len(chunk)
            rms_vals.append(math.sqrt(mean_sq))

    peak = max(rms_vals) if rms_vals else 1.0
    if peak < 1e-6:
        return [0.0] * target_frames

    # Normalize & slightly smooth
    smoothed = []
    prev = 0.0
    for r in rms_vals:
        norm = min(1.0, (r / peak) * 1.35)
        if norm < 0.08:
            norm = 0.0
        cur = prev * 0.42 + norm * 0.58
        smoothed.append(round(cur, 3))
        prev = cur
    return smoothed


def build_display_word_timings(display_text: str, word_events, audio_dur: float):
    words = display_text.split()
    if not words:
        return []

    # Use WordBoundary overall span if available
    if word_events:
        t_start = max(0.0, word_events[0]["start"])
        t_end = min(audio_dur, max(t_start + 0.25, word_events[-1]["end"]))
        if len(word_events) == len(words):
            return [
                {"word": words[i], "start": word_events[i]["start"], "end": word_events[i]["end"]}
                for i in range(len(words))
            ]
    else:
        t_start = 0.04
        t_end = max(0.3, audio_dur - 0.08)

    # Weight duration by character length + punctuation pauses
    weights = []
    for w in words:
        clean_len = max(2, len(re.sub(r"[^A-Za-z0-9]", "", w)))
        bonus = 0.0
        if w.endswith((".", "!", "?")):
            bonus = 2.6
        elif w.endswith((",", ";", ":")):
            bonus = 1.4
        weights.append(clean_len + bonus)

    total_w = sum(weights) or 1.0
    span = max(0.2, t_end - t_start)
    cur = t_start
    result = []
    for w, wt in zip(words, weights):
        dur = span * (wt / total_w)
        result.append({"word": w, "start": cur, "end": cur + dur})
        cur += dur
    return result


def make_subtitle_chunks(words, max_words=6):
    chunks = []
    buf = []
    start_idx = 0
    for i, w in enumerate(words):
        if not buf:
            start_idx = i
        buf.append(w)
        break_punct = w.endswith((".", "!", "?")) or (w.endswith(",") and len(buf) >= 4)
        if len(buf) >= max_words or break_punct or i == len(words) - 1:
            chunks.append((start_idx, buf))
            buf = []
    return chunks


def main():
    for d in (OUT_DIR, AUDIO_DIR, WAV_DIR):
        d.mkdir(parents=True, exist_ok=True)

    with open("timeline.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data["meta"]
    voices = data["voices"]
    fps = int(meta.get("fps", 30))
    width = int(meta.get("width", 1080))
    height = int(meta.get("height", 1920))
    credit = meta.get("credit", "Dibuat oleh Bajabesi")

    # 1. Generate all TTS audio + WordBoundary timestamps FIRST (before Playwright!)
    items = []
    idx = 0
    for s_idx, scene in enumerate(data["scenes"]):
        for line in scene["dialog"]:
            idx += 1
            sp_key = line["speaker"]
            sp_cfg = voices[sp_key]
            items.append({
                "idx": idx,
                "scene_idx": s_idx,
                "scene": scene,
                "line": line,
                "sp_key": sp_key,
                "speaker_label": sp_cfg["label"],
                "voice": sp_cfg["voice"],
                "rate": sp_cfg["rate"],
                "pitch": sp_cfg["pitch"],
                "text": line["text"],
                "vo_text": line.get("vo_text") or line["text"],
                "audio_path": AUDIO_DIR / f"line_{idx:02d}.mp3",
                "wav_path": WAV_DIR / f"line_{idx:02d}.wav",
            })

    asyncio.run(generate_tts_and_timings(items))

    # 2. Pad each line into frame-locked WAV + build per-frame animation payload
    wav_list = []
    frames_meta = []
    scene_runtime = []
    scene_times = {}
    cursor_frame = 0

    for item in items:
        audio_dur = get_audio_duration(item["audio_path"])
        pad_after = float(item["line"].get("pad_after", 0.35))
        line_frames = max(int(fps * 0.8), math.ceil((audio_dur + pad_after) * fps))
        exact_sec = line_frames / fps

        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(item["audio_path"]),
                "-af", "apad",
                "-t", f"{exact_sec:.6f}",
                "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le",
                str(item["wav_path"]),
            ],
            check=True,
        )
        wav_list.append(item["wav_path"])

        rms = compute_rms_envelope(item["audio_path"], fps, line_frames)
        w_timings = build_display_word_timings(item["text"], item["word_events"], audio_dur)
        display_words = item["text"].split()
        chunks = make_subtitle_chunks(display_words, max_words=6)

        s_idx = item["scene_idx"]
        start_t = cursor_frame / fps
        end_t = (cursor_frame + line_frames) / fps
        if s_idx not in scene_times:
            scene_times[s_idx] = [start_t, end_t]
        else:
            scene_times[s_idx][1] = end_t

        for lf in range(line_frames):
            local_t = lf / fps
            active_w = 0
            for wi, wt in enumerate(w_timings):
                if local_t >= wt["start"]:
                    active_w = wi
            if local_t > audio_dur:
                active_w = len(display_words) - 1

            ch_start, ch_words = chunks[-1] if chunks else (0, [])
            for cs, cw in chunks:
                if cs <= active_w < cs + len(cw):
                    ch_start, ch_words = cs, cw
                    break

            frames_meta.append({
                "scene_idx": s_idx,
                "local_t": round(local_t, 3),
                "amp": rms[lf],
                "speaker": item["sp_key"],
                "speaker_label": item["speaker_label"],
                "gesture": item["line"].get("gesture"),
                "gesture_nabil": item["line"].get("gesture_nabil"),
                "bubble": item["line"].get("bubble"),
                "active_item": item["line"].get("active_item"),
                "shoe_focus": item["line"].get("shoe_focus"),
                "show_socks": item["line"].get("show_socks", False),
                "step_back": item["line"].get("step_back", False),
                "chunk_start_idx": ch_start,
                "chunk_words": ch_words,
                "active_word_idx": active_w,
            })
        cursor_frame += line_frames

    total_frames = cursor_frame
    for s_idx, sc in enumerate(data["scenes"]):
        st, en = scene_times[s_idx]
        sc_copy = dict(sc)
        sc_copy.pop("dialog", None)
        sc_copy["start_t"] = st
        sc_copy["end_t"] = en
        scene_runtime.append(sc_copy)

    # Precompute scene progress fraction per frame
    for fi, fm in enumerate(frames_meta):
        sc = scene_runtime[fm["scene_idx"]]
        dur = max(0.01, sc["end_t"] - sc["start_t"])
        fm["scene_frac"] = round(min(1.0, max(0.0, ((fi / fps) - sc["start_t"]) / dur)), 3)

    # 3. Concat all WAVs cleanly (zero drift)
    wav_concat = OUT_DIR / "wav_concat.txt"
    wav_concat.write_text(
        "\n".join(f"file '{wp.resolve()}'" for wp in wav_list) + "\n",
        encoding="utf-8",
    )
    master_wav = OUT_DIR / "master_audio.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(wav_concat),
            "-c:a", "copy",
            str(master_wav),
        ],
        check=True,
    )

    print(f"Total durasi: {total_frames / fps:.2f} detik ({total_frames} frame @ {fps} fps)", flush=True)

    # 4. Render frame-by-frame directly into ffmpeg stdin via JPEG pipe
    final_video = OUT_DIR / "tryon_skechers_nabil.mp4"
    ffmpeg_log = OUT_DIR / "ffmpeg.log"

    with open(ffmpeg_log, "w", encoding="utf-8") as log_f:
        ffmpeg_proc = subprocess.Popen(
            [
                "ffmpeg", "-y",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
                "-i", str(master_wav),
                "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                str(final_video),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=log_f,
        )

        template_url = Path("template.html").resolve().as_uri()
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(template_url, wait_until="load")
            page.evaluate(
                "rt => window.initRuntime(rt)",
                {
                    "fps": fps,
                    "credit": credit,
                    "scenes": scene_runtime,
                    "frames": frames_meta,
                },
            )

            for fi in range(total_frames):
                page.evaluate("f => window.drawFrame(f)", fi)
                jpg = page.screenshot(type="jpeg", quality=88)
                ffmpeg_proc.stdin.write(jpg)
                if fi == 0 or (fi + 1) % 150 == 0 or fi == total_frames - 1:
                    pct = (fi + 1) * 100.0 / total_frames
                    print(f"[Render] Frame {fi + 1}/{total_frames} ({pct:.1f}%)", flush=True)

            browser.close()

        ffmpeg_proc.stdin.close()
        ret = ffmpeg_proc.wait()

    if ret != 0:
        err_tail = ffmpeg_log.read_text(encoding="utf-8", errors="ignore")[-2000:]
        raise RuntimeError(f"ffmpeg gagal (exit {ret}):\n{err_tail}")

    print(f"Selesai! Video full animasi tersimpan di: {final_video}", flush=True)


if __name__ == "__main__":
    main()
