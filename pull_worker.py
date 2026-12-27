"""
HİDO AI Media Factory — Zero-VPS / Zero-Credit-Card Signed Pull FFmpeg Worker
Works identically in BOTH modes:
  1. Local Windows/Linux/macOS PC (runs continuously, polls hido.com.tr every 15s, NO port forwarding or tunnel needed!)
  2. GitHub Actions 7/24 Free Cloud Runner (run with `--once --max-jobs 3`, 2,000 free min/month, no credit card!)

Configuration:
  Set env vars OR create worker/hido_media_worker/.env:
    HIDO_BASE_URL=https://hido.com.tr
    HIDO_WORKER_HMAC_SECRET=<secret from https://hido.com.tr/admin/ai-media-factory/settings>
    HIDO_WORKER_NAME=pc-ffmpeg-8.1   (or github-actions-ubuntu)
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import platform
import secrets
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from renderer import render_manifest_to_mp4  # noqa: E402


def load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def signed_post_json(url: str, secret: str, payload: Dict[str, Any], timeout: int = 30) -> Dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    sig = hmac.new(secret.encode("utf-8"), f"{ts}.{nonce}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Hido-Timestamp": ts,
            "X-Hido-Nonce": nonce,
            "X-Hido-Signature": f"sha256={sig}",
            "User-Agent": "Mozilla/5.0 (compatible; HIDO-Pull-Worker/2026.12; +https://hido.com.tr)",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def signed_upload_mp4(callback_url: str, secret: str, meta: Dict[str, Any], mp4_path: Path, timeout: int = 120) -> Dict[str, Any]:
    mp4_bytes = mp4_path.read_bytes()
    meta["file_sha256"] = hashlib.sha256(mp4_bytes).hexdigest()
    meta_bytes = json.dumps(meta, ensure_ascii=False).encode("utf-8")
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    sig = hmac.new(secret.encode("utf-8"), f"{ts}.{nonce}.".encode("utf-8") + meta_bytes, hashlib.sha256).hexdigest()

    boundary = "----HidoPullBoundary" + secrets.token_hex(12)
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="meta"\r\nContent-Type: application/json\r\n\r\n'.encode("utf-8"),
        meta_bytes,
        f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="video_file"; filename="{mp4_path.name}"\r\nContent-Type: video/mp4\r\n\r\n'.encode("utf-8"),
        mp4_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)

    req = urllib.request.Request(
        callback_url,
        data=body,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "X-Hido-Timestamp": ts,
            "X-Hido-Nonce": nonce,
            "X-Hido-Signature": f"sha256={sig}",
            "User-Agent": "Mozilla/5.0 (compatible; HIDO-Pull-Worker/2026.12; +https://hido.com.tr)",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def process_one_poll(base_url: str, secret: str, worker_name: str, out_dir: Path, cleanup: bool = False) -> bool:
    pull_url = base_url.rstrip("/") + "/api/ai-media-factory/worker/pull"
    res = signed_post_json(pull_url, secret, {"worker_name": worker_name, "platform": platform.system()})
    job = res.get("job")
    if not job:
        return False

    job_id = int(job["job_id"])
    project_id = int(job["project_id"])
    manifest = job["manifest"]
    callback_url = str(manifest.get("callback_url") or (base_url.rstrip("/") + "/api/ai-media-factory/worker/callback"))
    uid = str(manifest.get("production_uid") or f"HMF-{project_id}")

    print(f"[{time.strftime('%H:%M:%S')}] Claimed job #{job_id} -> project #{project_id} ({uid})")
    mp4_path: Optional[Path] = None
    try:
        render_res = render_manifest_to_mp4(manifest, out_dir)
        mp4_path = Path(render_res["file_path"])
        print(
            f"[{time.strftime('%H:%M:%S')}] Rendered {uid}: {render_res['resolution']} "
            f"{render_res['codec']} {render_res['duration_sec']}s "
            f"({round(render_res['file_size_bytes']/1024, 1)} KB) sync={render_res['audio_sync_verified']}"
        )

        cb = signed_upload_mp4(callback_url, secret, {
            "job_id": job_id,
            "project_id": project_id,
            "production_uid": uid,
            "language": manifest.get("language", "tr"),
            "status": "rendered",
            "resolution": render_res["resolution"],
            "codec": render_res["codec"],
            "duration_sec": render_res["duration_sec"],
            "audio_sync_verified": render_res["audio_sync_verified"],
            "file_size_bytes": render_res["file_size_bytes"],
            "render_engine": worker_name,
        }, mp4_path)
        print(f"[{time.strftime('%H:%M:%S')}] Uploaded MP4 to hido.com.tr -> {cb}")
        return True
    except Exception as exc:
        print(f"[{time.strftime('%H:%M:%S')}] ERROR job #{job_id}: {exc}", file=sys.stderr)
        try:
            signed_post_json(callback_url, secret, {
                "job_id": job_id,
                "project_id": project_id,
                "status": "failed",
                "render_engine": worker_name,
                "error": str(exc)[:500],
            })
        except Exception as cb_exc:
            print(f"[{time.strftime('%H:%M:%S')}] Callback report failed: {cb_exc}", file=sys.stderr)
        return True
    finally:
        if cleanup and mp4_path:
            for ext in ("", ".srt", ".vtt"):
                p = mp4_path if ext == "" else mp4_path.with_suffix(ext)
                try:
                    if p.is_file():
                        p.unlink()
                except Exception:
                    pass


def main() -> int:
    load_dotenv(SCRIPT_DIR / ".env")

    parser = argparse.ArgumentParser(description="HİDO AI Media Factory Zero-VPS Pull FFmpeg Worker")
    parser.add_argument("--once", action="store_true", help="Process pending jobs up to --max-jobs and exit (ideal for GitHub Actions)")
    parser.add_argument("--max-jobs", type=int, default=3, help="Max jobs per --once invocation")
    parser.add_argument("--interval", type=int, default=15, help="Poll interval in seconds in continuous mode")
    parser.add_argument("--cleanup", action="store_true", help="Delete local MP4 after uploading to hido.com.tr")
    args = parser.parse_args()

    base_url = os.getenv("HIDO_BASE_URL", "https://hido.com.tr").strip()
    secret = os.getenv("HIDO_WORKER_HMAC_SECRET", "").strip()
    worker_name = os.getenv("HIDO_WORKER_NAME", f"pc-{socket.gethostname()}").strip()
    out_dir = Path(os.getenv("HIDO_RENDER_OUTPUT_DIR", str(SCRIPT_DIR / "renders"))).resolve()

    if not secret:
        print("ERROR: HIDO_WORKER_HMAC_SECRET is not set (configure .env or GitHub Actions secret).", file=sys.stderr)
        return 1

    print(f"HİDO Pull FFmpeg Worker started | target={base_url} | name={worker_name} | mode={'once' if args.once else 'loop'}")

    if args.once:
        done = 0
        while done < max(1, args.max_jobs):
            did_work = process_one_poll(base_url, secret, worker_name, out_dir, cleanup=args.cleanup)
            if not did_work:
                if done == 0:
                    print(f"[{time.strftime('%H:%M:%S')}] Queue idle (heartbeat sent -> hido.com.tr Worker: Online).")
                break
            done += 1
        return 0

    while True:
        try:
            did_work = process_one_poll(base_url, secret, worker_name, out_dir, cleanup=args.cleanup)
            if not did_work:
                time.sleep(max(5, args.interval))
        except KeyboardInterrupt:
            print("\nWorker stopped gracefully.")
            return 0
        except urllib.error.HTTPError as e:
            print(f"[{time.strftime('%H:%M:%S')}] HTTP {e.code}: {e.read().decode('utf-8','replace')[:180]}", file=sys.stderr)
            time.sleep(max(10, args.interval))
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] Poll warning: {e}", file=sys.stderr)
            time.sleep(max(10, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
