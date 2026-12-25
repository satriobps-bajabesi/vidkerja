# Kisah Padil: Caddy Galatama RW 08 (@bajabesi)

Paket **flat-root** lengkap untuk render otomatis video animasi vertikal **9:16 (1080×1920)** melalui **GitHub Actions** (Playwright Chromium + FFmpeg + `edge-tts`).

## Isi Paket (20 file flat-root)
- `.github/workflows/render_video.yml` — Workflow `Render Video - Kisah Padil (RW 08)` dengan deteksi root otomatis (anti `ModuleNotFoundError: No module named 'engine'`).
- `script.json` — 11 segmen adegan lengkap (Bojonggede, chat HP Adit, ojol tertukar, proposal `Anggaran Tenda`, stempel `ARSIP RT`, strike babon, ending `@bajabesi`).
- `voices.json` — 7 karakter suara `edge-tts` + filter FFmpeg per peran (`narrator`, `padil`, `adit`, `pak_rt`, `pak_rw`, `ibu_pkk`, `warga_kolam`).
- `pronunciation.json` — Kamus fonetik TTS-only (`RW 08` -> `er-we nol delapan`, `caddy` -> `ke-di`, `essen` -> `e-sen`, dll.) tanpa mengubah teks subtitle.
- `requirements.txt` & `README.md`.
- `engine/` — `__init__.py`, `sfx_gen.py`, `build_audio.py`, `build_video.py`, `qa_check.py`, `build_all.py`.
- `renderer/` — `index.html`, `styles.css`, `palette.js`, `backgrounds.js`, `props.js`, `characters.js`, `subtitles.js`, `scene.js`.

## Cara Upload ke GitHub (Repo `viddtamaclaud`)
1. Ekstrak `Kisah_Padil_Galatama_v2_fixed.zip`.
2. Pastikan isi hasil ekstrak (`.github/`, `engine/`, `renderer/`, `script.json`, `voices.json`, `pronunciation.json`, `requirements.txt`, `README.md`) ditaruh langsung di **root** repositori.
3. Push ke GitHub -> tab **Actions** -> **Render Video - Kisah Padil (RW 08)** -> **Run workflow**.
4. Unduh artifact `Kisah_Padil_Galatama_RW08_MP4` dan `Kisah_Padil_QA_Report`.

## Perbaikan Utama di v2 Fixed
- **Anti `ModuleNotFoundError`**: flat-root + `engine/__init__.py` + auto-detect `workdir` & `PYTHONPATH`.
- **Anti Flash Frame `RT 08`**: overlay `endingCard` dikunci khusus untuk `scene_11_ending` dan semua overlay di-reset tiap frame.
- **Anti Strip Hitam**: overscan bleed `140px` di semua sisi background + clamp pan/shake kamera.
- **Prop & Z-Index Terkunci**: `joran` terikat pada koordinat tangan Adit; `kresek` otomatis menyesuaikan posisi meja / motor ojol / lapak pancing agar tidak melayang atau menimpa wajah.
- **Audio Bersih**: dialog disusun berurutan (nol chorus tumpang tindih), ducking BGM otomatis, normalisasi peak, dan kamus fonetik khusus TTS.
- **Insert Layar Penuh Terbaca**: tampilan HP chat Adit dan dokumen Proposal RW 08 (`Anggaran Tenda` + stempel merah `ARSIP RT`).

## Uji Lokal Cepat
```bash
python -m engine.qa_check --preflight
python -m engine.build_all --skip-tts --dry-run
```
