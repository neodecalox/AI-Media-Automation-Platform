from fastapi import APIRouter, Depends, HTTPException, Request

from amap_api.deps import AgentContext, get_agent_context

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


@router.get("/identity")
def agent_identity(agent: AgentContext = Depends(get_agent_context)) -> dict:
    return {
        "id": str(agent.principal.id),
        "tenant_id": str(agent.tenant_id),
        "kind": agent.principal.kind,
        "scopes": agent.principal.scopes,
    }


@router.post("/heartbeat")
def agent_heartbeat(
    request: Request,
    agent: AgentContext = Depends(get_agent_context),
) -> dict:
    raise HTTPException(
        status_code=409,
        detail="Gateway heartbeat is not enabled until M3",
    )
