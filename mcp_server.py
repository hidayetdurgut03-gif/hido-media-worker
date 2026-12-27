"""
HİDO Video Studio — Free Zero-Cost MCP Server (stdio)
Exposes 6 real video, voice, cartoon artwork & queue worker tools to Antigravity / MCP clients:
  1. generate_cartoon_scene_image  — Pollinations Flux 3D cartoon/cinema artwork ($0, no watermark)
  2. search_free_stock_videos      — Pexels / Pixabay / NASA 4K public-domain footage
  3. generate_turkish_neural_voice — edge-tts Turkish/multilingual neural speech ($0, no API key)
  4. render_cartoon_episode        — Full FFmpeg organic episode (music + voice + Ken Burns + SRT/VTT + ffprobe)
  5. pull_and_render_hido_queue    — Run pull_worker.py --once to claim, render & upload next hido.com.tr job
  6. studio_health_check           — Verify ffmpeg, ffprobe, edge_tts, Pillow, mcp & .env status
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

WORKER_DIR = Path(__file__).resolve().parent
if str(WORKER_DIR) not in sys.path:
    sys.path.insert(0, str(WORKER_DIR))

try:
    from mcp.server.mcpserver import MCPServer as FastMCP  # type: ignore  # mcp >= 2.0
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore  # mcp 1.x

import renderer  # noqa: E402

mcp = FastMCP("hido-video-studio")


@mcp.tool()
def generate_cartoon_scene_image(
    prompt: str,
    output_path: str,
    width: int = 1280,
    height: int = 720,
    seed: int = 42,
) -> str:
    """Generate an organic, watermark-free 3D cartoon or cinematic scene image (Gemini Nano Banana 2.1 -> Flux fallback)."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    provider = "pollinations"
    model_used = "flux"
    ok, interaction_id, gem_model = renderer.fetch_gemini_scene_image(prompt, out, width=int(width), height=int(height))
    if ok:
        provider = "gemini"
        model_used = gem_model or "gemini-nano-banana-2.1"
    else:
        ok = renderer.fetch_ai_scene_image(prompt, out, width=int(width), height=int(height), seed=int(seed))
    return json.dumps({
        "ok": ok,
        "provider": provider if ok else None,
        "model": model_used if ok else None,
        "interaction_id": interaction_id,
        "output_path": str(out),
        "bytes": out.stat().st_size if out.is_file() else 0,
        "width": int(width),
        "height": int(height),
        "seed": int(seed),
    }, ensure_ascii=False)


@mcp.tool()
def search_free_stock_videos(
    query: str,
    output_path: str,
    orientation: str = "landscape",
    category: str = "science_discovery",
) -> str:
    """Fetch free HD stock footage via Pexels / Pixabay (if env keys set) or zero-key NASA 4K API."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    got = renderer.fetch_free_stock_video(query, out, orientation=orientation, category=category)
    return json.dumps({
        "ok": got is not None,
        "output_path": str(got) if got else None,
        "bytes": got.stat().st_size if (got and got.is_file()) else 0,
    }, ensure_ascii=False)


@mcp.tool()
def generate_turkish_neural_voice(
    text: str,
    output_mp3: str,
    voice: str = "tr-TR-EmelNeural",
    rate: str = "+0%",
) -> str:
    """Synthesize natural Turkish or multilingual neural speech using edge-tts ($0, no API key)."""
    out = Path(output_mp3)
    out.parent.mkdir(parents=True, exist_ok=True)
    ok = renderer.synthesize_neural_tts_scene(text, out, voice=voice, rate=rate)
    ffprobe = shutil.which("ffprobe") or "ffprobe"
    dur = renderer.probe_duration(out, ffprobe) if (ok and shutil.which("ffprobe")) else 0.0
    return json.dumps({
        "ok": ok,
        "output_mp3": str(out),
        "voice": voice,
        "duration_sec": round(dur, 2),
        "bytes": out.stat().st_size if out.is_file() else 0,
    }, ensure_ascii=False)


@mcp.tool()
def render_cartoon_episode(
    title: str,
    scenes_json: str,
    output_dir: str,
    category: str = "kids_education",
    is_shorts: bool = False,
    burn_subtitles: bool = True,
) -> str:
    """
    Render a complete organic, badge-free 3D cartoon or documentary MP4 episode with:
      - Natural neural voiceover (edge-tts)
      - Original royalty-free cheerful xylophone/marimba melody or cinematic bed
      - Real Flux 3D cartoon / HD stock visuals + smooth Ken Burns motion
      - Speech-timed SRT & VTT + ffprobe verification
    scenes_json must be a JSON list of objects with narration_text and optional visual_prompt / duration_sec.
    """
    scenes = json.loads(scenes_json)
    if not isinstance(scenes, list) or not scenes:
        return json.dumps({"ok": False, "error": "scenes_json boş olmayan bir JSON dizi olmalıdır."}, ensure_ascii=False)

    res = {"width": 1080, "height": 1920} if is_shorts else {"width": 1920, "height": 1080}
    safe_uid = "HMF-MCP-" + "".join(ch for ch in title.upper() if ch.isalnum())[:12]
    manifest: Dict[str, Any] = {
        "production_uid": safe_uid or "HMF-MCP-EPISODE",
        "title": title,
        "category": category,
        "language": "tr",
        "resolution": res,
        "burn_subtitles": bool(burn_subtitles),
        "scenes": scenes,
    }
    result = renderer.render_manifest_to_mp4(manifest, Path(output_dir))
    return json.dumps({"ok": True, **result}, ensure_ascii=False)


@mcp.tool()
def pull_and_render_hido_queue(once: bool = True) -> str:
    """Run pull_worker.py to claim, render and upload the next queued render job from hido.com.tr."""
    script = WORKER_DIR / "pull_worker.py"
    if not script.is_file():
        return json.dumps({"ok": False, "error": f"pull_worker.py bulunamadı: {script}"}, ensure_ascii=False)

    cmd = [sys.executable, str(script)]
    if once:
        cmd.append("--once")

    proc = subprocess.run(cmd, cwd=str(WORKER_DIR), capture_output=True, text=True, timeout=300)
    return json.dumps({
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": proc.stdout[-2500:],
        "stderr": proc.stderr[-1000:],
    }, ensure_ascii=False)


@mcp.tool()
def render_animated_25d_episode(episode_json_path: str, output_dir: str) -> str:
    """
    Render a full 30 FPS 2.5D animated multi-character Turkish cartoon episode (3+ minutes) with:
      - Clean flood-fill RGBA character sprites walking, hopping, breathing & dancing
      - 3 distinct flowing Turkish neural voices with FFmpeg silence-trimming + sidechain music ducking + -14 LUFS mastering
      - Living environment animations (butterflies, sparkles, singing bluebirds, falling leaves, fireflies, pop-up numbers)
      - Organic full-screen 1080p MP4 + SRT/VTT + ffprobe verification
    """
    import cartoon_animator  # noqa: E402
    episode = json.loads(Path(episode_json_path).read_text(encoding="utf-8"))
    result = cartoon_animator.render_25d_cartoon_episode(episode, Path(output_dir))
    return json.dumps({"ok": True, **result}, ensure_ascii=False)


@mcp.tool()
def studio_health_check() -> str:
    """Check health of local zero-cost video studio dependencies (FFmpeg, edge-tts, Pillow, mcp, .env)."""
    env_file = WORKER_DIR / ".env"
    pull_script = WORKER_DIR / "pull_worker.py"
    return json.dumps({
        "ok": bool(shutil.which("ffmpeg") and shutil.which("ffprobe") and renderer.HAS_EDGE_TTS and renderer.HAS_PIL),
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "has_edge_tts": renderer.HAS_EDGE_TTS,
        "has_pillow": renderer.HAS_PIL,
        "has_google_genai": renderer.HAS_GOOGLE_GENAI,
        "gemini_api_key_set": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "pexels_key_set": bool(os.getenv("PEXELS_API_KEY", "").strip()),
        "pixabay_key_set": bool(os.getenv("PIXABAY_API_KEY", "").strip()),
        "pull_worker_exists": pull_script.is_file(),
        "env_file_exists": env_file.is_file(),
        "worker_dir": str(WORKER_DIR),
    }, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
