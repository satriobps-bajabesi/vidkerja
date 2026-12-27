import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "data/config.json").read_text(encoding="utf-8"))

CHUNKS_DIR = ROOT / "build/chunks"
AUDIO_WAV = ROOT / "build/audio/master.wav"
OUT_MP4 = ROOT / "build/output" / f"{CONFIG['project_name']}.mp4"


def main() -> None:
    parts = sorted(CHUNKS_DIR.glob("part_*.mp4"), key=lambda p: int(p.stem.split("_")[-1]))
    if not parts:
        raise FileNotFoundError(f"Tidak ada chunk part_*.mp4 di {CHUNKS_DIR}")
    if not AUDIO_WAV.exists():
        raise FileNotFoundError(f"Audio tidak ditemukan: {AUDIO_WAV}")

    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    concat_file = CHUNKS_DIR / "concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in parts) + "\n",
        encoding="utf-8",
    )

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-i", str(AUDIO_WAV),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(OUT_MP4),
    ]
    subprocess.run(cmd, check=True)
    print(f"Video final selesai -> {OUT_MP4}")


if __name__ == "__main__":
    main()
