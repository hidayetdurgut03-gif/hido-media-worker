"""
HİDO AI Media Factory — Google Cloud Run Serverless FastAPI + FFmpeg Render Worker
Designed specifically for Cloud Run (scale-to-zero, ephemeral /tmp disk, dynamic $PORT):
  - Verifies X-Hido-Signature (HMAC-SHA256), X-Hido-Timestamp (±300s), and X-Hido-Nonce (replay lock)
  - On Cloud Run (K_SERVICE set), executes render BEFORE returning HTTP 200 so Cloud Run never throttles CPU mid-render
  - Uploads the finished MP4 back to https://hido.com.tr/api/ai-media-factory/worker/callback via signed HTTPS
    (HMAC over metadata + MP4 SHA-256) so the final MP4 is stored permanently on hido.com.tr even after scale-to-zero!
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import shutil
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from renderer import render_manifest_to_mp4

app = FastAPI(title="HİDO AI Media Factory — Cloud Run FFmpeg Worker", version="2026.12.2")

WORKER_SECRET = os.getenv("HIDO_WORKER_HMAC_SECRET", "")
OUTPUT_DIR = Path(os.getenv("HIDO_RENDER_OUTPUT_DIR", "/tmp/renders")).resolve()
IS_CLOUD_RUN = bool(os.getenv("K_SERVICE", ""))
EXECUTOR = ThreadPoolExecutor(max_workers=int(os.getenv("HIDO_MAX_CONCURRENT_RENDERS", "2")))
SEEN_NONCES: Dict[str, float] = {}
JOBS: Dict[str, Dict[str, Any]] = {}


def verify_signature(raw_body: bytes, timestamp: str, nonce: str, sig_header: str) -> None:
    if not WORKER_SECRET:
        raise HTTPException(status_code=500, detail="HIDO_WORKER_HMAC_SECRET is not configured on worker.")
    if not timestamp or not nonce or not sig_header:
        raise HTTPException(status_code=403, detail="Missing signature headers.")
    try:
        ts_int = int(timestamp)
    except ValueError:
        raise HTTPException(status_code=403, detail="Invalid timestamp.")
    if abs(time.time() - ts_int) > 300:
        raise HTTPException(status_code=403, detail="Timestamp outside ±300s window.")

    now = time.time()
    for k in [nk for nk, exp in SEEN_NONCES.items() if exp < now]:
        SEEN_NONCES.pop(k, None)
    if nonce in SEEN_NONCES:
        raise HTTPException(status_code=403, detail="Replay nonce rejected.")

    sig_clean = sig_header[7:] if sig_header.startswith("sha256=") else sig_header
    signed_payload = f"{timestamp}.{nonce}.".encode("utf-8") + raw_body
    expected = hmac.new(WORKER_SECRET.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.lower(), sig_clean.strip().lower()):
        raise HTTPException(status_code=403, detail="Invalid HMAC-SHA256 signature.")

    SEEN_NONCES[nonce] = now + 600


def post_signed_callback(callback_url: str, payload: Dict[str, Any], mp4_path: Path | None = None) -> Dict[str, Any]:
    """Post signed metadata + optional rendered MP4 file back to hido.com.tr."""
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    ua = "Mozilla/5.0 (compatible; HIDO-FFmpeg-Worker/2026.12; +https://hido.com.tr)"

    if mp4_path and mp4_path.is_file():
        mp4_bytes = mp4_path.read_bytes()
        payload["file_sha256"] = hashlib.sha256(mp4_bytes).hexdigest()
        meta_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        sig = hmac.new(WORKER_SECRET.encode("utf-8"), f"{ts}.{nonce}.".encode("utf-8") + meta_bytes, hashlib.sha256).hexdigest()

        boundary = "----HidoWorkerBoundary" + secrets.token_hex(12)
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"meta\"\r\nContent-Type: application/json\r\n\r\n".encode("utf-8"),
            meta_bytes,
            f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"video_file\"; filename=\"{mp4_path.name}\"\r\nContent-Type: video/mp4\r\n\r\n".encode("utf-8"),
            mp4_bytes,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        body = b"".join(parts)
        ctype = f"multipart/form-data; boundary={boundary}"
    else:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        sig = hmac.new(WORKER_SECRET.encode("utf-8"), f"{ts}.{nonce}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
        ctype = "application/json"

    req = urllib.request.Request(
        callback_url,
        data=body,
        method="POST",
        headers={
            "Content-Type": ctype,
            "X-Hido-Timestamp": ts,
            "X-Hido-Nonce": nonce,
            "X-Hido-Signature": f"sha256={sig}",
            "User-Agent": ua,
        },
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read().decode("utf-8", "replace")
        try:
            return json.loads(raw)
        except Exception:
            return {"raw": raw[:300]}


def execute_render_job(job_id: str, manifest: Dict[str, Any]) -> Dict[str, Any]:
    JOBS[job_id]["status"] = "rendering"
    callback_url = str(manifest.get("callback_url") or "")
    mp4_file: Path | None = None
    try:
        res = render_manifest_to_mp4(manifest, OUTPUT_DIR)
        mp4_file = Path(res["file_path"]) if res.get("file_path") else None
        JOBS[job_id].update({"status": "rendered", "result": res})

        cb_resp: Dict[str, Any] = {}
        if callback_url:
            cb_resp = post_signed_callback(callback_url, {
                "project_id": manifest.get("project_id"),
                "production_uid": manifest.get("production_uid"),
                "language": manifest.get("language", "tr"),
                "status": "rendered",
                "resolution": res["resolution"],
                "codec": res["codec"],
                "duration_sec": res["duration_sec"],
                "audio_sync_verified": res["audio_sync_verified"],
                "file_size_bytes": res["file_size_bytes"],
            }, mp4_path=mp4_file)
        return {"ok": True, "job_id": job_id, "status": "rendered", "result": res, "callback": cb_resp}
    except Exception as exc:
        JOBS[job_id].update({"status": "failed", "error": str(exc)})
        if callback_url:
            try:
                post_signed_callback(callback_url, {
                    "project_id": manifest.get("project_id"),
                    "status": "failed",
                    "error": str(exc),
                })
            except Exception:
                pass
        return {"ok": False, "job_id": job_id, "status": "failed", "error": str(exc)}
    finally:
        # Free ephemeral /tmp disk on Cloud Run after uploading to hido.com.tr
        if IS_CLOUD_RUN and mp4_file:
            for ext in ("", ".srt", ".vtt"):
                p = mp4_file if ext == "" else mp4_file.with_suffix(ext)
                try:
                    if p.is_file():
                        p.unlink()
                except Exception:
                    pass


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "service": "hido-ffmpeg-render-worker",
        "runtime": "cloud_run" if IS_CLOUD_RUN else "standalone",
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
        "ffprobe_available": shutil.which("ffprobe") is not None,
        "secret_configured": bool(WORKER_SECRET),
        "active_jobs": sum(1 for j in JOBS.values() if j["status"] in ("queued", "rendering")),
    }


@app.post("/render")
async def enqueue_render(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hido_timestamp: str = Header(default=""),
    x_hido_nonce: str = Header(default=""),
    x_hido_signature: str = Header(default=""),
) -> Dict[str, Any]:
    raw_body = await request.body()
    verify_signature(raw_body, x_hido_timestamp, x_hido_nonce, x_hido_signature)
    manifest = json.loads(raw_body.decode("utf-8"))
    job_id = str(manifest.get("production_uid") or secrets.token_hex(8))
    JOBS[job_id] = {"job_id": job_id, "status": "queued", "created_at": time.time()}

    # On Cloud Run, run inline so CPU is never throttled after early HTTP 200
    if IS_CLOUD_RUN or manifest.get("sync_render"):
        return execute_render_job(job_id, manifest)

    background_tasks.add_task(EXECUTOR.submit, execute_render_job, job_id, manifest)
    return {"ok": True, "job_id": job_id, "status": "queued"}


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> Dict[str, Any]:
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS[job_id]
