from __future__ import annotations

import os
import subprocess
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

PASSWORD = "correct-horse-battery"


def unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:10]}@example.com"


def register_and_login(client: TestClient, email: str) -> dict:
    register = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    assert register.status_code == 200, register.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return login.json()


def auth_header(token: str, org_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if org_id:
        headers["X-Organization-Id"] = org_id
    return headers


def create_org(client: TestClient, token: str, name: str) -> dict:
    response = client.post(
        "/api/v1/organizations",
        headers=auth_header(token),
        json={"name": name, "timezone": "UTC"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def make_video(path: Path) -> Path:
    ffmpeg = os.getenv("FFMPEG_BIN", "ffmpeg")
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:d=1",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path
