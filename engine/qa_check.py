"""QA checker pra-render dan pasca-render untuk Kisah Padil Galatama (RW 08)."""
from __future__ import annotations

import argparse
import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path


def _check_json_files(root: Path) -> list[str]:
    errs = []
    required = ["script.json", "voices.json", "pronunciation.json"]
    data = {}
    for name in required:
        p = root / name
        if not p.exists():
            errs.append(f"File wajib hilang: {name}")
            continue
        try:
            data[name] = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            errs.append(f"JSON invalid pada {name}: {exc}")

    if len(data) == 3:
        voices = data["voices.json"].get("characters", {})
        if len(voices) < 7:
            errs.append(f"Jumlah suara di voices.json kurang dari 7 (ditemukan {len(voices)})")
        scenes = data["script.json"].get("scenes", [])
        if len(scenes) < 1:
            errs.append("script.json tidak memiliki scenes.")
        for sc in scenes:
            for ln in sc.get("lines", []):
                spk = ln.get("speaker")
                if spk not in voices:
                    errs.append(f"Speaker '{spk}' di {sc['id']} tidak ada di voices.json")
        if scenes and scenes[-1]["id"] != "scene_11_ending":
            errs.append("Scene terakhir diharapkan 'scene_11_ending' untuk guard anti flash-frame.")
    return errs


def _check_python_ast(root: Path) -> list[str]:
    errs = []
    for py in sorted((root / "engine").glob("*.py")):
        try:
            ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except SyntaxError as exc:
            errs.append(f"Syntax error di {py.name}: {exc}")
    return errs


def _check_renderer_assets(root: Path) -> list[str]:
    errs = []
    needed = [
        "renderer/index.html",
        "renderer/styles.css",
        "renderer/palette.js",
        "renderer/backgrounds.js",
        "renderer/characters.js",
        "renderer/props.js",
        "renderer/subtitles.js",
        "renderer/scene.js",
    ]
    for rel in needed:
        p = root / rel
        if not p.exists():
            errs.append(f"Aset renderer hilang: {rel}")
            continue
        if rel.endswith(".js"):
            text = p.read_text(encoding="utf-8")
            if text.count("{") != text.count("}"):
                errs.append(f"Brace tidak seimbang di {rel}: {{={text.count('{')}, }}={text.count('}')}")
            if text.count("(") != text.count(")"):
                errs.append(f"Paren tidak seimbang di {rel}: (={text.count('(')}, )={text.count(')')}")
    return errs


def _check_timeline_no_overlap(timeline_path: Path) -> list[str]:
    errs = []
    tl = json.loads(timeline_path.read_text(encoding="utf-8"))
    if tl.get("audio_peak", 0.0) > 0.995:
        errs.append(f"Audio peak berpotensi clipping: {tl['audio_peak']}")
    prev_end = -0.001
    for sc in tl.get("scenes", []):
        for ln in sc.get("lines", []):
            if ln["start_s"] < prev_end - 0.005:
                errs.append(
                    f"Overlap dialog terdeteksi pada {sc['id']} ({ln['start_s']:.3f}s < {prev_end:.3f}s)"
                )
            prev_end = ln["end_s"]
    return errs


def _check_qa_frames(frames_dir: Path) -> tuple[list[str], dict]:
    errs = []
    stats = {"frames_checked": 0, "black_edge_flags": [], "ending_leak_flags": []}
    try:
        from PIL import Image
    except ImportError:
        stats["note"] = "Pillow tidak terpasang, melewati inspeksi piksel."
        return errs, stats

    for p in sorted(frames_dir.glob("*.png")):
        stats["frames_checked"] += 1
        im = Image.open(p).convert("RGB")
        w, h = im.size
        edges = [
            im.crop((0, 0, 12, h)),
            im.crop((w - 12, 0, w, h)),
            im.crop((0, 0, w, 12)),
            im.crop((0, h - 12, w, h)),
        ]
        for e in edges:
            pixels = list(e.getdata())
            step = max(1, len(pixels) // 400)
            sample = pixels[::step]
            avg_lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in sample) / len(sample)
            if avg_lum < 4.0:
                stats["black_edge_flags"].append(p.name)
                errs.append(f"Tepi hitam (overscan kurang?) terdeteksi di {p.name}")
                break

        if "scene_11_ending" not in p.name:
            box = im.crop((int(w * 0.25), int(h * 0.18), int(w * 0.75), int(h * 0.34)))
            px = list(box.getdata())
            step = max(1, len(px) // 300)
            samp = px[::step]
            deep_rt_bg = sum(1 for r, g, b in samp if 12 <= r <= 32 and 22 <= g <= 44 and 46 <= b <= 74)
            red_stamp = sum(1 for r, g, b in samp if r > 175 and g < 60 and b < 60)
            if (deep_rt_bg / len(samp)) > 0.65 and (red_stamp / len(samp)) > 0.08:
                stats["ending_leak_flags"].append(p.name)
                errs.append(f"Kemungkinan flash-frame RT 08 bocor di {p.name}")

    return errs, stats


def _check_mp4(mp4_path: Path) -> tuple[list[str], dict]:
    errs = []
    info = {}
    if not mp4_path.exists() or mp4_path.stat().st_size < 1024:
        return [f"File MP4 tidak valid / kosong: {mp4_path}"], info
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        info["note"] = "ffprobe tidak ditemukan."
        return errs, info
    raw = subprocess.check_output([
        ffprobe, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(mp4_path),
    ], text=True)
    meta = json.loads(raw)
    info["size_mb"] = round(mp4_path.stat().st_size / (1024 * 1024), 2)
    streams = meta.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream:
        errs.append("Stream video hilang di MP4.")
    else:
        info["resolution"] = f"{v_stream.get('width')}x{v_stream.get('height')}"
        if (v_stream.get("width"), v_stream.get("height")) != (1080, 1920):
            errs.append(f"Resolusi salah: {info['resolution']} (seharusnya 1080x1920)")
    if not a_stream:
        errs.append("Stream audio hilang di MP4.")
    return errs, info


def run_qa(project_root: Path, phase: str = "preflight") -> dict:
    errors = []
    report = {"phase": phase, "errors": [], "details": {}}
    errors += _check_json_files(project_root)
    errors += _check_python_ast(project_root)
    errors += _check_renderer_assets(project_root)

    if phase == "post":
        tl_path = project_root / "build" / "timeline.json"
        if tl_path.exists():
            errors += _check_timeline_no_overlap(tl_path)
        else:
            errors.append("build/timeline.json tidak ditemukan.")
        frames_dir = project_root / "build" / "qa_frames"
        if frames_dir.exists():
            f_errs, f_stats = _check_qa_frames(frames_dir)
            errors += f_errs
            report["details"]["visual_qa"] = f_stats
        mp4_path = project_root / "output" / "Kisah_Padil_Galatama_RW08.mp4"
        m_errs, m_info = _check_mp4(mp4_path)
        errors += m_errs
        report["details"]["mp4"] = m_info

    report["errors"] = errors
    report["passed"] = len(errors) == 0
    out_path = project_root / "build" / "qa_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--post", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    phase = "post" if args.post else "preflight"
    rep = run_qa(root, phase=phase)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
