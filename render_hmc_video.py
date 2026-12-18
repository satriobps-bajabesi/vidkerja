"""
Renderer Video 16:9 (1920x1080) HMC Skechers — Billy
Dengan Auto-TTS Bahasa Indonesia (edge-tts: id-ID-ArdiNeural) tanpa perlu upload audio.

Kebutuhan:
  pip install playwright edge-tts
  playwright install chromium
  # + ffmpeg terpasang di PATH

Cara pakai:
  python render_hmc_video.py
  # Opsional ganti suara / fps:
  python render_hmc_video.py --voice id-ID-ArdiNeural --fps 30
"""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import edge_tts
from playwright.sync_api import sync_playwright


async def generate_scene_audio(text: str, out_mp3: Path, voice: str, rate: str):
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_mp3))


def get_audio_duration_ms(mp3_path: Path) -> int:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(mp3_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return int(round(float(res.stdout.strip()) * 1000))


def build_auto_voiceover_and_sync_timeline(timeline: dict, voice: str, rate: str, work_dir: Path) -> tuple[dict, Path]:
    audio_dir = work_dir / "_audio_scenes"
    audio_dir.mkdir(parents=True, exist_ok=True)

    concat_list = audio_dir / "concat.txt"
    synced_scenes = []
    synced_subs = []
    cursor_ms = 0

    print(f"Generating TTS voiceover ({voice}, rate={rate}) per scene...")
    with concat_list.open("w", encoding="utf-8") as cf:
        for i, sc in enumerate(timeline["scenes"]):
            scene_mp3 = audio_dir / f"scene_{i+1:02d}.mp3"
            vo_text = sc["vo_text"]
            asyncio.run(generate_scene_audio(vo_text, scene_mp3, voice=voice, rate=rate))
            dur_ms = get_audio_duration_ms(scene_mp3)

            # Tambahkan jeda napas tipis 300ms antar scene (kecuali scene terakhir)
            pad_ms = 300 if i < len(timeline["scenes"]) - 1 else 0
            total_sc_ms = dur_ms + pad_ms

            sc_copy = dict(sc)
            sc_copy["start_ms"] = cursor_ms
            sc_copy["end_ms"] = cursor_ms + total_sc_ms
            synced_scenes.append(sc_copy)

            # Re-sync subtitle chunk untuk scene ini agar pas dengan suara asli
            words = vo_text.split()
            chunk_size = 9
            chunks = [words[j:j + chunk_size] for j in range(0, len(words), chunk_size)]
            per_chunk = dur_ms / max(1, len(chunks))
            for idx, ch in enumerate(chunks):
                synced_subs.append({
                    "scene_id": sc["id"],
                    "start_ms": int(cursor_ms + idx * per_chunk),
                    "end_ms": int(cursor_ms + (idx + 1) * per_chunk),
                    "text": " ".join(ch),
                })

            cf.write(f"file '{scene_mp3.resolve()}'\n")
            if pad_ms > 0:
                silence_mp3 = audio_dir / f"silence_{i+1:02d}.mp3"
                subprocess.run([
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", f"{pad_ms/1000.0:.3f}", "-q:a", "9", "-acodec", "libmp3lame",
                    str(silence_mp3),
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                cf.write(f"file '{silence_mp3.resolve()}'\n")

            print(f"  Scene {i+1:02d} ({sc['id']}): {dur_ms/1000:.2f}s (+{pad_ms}ms pad)")
            cursor_ms += total_sc_ms

    merged_mp3 = work_dir / "voiceover_auto.mp3"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(concat_list), "-c", "copy", str(merged_mp3),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    new_timeline = dict(timeline)
    new_timeline["meta"] = dict(timeline["meta"])
    new_timeline["meta"]["total_ms"] = cursor_ms
    new_timeline["scenes"] = synced_scenes
    new_timeline["subtitles"] = synced_subs
    return new_timeline, merged_mp3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeline", default="hmc_skechers_timeline.json")
    parser.add_argument("--template", default="hmc_skechers_template.html")
    parser.add_argument("--output", default="hmc_skechers_16x9.mp4")
    parser.add_argument("--audio", default=None, help="Opsional: jika ingin override pakai file audio sendiri")
    parser.add_argument("--voice", default="id-ID-ArdiNeural", help="Suara edge-tts Bahasa Indonesia pria")
    parser.add_argument("--rate", default="+0%", help="Kecepatan bicara, mis. +5% atau -5%")
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    timeline = json.loads(Path(args.timeline).read_text(encoding="utf-8"))
    work_dir = Path("_hmc_build")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    if args.audio and os.path.exists(args.audio):
        audio_path = Path(args.audio)
        print(f"Menggunakan file audio manual: {audio_path}")
    else:
        timeline, audio_path = build_auto_voiceover_and_sync_timeline(
            timeline, voice=args.voice, rate=args.rate, work_dir=work_dir
        )

    total_ms = timeline["meta"]["total_ms"]
    width = timeline["meta"].get("width", 1920)
    height = timeline["meta"].get("height", 1080)
    fps = args.fps or timeline["meta"].get("fps", 30)
    total_frames = int((total_ms / 1000.0) * fps)

    frames_dir = work_dir / "frames"
    frames_dir.mkdir(parents=True)

    html_uri = Path(args.template).resolve().as_uri()
    print(f"Rendering {total_frames} frames ({width}x{height} @ {fps}fps, durasi {total_ms/1000:.1f}s)...")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(html_uri, wait_until="load")
        page.evaluate("document.body.classList.add('render-mode')")
        page.evaluate("data => window.initTimeline(data)", timeline)

        for i in range(total_frames):
            ms = (i / fps) * 1000.0
            page.evaluate(f"window.renderAtTime({ms:.2f})")
            page.screenshot(path=str(frames_dir / f"frame_{i:05d}.png"))
            if i % fps == 0:
                print(f"  Progress: {i}/{total_frames} ({ms/1000:.1f}s)")
        browser.close()

    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", str(frames_dir / "frame_%05d.png"),
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "18",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        args.output,
    ]
    print("Menggabungkan frame + voiceover ke MP4 via FFmpeg...")
    subprocess.run(cmd, check=True)
    shutil.rmtree(work_dir)
    print(f"Selesai! Video tersimpan di: {args.output}")


if __name__ == "__main__":
    main()
