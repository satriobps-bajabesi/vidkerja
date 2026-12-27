import argparse
import json
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "data/config.json").read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True, help="Batas akhir eksklusif")
    parser.add_argument("--out", type=str, required=True)
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_url = (ROOT / CONFIG["html_path"]).resolve().as_uri() + "?clean=1"

    fps = CONFIG["fps"]
    w, h = CONFIG["width"], CONFIG["height"]

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "image2pipe", "-vcodec", "png", "-framerate", str(fps), "-i", "-",
        "-vf", f"scale={w}:{h}:flags=lanczos,setsar=1",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
        "-pix_fmt", "yuv420p", str(out_path),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            page.goto(html_url, wait_until="load")
            page.evaluate("() => document.fonts.ready")

            total_shard = args.end - args.start
            for idx, f in enumerate(range(args.start, args.end)):
                page.evaluate(f"window.setFrame({f})")
                png_bytes = page.screenshot(type="png")
                proc.stdin.write(png_bytes)
                if idx % 100 == 0 or idx == total_shard - 1:
                    print(f"[render] frame {f} ({idx + 1}/{total_shard})")

            browser.close()
    finally:
        if proc.stdin:
            proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg gagal ({ret}): {stderr}")

    print(f"Chunk selesai -> {out_path}")


if __name__ == "__main__":
    main()
