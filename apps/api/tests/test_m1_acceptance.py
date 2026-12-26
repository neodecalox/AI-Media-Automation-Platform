from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from tests.m1_helpers import (
    auth_header,
    create_org,
    make_video,
    register_and_login,
    unique_email,
)

pytestmark = pytest.mark.skipif(
    os.getenv("AMAP_INTEGRATION") != "1",
    reason="M1 acceptance tests require live PostgreSQL",
)


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AMAP_ENV", "test")
    monkeypatch.setenv("AMAP_AUTH_SECRET", "test-auth-secret-value-32chars-min")
    monkeypatch.setenv("AMAP_STORAGE_BACKEND", "local")
    monkeypatch.setenv("AMAP_STORAGE_ROOT", str(tmp_path / "objects"))
    monkeypatch.setenv("AMAP_PUBLIC_API_BASE_URL", "http://testserver")
    from amap_api.config import get_settings
    from amap_api.db import reset_engine
    from amap_api.main import app

    get_settings.cache_clear()
    reset_engine()
    with TestClient(app) as test_client:
        yield test_client
    reset_engine()
    get_settings.cache_clear()


def test_ac02_cross_tenant_project_and_asset_isolation(client: TestClient, tmp_path: Path) -> None:
    user_a = register_and_login(client, unique_email("usera"))
    user_b = register_and_login(client, unique_email("userb"))
    org_a = create_org(client, user_a["access_token"], "Tenant A")
    org_b = create_org(client, user_b["access_token"], "Tenant B")

    project_b = client.post(
        "/api/v1/projects",
        headers=auth_header(user_b["access_token"], org_b["id"]),
        json={"title": "Secret B"},
    )
    assert project_b.status_code == 200
    project_b_id = project_b.json()["id"]

    denied_get = client.get(
        f"/api/v1/projects/{project_b_id}",
        headers=auth_header(user_a["access_token"], org_b["id"]),
    )
    assert denied_get.status_code == 404

    denied_get_with_own_org = client.get(
        f"/api/v1/projects/{project_b_id}",
        headers=auth_header(user_a["access_token"], org_a["id"]),
    )
    assert denied_get_with_own_org.status_code == 404

    denied_patch = client.patch(
        f"/api/v1/projects/{project_b_id}",
        headers=auth_header(user_a["access_token"], org_a["id"]),
        json={"title": "Hijack"},
    )
    assert denied_patch.status_code == 404

    denied_delete = client.delete(
        f"/api/v1/projects/{project_b_id}",
        headers=auth_header(user_a["access_token"], org_a["id"]),
    )
    assert denied_delete.status_code == 404

    video = make_video(tmp_path / "clip-b.mp4")
    upload = client.post(
        "/api/v1/assets/uploads",
        headers=auth_header(user_b["access_token"], org_b["id"]),
        json={
            "filename": "clip-b.mp4",
            "content_type": "video/mp4",
            "bytes": video.stat().st_size,
            "project_id": project_b_id,
            "rights_confirmed": True,
        },
    )
    assert upload.status_code == 200, upload.text
    asset_b_id = upload.json()["id"]
    put = client.put(upload.json()["upload_url"], content=video.read_bytes())
    assert put.status_code == 204, put.text
    complete = client.post(
        f"/api/v1/assets/{asset_b_id}/complete",
        headers=auth_header(user_b["access_token"], org_b["id"]),
    )
    assert complete.status_code == 200, complete.text

    denied_download = client.get(
        f"/api/v1/assets/{asset_b_id}/download-url",
        headers=auth_header(user_a["access_token"], org_a["id"]),
    )
    assert denied_download.status_code == 404

    download = client.get(
        f"/api/v1/assets/{asset_b_id}/download-url",
        headers=auth_header(user_b["access_token"], org_b["id"]),
    )
    assert download.status_code == 200
    signed = download.json()["url"]
    parsed = urlparse(signed)
    query = parse_qs(parsed.query)
    tampered = signed.replace(query["tenant_id"][0], org_a["id"])
    tampered_response = client.get(tampered)
    assert tampered_response.status_code == 403


def test_ac03_role_and_agent_restrictions(client: TestClient) -> None:
    owner = register_and_login(client, unique_email("owner"))
    org = create_org(client, owner["access_token"], "Role Org")
    roles = {}
    for role in ("admin", "creator", "viewer", "operator"):
        email = unique_email(role)
        invited = client.post(
            f"/api/v1/organizations/{org['id']}/invitations",
            headers=auth_header(owner["access_token"], org["id"]),
            json={"email": email, "role": role},
        )
        assert invited.status_code == 200, invited.text
        member = register_and_login(client, email)
        accepted = client.post(
            "/api/v1/invitations/accept",
            headers=auth_header(member["access_token"]),
            json={"token": invited.json()["token"]},
        )
        assert accepted.status_code == 200, accepted.text
        roles[role] = member

    viewer_create = client.post(
        "/api/v1/projects",
        headers=auth_header(roles["viewer"]["access_token"], org["id"]),
        json={"title": "Viewer project"},
    )
    assert viewer_create.status_code == 403

    operator_invite = client.post(
        f"/api/v1/organizations/{org['id']}/invitations",
        headers=auth_header(roles["operator"]["access_token"], org["id"]),
        json={"email": unique_email("nope"), "role": "viewer"},
    )
    assert operator_invite.status_code == 403

    creator_project = client.post(
        "/api/v1/projects",
        headers=auth_header(roles["creator"]["access_token"], org["id"]),
        json={"title": "Creator project"},
    )
    assert creator_project.status_code == 200, creator_project.text

    admin_invite = client.post(
        f"/api/v1/organizations/{org['id']}/invitations",
        headers=auth_header(roles["admin"]["access_token"], org["id"]),
        json={"email": unique_email("later"), "role": "viewer"},
    )
    assert admin_invite.status_code == 200, admin_invite.text

    principal = client.post(
        f"/api/v1/organizations/{org['id']}/agent-principals",
        headers=auth_header(owner["access_token"], org["id"]),
    )
    assert principal.status_code == 200, principal.text
    agent_token = principal.json()["token"]

    agent_on_human = client.get(
        "/api/v1/projects",
        headers=auth_header(agent_token, org["id"]),
    )
    assert agent_on_human.status_code == 401

    human_on_agent = client.get(
        "/api/v1/agent/identity",
        headers=auth_header(owner["access_token"]),
    )
    assert human_on_agent.status_code == 401

    agent_identity = client.get(
        "/api/v1/agent/identity",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert agent_identity.status_code == 200
    assert agent_identity.json()["kind"] == "agent"

    creator_agent = client.post(
        f"/api/v1/organizations/{org['id']}/agent-principals",
        headers=auth_header(roles["creator"]["access_token"], org["id"]),
    )
    assert creator_agent.status_code == 403


def test_ac04_upload_validate_project_and_signed_download(client: TestClient, tmp_path: Path) -> None:
    user = register_and_login(client, unique_email("media"))
    org = create_org(client, user["access_token"], "Media Org")
    project = client.post(
        "/api/v1/projects",
        headers=auth_header(user["access_token"], org["id"]),
        json={"title": "Original clip"},
    )
    assert project.status_code == 200
    video = make_video(tmp_path / "original.mp4")
    upload = client.post(
        "/api/v1/assets/uploads",
        headers=auth_header(user["access_token"], org["id"]),
        json={
            "filename": "original.mp4",
            "content_type": "video/mp4",
            "bytes": video.stat().st_size,
            "project_id": project.json()["id"],
            "rights_confirmed": True,
        },
    )
    assert upload.status_code == 200, upload.text
    put = client.put(upload.json()["upload_url"], content=video.read_bytes())
    assert put.status_code == 204
    complete = client.post(
        f"/api/v1/assets/{upload.json()['id']}/complete",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert complete.status_code == 200, complete.text
    body = complete.json()
    assert body["status"] == "ready"
    assert body["sha256"]
    assert body["mime_type"] == "video/mp4"
    assert body["project_id"] == project.json()["id"]

    download = client.get(
        f"/api/v1/assets/{body['id']}/download-url",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert download.status_code == 200
    signed = download.json()["url"]
    fetched = client.get(signed)
    assert fetched.status_code == 200
    assert fetched.content == video.read_bytes()

    expired = signed.replace(
        f"expires={download.json()['expires_at']}",
        "expires=1",
    )
    expired_response = client.get(expired)
    assert expired_response.status_code == 403


def test_ac06_invalid_media_and_quota_are_rejected(client: TestClient) -> None:
    user = register_and_login(client, unique_email("quota"))
    org = create_org(client, user["access_token"], "Quota Org")
    headers = auth_header(user["access_token"], org["id"])

    invalid = client.post(
        "/api/v1/assets/uploads",
        headers=headers,
        json={
            "filename": "notes.txt",
            "content_type": "video/mp4",
            "bytes": 12,
            "rights_confirmed": True,
        },
    )
    assert invalid.status_code == 200, invalid.text
    put = client.put(invalid.json()["upload_url"], content=b"not-a-video")
    assert put.status_code == 204
    complete = client.post(f"/api/v1/assets/{invalid.json()['id']}/complete", headers=headers)
    assert complete.status_code == 422
    assert "error" in complete.json()
    listed = client.get("/api/v1/assets", headers=headers)
    rejected = next(item for item in listed.json()["items"] if item["id"] == invalid.json()["id"])
    assert rejected["status"] == "rejected"

    quota = client.patch(
        "/api/v1/entitlements/core",
        headers=headers,
        json={"media_bytes": 8},
    )
    assert quota.status_code == 200, quota.text
    over = client.post(
        "/api/v1/assets/uploads",
        headers=headers,
        json={
            "filename": "big.mp4",
            "content_type": "video/mp4",
            "bytes": 16,
            "rights_confirmed": True,
        },
    )
    assert over.status_code == 429
    assert "quota" in over.json()["error"]["message"].lower()

    usage = client.get("/api/v1/usage", headers=headers)
    assert usage.status_code == 200
    assert usage.json()["used"]["media_bytes"] == 0
