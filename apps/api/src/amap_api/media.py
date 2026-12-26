from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ARCHIVE_SIGNATURES = (
    b"PK\x03\x04",
    b"Rar!\x1a\x07",
    b"7z\xbc\xaf'\x1c",
    b"\x1f\x8b",
)

ALLOWED_MIME = {
    "video/mp4": "mp4",
    "video/webm": "webm",
    "image/jpeg": "jpeg",
    "image/png": "png",
}


class MediaValidationError(ValueError):
    pass


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def detect_mime(data: bytes) -> str | None:
    if data.startswith(ARCHIVE_SIGNATURES):
        return None
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "video/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def probe_media(data: bytes, mime_type: str) -> dict:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise MediaValidationError("Media probe tool is unavailable")
    suffix = ".mp4" if mime_type == "video/mp4" else ".bin"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(data)
        temp_path = Path(handle.name)
    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration,format_name:stream=codec_type,width,height",
                "-of",
                "json",
                str(temp_path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    finally:
        temp_path.unlink(missing_ok=True)
    if result.returncode != 0:
        raise MediaValidationError("Media file is malformed or unreadable")
    payload = json.loads(result.stdout or "{}")
    duration = float(payload.get("format", {}).get("duration") or 0)
    if mime_type.startswith("video/") and duration <= 0:
        raise MediaValidationError("Video duration could not be validated")
    streams = payload.get("streams") or []
    video_stream = next((item for item in streams if item.get("codec_type") == "video"), {})
    return {
        "duration_seconds": duration,
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "format_name": payload.get("format", {}).get("format_name"),
    }


def validate_upload(
    data: bytes,
    *,
    declared_mime: str,
    max_bytes: int,
) -> dict:
    if not data:
        raise MediaValidationError("Uploaded file is empty")
    if len(data) > max_bytes:
        raise MediaValidationError("Uploaded file exceeds the maximum allowed size")
    if data.startswith(ARCHIVE_SIGNATURES):
        raise MediaValidationError("Archive uploads are not allowed")
    detected = detect_mime(data)
    if detected is None:
        raise MediaValidationError("File content type is not allowed")
    if declared_mime not in ALLOWED_MIME:
        raise MediaValidationError("Declared content type is not allowed")
    if detected != declared_mime:
        raise MediaValidationError("Declared content type does not match file content")
    metadata = probe_media(data, detected) if detected.startswith("video/") else {}
    return {
        "mime_type": detected,
        "bytes": len(data),
        "sha256": sha256_hex(data),
        "metadata": metadata,
    }
