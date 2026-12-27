"""
HİDO Media Factory — Broadcast-Grade FFmpeg Video Renderer v2
Features:
  - Per-Scene Natural Neural Voiceover (edge-tts, $0, no API key):
      * cartoon_tech / kids_education -> tr-TR-EmelNeural (warm expressive cartoon narrator)
      * finance / ai_tech / nature / culture / science -> tr-TR-AhmetNeural
      * Multilingual: en-US-AndrewNeural, de-DE-ConradNeural, ar-SA-HamedNeural, es-ES-AlvaroNeural
  - Original Royalty-Free Musical Melody Bed:
      * Kids / Cartoon Tech -> cheerful upbeat xylophone/marimba pentatonic tune + warm bass bounce
      * Documentary / Finance / Cyber -> warm cinematic harmonic pulse bed
  - 4-Tier Real Visual Scene Acquisition (100% Organic Full-Screen Artwork, ZERO AI badges/boxes):
      * Tier 1: Local scene.video_path (e.g. Veo / Kling / Runway clip)
      * Tier 2: Free HD stock footage (Pexels / Pixabay if env key set, or zero-key NASA 4K for science)
      * Tier 3: Bespoke 3D Cartoon / Cinematic Artwork (Pollinations.ai Flux, $0, no watermark)
                + optional clean drop-shadow Turkish cinema subtitles + smooth FFmpeg Ken Burns motion
      * Tier 4: Rich Pillow multi-layer procedural illustration (offline fallback only)
  - Exact real-speech-timed SRT & VTT subtitles + embedded mov_text track + ffprobe verification
"""
from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import edge_tts  # type: ignore
    HAS_EDGE_TTS = True
except Exception:
    HAS_EDGE_TTS = False

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
    HAS_PIL = True
except Exception:
    HAS_PIL = False

try:
    from google import genai  # type: ignore
    HAS_GOOGLE_GENAI = True
except Exception:
    HAS_GOOGLE_GENAI = False


def _load_local_dotenv() -> None:
    """Load GEMINI_API_KEY / optional keys from worker/hido_media_worker/.env when not in os.environ."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_local_dotenv()


CATEGORY_PALETTES = {
    "finance_economy": {
        "bg_a": (10, 18, 36),
        "bg_b": (6, 78, 59),
        "accent": (245, 158, 11),
        "accent2": (16, 185, 129),
        "badge": "HİDO FİNANS & EKONOMİ",
        "motif": "finance",
        "voice_tr": "tr-TR-AhmetNeural",
        "musical_mode": "cinematic",
        "chord_hz": [196.00, 246.94, 293.66, 392.00],
        "art_style": "cinematic editorial financial documentary photography, sleek dark slate and warm gold lighting, dramatic depth of field, ultra detailed 8k render, no text, no subtitles, no UI, no badges, no logos, no watermarks",
    },
    "ai_tech_cyber": {
        "bg_a": (7, 11, 24),
        "bg_b": (30, 27, 75),
        "accent": (56, 189, 248),
        "accent2": (129, 140, 248),
        "badge": "HİDO AI & SİBER GÜVENLİK",
        "motif": "cyber",
        "voice_tr": "tr-TR-AhmetNeural",
        "musical_mode": "cinematic",
        "chord_hz": [220.00, 277.18, 329.63, 440.00],
        "art_style": "sleek futuristic 3D cybersecurity and technology cinema visualization, glowing blue shield and holographic network, clean studio lighting, ultra detailed 8k render, no text, no subtitles, no UI, no badges, no logos, no watermarks",
    },
    "cartoon_tech": {
        "bg_a": (12, 74, 110),
        "bg_b": (49, 46, 129),
        "accent": (250, 204, 21),
        "accent2": (34, 211, 238),
        "badge": "HİDO ÇİZGİ FİLM & BİLİŞİM",
        "motif": "cartoon",
        "voice_tr": "tr-TR-EmelNeural",
        "musical_mode": "cheerful_kids",
        "chord_hz": [261.63, 329.63, 392.00, 523.25],
        "art_style": "Pixar-grade original 3D animated cartoon movie still, cute friendly young red fox cub explorer wearing a turquoise scarf and small wooden backpack, big expressive sparkling eyes, joyful warm cinematic global illumination, vibrant lush storybook world, ultra detailed 8k render, no text, no letters, no subtitles, no UI, no badges, no logos, no watermarks",
    },
    "kids_education": {
        "bg_a": (14, 116, 144),
        "bg_b": (30, 58, 138),
        "accent": (250, 204, 21),
        "accent2": (52, 211, 153),
        "badge": "HİDO ÇOCUK EĞİTİMİ",
        "motif": "cartoon",
        "voice_tr": "tr-TR-EmelNeural",
        "musical_mode": "cheerful_kids",
        "chord_hz": [261.63, 329.63, 392.00, 523.25],
        "art_style": "Pixar-grade original 3D animated children cartoon movie still, adorable charming red fox cub explorer named Kiko wearing a turquoise scarf and tiny wooden backpack, bright cheerful magical storybook forest, warm soft global illumination, vibrant colors, expressive smiling face, ultra detailed 8k render, no text, no letters, no subtitles, no UI, no badges, no logos, no watermarks",
    },
    "nature_documentary": {
        "bg_a": (6, 48, 42),
        "bg_b": (11, 17, 32),
        "accent": (52, 211, 153),
        "accent2": (56, 189, 248),
        "badge": "HİDO DOĞA BELGESELİ",
        "motif": "nature",
        "voice_tr": "tr-TR-AhmetNeural",
        "musical_mode": "cinematic",
        "chord_hz": [220.00, 261.63, 329.63, 440.00],
        "art_style": "National Geographic style photorealistic wildlife nature documentary photography, golden hour sunlight, misty mountains and lush forest, cinematic depth of field, ultra detailed 8k, no text, no subtitles, no UI, no badges, no logos, no watermarks",
    },
    "world_culture": {
        "bg_a": (69, 26, 3),
        "bg_b": (17, 24, 39),
        "accent": (251, 191, 36),
        "accent2": (245, 158, 11),
        "badge": "HİDO DÜNYA KÜLTÜRLERİ",
        "motif": "culture",
        "voice_tr": "tr-TR-AhmetNeural",
        "musical_mode": "cinematic",
        "chord_hz": [293.66, 349.23, 440.00, 587.33],
        "art_style": "cinematic architectural heritage documentary photography, warm golden sunset light, intricate historic stone carvings, wide lens composition, ultra detailed 8k, no text, no subtitles, no UI, no badges, no logos, no watermarks",
    },
    "science_discovery": {
        "bg_a": (15, 23, 42),
        "bg_b": (49, 46, 129),
        "accent": (56, 189, 248),
        "accent2": (34, 211, 238),
        "badge": "HİDO BİLİM & KEŞİF",
        "motif": "science",
        "voice_tr": "tr-TR-AhmetNeural",
        "musical_mode": "cinematic",
        "chord_hz": [246.94, 329.63, 392.00, 493.88],
        "art_style": "epic scientific space and ocean discovery cinema photography, luminous cosmic colors, dramatic lighting, ultra detailed 8k, no text, no subtitles, no UI, no badges, no logos, no watermarks",
    },
}

LANG_VOICES = {
    "en": "en-US-AndrewNeural",
    "de": "de-DE-ConradNeural",
    "ar": "ar-SA-HamedNeural",
    "es": "es-ES-AlvaroNeural",
}


def find_ttf_font(bold: bool = True) -> Optional[str]:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def probe_duration(path: Path, ffprobe: str) -> float:
    p = subprocess.run(
        [ffprobe, "-v", "quiet", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, timeout=15,
    )
    try:
        return max(0.5, float(p.stdout.strip()))
    except Exception:
        return 5.0


def synthesize_neural_tts_scene(text: str, out_mp3: Path, voice: str, rate: str = "+0%") -> bool:
    """Synthesize broadcast-quality natural neural voiceover using edge-tts ($0, no API key)."""
    if not HAS_EDGE_TTS or not text.strip():
        return False

    async def _run() -> None:
        comm = edge_tts.Communicate(text=text.strip(), voice=voice, rate=rate)
        await comm.save(str(out_mp3))

    for attempt in range(2):
        try:
            asyncio.run(_run())
            if out_mp3.is_file() and out_mp3.stat().st_size > 1500:
                return True
        except Exception:
            if attempt == 0:
                time.sleep(0.8)
    return False


def generate_music_bed_wav(out_path: Path, duration_sec: float, mode: str, chord_hz: List[float], sample_rate: int = 48000) -> None:
    """
    Synthesize 100% original, royalty-free stereo music bed (Zero copyright claims!):
      - cheerful_kids: upbeat major-pentatonic xylophone/marimba children's melody + warm bouncy bass
      - cinematic: warm ambient harmonic pad with gentle swell
    """
    total_frames = int(max(1.0, duration_sec) * sample_rate)
    chunk_frames = 4800
    fade_frames = int(min(1.4, duration_sec * 0.14) * sample_rate)

    # Cheerful C-major pentatonic kids melody sequence (120 BPM eighth-note sparkle)
    melody_notes = [
        523.25, 587.33, 659.25, 783.99,  # C5 D5 E5 G5
        880.00, 783.99, 659.25, 523.25,  # A5 G5 E5 C5
        659.25, 783.99, 880.00, 1046.50, # E5 G5 A5 C6
        783.99, 659.25, 587.33, 523.25,  # G5 E5 D5 C5
    ]
    bass_notes = [130.81, 164.81, 196.00, 164.81]  # C3 E3 G3 E3
    beat_sec = 0.375  # ~160 eighth steps/min -> joyful upbeat bounce

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        frame_idx = 0
        while frame_idx < total_frames:
            n = min(chunk_frames, total_frames - frame_idx)
            buf = bytearray(n * 4)
            for i in range(n):
                idx = frame_idx + i
                t = idx / sample_rate
                if mode == "cheerful_kids":
                    step_f = t / beat_sec
                    step_i = int(step_f)
                    local_t = (step_f - step_i) * beat_sec
                    # Xylophone / marimba pluck envelope
                    m_hz = melody_notes[step_i % len(melody_notes)]
                    pluck = math.exp(-local_t * 9.5) * (1.0 - math.exp(-local_t * 180.0))
                    # Fundamental + gentle wooden bell overtone
                    mel = pluck * (0.14 * math.sin(2.0 * math.pi * m_hz * t) + 0.045 * math.sin(4.0 * math.pi * m_hz * t))

                    # Warm bouncy triangle-like bass on every 2nd step
                    b_step_f = t / (beat_sec * 2.0)
                    b_step_i = int(b_step_f)
                    b_local = (b_step_f - b_step_i) * beat_sec * 2.0
                    b_hz = bass_notes[b_step_i % len(bass_notes)]
                    b_env = math.exp(-b_local * 4.5) * (1.0 - math.exp(-b_local * 120.0))
                    bass = b_env * 0.11 * (math.sin(2.0 * math.pi * b_hz * t) + 0.25 * math.sin(6.0 * math.pi * b_hz * t))

                    # Soft shaker chime accent on off-beats
                    chime = 0.0
                    if step_i % 4 == 2:
                        chime = math.exp(-local_t * 22.0) * 0.03 * math.sin(2.0 * math.pi * 1567.98 * t)

                    # Gentle stereo pan shimmer for melody
                    pan = 0.5 + 0.18 * math.sin(2.0 * math.pi * 0.25 * t)
                    val_l = mel * (1.0 - pan * 0.35) + bass + chime * 0.8
                    val_r = mel * (0.65 + pan * 0.35) + bass + chime * 1.1
                else:
                    lfo = 0.72 + 0.28 * math.sin(2.0 * math.pi * 0.14 * t)
                    val_l = 0.0
                    val_r = 0.0
                    for j, hz in enumerate(chord_hz):
                        phase = 2.0 * math.pi * hz * t
                        amp = 0.075 / (1.0 + j * 0.35)
                        val_l += amp * math.sin(phase)
                        val_r += amp * math.sin(phase + (j * 0.24))
                    val_l *= lfo
                    val_r *= lfo

                env = 1.0
                if idx < fade_frames:
                    env = idx / max(1, fade_frames)
                elif idx > total_frames - fade_frames:
                    env = (total_frames - idx) / max(1, fade_frames)

                sl = max(-32767, min(32767, int(val_l * env * 32767)))
                sr = max(-32767, min(32767, int(val_r * env * 32767)))
                struct.pack_into("<hh", buf, i * 4, sl, sr)
            wf.writeframes(buf)
            frame_idx += n


def extract_clean_keywords(text: str, max_words: int = 6) -> str:
    """Extract clean ASCII/English-friendly search keywords from a scene prompt."""
    clean = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    stop = {"the", "and", "with", "for", "style", "animated", "ultra", "detailed", "text", "watermark", "no", "logos", "lighting", "render", "cinematic", "frame"}
    words = [w for w in clean.split() if len(w) > 2 and w.lower() not in stop]
    return " ".join(words[:max_words]) or "nature landscape"


_STOCK_THEME_POOLS: Dict[str, List[str]] = {
    "ai_tech_cyber": [
        "cyber security", "server room", "data center", "computer code screen",
        "hacker typing dark", "network cables", "digital technology abstract",
        "laptop night", "circuit board macro", "city night timelapse",
    ],
    "finance_economy": [
        "stock market chart", "city skyline night", "office finance team",
        "global economy", "banking skyscraper", "trading screen",
        "business meeting modern", "digital payment",
    ],
    "science_discovery": [
        "space galaxy", "science laboratory", "microscope research",
        "astronomy telescope", "rocket launch", "quantum technology",
        "earth from space",
    ],
    "nature_documentary": [
        "aerial forest", "ocean waves", "mountain timelapse",
        "wildlife nature", "rainforest fog", "sunset clouds",
    ],
    "world_culture": [
        "historic architecture", "istanbul aerial", "ancient city",
        "museum gallery", "cultural festival", "street market night",
    ],
}


def build_stock_queries(sc: Dict[str, Any], category: str, title: str, scene_idx: int) -> List[str]:
    """Build ordered English stock-video queries from scene prompt + rotating category themes."""
    queries: List[str] = []
    vp = str(sc.get("visual_prompt") or "").strip()
    if vp:
        kw = extract_clean_keywords(vp, 4)
        if kw and kw != "nature landscape":
            queries.append(kw)
    pool = _STOCK_THEME_POOLS.get(category) or _STOCK_THEME_POOLS["ai_tech_cyber"]
    n = len(pool)
    start = ((max(1, scene_idx) - 1) * 2) % n
    for off in range(4):
        q = pool[(start + off) % n]
        if q.lower() not in [x.lower() for x in queries]:
            queries.append(q)
    return queries[:5]


def _download_stock_mp4(url: str, dest: Path, ua: str, max_bytes: int = 40 * 1024 * 1024) -> bool:
    """Download a stock MP4 with size cap (40 MB) and ftyp magic verification."""
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    written = 0
    head = b""
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(req, timeout=40) as vr:
            with open(dest, "wb") as fh:
                while True:
                    chunk = vr.read(65536)
                    if not chunk:
                        break
                    if len(head) < 16:
                        head += chunk[: 16 - len(head)]
                        if len(head) >= 8 and head[4:8] != b"ftyp":
                            fh.close()
                            dest.unlink(missing_ok=True)
                            return False
                    written += len(chunk)
                    if written > max_bytes:
                        fh.close()
                        dest.unlink(missing_ok=True)
                        return False
                    fh.write(chunk)
        if written < 50000 or len(head) < 8 or head[4:8] != b"ftyp":
            dest.unlink(missing_ok=True)
            return False
        return True
    except Exception:
        try:
            dest.unlink(missing_ok=True)
        except Exception:
            pass
        return False


def fetch_stock_clips(
    queries: List[str],
    count: int,
    orientation: str,
    out_dir: Path,
    used_ids: set,
) -> List[Path]:
    """Fetch multiple unique HD stock MP4 clips (Pexels -> Pixabay) avoiding repeats via used_ids."""
    if count <= 0 or not queries:
        return []
    ua = "Mozilla/5.0 (compatible; HIDO-VideoStudio/2026)"
    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not pexels_key and not pixabay_key:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    clips: List[Path] = []
    is_port = orientation == "portrait"

    def _pick_pexels_file(files: List[Dict[str, Any]]) -> Optional[str]:
        candidates = []
        for f in files:
            if not isinstance(f, dict) or str(f.get("file_type") or "") != "video/mp4":
                continue
            link = str(f.get("link") or "")
            if not link:
                continue
            w = int(f.get("width") or 0)
            h = int(f.get("height") or 0)
            main_dim = h if is_port else w
            if 960 <= main_dim <= 2560:
                candidates.append((abs(main_dim - 1920), link))
        if not candidates:
            return None
        candidates.sort(key=lambda x: x[0])
        return candidates[0][1]

    # 1. Pexels API
    if pexels_key:
        for q in queries:
            if len(clips) >= count:
                break
            try:
                url = f"https://api.pexels.com/videos/search?query={urllib.parse.quote(q)}&orientation={orientation}&per_page=15&size=medium"
                req = urllib.request.Request(url, headers={"Authorization": pexels_key, "User-Agent": ua})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = json.loads(r.read().decode("utf-8"))
                for v in data.get("videos", []):
                    if len(clips) >= count:
                        break
                    vid_id = f"px_{v.get('id')}"
                    if not v.get("id") or vid_id in used_ids:
                        continue
                    if float(v.get("duration") or 0) < 4.0:
                        continue
                    link = _pick_pexels_file(v.get("video_files") or [])
                    if not link:
                        continue
                    dest = out_dir / f"{vid_id}.mp4"
                    if _download_stock_mp4(link, dest, ua):
                        used_ids.add(vid_id)
                        clips.append(dest)
            except Exception:
                continue

    # 2. Pixabay API fallback
    if pixabay_key and len(clips) < count:
        for q in queries:
            if len(clips) >= count:
                break
            try:
                url = f"https://pixabay.com/api/videos/?key={urllib.parse.quote(pixabay_key)}&q={urllib.parse.quote(q)}&per_page=15"
                req = urllib.request.Request(url, headers={"User-Agent": ua})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = json.loads(r.read().decode("utf-8"))
                for hit in data.get("hits", []):
                    if len(clips) >= count:
                        break
                    vid_id = f"pb_{hit.get('id')}"
                    if not hit.get("id") or vid_id in used_ids:
                        continue
                    if float(hit.get("duration") or 0) < 4.0:
                        continue
                    vids = hit.get("videos") or {}
                    link = (vids.get("large") or {}).get("url") or (vids.get("medium") or {}).get("url")
                    if not link:
                        continue
                    dest = out_dir / f"{vid_id}.mp4"
                    if _download_stock_mp4(str(link), dest, ua):
                        used_ids.add(vid_id)
                        clips.append(dest)
            except Exception:
                continue

    return clips


def fetch_free_stock_video(query: str, out_mp4: Path, orientation: str = "landscape", category: str = "") -> Optional[Path]:
    """Tier 2 (compat wrapper): Free HD stock footage via Pexels / Pixabay or zero-key NASA 4K API."""
    q = extract_clean_keywords(query, 4)
    ua = "Mozilla/5.0 (compatible; HIDO-VideoStudio/2026)"

    clips = fetch_stock_clips([q], 1, orientation, out_mp4.parent, set())
    if clips:
        try:
            shutil.move(str(clips[0]), str(out_mp4))
            return out_mp4
        except Exception:
            return clips[0]

    # Zero-key NASA 4K public-domain video API for science_discovery
    if category == "science_discovery":
        try:
            url = f"https://images-api.nasa.gov/search?q={urllib.parse.quote(q)}&media_type=video&page_size=3"
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
            for item in ((data.get("collection") or {}).get("items") or [])[:2]:
                href = item.get("href", "")
                if not href:
                    continue
                with urllib.request.urlopen(urllib.request.Request(href, headers={"User-Agent": ua}), timeout=12) as ar:
                    assets = json.loads(ar.read().decode("utf-8"))
                mp4s = [a for a in assets if isinstance(a, str) and a.lower().endswith("~medium.mp4")] or [a for a in assets if isinstance(a, str) and a.lower().endswith(".mp4")]
                if mp4s and _download_stock_mp4(mp4s[0], out_mp4, ua):
                    return out_mp4
        except Exception:
            pass

    return None


def _resolve_bold_font() -> Optional[str]:
    for cand in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if os.path.isfile(cand):
            return cand
    return None


def _escape_ffmpeg_filter_path(path_str: str) -> str:
    return path_str.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _build_shot_durations(total_dur: float, seed: int) -> List[float]:
    """Split a scene duration into 2..6 rhythmic shots (~2.4-3.8s each) summing exactly to total_dur."""
    rng = random.Random(seed)
    n_shots = max(2, min(6, int(math.ceil(total_dur / 3.2))))
    if total_dur < 5.0:
        n_shots = 2
    weights = [rng.uniform(2.4, 3.8) for _ in range(n_shots)]
    s = sum(weights)
    durs = [round(total_dur * (w / s), 2) for w in weights]
    diff = round(total_dur - sum(durs), 2)
    durs[-1] = round(max(1.5, durs[-1] + diff), 2)
    return durs


def _build_cinematic_shot_vf(width: int, height: int, shot_dur: float, shot_idx: int, is_long_16_9: bool) -> str:
    """Slow camera drift + teal/orange grade + vignette + optional 2.35:1 letterbox + clean fades."""
    sw = int(round(width * 1.12 / 2)) * 2
    sh = int(round(height * 1.12 / 2)) * 2
    mode = shot_idx % 3
    if mode == 0:
        crop_expr = f"crop={width}:{height}:x='(iw-{width})/2 + (iw-{width})/2*sin(t*0.35)':y='(ih-{height})/2'"
    elif mode == 1:
        crop_expr = f"crop={width}:{height}:x='(iw-{width})/2 - (iw-{width})/2*sin(t*0.35)':y='(ih-{height})/2'"
    else:
        crop_expr = f"crop={width}:{height}:x='(iw-{width})/2':y='(ih-{height})/2 + (ih-{height})/2*sin(t*0.30)'"

    parts = [
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase",
        crop_expr,
        "fps=30",
        "eq=contrast=1.08:saturation=0.92:brightness=-0.02",
        "colorbalance=rs=-0.04:bs=0.05:rh=0.04:bh=-0.03",
        "vignette=PI/5",
    ]
    if is_long_16_9:
        parts.append("drawbox=x=0:y=0:w=iw:h=ih*0.12:color=black:t=fill")
        parts.append("drawbox=x=0:y=ih*0.88:w=iw:h=ih*0.12:color=black:t=fill")
    fade_out_st = max(0.3, shot_dur - 0.25)
    parts.append(f"fade=t=in:st=0:d=0.25,fade=t=out:st={fade_out_st:.2f}:d=0.25")
    parts.append("format=yuv420p")
    return ",".join(parts)


def _build_text_overlay_vf(
    text: str,
    is_title_card: bool,
    width: int,
    height: int,
    tmp_path: Path,
    scene_idx: int,
    font_path: Optional[str],
    is_long_16_9: bool,
) -> Optional[str]:
    """Build a safe drawtext overlay using textfile= (no quoting injection)."""
    clean = " ".join((text or "").strip().split())
    if not clean or not font_path:
        return None
    if is_title_card:
        # Wrap long titles to 2 lines cleanly
        words = clean.split()
        if len(words) > 4:
            mid = len(words) // 2
            clean = " ".join(words[:mid]) + "\n" + " ".join(words[mid:])
        font_sz = max(32, int(round(height * (0.052 if width > height else 0.034))))
        txt_file = tmp_path / f"overlay_title_{scene_idx:02d}.txt"
        txt_file.write_text(clean, encoding="utf-8", newline="\n")
        esc_font = _escape_ffmpeg_filter_path(font_path)
        esc_txt = _escape_ffmpeg_filter_path(str(txt_file))
        alpha_expr = "if(lt(t,0.4),t/0.4,if(lt(t,2.0),1,if(lt(t,2.5),(2.5-t)/0.5,0)))"
        return (
            f"drawtext=fontfile='{esc_font}':textfile='{esc_txt}':reload=0:"
            f"fontsize={font_sz}:fontcolor=white:line_spacing=10:"
            f"box=1:boxcolor=black@0.48:boxborderw=22:"
            f"x=(w-text_w)/2:y=(h-text_h)/2:alpha='{alpha_expr}'"
        )
    # Lower-third key phrase: first <=6 words
    phrase = " ".join(clean.split()[:6])
    font_sz = max(24, int(round(height * (0.034 if width > height else 0.024))))
    txt_file = tmp_path / f"overlay_lt_{scene_idx:02d}.txt"
    txt_file.write_text(phrase, encoding="utf-8")
    esc_font = _escape_ffmpeg_filter_path(font_path)
    esc_txt = _escape_ffmpeg_filter_path(str(txt_file))
    y_pos = "h*0.79-text_h" if is_long_16_9 else "h*0.84-text_h"
    x_pos = "if(lt(t,0.35),w*0.04-(1-t/0.35)*60,w*0.04)"
    alpha_expr = "if(lt(t,0.35),t/0.35,if(lt(t,2.1),1,if(lt(t,2.5),(2.5-t)/0.4,0)))"
    return (
        f"drawtext=fontfile='{esc_font}':textfile='{esc_txt}':reload=0:"
        f"fontsize={font_sz}:fontcolor=white:"
        f"box=1:boxcolor=0x0f172a@0.72:boxborderw=14:"
        f"x='{x_pos}':y={y_pos}:alpha='{alpha_expr}'"
    )


_GEMINI_IMAGE_QUOTA_EXHAUSTED = False


def _extract_gemini_image_b64(body: Dict[str, Any]) -> Optional[str]:
    """Extract base64 image data from a Gemini Interactions API REST response."""
    oi = body.get("output_image")
    if isinstance(oi, dict) and oi.get("data"):
        return str(oi["data"])
    for step in (body.get("steps") or []):
        if not isinstance(step, dict):
            continue
        for item in (step.get("content") or step.get("outputs") or []):
            if isinstance(item, dict) and item.get("type") == "image" and item.get("data"):
                return str(item["data"])
    for item in (body.get("outputs") or []):
        if isinstance(item, dict) and item.get("type") == "image" and item.get("data"):
            return str(item["data"])
    return None


def fetch_gemini_scene_image(
    prompt: str,
    out_jpg: Path,
    width: int,
    height: int,
    prev_interaction_id: Optional[str] = None,
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Generate bespoke, watermark-free, character-consistent 3D cartoon or cinematic imagery
    using direct fast-fail REST calls to Gemini Interactions API
    (gemini-nano-banana-2.1 -> gemini-3.1-flash-lite-image).
    Skips immediately in 0 ms for the rest of the session if Free Tier returns limit: 0 (HTTP 429).
    Automatically activates the moment Paid Tier is enabled on Google AI Studio.
    """
    global _GEMINI_IMAGE_QUOTA_EXHAUSTED
    if _GEMINI_IMAGE_QUOTA_EXHAUSTED:
        return False, None, None

    _load_local_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False, None, None

    aspect = "9:16" if height > width else "16:9"
    preferred = os.getenv("GEMINI_IMAGE_MODEL", "gemini-nano-banana-2.1").strip() or "gemini-nano-banana-2.1"
    models = [preferred]
    for m in ("gemini-nano-banana-2.1", "gemini-3.1-flash-lite-image"):
        if m not in models:
            models.append(m)

    url = f"https://generativelanguage.googleapis.com/v1beta/interactions?key={urllib.parse.quote(api_key)}"
    rate_limited_models = 0

    for model_name in models:
        attempts = [prev_interaction_id, None] if prev_interaction_id else [None]
        for pid in attempts:
            payload: Dict[str, Any] = {
                "model": model_name,
                "input": prompt,
                "response_format": {
                    "type": "image",
                    "aspect_ratio": aspect,
                    "image_size": "1K",
                },
            }
            if pid:
                payload["previous_interaction_id"] = pid
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                    "Api-Revision": "2026-05-20",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=35) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                img_b64 = _extract_gemini_image_b64(body)
                if img_b64:
                    raw = base64.b64decode(img_b64)
                    if HAS_PIL:
                        img = Image.open(BytesIO(raw))
                        img.verify()
                        img = Image.open(BytesIO(raw)).convert("RGB")
                        img.save(str(out_jpg), format="JPEG", quality=94)
                    else:
                        out_jpg.write_bytes(raw)
                    if out_jpg.is_file() and out_jpg.stat().st_size > 15000:
                        return True, body.get("id"), model_name
            except urllib.error.HTTPError as he:
                err_txt = ""
                try:
                    err_txt = he.read().decode("utf-8", "replace")[:300]
                except Exception:
                    pass
                print(f"[gemini_image] model={model_name} HTTP {he.code}: {err_txt}", flush=True)
                if he.code in (403, 429):
                    rate_limited_models += 1
                    if "limit: 0" in err_txt or "Free Tier" in err_txt:
                        _GEMINI_IMAGE_QUOTA_EXHAUSTED = True
                        return False, None, None
                    break
            except Exception as exc:
                print(f"[gemini_image] model={model_name} err={type(exc).__name__}: {str(exc)[:200]}", flush=True)
                break

    if rate_limited_models >= len(models):
        _GEMINI_IMAGE_QUOTA_EXHAUSTED = True
    return False, None, None


def fetch_ai_scene_image(prompt: str, out_jpg: Path, width: int, height: int, seed: int) -> bool:
    """
    Tier 3: Generate bespoke FREE AI 3D cartoon / cinematic illustration via Pollinations.ai Flux.
    Uses polite retry backoff so anonymous rate limits never drop scenes to flat fallback plates,
    and cleanly trims the bottom 7% strip so the output frame is 100% organic and watermark-free.
    """
    clean_prompt = " ".join(prompt.strip().split())[:720]
    url = (
        f"https://image.pollinations.ai/prompt/{urllib.parse.quote(clean_prompt)}"
        f"?width={width}&height={height}&nologo=true&seed={seed}&model=flux"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})

    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
            if len(raw) < 15000:
                time.sleep(8.0 + attempt * 4.0)
                continue
            if HAS_PIL:
                img = Image.open(BytesIO(raw))
                img.verify()
                img = Image.open(BytesIO(raw)).convert("RGB")
                # Trim bottom 7% to cleanly remove any provider corner watermark
                w, h = img.size
                trim_h = int(h * 0.93)
                if trim_h > 200:
                    img = img.crop((0, 0, w, trim_h))
                img.save(str(out_jpg), format="JPEG", quality=93)
            else:
                out_jpg.write_bytes(raw)
            return out_jpg.is_file() and out_jpg.stat().st_size > 15000
        except urllib.error.HTTPError as he:
            wait_s = 14.0 + attempt * 6.0 if he.code == 429 else 5.0 + attempt * 3.0
            time.sleep(wait_s)
        except Exception:
            time.sleep(6.0 + attempt * 4.0)
    return False


def wrap_text_pil(text: str, font: Any, max_width: int, draw: Any, max_lines: int = 3) -> List[str]:
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if cur and (bbox[2] - bbox[0]) > max_width:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
        else:
            cur = test
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def overlay_minimal_cinema_caption(
    base_image_path: Path,
    out_png: Path,
    width: int,
    height: int,
    scene_idx: int,
    total_scenes: int,
    narration: str,
    pal: Dict[str, Any],
    show_subtitles: bool = True,
) -> None:
    """
    100% Organic Full-Screen Cinema Frame:
      - ZERO top-left brand/AI badges or scene counters
      - ZERO bordered dark pill boxes covering the artwork
      - Optional clean cinema-style white Turkish subtitles over a subtle bottom vignette
    """
    img = Image.open(str(base_image_path)).convert("RGBA")
    # Center-crop & resize cleanly to exact canvas dimensions
    src_w, src_h = img.size
    target_ratio = width / max(1, height)
    src_ratio = src_w / max(1, src_h)
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    img = img.resize((width, height), Image.Resampling.LANCZOS)

    if show_subtitles and narration.strip():
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")
        is_vert = height > width

        # Soft smooth bottom gradient vignette (height * 0.80 -> height, alpha 0 -> 135)
        vig_start = int(height * 0.80)
        vig_span = max(1, height - vig_start)
        for y in range(vig_start, height):
            ratio = (y - vig_start) / vig_span
            alpha = int(135 * (ratio ** 1.4))
            draw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

        font_bold = find_ttf_font(True)
        font_reg = find_ttf_font(False)
        fs_cap = max(22, int(width * (0.038 if is_vert else 0.026)))
        f_cap = ImageFont.truetype(font_bold or font_reg, fs_cap) if (font_bold or font_reg) else ImageFont.load_default()

        max_tw = int(width * 0.86)
        lines = wrap_text_pil(narration.strip(), f_cap, max_tw, draw, max_lines=3 if is_vert else 2)
        line_h = int(fs_cap * 1.32)
        total_h = len(lines) * line_h
        ty = height - total_h - int(height * 0.045)
        for ln in lines:
            lb = draw.textbbox((0, 0), ln, font=f_cap)
            lx = (width - (lb[2] - lb[0])) // 2
            draw.text(
                (lx, ty),
                ln,
                font=f_cap,
                fill=(255, 255, 255, 255),
                stroke_width=3,
                stroke_fill=(0, 0, 0, 220),
            )
            ty += line_h

        img = Image.alpha_composite(img, overlay)

    img.convert("RGB").save(str(out_png), format="PNG")


def render_procedural_fallback_plate(
    out_png: Path,
    width: int,
    height: int,
    scene_idx: int,
    total_scenes: int,
    title: str,
    narration: str,
    pal: Dict[str, Any],
    show_subtitles: bool = True,
) -> None:
    """Tier 4: Offline procedural gradient artwork used ONLY if AI image generation & network are unreachable."""
    rng = random.Random(scene_idx * 997 + len(title))
    bg_a, bg_b = (pal["bg_a"], pal["bg_b"]) if scene_idx % 2 == 1 else (pal["bg_b"], pal["bg_a"])
    acc, acc2 = pal["accent"], pal["accent2"]
    im = Image.new("RGBA", (width, height), (*bg_a, 255))
    draw = ImageDraw.Draw(im, "RGBA")
    for y in range(0, height, 6):
        t = y / max(1, height)
        draw.rectangle([(0, y), (width, y + 6)], fill=(int(bg_a[0] + (bg_b[0] - bg_a[0]) * t), int(bg_a[1] + (bg_b[1] - bg_a[1]) * t), int(bg_a[2] + (bg_b[2] - bg_a[2]) * t), 255))
    for i in range(5):
        cx, cy = rng.randint(int(width * 0.1), int(width * 0.9)), rng.randint(int(height * 0.2), int(height * 0.7))
        rad = rng.randint(90, 220)
        draw.ellipse([(cx - rad, cy - rad), (cx + rad, cy + rad)], fill=(*(acc if i % 2 == 0 else acc2), 45))
    tmp_raw = out_png.with_suffix(".raw.png")
    im.convert("RGB").save(str(tmp_raw), format="PNG")
    overlay_minimal_cinema_caption(tmp_raw, out_png, width, height, scene_idx, total_scenes, narration or title, pal, show_subtitles=show_subtitles)
    try:
        tmp_raw.unlink()
    except Exception:
        pass


def fmt_ts(sec: float, sep: str) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = min(999, int(round((sec - int(sec)) * 1000)))
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def build_scene_ai_prompt(sc: Dict[str, Any], pal: Dict[str, Any], title: str) -> str:
    vp = str(sc.get("visual_prompt") or "").strip()
    art_style = pal.get("art_style", "cinematic 3D illustration, ultra detailed, no text, no watermark")
    # Prefer English scene descriptions directly; otherwise wrap with category art style
    if vp and len(vp) > 15:
        if "no text" in vp.lower() or "3d" in vp.lower() or "photorealistic" in vp.lower():
            return vp
        return f"{vp}, {art_style}"
    return f"Story scene inspired by {title}: {art_style}"


def render_manifest_to_mp4(manifest: Dict[str, Any], output_dir: Path) -> Dict[str, Any]:
    """
    Broadcast-Grade v2 Pipeline:
      1. Natural Turkish/Multilingual Neural Voiceover (edge-tts) per scene -> exact duration.
      2. 4-Tier Real Visual Acquisition (local video -> stock HD video -> free AI 3D cartoon/cinema art -> offline fallback).
      3. Fast smooth FFmpeg Ken Burns zoompan motion + fade transitions.
      4. Original royalty-free cheerful xylophone/marimba melody (kids/cartoon) or harmonic cinematic bed ducked under voice.
      5. Speech-timed SRT & VTT + embedded mov_text + ffprobe A/V sync & decode verification.
    """
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg veya ffprobe sistem PATH içinde bulunamadı.")

    output_dir.mkdir(parents=True, exist_ok=True)
    uid = str(manifest.get("production_uid") or f"HMF-{manifest.get('project_id', 0)}")
    category = str(manifest.get("category") or "nature_documentary")
    pal = CATEGORY_PALETTES.get(category, CATEGORY_PALETTES["nature_documentary"])

    lang_raw = str(manifest.get("language") or "tr").lower()[:2]
    voice = str(manifest.get("voice_override") or (pal["voice_tr"] if lang_raw == "tr" else LANG_VOICES.get(lang_raw, pal["voice_tr"])))

    res = manifest.get("resolution") or {"width": 1920, "height": 1080}
    width = int(res.get("width", 1920))
    height = int(res.get("height", 1080))
    is_vert = height > width
    gen_w, gen_h = (720, 1280) if is_vert else (1280, 720)
    scenes = manifest.get("scenes") or []
    if not scenes:
        raise ValueError("Manifest en az 1 sahne içermelidir.")

    title = str(manifest.get("title") or uid)
    show_subtitles = bool(manifest.get("burn_subtitles", True))
    base_seed = abs(hash(manifest.get("character_seed_key") or category)) % 50000 + 100
    out_mp4 = output_dir / f"{uid}.mp4"
    out_srt = output_dir / f"{uid}.srt"
    out_vtt = output_dir / f"{uid}.vtt"

    gemini_visuals_count = 0
    ai_visuals_count = 0
    stock_videos_count = 0
    stock_shots_count = 0
    title_overlays = 0
    hosting_audio_count = 0
    hosting_clip_count = 0
    fallback_count = 0
    used_stock_ids: set = set()
    bold_font = _resolve_bold_font()
    is_long_16_9 = (width > height and str(manifest.get("format") or "long_16_9") in ("long_16_9", "doc_4k"))
    prev_interaction_id: Optional[str] = None
    gemini_models_used: List[str] = []

    with tempfile.TemporaryDirectory(prefix=f"hido_v2_{uid}_") as tmp:
        tmp_path = Path(tmp)
        scene_clips: List[Path] = []
        srt_lines: List[str] = []
        vtt_lines: List[str] = ["WEBVTT", ""]
        cursor = 0.0
        any_neural_speech = False

        for idx, sc in enumerate(scenes, start=1):
            narration = str(sc.get("narration_text") or "").strip()
            fallback_dur = max(4.5, min(15.0, float(sc.get("duration_sec", 6.0))))

            # 1. Per-scene Natural Neural Speech Audio
            sc_audio = tmp_path / f"scene_{idx:02d}_voice.mp3"
            explicit_sc_audio = sc.get("audio_path")
            if (not explicit_sc_audio or not os.path.isfile(explicit_sc_audio)) and sc.get("audio_url"):
                dl_audio = fetch_remote_asset(str(sc.get("audio_url")), tmp_path / f"scene_{idx:02d}_host_voice.mp3", "audio")
                if dl_audio:
                    explicit_sc_audio = str(dl_audio)
                    hosting_audio_count += 1
            has_sc_audio = False
            if explicit_sc_audio and os.path.isfile(explicit_sc_audio):
                sc_audio = Path(explicit_sc_audio)
                has_sc_audio = True
                any_neural_speech = True
            elif synthesize_neural_tts_scene(narration, sc_audio, voice):
                has_sc_audio = True
                any_neural_speech = True

            dur = round(max(4.5, probe_duration(sc_audio, ffprobe) + 0.75), 2) if has_sc_audio else fallback_dur

            srt_lines += [str(idx), f"{fmt_ts(cursor, ',')} --> {fmt_ts(cursor + dur - 0.12, ',')}", narration or title, ""]
            vtt_lines += [f"{fmt_ts(cursor, '.')} --> {fmt_ts(cursor + dur - 0.12, '.')}", narration or title, ""]
            cursor += dur

            # 2. Cinematic Multi-Shot Visual Acquisition
            clip_path = tmp_path / f"scene_{idx:02d}.mp4"
            src_video = sc.get("video_path")
            src_image = sc.get("image_path")
            if (not src_video or not os.path.isfile(src_video)) and sc.get("video_url"):
                dl_video = fetch_remote_asset(str(sc.get("video_url")), tmp_path / f"scene_{idx:02d}_host_clip.mp4", "video")
                if dl_video:
                    src_video = str(dl_video)
                    hosting_clip_count += 1
            if (not src_image or not os.path.isfile(src_image)) and sc.get("image_url"):
                dl_img = fetch_remote_asset(str(sc.get("image_url")), tmp_path / f"scene_{idx:02d}_host_img.png", "image")
                if dl_img:
                    src_image = str(dl_img)

            shot_durs = _build_shot_durations(dur, base_seed + idx * 17)
            use_video_path: Optional[Path] = Path(src_video) if (src_video and os.path.isfile(src_video)) else None
            stock_clips: List[Path] = []
            if not use_video_path and category not in ("cartoon_tech", "kids_education"):
                orient = "portrait" if is_vert else "landscape"
                queries = build_stock_queries(sc, category, title, idx)
                stock_clips = fetch_stock_clips(queries, len(shot_durs), orient, tmp_path / "stock_pool", used_stock_ids)
                if not stock_clips and category == "science_discovery":
                    nasa_one = fetch_free_stock_video(str(sc.get("visual_prompt") or title), tmp_path / f"scene_{idx:02d}_nasa.mp4", orient, category)
                    if nasa_one:
                        stock_clips = [nasa_one]
                if stock_clips:
                    stock_videos_count += len(stock_clips)

            multi_shot_video: Optional[Path] = None
            overlay_vf: Optional[str] = None

            if stock_clips:
                shot_files: List[Path] = []
                rng = random.Random(base_seed + idx * 31)
                for s_i, s_dur in enumerate(shot_durs):
                    src_c = stock_clips[s_i % len(stock_clips)]
                    try:
                        c_dur = probe_duration(src_c, ffprobe)
                    except Exception:
                        c_dur = s_dur
                    max_off = max(0.0, c_dur - s_dur - 0.2)
                    off = round(rng.uniform(0.0, max_off), 2) if max_off > 0.1 else 0.0
                    shot_vf = _build_cinematic_shot_vf(width, height, s_dur, s_i + idx, is_long_16_9)
                    shot_out = tmp_path / f"scene_{idx:02d}_shot_{s_i:02d}.mp4"
                    s_cmd = [
                        ffmpeg, "-y",
                        "-stream_loop", "-1", "-ss", f"{off:.2f}", "-t", f"{s_dur:.2f}",
                        "-i", str(src_c),
                        "-an", "-vf", shot_vf,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
                        str(shot_out),
                    ]
                    sp = subprocess.run(s_cmd, capture_output=True, text=True, timeout=120)
                    if sp.returncode != 0:
                        raise RuntimeError(f"FFmpeg stok shot #{idx}.{s_i} hatası: {sp.stderr[-250:]}")
                    shot_files.append(shot_out)
                    stock_shots_count += 1

                s_cat_txt = tmp_path / f"scene_{idx:02d}_shots.txt"
                s_cat_txt.write_text("\n".join(f"file '{str(sf).replace(chr(92), '/')}'" for sf in shot_files), encoding="utf-8")
                multi_shot_video = tmp_path / f"scene_{idx:02d}_multi.mp4"
                sc_p = subprocess.run(
                    [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(s_cat_txt), "-c", "copy", str(multi_shot_video)],
                    capture_output=True, text=True, timeout=90,
                )
                if sc_p.returncode != 0:
                    raise RuntimeError(f"FFmpeg sahne #{idx} shot concat hatası: {sc_p.stderr[-250:]}")
                if not show_subtitles:
                    overlay_vf = _build_text_overlay_vf(
                        title if idx == 1 else narration, idx == 1, width, height, tmp_path, idx, bold_font, is_long_16_9
                    )
                    if overlay_vf:
                        title_overlays += 1

            if multi_shot_video:
                vid_input = ["-i", str(multi_shot_video)]
                vf = overlay_vf if overlay_vf else "format=yuv420p"
            elif use_video_path:
                vid_input = ["-stream_loop", "-1", "-i", str(use_video_path)]
                vf = _build_cinematic_shot_vf(width, height, dur, idx, is_long_16_9)
                if not show_subtitles:
                    ov = _build_text_overlay_vf(
                        title if idx == 1 else narration, idx == 1, width, height, tmp_path, idx, bold_font, is_long_16_9
                    )
                    if ov:
                        vf = f"{vf},{ov}"
                        title_overlays += 1
            else:
                # Image fallback (multi-angle Pollinations shots when keyless, single image if src_image/Gemini)
                raw_img = tmp_path / f"scene_{idx:02d}_raw.jpg"
                plate_png = tmp_path / f"scene_{idx:02d}_plate.png"
                angle_plates: List[Path] = []

                if src_image and os.path.isfile(src_image):
                    raw_img = Path(src_image)
                    ai_visuals_count += 1
                    overlay_minimal_cinema_caption(raw_img, plate_png, gen_w, gen_h, idx, len(scenes), narration, pal, show_subtitles=show_subtitles)
                    angle_plates = [plate_png]
                else:
                    ai_prompt = build_scene_ai_prompt(sc, pal, title)
                    gem_prompt = ai_prompt
                    if prev_interaction_id and category in ("kids_education", "cartoon_tech"):
                        gem_prompt = (
                            "Keep the exact same adorable 3D red fox cub explorer Kiko wearing the turquoise scarf "
                            "and tiny wooden backpack from the previous image (same face, fur, eyes, outfit). "
                            f"New scene: {ai_prompt}"
                        )
                    gem_ok, new_pid, gem_model = fetch_gemini_scene_image(
                        gem_prompt, raw_img, gen_w, gen_h, prev_interaction_id=prev_interaction_id
                    )
                    if gem_ok:
                        gemini_visuals_count += 1
                        ai_visuals_count += 1
                        if new_pid:
                            prev_interaction_id = new_pid
                        if gem_model and gem_model not in gemini_models_used:
                            gemini_models_used.append(gem_model)
                        overlay_minimal_cinema_caption(raw_img, plate_png, gen_w, gen_h, idx, len(scenes), narration, pal, show_subtitles=show_subtitles)
                        angle_plates = [plate_png]
                    else:
                        variants = ["wide establishing shot", "close-up detail", "low angle"]
                        for v_i, var in enumerate(variants):
                            if idx > 1 or v_i > 0:
                                time.sleep(3.0)
                            v_raw = tmp_path / f"scene_{idx:02d}_v{v_i}.jpg"
                            v_plate = tmp_path / f"scene_{idx:02d}_v{v_i}.png"
                            if fetch_ai_scene_image(f"{ai_prompt}, {var}", v_raw, gen_w, gen_h, seed=base_seed + idx * 10 + v_i):
                                ai_visuals_count += 1
                                overlay_minimal_cinema_caption(v_raw, v_plate, gen_w, gen_h, idx, len(scenes), narration, pal, show_subtitles=show_subtitles)
                                angle_plates.append(v_plate)
                        if not angle_plates:
                            fallback_count += 1
                            render_procedural_fallback_plate(plate_png, gen_w, gen_h, idx, len(scenes), title, narration, pal, show_subtitles=show_subtitles)
                            angle_plates = [plate_png]

                if len(angle_plates) > 1:
                    img_shots: List[Path] = []
                    per_dur = round(dur / len(angle_plates), 2)
                    for a_i, ap in enumerate(angle_plates):
                        ad = per_dur if a_i < len(angle_plates) - 1 else round(max(1.5, dur - per_dur * (len(angle_plates) - 1)), 2)
                        fr = max(30, int(round(ad * 30)))
                        mm = (idx + a_i) % 4
                        if mm == 1:
                            zp_s = f"zoompan=z='min(zoom+0.0008,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s={gen_w}x{gen_h}:fps=30"
                        elif mm == 2:
                            zp_s = f"zoompan=z='1.08':x='(iw-iw/zoom)*(on/{fr})':y='ih/2-(ih/zoom/2)':d={fr}:s={gen_w}x{gen_h}:fps=30"
                        elif mm == 3:
                            zp_s = f"zoompan=z='if(lte(on,1),1.10,max(1.00,zoom-0.0008))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s={gen_w}x{gen_h}:fps=30"
                        else:
                            zp_s = f"zoompan=z='1.08':x='(iw-iw/zoom)*(1-on/{fr})':y='ih/2-(ih/zoom/2)':d={fr}:s={gen_w}x{gen_h}:fps=30"
                        grade = "eq=contrast=1.08:saturation=0.92:brightness=-0.02,colorbalance=rs=-0.04:bs=0.05:rh=0.04:bh=-0.03,vignette=PI/5"
                        lbox = ",drawbox=x=0:y=0:w=iw:h=ih*0.12:color=black:t=fill,drawbox=x=0:y=ih*0.88:w=iw:h=ih*0.12:color=black:t=fill" if is_long_16_9 else ""
                        s_vf = f"{zp_s},scale={width}:{height}:flags=lanczos,{grade}{lbox},fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.3, ad-0.25):.2f}:d=0.25,format=yuv420p"
                        s_out = tmp_path / f"scene_{idx:02d}_ang_{a_i}.mp4"
                        ap_proc = subprocess.run([
                            ffmpeg, "-y", "-i", str(ap),
                            "-t", f"{ad:.2f}",
                            "-an", "-vf", s_vf,
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
                            str(s_out),
                        ], capture_output=True, text=True, timeout=120)
                        if ap_proc.returncode != 0:
                            raise RuntimeError(f"FFmpeg açı shot #{idx}.{a_i} hatası: {ap_proc.stderr[-250:]}")
                        img_shots.append(s_out)
                    a_cat = tmp_path / f"scene_{idx:02d}_ang.txt"
                    a_cat.write_text("\n".join(f"file '{str(x).replace(chr(92), '/')}'" for x in img_shots), encoding="utf-8")
                    ang_multi = tmp_path / f"scene_{idx:02d}_ang_multi.mp4"
                    subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(a_cat), "-c", "copy", str(ang_multi)], capture_output=True, text=True, timeout=90, check=True)
                    vid_input = ["-i", str(ang_multi)]
                    if not show_subtitles:
                        ov = _build_text_overlay_vf(title if idx == 1 else narration, idx == 1, width, height, tmp_path, idx, bold_font, is_long_16_9)
                        if ov:
                            vf = ov
                            title_overlays += 1
                        else:
                            vf = "format=yuv420p"
                    else:
                        vf = "format=yuv420p"
                else:
                    frames = max(30, int(round(dur * 30)))
                    motion_mode = idx % 4
                    if motion_mode == 1:
                        zp = f"zoompan=z='min(zoom+0.00055,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={gen_w}x{gen_h}:fps=30"
                    elif motion_mode == 2:
                        zp = f"zoompan=z='1.06':x='(iw-iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={gen_w}x{gen_h}:fps=30"
                    elif motion_mode == 3:
                        zp = f"zoompan=z='if(lte(on,1),1.08,max(1.00,zoom-0.00055))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={gen_w}x{gen_h}:fps=30"
                    else:
                        zp = f"zoompan=z='1.06':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={gen_w}x{gen_h}:fps=30"
                    vid_input = ["-loop", "1", "-i", str(angle_plates[0])]
                    vf = f"{zp},scale={width}:{height}:flags=lanczos,fade=t=in:st=0:d=0.4,fade=t=out:st={max(0.5, dur-0.4):.2f}:d=0.4,format=yuv420p"

            if has_sc_audio:
                cmd = [
                    ffmpeg, "-y", *vid_input, "-i", str(sc_audio),
                    "-t", f"{dur:.2f}",
                    "-vf", vf,
                    "-af", f"aresample=48000,adelay=250|250,apad=whole_dur={dur:.2f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    str(clip_path),
                ]
            else:
                cmd = [
                    ffmpeg, "-y", *vid_input, "-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=48000:d={dur:.2f}",
                    "-t", f"{dur:.2f}",
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    str(clip_path),
                ]

            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg sahne #{idx} render hatası: {proc.stderr[-300:]}")
            scene_clips.append(clip_path)

        # 3. Concat all scenes
        concat_list = tmp_path / "concat.txt"
        concat_list.write_text("\n".join(f"file '{str(c).replace(chr(92), '/')}'" for c in scene_clips), encoding="utf-8")
        combined_av = tmp_path / "combined_av.mp4"
        proc_cat = subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(combined_av)],
            capture_output=True, text=True, timeout=120,
        )
        if proc_cat.returncode != 0:
            raise RuntimeError(f"FFmpeg concat hatası: {proc_cat.stderr[-300:]}")

        # 4. Write exact speech-timed SRT & VTT
        out_srt.write_text("\n".join(srt_lines), encoding="utf-8")
        out_vtt.write_text("\n".join(vtt_lines), encoding="utf-8")

        # 5. Mix cheerful kids melody / cinematic pad + neural narration + soft mov_text subtitles
        total_dur = probe_duration(combined_av, ffprobe)
        music_wav = tmp_path / "music.wav"
        musical_mode = pal.get("musical_mode", "cinematic")
        generate_music_bed_wav(music_wav, total_dur, musical_mode, pal["chord_hz"])

        music_vol = "0.22" if (musical_mode == "cheerful_kids" and any_neural_speech) else ("0.16" if any_neural_speech else "0.55")
        mux_cmd = [
            ffmpeg, "-y",
            "-i", str(combined_av),
            "-i", str(music_wav),
            "-i", str(out_srt),
            "-filter_complex", f"[0:a]volume=1.15[vox];[1:a]volume={music_vol}[bg];[vox][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v:0", "-map", "[aout]", "-map", "2:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-c:s", "mov_text", "-metadata:s:s:0", f"language={'tur' if lang_raw == 'tr' else lang_raw}",
            "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ]
        proc_mux = subprocess.run(mux_cmd, capture_output=True, text=True, timeout=180)
        if proc_mux.returncode != 0:
            raise RuntimeError(f"FFmpeg final mux hatası: {proc_mux.stderr[-300:]}")

    probe = verify_rendered_mp4(out_mp4, ffmpeg, ffprobe)
    probe.update({
        "file_path": str(out_mp4),
        "srt_path": str(out_srt),
        "vtt_path": str(out_vtt),
        "speech_mixed": any_neural_speech,
        "voice_used": voice if any_neural_speech else "music_only",
        "musical_mode": musical_mode,
        "gemini_visuals_count": gemini_visuals_count,
        "gemini_models_used": gemini_models_used,
        "ai_visuals_count": ai_visuals_count,
        "stock_videos_count": stock_videos_count,
        "stock_shots_count": stock_shots_count,
        "title_overlays": title_overlays,
        "hosting_audio_count": hosting_audio_count,
        "hosting_clip_count": hosting_clip_count,
        "fallback_count": fallback_count,
    })
    return probe


class _SameHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block redirects that downgrade HTTPS or leave the expected hosting domain."""

    def __init__(self, allowed_host: str):
        super().__init__()
        self.allowed_host = allowed_host.lower()

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme.lower() != "https" or (parsed.hostname or "").lower() != self.allowed_host:
            raise urllib.error.HTTPError(newurl, 403, "Blocked cross-host redirect", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_magic(head: bytes, kind: str) -> bool:
    if kind == "video":
        return len(head) >= 8 and head[4:8] == b"ftyp"
    if kind == "image":
        if head.startswith(b"\xff\xd8\xff"):
            return True
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return True
        if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return True
        return False
    if kind == "audio":
        if head.startswith(b"ID3"):
            return True
        if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
            return True
        return False
    return False


def fetch_remote_asset(url: str, dest: Path, kind: str) -> Optional[Path]:
    """Safely download a hosting-hosted media asset (HTTPS, same-host, size & magic checked)."""
    if not url or not isinstance(url, str):
        return None
    caps = {"video": 60 * 1024 * 1024, "image": 10 * 1024 * 1024, "audio": 20 * 1024 * 1024}
    max_bytes = caps.get(kind)
    if max_bytes is None:
        return None

    base_host = (urllib.parse.urlparse(os.getenv("HIDO_BASE_URL", "https://hido.com.tr")).hostname or "hido.com.tr").lower()
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() != "https" or (parsed.hostname or "").lower() != base_host:
        return None

    opener = urllib.request.build_opener(_SameHostRedirectHandler(base_host))
    req = urllib.request.Request(url.strip(), headers={"User-Agent": "HIDO-Cloud-Worker/1.0"})
    written = 0
    head = b""
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with opener.open(req, timeout=60) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            with open(dest, "wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    if len(head) < 32:
                        head += chunk[: 32 - len(head)]
                        if len(head) >= 12 and not _check_magic(head, kind):
                            fh.close()
                            dest.unlink(missing_ok=True)
                            return None
                    written += len(chunk)
                    if written > max_bytes:
                        fh.close()
                        dest.unlink(missing_ok=True)
                        return None
                    fh.write(chunk)
        if written == 0 or not _check_magic(head, kind):
            dest.unlink(missing_ok=True)
            return None
        return dest
    except Exception:
        try:
            dest.unlink(missing_ok=True)
        except Exception:
            pass
        return None


def verify_rendered_mp4(mp4_path: Path, ffmpeg: str, ffprobe: str) -> Dict[str, Any]:
    if not mp4_path.is_file() or mp4_path.stat().st_size < 10000:
        raise RuntimeError("Çıktı MP4 dosyası geçersiz veya çok küçük.")

    p = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(mp4_path)],
        capture_output=True, text=True, timeout=30,
    )
    if p.returncode != 0:
        raise RuntimeError("ffprobe analizi başarısız.")
    info = json.loads(p.stdout)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    s_stream = next((s for s in streams if s.get("codec_type") == "subtitle"), None)
    if not v_stream or not a_stream:
        raise RuntimeError("MP4 dosyasında video veya ses akışı eksik.")

    v_dur = float(v_stream.get("duration") or info.get("format", {}).get("duration") or 0)
    a_dur = float(a_stream.get("duration") or info.get("format", {}).get("duration") or 0)
    sync_delta = abs(v_dur - a_dur)
    dec = subprocess.run([ffmpeg, "-v", "error", "-i", str(mp4_path), "-f", "null", "-"], capture_output=True, text=True, timeout=60)
    decode_errors = dec.stderr.strip()

    return {
        "status": "rendered",
        "resolution": f"{v_stream.get('width')}x{v_stream.get('height')}",
        "codec": f"{v_stream.get('codec_name')}/{a_stream.get('codec_name')}",
        "duration_sec": round(v_dur, 2),
        "audio_duration_sec": round(a_dur, 2),
        "av_sync_delta_sec": round(sync_delta, 3),
        "audio_sync_verified": (sync_delta <= 0.6 and decode_errors == ""),
        "has_subtitle_track": s_stream is not None,
        "corrupted_frames_detected": decode_errors != "",
        "file_size_bytes": mp4_path.stat().st_size,
    }
