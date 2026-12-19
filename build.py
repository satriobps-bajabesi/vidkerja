import asyncio
import json
import os
import subprocess
from pathlib import Path
import edge_tts
from playwright.sync_api import sync_playwright

OUT_DIR = Path("build")
AUDIO_DIR = OUT_DIR / "audio"
FRAME_DIR = OUT_DIR / "frames"
CLIP_DIR = OUT_DIR / "clips"


async def generate_tts(text: str, voice: str, rate: str, pitch: str, out_path: Path):
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_path))


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def main():
    for d in (OUT_DIR, AUDIO_DIR, FRAME_DIR, CLIP_DIR):
        d.mkdir(parents=True, exist_ok=True)

    with open("timeline.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data["meta"]
    voices = data["voices"]
    fps = meta.get("fps", 30)
    credit = meta.get("credit", "Dibuat oleh Bajabesi")

    clip_paths = []
    template_url = Path("template.html").resolve().as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": meta["width"], "height": meta["height"]})
        page.goto(template_url)

        idx = 0
        for scene in data["scenes"]:
            for line in scene["dialog"]:
                idx += 1
                sp_key = line["speaker"]
                sp_cfg = voices[sp_key]
                audio_path = AUDIO_DIR / f"line_{idx:02d}.mp3"
                frame_path = FRAME_DIR / f"line_{idx:02d}.png"
                clip_path = CLIP_DIR / f"line_{idx:02d}.mp4"

                vo_text = line.get("vo_text") or line["text"]
                asyncio.run(
                    generate_tts(
                        vo_text,
                        sp_cfg["voice"],
                        sp_cfg["rate"],
                        sp_cfg["pitch"],
                        audio_path,
                    )
                )

                duration = get_audio_duration(audio_path) + 0.35

                payload = {
                    "bg": scene["bg"],
                    "badge": scene["badge"],
                    "headline": scene["headline"],
                    "highlight": scene.get("highlight", ""),
                    "bullets": scene.get("bullets", []),
                    "mode": scene.get("mode", "host"),
                    "speaker": sp_key,
                    "speaker_label": sp_cfg["label"],
                    "dialog_text": line["text"],
                    "credit": credit,
                }
                page.evaluate("payload => window.renderFrame(payload)", payload)
                page.wait_for_timeout(120)
                page.screenshot(path=str(frame_path))

                cmd = [
                    "ffmpeg", "-y",
                    "-loop", "1", "-i", str(frame_path),
                    "-i", str(audio_path),
                    "-c:v", "libx264", "-tune", "stillimage",
                    "-c:a", "aac", "-b:a", "192k",
                    "-pix_fmt", "yuv420p",
                    "-r", str(fps),
                    "-t", f"{duration:.3f}",
                    "-shortest",
                    str(clip_path),
                ]
                subprocess.run(cmd, check=True)
                clip_paths.append(clip_path)

        browser.close()

    concat_file = OUT_DIR / "concat.txt"
    with open(concat_file, "w", encoding="utf-8") as f:
        for cp in clip_paths:
            f.write(f"file '{cp.resolve()}'\n")

    final_video = OUT_DIR / "tryon_skechers_nabil.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy",
            str(final_video),
        ],
        check=True,
    )
    print(f"Selesai! Video tersimpan di: {final_video}")


if __name__ == "__main__":
    main()
