from fastapi import HTTPException

ROLES = ("owner", "admin", "creator", "reviewer", "operator", "viewer")

PERMISSIONS: dict[str, set[str]] = {
    "owner": {
        "org.read",
        "org.manage",
        "members.read",
        "members.manage",
        "projects.read",
        "projects.write",
        "assets.read",
        "assets.write",
        "usage.read",
        "audit.read",
        "entitlements.manage",
        "agents.manage",
    },
    "admin": {
        "org.read",
        "org.manage",
        "members.read",
        "members.manage",
        "projects.read",
        "projects.write",
        "assets.read",
        "assets.write",
        "usage.read",
        "audit.read",
        "entitlements.manage",
        "agents.manage",
    },
    "creator": {
        "org.read",
        "members.read",
        "projects.read",
        "projects.write",
        "assets.read",
        "assets.write",
        "usage.read",
    },
    "reviewer": {
        "org.read",
        "members.read",
        "projects.read",
        "assets.read",
        "usage.read",
    },
    "operator": {
        "org.read",
        "members.read",
        "projects.read",
        "assets.read",
        "usage.read",
    },
    "viewer": {
        "org.read",
        "members.read",
        "projects.read",
        "assets.read",
        "usage.read",
    },
}


def require_permission(role: str, permission: str) -> None:
    if permission not in PERMISSIONS.get(role, set()):
        raise HTTPException(status_code=403, detail="Role is not allowed to perform this action")
