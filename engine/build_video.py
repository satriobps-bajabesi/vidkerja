"""Renderer deterministik Playwright Chromium -> FFmpeg H.264 vertical 9:16 (1080x1920)."""
from __future__ import annotations

import functools
import http.server
import shutil
import socketserver
import subprocess
import threading
from pathlib import Path


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _start_static_server(root_dir: Path):
    handler = functools.partial(_QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def _find_scene_and_line(timeline: dict, t_s: float):
    scenes = timeline["scenes"]
    if t_s < scenes[0]["start_s"]:
        active_scene = scenes[0]
    elif t_s >= scenes[-1]["end_s"]:
        active_scene = scenes[-1]
    else:
        active_scene = scenes[0]
        for sc in scenes:
            if sc["start_s"] <= t_s < sc["end_s"]:
                active_scene = sc
                break

    active_line = None
    active_chunk = None
    for ln in active_scene["lines"]:
        if ln["start_s"] <= t_s <= ln["end_s"]:
            active_line = ln
            for ch in ln["chunks"]:
                if ch["start_s"] <= t_s <= ch["end_s"]:
                    active_chunk = ch["text"]
                    break
            if active_chunk is None and ln["chunks"]:
                active_chunk = ln["chunks"][-1]["text"]
            break

    return active_scene, active_line, active_chunk


def _qa_sample_indices(timeline: dict) -> set[int]:
    fps = timeline["fps"]
    total = timeline["total_frames"]
    picks = {0, min(total - 1, 12)}
    for sc in timeline["scenes"]:
        f_start = int(sc["start_s"] * fps)
        f_mid = int(((sc["start_s"] + sc["end_s"]) * 0.5) * fps)
        f_end = max(0, int(sc["end_s"] * fps) - 2)
        picks.update([
            max(0, min(total - 1, f_start + 1)),
            max(0, min(total - 1, f_mid)),
            max(0, min(total - 1, f_end)),
        ])
    return picks


def render_video(
    project_root: Path,
    timeline: dict,
    max_frames: int | None = None,
) -> Path:
    from playwright.sync_api import sync_playwright

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg tidak ditemukan di PATH.")

    width = int(timeline["width"])
    height = int(timeline["height"])
    fps = int(timeline["fps"])
    total_frames = int(timeline["total_frames"])
    if max_frames is not None:
        total_frames = min(total_frames, int(max_frames))

    output_dir = project_root / "output"
    qa_frames_dir = project_root / "build" / "qa_frames"
    output_dir.mkdir(parents=True, exist_ok=True)
    qa_frames_dir.mkdir(parents=True, exist_ok=True)
    for old_png in qa_frames_dir.glob("*.png"):
        old_png.unlink()

    out_mp4 = output_dir / "Kisah_Padil_Galatama_RW08.mp4"
    audio_path = project_root / timeline["master_audio"]
    qa_indices = _qa_sample_indices(timeline)

    httpd, port = _start_static_server(project_root)
    url = f"http://127.0.0.1:{port}/renderer/index.html"

    ffmpeg_cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "image2pipe",
        "-vcodec", "png",
        "-r", str(fps),
        "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(url, wait_until="load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(120)

            for fr in range(total_frames):
                t_s = fr / fps
                sc, ln, chunk_txt = _find_scene_and_line(timeline, t_s)
                sc_dur = max(0.001, sc["end_s"] - sc["start_s"])
                sc_prog = max(0.0, min(1.0, (t_s - sc["start_s"]) / sc_dur))
                mouth = timeline["mouth_env"][fr] if fr < len(timeline["mouth_env"]) else 0.0

                state = {
                    "frame": fr,
                    "time_s": round(t_s, 4),
                    "fps": fps,
                    "watermark": timeline.get("watermark", "@bajabesi"),
                    "scene": {
                        "id": sc["id"],
                        "index": sc["index"],
                        "title": sc["title"],
                        "background": sc["background"],
                        "camera": sc["camera"],
                        "props": sc["props"],
                        "characters": sc["characters"],
                        "insert": sc["insert"],
                        "progress": round(sc_prog, 4),
                        "duration_s": round(sc_dur, 4),
                    },
                    "speaker": ln["speaker"] if ln else None,
                    "speaker_label": ln["speaker_label"] if ln else "",
                    "mood": ln["mood"] if ln else "neutral",
                    "subtitle": chunk_txt or "",
                    "mouth_open": mouth,
                    "is_ending_scene": sc["id"] == "scene_11_ending",
                }

                page.evaluate("(s) => window.renderFrame(s)", state)
                png_bytes = page.screenshot(type="png", animations="disabled")
                if proc.stdin:
                    proc.stdin.write(png_bytes)

                if fr in qa_indices:
                    (qa_frames_dir / f"frame_{fr:05d}_{sc['id']}.png").write_bytes(png_bytes)

                if fr % max(1, fps * 5) == 0 or fr == total_frames - 1:
                    pct = (fr + 1) * 100.0 / total_frames
                    print(f"[render] {fr + 1}/{total_frames} ({pct:.1f}%) — {sc['id']}")

            browser.close()
    finally:
        if proc.stdin:
            proc.stdin.close()
        ret = proc.wait()
        httpd.shutdown()
        httpd.server_close()

    if ret != 0:
        raise RuntimeError(f"FFmpeg gagal dengan exit code {ret}")
    return out_mp4
