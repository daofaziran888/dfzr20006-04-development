"""环评代核与闭坑前置核验API端点。"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas import ActionResult
from app.services import eia_acceptance as eia

router = APIRouter(prefix="/api/eia", tags=["环评代核"])


# ---- 复核权限（矿山 + 监测因子 + 受托人）----

@router.post("/delegations", response_model=ActionResult)
def create_delegation(payload: dict) -> ActionResult:
    result = eia.create_delegation(payload)
    return ActionResult(ok=result["ok"], message=result["message"],
                        entry=result.get("delegation"))


@router.get("/delegations")
def list_delegations(
    mine_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict:
    rows = list(eia.store.rows(eia.DELEGATION_TABLE))
    if mine_id is not None:
        rows = [row for row in rows if int(row.get("mine_id") or 0) == mine_id]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    return {"items": rows, "total": len(rows)}


@router.get("/delegations/{delegation_id}")
def get_delegation(delegation_id: int) -> dict:
    row = eia.store.find(eia.DELEGATION_TABLE, delegation_id)
    if row is None:
        return {"ok": False, "message": f"复核权限 {delegation_id} 不存在"}
    return {"ok": True, "delegation": row}


@router.post("/delegations/{delegation_id}/revoke")
def revoke_delegation(delegation_id: int, payload: dict | None = None) -> dict:
    payload = payload or {}
    return eia.revoke_delegation(
        delegation_id,
        operator=payload.get("operator"),
        reason=str(payload.get("reason") or ""),
    )


@router.post("/delegations/{delegation_id}/reopen", response_model=ActionResult)
def reopen_delegation(delegation_id: int, payload: dict | None = None) -> ActionResult:
    payload = payload or {}
    result = eia.reopen_delegation(
        delegation_id, operator=payload.get("operator"),
        remark=str(payload.get("remark") or ""),
    )
    return ActionResult(ok=result["ok"], message=result["message"],
                        entry=result.get("delegation"))


# ---- 环评受理意见 ----

@router.post("/acceptances", response_model=ActionResult)
def create_acceptance(payload: dict) -> ActionResult:
    result = eia.create_acceptance(payload)
    return ActionResult(ok=result["ok"], message=result["message"],
                        entry=result.get("acceptance"))


@router.get("/acceptances")
def list_acceptances(
    mine_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict:
    rows = list(eia.store.rows(eia.ACCEPTANCE_TABLE))
    if mine_id is not None:
        rows = [row for row in rows if int(row.get("mine_id") or 0) == mine_id]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    return {"items": rows, "total": len(rows)}


@router.get("/acceptances/lookup")
def lookup_acceptance(
    mine_id: int = Query(...),
    factor: str = Query(...),
    category: str | None = Query(default=None),
) -> dict:
    """重复签发时回查原受理结果。"""
    return eia.lookup_acceptance(mine_id, factor, category)


@router.get("/acceptances/{acceptance_id}")
def get_acceptance(acceptance_id: int) -> dict:
    detail = eia.acceptance_detail(acceptance_id)
    if detail is None:
        return {"ok": False, "message": f"受理意见 {acceptance_id} 不存在"}
    return {"ok": True, **detail}


@router.post("/acceptances/{acceptance_id}/sign")
def sign_acceptance(acceptance_id: int, payload: dict | None = None) -> dict:
    payload = payload or {}
    return eia.sign_acceptance(
        acceptance_id, signer=payload.get("signer"),
        delegation_id=payload.get("delegation_id"),
    )


@router.post("/acceptances/{acceptance_id}/submit")
def submit_acceptance(acceptance_id: int, payload: dict | None = None) -> dict:
    payload = payload or {}
    return eia.submit_acceptance(
        acceptance_id, signer=payload.get("signer"),
        delegation_id=payload.get("delegation_id"),
    )


@router.post("/acceptances/{acceptance_id}/revoke")
def revoke_acceptance(acceptance_id: int, payload: dict | None = None) -> dict:
    payload = payload or {}
    return eia.revoke_acceptance(
        acceptance_id, operator=payload.get("operator"),
        reason=str(payload.get("reason") or ""),
    )


# ---- 闭坑前置核验 ----

@router.post("/closures/{closure_id}/verify")
def verify_closure(closure_id: int, payload: dict | None = None) -> dict:
    payload = payload or {}
    return eia.verify_closure_environment(
        closure_id, factor=payload.get("factor"), operator=payload.get("operator"))


@router.get("/closures/{closure_id}/trace")
def closure_trace(closure_id: int) -> dict:
    """回查闭坑审查采用的受理意见、签字人与委托范围。"""
    return eia.adoption_trace(closure_id)


# ---- 环境影响补正待办 ----

@router.get("/remediations")
def list_remediations(
    mine_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict:
    rows = eia.list_remediations(mine_id, status)
    return {"items": rows, "total": len(rows)}


@router.post("/remediations/{remediation_id}/resubmit", response_model=ActionResult)
def resubmit_remediation(remediation_id: int, payload: dict | None = None) -> ActionResult:
    payload = payload or {}
    result = eia.resubmit_remediation(
        remediation_id, documents=str(payload.get("documents") or ""),
        actor=payload.get("actor"),
    )
    return ActionResult(ok=result["ok"], message=result["message"],
                        entry=result.get("remediation"))
