import array
import json
import math
import re
import shutil
import struct
import subprocess
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
FPS = 24
SR = 44100
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".flac", ".mp4", ".webm"}


def load_font(size: int, kind: str = "sans_bold"):
    groups = {
        "sans_bold": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ],
        "sans": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ],
        "serif_bold": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
        "serif": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ],
    }
    for path in groups.get(kind, groups["sans_bold"]):
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


F_BADGE = load_font(21, "sans_bold")
F_SPEAKER = load_font(19, "sans_bold")
F_SUB = load_font(29, "sans_bold")
F_SMALL = load_font(20, "sans")
F_SMALL_B = load_font(21, "sans_bold")
F_MED = load_font(26, "sans_bold")
F_TITLE = load_font(34, "serif_bold")
F_HERO = load_font(56, "serif_bold")
F_DARVO_KEY = load_font(44, "serif_bold")
F_DARVO_TITLE = load_font(26, "sans_bold")
F_DARVO_DESC = load_font(21, "sans")
F_QUOTE = load_font(36, "serif_bold")
F_QUOTE_GOLD = load_font(40, "serif_bold")
F_CREDIT = load_font(20, "sans")


PALETTES = {
    "warm": {
        "bg": (34, 27, 22),
        "wall": (52, 39, 29),
        "wood": (76, 52, 34),
        "wood_dark": (46, 31, 21),
        "lamp": (248, 204, 122),
        "accent": (230, 192, 114),
        "rim": (248, 206, 130),
        "sky": (24, 26, 38),
    },
    "neutral": {
        "bg": (30, 28, 27),
        "wall": (46, 42, 39),
        "wood": (68, 52, 40),
        "wood_dark": (40, 32, 26),
        "lamp": (238, 198, 128),
        "accent": (222, 188, 118),
        "rim": (235, 198, 138),
        "sky": (22, 25, 36),
    },
    "cool": {
        "bg": (22, 25, 31),
        "wall": (34, 39, 48),
        "wood": (52, 47, 45),
        "wood_dark": (30, 29, 31),
        "lamp": (212, 192, 152),
        "accent": (172, 194, 222),
        "rim": (184, 204, 228),
        "sky": (16, 20, 30),
    },
    "cold": {
        "bg": (16, 19, 26),
        "wall": (26, 31, 41),
        "wood": (40, 41, 46),
        "wood_dark": (24, 25, 30),
        "lamp": (186, 198, 214),
        "accent": (218, 128, 112),
        "rim": (162, 186, 214),
        "sky": (11, 14, 22),
    },
    "dark": {
        "bg": (13, 15, 20),
        "wall": (20, 23, 30),
        "wood": (34, 32, 32),
        "wood_dark": (18, 18, 21),
        "lamp": (220, 186, 124),
        "accent": (230, 197, 120),
        "rim": (214, 184, 126),
        "sky": (10, 12, 18),
    },
}


def hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def text_weight(text: str) -> float:
    base = len(re.sub(r"\s+", "", text))
    return float(
        max(
            4,
            base
            + text.count(".") * 9
            + text.count(",") * 4
            + text.count(":") * 5
            + text.count("?") * 9
            + text.count("!") * 7
            + text.count("—") * 6,
        )
    )


def wrap_text(draw, text: str, font, max_width: int):
    words = text.split()
    if not words:
        return []
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        box = draw.textbbox((0, 0), test, font=font)
        if (box[2] - box[0]) <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def draw_centered(draw, y: int, text: str, font, fill, cx: int = W // 2):
    b = draw.textbbox((0, 0), text, font=font)
    draw.text((cx - (b[2] - b[0]) // 2, y), text, font=font, fill=fill)


def find_audio_file(stem: str) -> Path:
    for folder in (Path("assets"), Path(".")):
        if not folder.exists():
            continue
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.stem.lower() == stem.lower() and p.suffix.lower() in AUDIO_EXTS:
                return p
    raise FileNotFoundError(
        f"File suara untuk '{stem}' tidak ditemukan. "
        f"Simpan sebagai assets/{stem}.mp3 (atau .wav/.m4a/.ogg/.opus)."
    )


def convert_to_wav(src: Path, dst: Path):
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-ar",
            str(SR),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def load_pcm(wav_path: Path) -> array.array:
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    samples = array.array("h")
    samples.frombytes(raw)
    return samples


def compute_rms_envelope(samples: array.array, win_sec: float = 0.01):
    win = max(1, int(SR * win_sec))
    out = []
    n = len(samples)
    for i in range(0, n, win):
        blk = samples[i : i + win]
        if not blk:
            break
        s2 = 0.0
        for v in blk:
            s2 += v * v
        out.append(math.sqrt(s2 / len(blk)))
    return out, win_sec


def detect_noise_threshold(rms_vals):
    if not rms_vals:
        return 250.0
    srt = sorted(rms_vals)
    p15 = srt[int(len(srt) * 0.15)]
    p92 = srt[int(len(srt) * 0.92)]
    return max(90.0, min(p92 * 0.11, max(p15 * 2.4, p92 * 0.05)))


def find_silence_valleys(rms_vals, win_sec: float, thr: float, min_gap_sec: float):
    valleys = []
    in_sil = False
    start = 0
    for i, val in enumerate(rms_vals):
        if val <= thr:
            if not in_sil:
                in_sil = True
                start = i
        else:
            if in_sil:
                dur = (i - start) * win_sec
                if dur >= min_gap_sec and start > 0:
                    mid = ((start + i) * 0.5) * win_sec
                    avg_r = sum(rms_vals[start:i]) / max(1, i - start)
                    valleys.append((mid, dur, avg_r / max(thr, 1.0)))
                in_sil = False
    return valleys


def trim_bounds(samples: array.array, win_sec: float = 0.01, pad_sec: float = 0.05):
    rms, ws = compute_rms_envelope(samples, win_sec)
    thr = detect_noise_threshold(rms)
    active = [i for i, v in enumerate(rms) if v > thr]
    if not active:
        return 0, len(samples)
    pad = int(pad_sec * SR)
    s0 = max(0, int(active[0] * ws * SR) - pad)
    s1 = min(len(samples), int((active[-1] + 1) * ws * SR) + pad)
    return s0, s1


def segment_speaker_audio(samples: array.array, texts: list, manual_trims: list):
    n_seg = len(texts)
    if n_seg == 1:
        t0, t1 = trim_bounds(samples)
        return [(t0 / SR, t1 / SR)]

    if all(mt is not None for mt in manual_trims):
        return [(float(mt[0]), float(mt[1])) for mt in manual_trims]

    # Potong hening awal & akhir supaya perhitungan rasio durasi akurat
    g0, g1 = trim_bounds(samples, pad_sec=0.04)
    trimmed = samples[g0:g1]
    offset_sec = g0 / SR
    total_dur = len(trimmed) / SR

    weights = [text_weight(t) for t in texts]
    w_sum = sum(weights)
    exp_durs = [total_dur * (w / w_sum) for w in weights]

    rms, ws = compute_rms_envelope(trimmed, 0.01)
    thr = detect_noise_threshold(rms)

    valleys = []
    for min_gap in (0.24, 0.16, 0.10, 0.05):
        cand = find_silence_valleys(rms, ws, thr, min_gap)
        if len(cand) >= n_seg - 1:
            valleys = cand
            break

    # Jika kandidat masih kurang, pakai titik lokal terendah di sekitar rasio teks
    if len(valleys) < n_seg - 1:
        cuts = [0.0]
        cum = 0.0
        for d in exp_durs[:-1]:
            cum += d
            center = int(cum / ws)
            rad = int(0.8 / ws)
            lo = max(1, center - rad)
            hi = min(len(rms) - 2, center + rad)
            if hi > lo:
                best_idx = min(range(lo, hi), key=lambda k: rms[k])
                cuts.append(best_idx * ws)
            else:
                cuts.append(cum)
        cuts.append(total_dur)
        intervals = [(offset_sec + cuts[i], offset_sec + cuts[i + 1]) for i in range(n_seg)]
    else:
        # Dynamic Programming: gabungkan bonus jeda hening panjang + kecocokan panjang kalimat
        times = [0.0] + [v[0] for v in valleys] + [total_dur]
        gdurs = [0.0] + [v[1] for v in valleys] + [0.0]
        grel = [1.0] + [v[2] for v in valleys] + [1.0]
        m = len(valleys)

        INF = 1e18
        dp = [[INF] * (m + 2) for _ in range(n_seg + 1)]
        parent = [[-1] * (m + 2) for _ in range(n_seg + 1)]
        dp[0][0] = 0.0

        for i in range(1, n_seg + 1):
            j_min = m + 1 if i == n_seg else i
            j_max = m + 1 if i == n_seg else m
            exp_d = max(exp_durs[i - 1], 0.8)
            for j in range(j_min, j_max + 1):
                p_start = 0 if i == 1 else i - 1
                p_end = 0 if i == 1 else j - 1
                gap_bonus = (
                    0.0
                    if i == n_seg
                    else -min(2.6, gdurs[j] * 2.8) - max(0.0, 1.0 - grel[j]) * 0.65
                )
                for p in range(p_start, p_end + 1):
                    if dp[i - 1][p] >= INF * 0.5:
                        continue
                    dur = times[j] - times[p]
                    if dur < 0.35:
                        continue
                    len_pen = ((dur - exp_d) / exp_d) ** 2 * 3.8
                    score = dp[i - 1][p] + len_pen + gap_bonus
                    if score < dp[i][j]:
                        dp[i][j] = score
                        parent[i][j] = p

        # Backtrack
        if dp[n_seg][m + 1] >= INF * 0.5:
            cuts = [0.0]
            cum = 0.0
            for d in exp_durs[:-1]:
                cum += d
                cuts.append(cum)
            cuts.append(total_dur)
        else:
            idx_list = [m + 1]
            cur = m + 1
            for i in range(n_seg, 0, -1):
                cur = parent[i][cur]
                idx_list.append(cur)
            idx_list.reverse()
            cuts = [times[k] for k in idx_list]

        intervals = [(offset_sec + cuts[i], offset_sec + cuts[i + 1]) for i in range(n_seg)]

    # Terapkan override trim manual bila ada pada segmen tertentu
    out = []
    for i, mt in enumerate(manual_trims):
        if mt is not None:
            out.append((float(mt[0]), float(mt[1])))
        else:
            out.append(intervals[i])
    return out


def normalize_chunk(samples: array.array, target_rms: float = 3400.0, max_peak: float = 29000.0) -> array.array:
    if not samples:
        return array.array("h")
    s0, s1 = trim_bounds(samples, pad_sec=0.04)
    chunk = samples[s0:s1]
    if not chunk:
        return array.array("h")

    rms, _ = compute_rms_envelope(chunk, 0.02)
    if rms:
        srt = sorted(rms)
        active_thr = max(120.0, srt[int(len(srt) * 0.90)] * 0.16)
        act = [v for v in rms if v >= active_thr]
        cur_rms = sum(act) / len(act) if act else max(rms)
    else:
        cur_rms = target_rms

    peak = max(abs(min(chunk)), abs(max(chunk)), 1)
    gain = target_rms / max(cur_rms, 120.0)
    gain = max(0.35, min(3.2, gain))
    if peak * gain > max_peak:
        gain = max_peak / peak

    fade_len = min(len(chunk) // 4, int(0.015 * SR))
    out = array.array("h")
    n = len(chunk)
    for i, v in enumerate(chunk):
        env = 1.0
        if i < fade_len:
            env = i / max(1, fade_len)
        elif i >= n - fade_len:
            env = (n - 1 - i) / max(1, fade_len)
        val = int(v * gain * env)
        if val > 32767:
            val = 32767
        elif val < -32768:
            val = -32768
        out.append(val)
    return out


def build_master_audio(data: dict, tmp_dir: Path, master_wav: Path, report_path: Path):
    speaker_samples = {}
    for spk in data["speaker_order"].keys():
        src = find_audio_file(spk)
        wav = tmp_dir / f"src_{spk}.wav"
        print(f"   • Memuat audio {spk}: {src}")
        convert_to_wav(src, wav)
        speaker_samples[spk] = load_pcm(wav)

    seg_by_id = {s["id"]: s for s in data["segments"]}
    sliced_clips = {}
    report_lines = ["LAPORAN PEMOTONGAN AUDIO OTOMATIS (untuk trim manual bila perlu)", "=" * 64, ""]

    for spk, id_list in data["speaker_order"].items():
        texts = [seg_by_id[sid]["text"] for sid in id_list]
        manual = [seg_by_id[sid].get("trim") for sid in id_list]
        bounds = segment_speaker_audio(speaker_samples[spk], texts, manual)

        report_lines.append(f"[{spk.upper()}] — total durasi file: {len(speaker_samples[spk]) / SR:.2f}s")
        for sid, (t0, t1) in zip(id_list, bounds):
            s0 = max(0, int(t0 * SR))
            s1 = min(len(speaker_samples[spk]), int(t1 * SR))
            raw_chunk = speaker_samples[spk][s0:s1]
            norm_chunk = normalize_chunk(raw_chunk)
            sliced_clips[sid] = norm_chunk
            preview = seg_by_id[sid]["text"][:62].replace("\n", " ")
            msg = f"  {sid:8s}  {t0:6.2f}s -> {t1:6.2f}s ({len(norm_chunk) / SR:5.2f}s) | {preview}..."
            print(msg)
            report_lines.append(msg)
        report_lines.append("")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(report_lines), encoding="utf-8")

    # Susun timeline terpadu
    voice_pcm = array.array("h")
    timeline = []
    cur = 0
    drop_windows = []

    for seg in data["segments"]:
        clip = sliced_clips[seg["id"]]
        pause_n = int(SR * float(seg.get("pause", 0.35)))
        t_start = cur / SR
        t_speech_end = (cur + len(clip)) / SR
        t_end = (cur + len(clip) + pause_n) / SR

        cues_in = seg.get("cues") or [{"text": seg["text"], "phase": seg.get("scene", ""), "weight": 1.0}]
        w_tot = sum(float(c.get("weight", text_weight(c["text"]))) for c in cues_in)
        cues_out = []
        ct = t_start
        speech_dur = max(0.2, t_speech_end - t_start)
        for ci, cue in enumerate(cues_in):
            cw = float(cue.get("weight", text_weight(cue["text"]))) / max(w_tot, 1e-6)
            c_end = t_speech_end if ci == len(cues_in) - 1 else ct + speech_dur * cw
            cues_out.append({"t0": ct, "t1": c_end, "text": cue["text"], "phase": cue.get("phase", seg.get("scene", ""))})
            if cue.get("phase") == "closing_2":
                # Heningkan ambient drone sejenak sebelum kalimat penutup
                drop_windows.append((max(0.0, ct - 0.35), t_end))
            ct = c_end

        timeline.append(
            {
                "t_start": t_start,
                "t_speech_end": t_speech_end,
                "t_end": t_end,
                "seg": seg,
                "cues": cues_out,
            }
        )
        voice_pcm.extend(clip)
        voice_pcm.extend([0] * pause_n)
        cur += len(clip) + pause_n

    # Mix ambient drone tipis (nuansa dokumenter dewasa)
    total_n = len(voice_pcm)
    total_dur = total_n / SR
    mixed = array.array("h", [0] * total_n)
    fade_in = int(SR * 1.4)
    fade_out = int(SR * 1.5)

    for i in range(total_n):
        t = i / SR
        amb_env = 1.0
        if i < fade_in:
            amb_env *= i / max(1, fade_in)
        if i >= total_n - fade_out:
            amb_env *= (total_n - 1 - i) / max(1, fade_out)

        for d0, d1 in drop_windows:
            if d0 <= t <= d1:
                # Turun halus selama 0.25s ke sunyi total
                amb_env *= max(0.0, 1.0 - (t - d0) / 0.25)

        if amb_env > 0.001:
            slow = 0.72 + 0.28 * math.sin(2.0 * math.pi * 0.09 * t)
            drone = (
                0.50 * math.sin(2.0 * math.pi * 55.0 * t)
                + 0.30 * math.sin(2.0 * math.pi * 82.41 * t)
                + 0.20 * math.sin(2.0 * math.pi * 110.0 * t)
            ) * 340.0 * amb_env * slow
        else:
            drone = 0.0

        val = int(voice_pcm[i] + drone)
        if val > 32767:
            val = 32767
        elif val < -32768:
            val = -32768
        mixed[i] = val

    with wave.open(str(master_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(mixed.tobytes())

    # Amplitudo lip-sync dari suara murni (tanpa drone)
    total_frames = int(math.ceil(total_dur * FPS))
    spf = SR // FPS
    raw_env = []
    for fi in range(total_frames):
        s0 = fi * spf
        s1 = min(total_n, s0 + spf)
        if s1 <= s0:
            raw_env.append(0.0)
            continue
        blk = voice_pcm[s0:s1]
        rms = math.sqrt(sum(v * v for v in blk) / len(blk))
        raw_env.append(rms)

    srt = sorted(raw_env)
    ref = max(srt[int(len(srt) * 0.94)] if srt else 1.0, 1400.0)
    smooth = []
    prev = 0.0
    for val in raw_env:
        norm = min(1.0, max(0.0, (val / ref - 0.07) / 0.93))
        cur_e = 0.62 * norm + 0.38 * prev
        smooth.append(cur_e)
        prev = cur_e

    return timeline, total_frames, smooth, total_dur


# ----------------- VISUAL HELPERS -----------------


def draw_poskamling_bg(draw, pal, t: float, flicker: bool = False):
    draw.rectangle([0, 0, W, H], fill=pal["bg"])

    # Langit malam di balik bilah poskamling
    draw.rectangle([0, 110, W, 520], fill=pal["sky"])
    # Garis atap genteng poskamling
    draw.polygon([(0, 195), (W, 195), (W, 255), (0, 255)], fill=(20, 18, 17))
    for x in range(0, W, 64):
        draw.line([(x, 195), (x - 16, 255)], fill=(38, 34, 30), width=2)

    # Dinding kayu bawah & tiang samping
    draw.rectangle([0, 520, W, H], fill=pal["wall"])
    for y in range(520, 960, 52):
        draw.line([(0, y), (W, y)], fill=pal["wood_dark"], width=3)
    draw.rectangle([0, 240, 38, 960], fill=pal["wood"])
    draw.rectangle([W - 38, 240, W, 960], fill=pal["wood"])

    # Papan kecil jadwal pos di dinding tengah
    draw.rounded_rectangle([292, 310, 428, 435], radius=6, fill=(44, 38, 32), outline=pal["wood"], width=4)
    draw.rectangle([308, 328, 412, 418], fill=(215, 206, 188, 175))
    for ry in (344, 360, 376, 392, 404):
        draw.line([(320, ry), (400, ry)], fill=(65, 58, 52, 165), width=2)

    # Lampu gantung poskamling & sorot cahaya lembut
    draw.line([(W // 2, 230), (W // 2, 290)], fill=(90, 86, 80), width=3)
    pulse = 0.94 + 0.06 * math.sin(t * 2.2)
    if flicker and (math.sin(t * 17.0) > 0.85):
        pulse *= 0.62
    lr, lg, lb = pal["lamp"]
    # Kerucut sorot halus
    draw.polygon([(W // 2 - 20, 300), (W // 2 + 20, 300), (W - 20, 950), (20, 950)], fill=(lr, lg, lb, int(18 * pulse)))
    for rad, alpha in ((170, 18), (110, 26), (52, 44)):
        rr = int(rad * pulse)
        draw.ellipse([W // 2 - rr, 300 - rr, W // 2 + rr, 300 + rr], fill=(lr, lg, lb, alpha))
    draw.polygon([(W // 2 - 36, 302), (W // 2 + 36, 302), (W // 2 + 16, 282), (W // 2 - 16, 282)], fill=(30, 30, 32))
    draw.ellipse([W // 2 - 11, 295, W // 2 + 11, 315], fill=(255, 244, 210))


def draw_adult_character(
    draw,
    cx: int,
    base_y: int,
    shirt,
    collar,
    hair,
    skin,
    glasses: bool,
    speaking: bool,
    expr: str,
    mouth: float,
    blink: bool,
    label: str,
    side: str,
    rim_color,
    scale: float = 1.0,
    dim: float = 1.0,
):
    bob = int(-4 * mouth * scale) if speaking else 0
    by = base_y + bob

    def sc(c):
        return tuple(int(max(0, min(255, ch * dim))) for ch in c)

    s = scale
    # Bahu & jaket/baju dewasa (proporsi tegas, bukan kartun bulat)
    sw = int(96 * s)
    draw.rounded_rectangle(
        [cx - sw, by - int(195 * s), cx + sw, base_y + int(22 * s)],
        radius=int(38 * s),
        fill=sc(shirt),
        outline=(16, 15, 16),
        width=max(2, int(3 * s)),
    )
    # Kerah dalam / V-neck
    draw.polygon(
        [
            (cx - int(32 * s), by - int(195 * s)),
            (cx + int(32 * s), by - int(195 * s)),
            (cx, by - int(128 * s)),
        ],
        fill=sc(collar),
    )
    if speaking:
        # Rim light tipis pada bahu pembicara
        rx = cx + sw - 4 if side == "left" else cx - sw + 4
        draw.line([(rx, by - int(165 * s)), (rx, by - int(45 * s))], fill=(*rim_color, 150), width=max(2, int(4 * s)))

    # Leher
    nw = int(23 * s)
    draw.rectangle([cx - nw, by - int(228 * s), cx + nw, by - int(186 * s)], fill=sc(skin))
    # Bayangan dagu
    draw.rectangle([cx - nw, by - int(228 * s), cx + nw, by - int(214 * s)], fill=sc(tuple(int(c * 0.78) for c in skin)))

    # Telinga
    for ex_sign in (-1, 1):
        ex = cx + ex_sign * int(58 * s)
        draw.ellipse(
            [ex - int(10 * s), by - int(298 * s), ex + int(10 * s), by - int(266 * s)],
            fill=sc(skin),
            outline=(18, 16, 15),
            width=max(1, int(2 * s)),
        )

    # Kepala & rahang lebih dewasa
    hw = int(58 * s)
    draw.rounded_rectangle(
        [cx - hw, by - int(350 * s), cx + hw, by - int(216 * s)],
        radius=int(44 * s),
        fill=sc(skin),
        outline=(18, 16, 15),
        width=max(2, int(3 * s)),
    )

    # Rambut rapi dewasa
    draw.chord(
        [cx - int(62 * s), by - int(360 * s), cx + int(62 * s), by - int(252 * s)],
        start=176,
        end=364,
        fill=sc(hair),
        outline=(14, 14, 16),
        width=max(1, int(2 * s)),
    )
    # Sisi rambut tipis
    draw.rectangle([cx - int(60 * s), by - int(314 * s), cx - int(48 * s), by - int(272 * s)], fill=sc(hair))
    draw.rectangle([cx + int(48 * s), by - int(314 * s), cx + int(60 * s), by - int(272 * s)], fill=sc(hair))

    # Arah pandang mata
    if expr == "acuh":
        shift = -6 * s if side == "left" else 6 * s
    else:
        shift = 5 * s if side == "left" else -5 * s
    ey = by - int(286 * s)

    for ox in (-int(22 * s), int(22 * s)):
        ex = cx + ox
        if blink or expr == "sedih":
            draw.line([(ex - int(10 * s), ey + int(2 * s)), (ex + int(10 * s), ey + int(2 * s))], fill=(24, 22, 20), width=max(2, int(3 * s)))
        else:
            draw.rounded_rectangle(
                [ex - int(10 * s), ey - int(6 * s), ex + int(10 * s), ey + int(6 * s)],
                radius=int(4 * s),
                fill=(238, 236, 230),
                outline=(24, 22, 20),
                width=max(1, int(2 * s)),
            )
            pr = int((4 if expr == "kaget" else 5) * s)
            draw.ellipse([ex + shift - pr, ey - pr, ex + shift + pr, ey + pr], fill=(22, 20, 20))

    # Kacamata tipis persegi (Soleh)
    if glasses:
        gw, gh = int(17 * s), int(11 * s)
        for ox in (-int(22 * s), int(22 * s)):
            draw.rounded_rectangle(
                [cx + ox - gw, ey - gh, cx + ox + gw, ey + gh],
                radius=int(4 * s),
                outline=(34, 38, 46),
                width=max(2, int(3 * s)),
            )
        draw.line([(cx - int(5 * s), ey), (cx + int(5 * s), ey)], fill=(34, 38, 46), width=max(2, int(3 * s)))

    # Garis hidung minimalis
    draw.line([(cx, by - int(282 * s)), (cx + int(3 * s), by - int(260 * s)), (cx - int(4 * s), by - int(258 * s))], fill=sc((168, 126, 98)), width=max(1, int(2 * s)))

    # Alis ekspresif
    brow_y = by - int(306 * s)
    bw = max(2, int(4 * s))
    if expr in ("serius", "tegas"):
        draw.line([(cx - int(35 * s), brow_y - int(2 * s)), (cx - int(10 * s), brow_y + int(5 * s))], fill=(22, 20, 20), width=bw)
        draw.line([(cx + int(10 * s), brow_y + int(5 * s)), (cx + int(35 * s), brow_y - int(2 * s))], fill=(22, 20, 20), width=bw)
    elif expr == "sedih":
        draw.line([(cx - int(35 * s), brow_y + int(6 * s)), (cx - int(10 * s), brow_y - int(4 * s))], fill=(22, 20, 20), width=bw)
        draw.line([(cx + int(10 * s), brow_y - int(4 * s)), (cx + int(35 * s), brow_y + int(6 * s))], fill=(22, 20, 20), width=bw)
    elif expr == "kaget":
        draw.line([(cx - int(35 * s), brow_y - int(7 * s)), (cx - int(10 * s), brow_y - int(9 * s))], fill=(22, 20, 20), width=bw)
        draw.line([(cx + int(10 * s), brow_y - int(9 * s)), (cx + int(35 * s), brow_y - int(7 * s))], fill=(22, 20, 20), width=bw)
    elif expr == "santai":
        draw.line([(cx - int(34 * s), brow_y), (cx - int(10 * s), brow_y - int(4 * s))], fill=(22, 20, 20), width=bw)
        draw.line([(cx + int(10 * s), brow_y - int(1 * s)), (cx + int(34 * s), brow_y - int(1 * s))], fill=(22, 20, 20), width=bw)
    else:
        draw.line([(cx - int(34 * s), brow_y), (cx - int(10 * s), brow_y)], fill=(22, 20, 20), width=bw)
        draw.line([(cx + int(10 * s), brow_y), (cx + int(34 * s), brow_y)], fill=(22, 20, 20), width=bw)

    # Mulut (lip-sync tenang & natural)
    my = by - int(242 * s)
    if speaking and mouth > 0.08:
        oh = int((4 + mouth * 13) * s)
        ow = int((11 + mouth * 6) * s)
        draw.rounded_rectangle(
            [cx - ow, my - oh // 2, cx + ow, my + oh // 2],
            radius=max(2, int(4 * s)),
            fill=(56, 26, 26),
            outline=(26, 18, 18),
            width=max(1, int(2 * s)),
        )
    elif expr == "senyum":
        draw.arc([cx - int(18 * s), my - int(12 * s), cx + int(18 * s), my + int(10 * s)], start=15, end=165, fill=(32, 24, 22), width=max(2, int(3 * s)))
    elif expr == "sedih":
        draw.arc([cx - int(18 * s), my - int(2 * s), cx + int(18 * s), my + int(18 * s)], start=195, end=345, fill=(32, 24, 22), width=max(2, int(3 * s)))
    elif expr == "santai":
        draw.line([(cx - int(14 * s), my + int(2 * s)), (cx + int(16 * s), my - int(2 * s))], fill=(32, 24, 22), width=max(2, int(3 * s)))
    else:
        draw.line([(cx - int(15 * s), my), (cx + int(15 * s), my)], fill=(32, 24, 22), width=max(2, int(3 * s)))

    # Label nama di meja (jika tidak dalam close-up polos)
    if label:
        active_bg = (*rim_color, 235) if speaking else (24, 26, 32, 210)
        txt_col = (18, 18, 20) if speaking else (210, 208, 202)
        draw.rounded_rectangle([cx - 56, base_y + 34, cx + 56, base_y + 66], radius=12, fill=active_bg)
        draw_centered(draw, base_y + 39, label, F_SPEAKER, txt_col, cx=cx)


def draw_scene_hook(draw, pal, t: float, phase: str):
    draw_poskamling_bg(draw, pal, t)
    # Siluet dua pria berhadapan di bawah sorot lampu redup
    for cx in (225, 495):
        draw.ellipse([cx - 48, 520, cx + 48, 622], fill=(10, 12, 16))
        draw.rounded_rectangle([cx - 88, 626, cx + 88, 920], radius=44, fill=(10, 12, 16))

    # Overlay gelap halus di tengah untuk keterbacaan tipografi
    draw.rectangle([0, 310, W, 620], fill=(10, 12, 17, 130))
    draw.rounded_rectangle([W // 2 - 44, 345, W // 2 + 44, 351], radius=3, fill=pal["accent"])
    if phase == "hook_intro":
        draw_centered(draw, 390, "TERKADANG...", F_TITLE, (220, 216, 208))
    elif phase == "hook_quote":
        draw_centered(draw, 382, "“JANGAN", F_HERO, (245, 242, 236))
        draw_centered(draw, 448, "JAHAT-JAHAT”", F_HERO, pal["accent"])
    else:
        draw_centered(draw, 378, "“JANGAN", F_TITLE, (220, 216, 208))
        draw_centered(draw, 422, "JAHAT-JAHAT”", F_TITLE, (220, 216, 208))
        draw.line([(160, 480), (W - 160, 480)], fill=(214, 92, 82, 200), width=3)
        draw_centered(draw, 502, "JUSTRU DIALAH SUMBERNYA", F_MED, (238, 124, 112))


def draw_scene_amanah(draw, pal, t: float):
    draw_poskamling_bg(draw, pal, t)
    # Papan jadwal & kunci poskamling (close-up tengah)
    draw.rounded_rectangle([140, 260, W - 140, 770], radius=18, fill=(236, 228, 210), outline=(138, 106, 72), width=6)
    # Klip besi atas
    draw.rounded_rectangle([290, 238, 430, 278], radius=10, fill=(76, 80, 88), outline=(40, 42, 46), width=3)
    draw_centered(draw, 304, "JADWAL JAGA MALAM", F_MED, (34, 30, 26))
    draw_centered(draw, 342, "Mandat Pak RT  •  Poskamling", F_SMALL, (108, 92, 74))
    draw.line([(185, 382), (W - 185, 382)], fill=(140, 126, 106), width=3)

    rows = [
        ("Penanggung Jawab", "DODY"),
        ("Status Tempat", "Wajib Terjaga"),
        ("Laporan & Kunci", "Harus Rapi"),
        ("Hak Tongkrongan", "Izin Kumpul"),
    ]
    ry = 415
    for k, v in rows:
        draw.text((185, ry), k, font=F_SMALL, fill=(72, 64, 56))
        b = draw.textbbox((0, 0), v, font=F_SMALL_B)
        draw.text((W - 185 - (b[2] - b[0]), ry), v, font=F_SMALL_B, fill=(32, 28, 24))
        draw.line([(185, ry + 40), (W - 185, ry + 40)], fill=(196, 188, 170), width=2)
        ry += 62

    # Ikon kunci kuningan sederhana
    kx, ky = W // 2, 712
    draw.ellipse([kx - 92, ky - 22, kx - 48, ky + 22], outline=(182, 134, 48), width=7)
    draw.line([(kx - 48, ky), (kx + 58, ky)], fill=(182, 134, 48), width=8)
    draw.line([(kx + 28, ky), (kx + 28, ky + 18)], fill=(182, 134, 48), width=7)
    draw.line([(kx + 48, ky), (kx + 48, ky + 22)], fill=(182, 134, 48), width=7)


def draw_scene_gate_prop(draw, pal, t: float):
    draw_poskamling_bg(draw, pal, t)
    # Ilustrasi gerbang besi sedikit terbuka + gembok menggantung
    draw.rectangle([100, 290, W - 100, 810], fill=(14, 17, 24, 210))
    for x in range(125, 345, 36):
        draw.rectangle([x, 300, x + 10, 800], fill=(78, 84, 92))
    # Daun gerbang kanan sedikit miring terbuka
    for x in range(405, 600, 36):
        draw.rectangle([x, 300, x + 10, 800], fill=(64, 70, 78))
    draw.rectangle([110, 525, 355, 540], fill=(72, 76, 84))
    draw.rectangle([395, 525, 610, 540], fill=(60, 64, 72))

    # Gembok terbuka
    draw.arc([338, 468, 396, 540], start=190, end=350, fill=(214, 168, 78), width=8)
    draw.rounded_rectangle([332, 514, 404, 576], radius=10, fill=(208, 158, 68), outline=(112, 82, 32), width=3)
    draw.ellipse([362, 534, 374, 546], fill=(32, 26, 18))
    draw.rectangle([365, 544, 371, 558], fill=(32, 26, 18))

    # Tag status merah lembut
    draw.rounded_rectangle([180, 690, W - 180, 762], radius=14, fill=(32, 18, 18, 230), outline=(218, 102, 88), width=3)
    draw_centered(draw, 712, "GERBANG TERBUKA  •  CATATAN KOSONG", F_SPEAKER, (242, 134, 122))


def draw_scene_dialog(draw, pal, seg, t: float, mouth: float):
    draw_poskamling_bg(draw, pal, t, flicker=(seg.get("mood") == "cold"))
    spk = seg["speaker"]
    blink_d = (t % 4.3) > 4.16
    blink_s = ((t + 1.9) % 4.9) > 4.76

    dody_active = spk == "dody"
    soleh_active = spk == "soleh"

    draw_adult_character(
        draw,
        cx=195,
        base_y=790,
        shirt=(62, 92, 78),
        collar=(210, 206, 198),
        hair=(28, 26, 26),
        skin=(220, 174, 138),
        glasses=False,
        speaking=dody_active,
        expr=seg.get("dody_expr", "biasa"),
        mouth=mouth if dody_active else 0.0,
        blink=blink_d,
        label="DODY",
        side="left",
        rim_color=pal["rim"],
        scale=1.0,
        dim=1.0 if (dody_active or spk == "narator") else 0.72,
    )
    draw_adult_character(
        draw,
        cx=525,
        base_y=790,
        shirt=(46, 62, 82),
        collar=(205, 212, 222),
        hair=(22, 22, 26),
        skin=(210, 166, 132),
        glasses=True,
        speaking=soleh_active,
        expr=seg.get("soleh_expr", "biasa"),
        mouth=mouth if soleh_active else 0.0,
        blink=blink_s,
        label="SOLEH",
        side="right",
        rim_color=pal["rim"],
        scale=1.0,
        dim=1.0 if (soleh_active or spk == "narator") else 0.72,
    )
    # Pagar kayu / meja pos depan
    draw.rectangle([0, 795, W, H], fill=pal["wood_dark"])
    draw.line([(0, 795), (W, 795)], fill=pal["wood"], width=8)


def draw_scene_soleh_close(draw, pal, seg, t: float, mouth: float):
    draw_poskamling_bg(draw, pal, t, flicker=(seg.get("mood") == "cold"))
    draw.rectangle([0, 0, W, H], fill=(10, 12, 18, 95))
    # Siluet tipis Dody di tepi kiri belakang
    draw_adult_character(
        draw,
        cx=130,
        base_y=845,
        shirt=(42, 52, 48),
        collar=(130, 130, 130),
        hair=(20, 20, 22),
        skin=(140, 112, 92),
        glasses=False,
        speaking=False,
        expr="diam",
        mouth=0.0,
        blink=False,
        label="",
        side="left",
        rim_color=pal["rim"],
        scale=0.82,
        dim=0.45,
    )
    # Fokus dewasa pada Soleh
    blink_s = ((t + 1.2) % 4.6) > 4.46
    draw_adult_character(
        draw,
        cx=415,
        base_y=835,
        shirt=(44, 60, 80),
        collar=(210, 216, 224),
        hair=(22, 22, 26),
        skin=(214, 170, 136),
        glasses=True,
        speaking=(seg["speaker"] == "soleh"),
        expr=seg.get("soleh_expr", "tegas"),
        mouth=mouth if seg["speaker"] == "soleh" else 0.0,
        blink=blink_s,
        label="SOLEH",
        side="right",
        rim_color=pal["accent"],
        scale=1.22,
        dim=1.0,
    )
    draw.rectangle([0, 845, W, H], fill=pal["wood_dark"])


def draw_scene_imbas(draw, pal, t: float, phase: str):
    draw_poskamling_bg(draw, pal, t)
    if phase == "imbas_shift":
        draw.rectangle([0, 0, W, H], fill=(10, 12, 18, 135))
        draw_adult_character(
            draw,
            cx=W // 2,
            base_y=815,
            shirt=(58, 86, 74),
            collar=(198, 194, 188),
            hair=(26, 24, 24),
            skin=(212, 168, 132),
            glasses=False,
            speaking=False,
            expr="sedih",
            mouth=0.0,
            blink=False,
            label="DODY",
            side="left",
            rim_color=(214, 118, 108),
            scale=1.12,
            dim=0.92,
        )
        draw.rectangle([0, 825, W, H], fill=(16, 16, 20))
        return

    # Kertas pengumuman resmi tertempel di papan poskamling
    draw.rectangle([108, 256, W - 92, 778], fill=(8, 8, 10, 145))
    draw.rectangle([96, 244, W - 104, 766], fill=(238, 232, 218), outline=(160, 148, 130), width=4)
    # Lakban atas
    draw.rectangle([W // 2 - 58, 228, W // 2 + 50, 260], fill=(214, 198, 152, 210))

    draw_centered(draw, 290, "PENGUMUMAN RT", F_MED, (42, 34, 28))
    draw.line([(145, 336), (W - 155, 336)], fill=(120, 108, 94), width=3)

    draw.rounded_rectangle([146, 378, W - 154, 492], radius=12, fill=(182, 52, 46, 24), outline=(176, 46, 40), width=5)
    draw_centered(draw, 402, "IZIN KUMPUL", F_TITLE, (168, 38, 32))
    draw_centered(draw, 444, "DIBEKUKAN", F_TITLE, (168, 38, 32))

    draw_centered(draw, 540, "Sanksi Bersama:", F_SMALL_B, (58, 50, 44))
    draw_centered(draw, 578, "Kerja Bakti Satu Tongkrongan", F_SMALL, (78, 66, 58))
    draw.line([(165, 636), (W - 175, 636)], fill=(168, 158, 140), width=2)
    draw_centered(draw, 668, "Dampak dari kelalaian yang diulang", F_SMALL, (118, 102, 88))


def draw_scene_darvo(draw, phase: str):
    draw.rectangle([0, 0, W, H], fill=(14, 16, 22))
    # Garis bingkai editorial halus
    draw.rectangle([28, 28, W - 28, H - 28], outline=(230, 197, 120, 38), width=2)

    if phase in ("closing_1", "closing_2"):
        draw.rounded_rectangle([W // 2 - 48, 335, W // 2 + 48, 341], radius=3, fill=(230, 197, 120))
        if phase == "closing_1":
            lines = ["Sudah diberitahu.", "Dinasehati.", "Diperingatkan.", "Tetap diulangi lagi..."]
            y = 430
            for ln in lines:
                draw_centered(draw, y, ln, F_QUOTE, (236, 232, 224))
                y += 66
        else:
            draw_centered(draw, 445, "Bukan orang lain", F_QUOTE, (216, 212, 204))
            draw_centered(draw, 496, "yang jahat.", F_QUOTE, (216, 212, 204))
            draw.line([(190, 580), (W - 190, 580)], fill=(230, 197, 120, 150), width=3)
            draw_centered(draw, 622, "Dia sendiri", F_QUOTE_GOLD, (230, 197, 120))
            draw_centered(draw, 678, "sumber kejahatannya.", F_QUOTE_GOLD, (230, 197, 120))
        return

    # Bagian kartu DARVO bertahap
    draw_centered(draw, 118, "PSIKOLOGI SOSIAL", F_SMALL_B, (164, 174, 192))
    draw_centered(draw, 154, "DARVO", F_HERO, (230, 197, 120))
    draw_centered(draw, 226, "Jennifer Freyd  •  1997", F_SMALL, (196, 194, 186))
    draw.line([(180, 268), (W - 180, 268)], fill=(230, 197, 120, 100), width=2)

    cards = [
        ("darvo_d", "D", "DENY", "Menyangkal kesalahan sendiri"),
        ("darvo_a", "A", "ATTACK", "Menyerang balik orang yang menegur"),
        ("darvo_rvo", "RVO", "REVERSE VICTIM & OFFENDER", "Pelaku berlagak korban, yang menegur dicap jahat"),
    ]
    order = {"darvo_intro": -1, "darvo_d": 0, "darvo_a": 1, "darvo_rvo": 2}
    active_idx = order.get(phase, 2)

    cy = 326
    for idx, (_, key, title, desc) in enumerate(cards):
        is_active = idx == active_idx
        is_past = idx < active_idx
        if is_active:
            bg = (34, 38, 48, 245)
            border = (230, 197, 120, 235)
            key_col = (230, 197, 120)
            t_col = (246, 244, 238)
            d_col = (212, 210, 202)
            bw = 4
        elif is_past:
            bg = (24, 27, 35, 220)
            border = (230, 197, 120, 95)
            key_col = (196, 174, 122)
            t_col = (216, 214, 208)
            d_col = (168, 170, 176)
            bw = 2
        else:
            bg = (18, 20, 27, 160)
            border = (90, 96, 110, 75)
            key_col = (84, 88, 98)
            t_col = (108, 112, 122)
            d_col = (88, 92, 102)
            bw = 2

        draw.rounded_rectangle([54, cy, W - 54, cy + 150], radius=18, fill=bg, outline=border, width=bw)
        draw.text((88, cy + 48), key, font=F_DARVO_KEY, fill=key_col)
        tx = 212
        draw.text((tx, cy + 34), title, font=F_DARVO_TITLE, fill=t_col)
        for li, ln in enumerate(wrap_text(draw, desc, F_DARVO_DESC, W - tx - 80)):
            draw.text((tx, cy + 72 + li * 28), ln, font=F_DARVO_DESC, fill=d_col)
        cy += 178


def draw_overlays(draw, data: dict, seg: dict, cue: dict, pal):
    # Badge atas (aman di luar notch / header TikTok & Reels)
    badge = seg.get("badge", "")
    if badge:
        bw_pad = 30
        b = draw.textbbox((0, 0), badge, font=F_BADGE)
        tw = b[2] - b[0]
        pw = tw + bw_pad * 2
        x0 = (W - pw) // 2
        draw.rounded_rectangle([x0, 72, x0 + pw, 118], radius=16, fill=(14, 16, 22, 218), outline=(*pal["accent"], 175), width=2)
        draw_centered(draw, 82, badge, F_BADGE, pal["accent"])

    # Subtitle card rapi (dilewati di hook & layar kutipan penutup)
    phase = cue["phase"]
    if seg["scene"] not in ("hook",) and phase not in ("closing_1", "closing_2"):
        spk_info = data["speakers"][seg["speaker"]]
        spk_col = hex_to_rgb(spk_info["color"])
        sub_text = cue["text"]
        lines = wrap_text(draw, sub_text, F_SUB, W - 124)
        lh = 39
        box_h = len(lines) * lh + 34
        y_bottom = 1126
        y_top = y_bottom - box_h

        draw.rounded_rectangle([44, y_top, W - 44, y_bottom], radius=20, fill=(12, 14, 20, 220), outline=(255, 255, 255, 36), width=2)
        # Pill nama pembicara
        pill_w = 132
        draw.rounded_rectangle([62, y_top - 18, 62 + pill_w, y_top + 14], radius=10, fill=spk_col)
        draw_centered(draw, y_top - 12, spk_info["label"], F_SPEAKER, (16, 18, 22), cx=62 + pill_w // 2)

        for i, ln in enumerate(lines):
            draw_centered(draw, y_top + 22 + i * lh, ln, F_SUB, (244, 242, 236))

    # Credit bajabesi tipis di pojok kiri bawah (aman dari ikon kanan Reels/TikTok/Shorts)
    credit = data.get("credit", "bajabesi")
    if credit:
        draw.text((40, 1208), credit, font=F_CREDIT, fill=(230, 226, 218, 152))


def render_video(data: dict, timeline: list, total_frames: int, env: list, master_wav: Path, out_mp4: Path):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(master_wav),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None

    tl_idx = 0
    for fi in range(total_frames):
        t = fi / FPS
        while tl_idx < len(timeline) - 1 and t >= timeline[tl_idx]["t_end"]:
            tl_idx += 1
        item = timeline[tl_idx]
        seg = item["seg"]
        cues = item["cues"]

        active_cue = cues[-1]
        for c in cues:
            if t < c["t1"]:
                active_cue = c
                break

        speaking = t < item["t_speech_end"]
        mouth = env[fi] if speaking else 0.0
        pal = PALETTES.get(seg.get("mood", "dark"), PALETTES["dark"])

        img = Image.new("RGB", (W, H), pal["bg"])
        draw = ImageDraw.Draw(img, "RGBA")

        scene = seg["scene"]
        if scene == "hook":
            draw_scene_hook(draw, pal, t, active_cue["phase"])
        elif scene == "amanah":
            draw_scene_amanah(draw, pal, t)
        elif scene == "gate_prop":
            draw_scene_gate_prop(draw, pal, t)
        elif scene == "dialog":
            draw_scene_dialog(draw, pal, seg, t, mouth)
        elif scene == "soleh_close":
            draw_scene_soleh_close(draw, pal, seg, t, mouth)
        elif scene == "imbas":
            draw_scene_imbas(draw, pal, t, active_cue["phase"])
        elif scene == "darvo":
            draw_scene_darvo(draw, active_cue["phase"])
        else:
            draw_scene_dialog(draw, pal, seg, t, mouth)

        draw_overlays(draw, data, seg, active_cue, pal)
        proc.stdin.write(img.tobytes())

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg gagal dengan exit code {ret}")


def main():
    data = json.loads(Path("script.json").read_text(encoding="utf-8"))
    tmp_dir = Path("build_tmp")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    print("1/3 Memotong otomatis & menyusun audio dari rekaman asli...")
    master_wav = tmp_dir / "master.wav"
    report_path = Path("output/timing_report.txt")
    timeline, total_frames, env, total_dur = build_master_audio(data, tmp_dir, master_wav, report_path)
    print(f"    Total durasi video: {total_dur:.2f} detik ({total_frames} frame)")

    out_mp4 = Path(data.get("output", "output/katanya_jangan_jahat.mp4"))
    print(f"2/3 Merender frame ke {out_mp4}...")
    render_video(data, timeline, total_frames, env, master_wav, out_mp4)
    print(f"3/3 Selesai! Video: {out_mp4} | Laporan potongan: {report_path}")


if __name__ == "__main__":
    main()
