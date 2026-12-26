from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from amap_api.audit import record_audit
from amap_api.db import get_session
from amap_api.deps import AuthContext, require_tenant_permission
from amap_api.models import Project

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


class ProjectCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    module: str = "core"


class ProjectUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    status: str | None = None


def _serialize(project: Project) -> dict:
    return {
        "id": str(project.id),
        "title": project.title,
        "module": project.module,
        "status": project.status,
        "created_by": str(project.created_by),
        "created_at": project.created_at.isoformat() if project.created_at else None,
    }


def _get_project(db: Session, tenant_id: UUID, project_id: UUID) -> Project:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.tenant_id == tenant_id)
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("")
def list_projects(
    auth: AuthContext = Depends(require_tenant_permission("projects.read")),
    db: Session = Depends(get_session),
) -> dict:
    projects = db.scalars(
        select(Project).where(Project.tenant_id == auth.tenant_id).order_by(Project.created_at.desc())
    ).all()
    return {"items": [_serialize(project) for project in projects]}


@router.post("")
def create_project(
    payload: ProjectCreateRequest,
    auth: AuthContext = Depends(require_tenant_permission("projects.write")),
    db: Session = Depends(get_session),
) -> dict:
    project = Project(
        tenant_id=auth.tenant_id,
        title=payload.title,
        module=payload.module,
        created_by=auth.user.id,
    )
    db.add(project)
    db.flush()
    record_audit(
        db,
        action="project.created",
        target_type="project",
        target_id=str(project.id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
    )
    payload_out = _serialize(project)
    db.commit()
    return payload_out


@router.get("/{project_id}")
def get_project(
    project_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("projects.read")),
    db: Session = Depends(get_session),
) -> dict:
    return _serialize(_get_project(db, auth.tenant_id, project_id))


@router.patch("/{project_id}")
def update_project(
    project_id: UUID,
    payload: ProjectUpdateRequest,
    auth: AuthContext = Depends(require_tenant_permission("projects.write")),
    db: Session = Depends(get_session),
) -> dict:
    project = _get_project(db, auth.tenant_id, project_id)
    if payload.title is not None:
        project.title = payload.title
    if payload.status is not None:
        project.status = payload.status
    record_audit(
        db,
        action="project.updated",
        target_type="project",
        target_id=str(project.id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
    )
    payload_out = _serialize(project)
    db.commit()
    return payload_out


@router.delete("/{project_id}")
def delete_project(
    project_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("projects.write")),
    db: Session = Depends(get_session),
) -> dict:
    project = _get_project(db, auth.tenant_id, project_id)
    db.delete(project)
    record_audit(
        db,
        action="project.deleted",
        target_type="project",
        target_id=str(project_id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
    )
    db.commit()
    return {"status": "deleted"}
