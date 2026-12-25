"""Orkestrator utama: Preflight QA -> Build Audio & Timeline -> Render Video -> Post QA."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.build_audio import build_audio_and_timeline
from engine.qa_check import run_qa


def main():
    parser = argparse.ArgumentParser(description="Build & Render Kisah Padil Galatama (RW 08)")
    parser.add_argument("--fps", type=int, default=24, help="Frame rate output (default 24)")
    parser.add_argument("--skip-tts", action="store_true", help="Gunakan suara sintetis dummy untuk uji offline")
    parser.add_argument("--dry-run", action="store_true", help="Lewati Playwright render (hanya audio + timeline + preflight QA)")
    parser.add_argument("--max-frames", type=int, default=None, help="Batasi jumlah frame untuk smoke test")
    args = parser.parse_args()

    print(f"[1/4] Preflight QA di {ROOT} ...")
    pre = run_qa(ROOT, phase="preflight")
    if not pre["passed"]:
        print("Preflight QA gagal:", pre["errors"])
        sys.exit(1)
    print("Preflight QA LULUS.")

    print("[2/4] Membangun audio 7 suara + SFX + BGM + timeline lip-sync ...")
    timeline = build_audio_and_timeline(ROOT, fps=args.fps, skip_tts=args.skip_tts)
    print(
        f"Audio & timeline selesai: durasi={timeline['duration_s']:.2f}s, "
        f"frames={timeline['total_frames']}, peak={timeline['audio_peak']}"
    )

    if args.dry_run:
        print("[dry-run] Melewati render video Playwright & FFmpeg.")
        return

    print("[3/4] Merender video vertikal 1080x1920 via Playwright + FFmpeg ...")
    from engine.build_video import render_video

    out_mp4 = render_video(ROOT, timeline, max_frames=args.max_frames)
    print(f"Video tersimpan di: {out_mp4}")

    print("[4/4] Post-render QA (overlap, strip hitam, flash-frame RT 08, MP4) ...")
    post = run_qa(ROOT, phase="post")
    if not post["passed"]:
        print("Post-render QA menemukan masalah:", post["errors"])
        sys.exit(1)
    print("Post-render QA LULUS!")


if __name__ == "__main__":
    main()
