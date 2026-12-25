"""Generator SFX & BGM prosedural (pure Python + math/wave)."""
import math
import random
import struct
import wave
from pathlib import Path

SR = 48000


def _clamp(v: float, lo: float = -0.98, hi: float = 0.98) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _save_wav(path: Path, samples: list[float], sample_rate: int = SR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max((abs(x) for x in samples), default=0.0)
    if peak > 0.95:
        gain = 0.92 / peak
        samples = [x * gain for x in samples]
    frames = bytearray()
    for x in samples:
        s = int(_clamp(x) * 32767.0)
        frames += struct.pack("<h", s)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frames)
    return path


def _env_ad(i: int, total: int, attack_s: float = 0.01, sr: int = SR) -> float:
    atk = max(1, int(attack_s * sr))
    if i < atk:
        return i / atk
    rem = max(1, total - atk)
    return max(0.0, 1.0 - (i - atk) / rem)


def synth_sfx(sfx_type: str, sample_rate: int = SR) -> list[float]:
    rng = random.Random(hash(sfx_type) & 0xFFFFFFFF)
    if sfx_type == "pop":
        n = int(0.14 * sample_rate)
        return [
            math.sin(2 * math.pi * (240 + 580 * (i / n)) * (i / sample_rate))
            * math.exp(-i / (0.045 * sample_rate)) * 0.75
            for i in range(n)
        ]

    if sfx_type == "notif_ping":
        n = int(0.45 * sample_rate)
        out = []
        for i in range(n):
            t = i / sample_rate
            f = 880.0 if t < 0.14 else 1318.5
            env = math.exp(-(t if t < 0.14 else (t - 0.14)) / 0.11)
            out.append((0.65 * math.sin(2 * math.pi * f * t) + 0.25 * math.sin(4 * math.pi * f * t)) * env * 0.7)
        return out

    if sfx_type == "whoosh":
        n = int(0.42 * sample_rate)
        out = []
        prev = 0.0
        for i in range(n):
            p = i / n
            env = math.sin(math.pi * p) ** 1.6
            white = rng.uniform(-1.0, 1.0)
            alpha = 0.06 + 0.24 * math.sin(math.pi * p)
            prev = prev + alpha * (white - prev)
            out.append(prev * env * 1.4)
        return out

    if sfx_type == "paper_rustle":
        n = int(0.5 * sample_rate)
        out = []
        prev = 0.0
        for i in range(n):
            t = i / sample_rate
            burst = 0.35 + 0.65 * abs(math.sin(2 * math.pi * 7.5 * t))
            env = math.sin(math.pi * (i / n)) * burst
            cur = rng.uniform(-1.0, 1.0)
            hp = cur - prev
            prev = cur
            out.append(hp * env * 0.42)
        return out

    if sfx_type == "plastic_bag":
        n = int(0.48 * sample_rate)
        out = []
        prev = 0.0
        for i in range(n):
            crackle = 1.0 if rng.random() > 0.72 else 0.18
            env = math.sin(math.pi * (i / n)) * crackle
            cur = rng.uniform(-1.0, 1.0)
            hp = cur - prev
            prev = cur
            out.append(hp * env * 0.55)
        return out

    if sfx_type == "scooter_rev":
        n = int(0.95 * sample_rate)
        out = []
        phase = 0.0
        for i in range(n):
            p = i / n
            freq = 68.0 + 72.0 * math.sin(math.pi * p) + 10.0 * math.sin(2 * math.pi * 14 * (i / sample_rate))
            phase += 2 * math.pi * freq / sample_rate
            wave_s = (2.0 * ((phase / (2 * math.pi)) % 1.0) - 1.0) * 0.45 + 0.45 * math.sin(phase)
            env = math.sin(math.pi * p) ** 0.7
            out.append(wave_s * env * 0.65)
        return out

    if sfx_type == "rod_whip":
        n = int(0.36 * sample_rate)
        out = []
        prev = 0.0
        for i in range(n):
            p = i / n
            env = (p ** 1.4) * (1.0 - p) * 3.8
            noise = rng.uniform(-1.0, 1.0)
            prev = prev * 0.6 + noise * 0.4
            tone = math.sin(2 * math.pi * (320 + 1100 * p) * (i / sample_rate)) * 0.25
            out.append((prev * 0.7 + tone) * env * 0.85)
        return out

    if sfx_type == "water_splash":
        n = int(0.72 * sample_rate)
        out = []
        lp = 0.0
        for i in range(n):
            t = i / sample_rate
            env = math.exp(-t / 0.22) * (1.0 - math.exp(-t / 0.02))
            white = rng.uniform(-1.0, 1.0)
            lp = lp + 0.22 * (white - lp)
            bub = math.sin(2 * math.pi * (280 + 180 * math.sin(18 * t)) * t) * 0.2 * math.exp(-t / 0.14)
            out.append((lp * 1.1 + bub) * env * 0.9)
        return out

    if sfx_type == "reel_spin":
        n = int(0.75 * sample_rate)
        out = []
        click_every = max(1, int(0.032 * sample_rate))
        for i in range(n):
            t = i / sample_rate
            local = i % click_every
            tick = math.exp(-local / (0.005 * sample_rate)) * math.sin(2 * math.pi * 1950 * t)
            whir = math.sin(2 * math.pi * (420 + 260 * (i / n)) * t) * 0.14
            env = math.sin(math.pi * (i / n)) ** 0.5
            out.append((tick * 0.65 + whir) * env * 0.85)
        return out

    if sfx_type == "stamp_thud":
        n = int(0.35 * sample_rate)
        out = []
        for i in range(n):
            t = i / sample_rate
            f = 135.0 * math.exp(-t / 0.06) + 42.0
            body = math.sin(2 * math.pi * f * t) * math.exp(-t / 0.09)
            snap = rng.uniform(-0.35, 0.35) * math.exp(-t / 0.018)
            out.append((body * 0.9 + snap) * 0.92)
        return out

    if sfx_type == "boing_comedy":
        n = int(0.55 * sample_rate)
        out = []
        phase = 0.0
        for i in range(n):
            t = i / sample_rate
            f = 210.0 + 170.0 * math.sin(2 * math.pi * 13.0 * t) * math.exp(-t / 0.25) + 95.0 * (i / n)
            phase += 2 * math.pi * f / sample_rate
            out.append(math.sin(phase) * math.exp(-t / 0.22) * 0.72)
        return out

    if sfx_type == "crowd_gasp":
        n = int(0.55 * sample_rate)
        out = []
        lp = 0.0
        for i in range(n):
            t = i / sample_rate
            p = i / n
            env = math.sin(math.pi * p) ** 0.9
            white = rng.uniform(-1.0, 1.0)
            lp = lp + 0.14 * (white - lp)
            vocal = (math.sin(2 * math.pi * 410 * t) + 0.5 * math.sin(2 * math.pi * 620 * t)) * 0.18
            out.append((lp * 0.8 + vocal) * env * 0.7)
        return out

    if sfx_type == "fanfare_win":
        notes = [(523.25, 0.0, 0.16), (659.25, 0.14, 0.16), (783.99, 0.28, 0.18), (1046.5, 0.44, 0.56)]
        n = int(1.05 * sample_rate)
        out = [0.0] * n
        for freq, start_s, dur_s in notes:
            s0 = int(start_s * sample_rate)
            ln = int(dur_s * sample_rate)
            for k in range(ln):
                idx = s0 + k
                if idx >= n:
                    break
                tk = k / sample_rate
                env = _env_ad(k, ln, 0.015, sample_rate)
                sig = 0.55 * math.sin(2 * math.pi * freq * tk) + 0.22 * math.sin(4 * math.pi * freq * tk)
                out[idx] += sig * env * 0.45
        return out

    n = int(0.18 * sample_rate)
    return [math.sin(2 * math.pi * 520 * (i / sample_rate)) * math.exp(-i / (0.06 * sample_rate)) * 0.45 for i in range(n)]


def generate_bgm(duration_s: float, tempo_bpm: int = 116, sample_rate: int = SR) -> list[float]:
    n = int(max(1.0, duration_s) * sample_rate) + 1
    out = [0.0] * n
    beat_s = 60.0 / max(70, min(160, tempo_bpm))
    step_s = beat_s / 2.0
    chords = [
        (130.81, [261.63, 329.63, 392.00, 523.25]),
        (98.00,  [246.94, 293.66, 392.00, 493.88]),
        (110.00, [261.63, 329.63, 440.00, 523.25]),
        (87.31,  [261.63, 349.23, 440.00, 523.25]),
    ]
    rng = random.Random(808)
    total_steps = int(duration_s / step_s) + 1
    for st in range(total_steps):
        s0 = int(st * step_s * sample_rate)
        if s0 >= n:
            break
        bass_f, notes = chords[(st // 8) % len(chords)]
        if st % 4 == 0:
            ln = min(int(step_s * 1.9 * sample_rate), n - s0)
            for k in range(ln):
                tk = k / sample_rate
                env = min(1.0, tk / 0.01) * math.exp(-tk / 0.24)
                out[s0 + k] += (math.sin(2 * math.pi * bass_f * tk) + 0.2 * math.sin(4 * math.pi * bass_f * tk)) * env * 0.28
        if st % 8 in (0, 2, 3, 5, 6):
            nf = notes[(st // 2) % len(notes)]
            ln = min(int(step_s * 1.2 * sample_rate), n - s0)
            for k in range(ln):
                tk = k / sample_rate
                env = min(1.0, tk / 0.006) * math.exp(-tk / 0.14)
                sig = math.sin(2 * math.pi * nf * tk) + 0.28 * math.sin(4 * math.pi * nf * tk)
                out[s0 + k] += sig * env * 0.15
        if st % 2 == 1:
            ln = min(int(0.04 * sample_rate), n - s0)
            prev = 0.0
            for k in range(ln):
                env = math.exp(-k / (0.012 * sample_rate))
                cur = rng.uniform(-1.0, 1.0)
                hp = cur - prev
                prev = cur
                out[s0 + k] += hp * env * 0.065

    fi = min(int(0.4 * sample_rate), n)
    fo = min(int(1.2 * sample_rate), n)
    for i in range(fi):
        out[i] *= i / fi
    for i in range(fo):
        out[n - 1 - i] *= i / fo
    return out


def build_sfx_bank(out_dir: Path) -> dict[str, Path]:
    types = [
        "pop", "notif_ping", "whoosh", "paper_rustle", "plastic_bag",
        "scooter_rev", "rod_whip", "water_splash", "reel_spin",
        "stamp_thud", "boing_comedy", "crowd_gasp", "fanfare_win",
    ]
    bank = {}
    for t in types:
        p = out_dir / f"{t}.wav"
        _save_wav(p, synth_sfx(t, SR), SR)
        bank[t] = p
    return bank


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        bank = build_sfx_bank(Path(td))
        bgm = generate_bgm(2.0, 116, SR)
        _save_wav(Path(td) / "bgm_test.wav", bgm, SR)
        print(f"SFX bank OK ({len(bank)} files), BGM samples={len(bgm)}")
