"""环评代核：带矿山与监测因子归属的复核权限、受理意见与闭坑前置核验。

业务约束：
- 复核权限只对「指定矿山 + 监测因子 + 被委托人」生效；其他矿山、粉尘材料
  不得沿用同一份权限。
- 同一批排水材料只采纳一份有效受理意见；重复签发可回查原受理结果。
- 撤回会作废在途提交，撤销后的权限不得继续给新批次代核。
- 闭坑审查必须用有效受理意见核验矿山、监测因子、授权人与签发资格，
  核验结论回写到环境影响补正待办，缺件可重新交验。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

DELEGATION_TABLE = "eia_delegation"
ACCEPTANCE_TABLE = "eia_acceptance"
ATTEMPT_TABLE = "eia_acceptance_attempt"
REMEDIATION_TABLE = "env_remediation"

VALID = "有效"
REVOKED = "已撤销"
PENDING_SUBMIT = "提交中"
SUPERSEDED = "已替代"
REJECTED = "已驳回"

FACTOR_CATEGORY = {
    "扬尘": "粉尘",
    "粉尘": "粉尘",
    "颗粒物": "粉尘",
}
DEFAULT_CATEGORY = "排水"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _next_id(table: str) -> int:
    rows = store.rows(table)
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _category_for(factor: str, category: str | None = None) -> str:
    if category:
        return category
    return FACTOR_CATEGORY.get(str(factor), DEFAULT_CATEGORY)


def _find_delegation(delegation_id: int | None) -> dict[str, Any] | None:
    if delegation_id is None:
        return None
    return store.find(DELEGATION_TABLE, int(delegation_id))


def _find_acceptance(acceptance_id: int | None) -> dict[str, Any] | None:
    if acceptance_id is None:
        return None
    return store.find(ACCEPTANCE_TABLE, int(acceptance_id))


def _batch_key(record: dict[str, Any]) -> tuple[int, str, str, str]:
    """同一批材料 = 矿山 + 监测因子 + 排放类别 + 批次。

    批次内两名签字人只采纳一份；重开权限后另立批次，可处理下一批。
    """
    return (
        int(record.get("mine_id") or 0),
        str(record.get("监测因子", "")),
        str(record.get("排放类别", "")),
        str(record.get("批次", "")),
    )


def _effective_in_batch(record: dict[str, Any]) -> dict[str, Any] | None:
    key = _batch_key(record)
    for row in store.rows(ACCEPTANCE_TABLE):
        if row.get("status") != VALID:
            continue
        if _batch_key(row) != key:
            continue
        if int(row.get("id", 0)) == int(record.get("id", 0)):
            continue
        return row
    return None


def _latest_valid(mine_id: int, factor: str, category: str) -> dict[str, Any] | None:
    """同一矿山因子的有效意见可能有多个批次，回查时取最新一份。"""
    matches = [
        row for row in store.rows(ACCEPTANCE_TABLE)
        if row.get("status") == VALID
        and int(row.get("mine_id") or 0) == int(mine_id)
        and str(row.get("监测因子", "")) == str(factor)
        and str(row.get("排放类别", "")) == str(category)
    ]
    return max(matches, key=lambda row: int(row.get("id", 0))) if matches else None


def _qualification_covers(qualification: str, category: str, factor: str) -> bool:
    text = str(qualification or "").strip()
    if not text:
        return False
    # 签发资格必须明确到排放类别；因子名允许写类别名（如“排水因子”）。
    if category == "排水":
        return "排水" in text
    if category == "粉尘":
        return "粉尘" in text or "扬尘" in text or "颗粒物" in text
    return factor in text


def _acceptance_summary(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if record is None:
        return None
    return {
        "acceptance_id": record.get("id"),
        "mine_id": record.get("mine_id"),
        "矿山名称": record.get("矿山名称"),
        "监测因子": record.get("监测因子"),
        "排放类别": record.get("排放类别"),
        "单据号": record.get("单据号"),
        "status": record.get("status"),
        "signer": record.get("signer") or record.get("受托人"),
        "受托人": record.get("受托人"),
        "委托人": record.get("委托人"),
        "delegation_id": record.get("delegation_id"),
        "签发时间": record.get("签发时间"),
        "批次": record.get("批次"),
    }


def _delegation_summary(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if record is None:
        return None
    return {
        "delegation_id": record.get("id"),
        "mine_id": record.get("mine_id"),
        "矿山名称": record.get("矿山名称"),
        "监测因子": record.get("监测因子"),
        "排放类别": record.get("排放类别"),
        "委托人": record.get("委托人"),
        "受托人": record.get("受托人"),
        "status": record.get("status"),
    }


def _scope_snapshot(
    acceptance: dict[str, Any], delegation: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """冻结当时签发所依据的委托范围，供闭坑审查追溯。"""
    if delegation is None:
        return acceptance.get("委托范围")
    return {
        "delegation_id": delegation.get("id"),
        "mine_id": delegation.get("mine_id"),
        "矿山名称": delegation.get("矿山名称"),
        "监测因子": delegation.get("监测因子"),
        "排放类别": delegation.get("排放类别"),
        "委托人": delegation.get("委托人"),
        "受托人": delegation.get("受托人"),
    }


def _log_attempt(
    acceptance: dict[str, Any],
    *,
    action: str,
    outcome: str,
    delegation: dict[str, Any] | None = None,
    signer: str | None = None,
    qualification: str | None = None,
    remark: str = "",
) -> dict[str, Any]:
    attempt = {
        "id": _next_id(ATTEMPT_TABLE),
        "acceptance_id": acceptance.get("id"),
        "delegation_id": (delegation or {}).get("id", acceptance.get("delegation_id")),
        "受理单据号": acceptance.get("单据号"),
        "受托人": (delegation or {}).get("受托人", acceptance.get("受托人")),
        "签字人": signer or acceptance.get("signer") or acceptance.get("受托人"),
        "签发资格": qualification if qualification is not None else acceptance.get("签发资格", ""),
        "action": action,
        "outcome": outcome,
        "时间": _now(),
        "备注": remark,
    }
    store.rows(ATTEMPT_TABLE).append(attempt)
    return attempt


# ===========================================================================
# 复核权限
# ===========================================================================

def create_delegation(values: dict[str, Any]) -> dict[str, Any]:
    required = ["mine_id", "监测因子", "委托人", "受托人"]
    missing = [key for key in required if not str(values.get(key) or "").strip()]
    if missing:
        return {"ok": False, "message": f"缺少必填字段：{'、'.join(missing)}"}
    mine = store.find("mine_register", int(values["mine_id"]))
    if mine is None:
        return {"ok": False, "message": f"矿山 {values['mine_id']} 不存在"}
    factor = str(values["监测因子"])
    category = _category_for(factor, values.get("排放类别"))
    max_id = _next_id(DELEGATION_TABLE)
    delegation = {
        "id": max_id,
        "status": VALID,
        "pending": False,
        "abnormal": False,
        "矿山名称": mine.get("矿山名称"),
        "mine_id": int(values["mine_id"]),
        "监测因子": factor,
        "排放类别": category,
        "委托人": str(values["委托人"]),
        "受托人": str(values["受托人"]),
        "单据号": str(values.get("单据号") or f"EIA-ACC-M{values['mine_id']}-{max_id}"),
        "受理意见": "",
        "签发资格": str(values.get("签发资格")
                     or f"矿山环评受理签发资格（{'排水' if category == '排水' else '粉尘'}因子）"),
        "签发时间": "",
        "批次": str(values.get("批次") or f"B-M{values['mine_id']}-{max_id}"),
        "备注说明": str(values.get("备注说明") or "带矿山与监测因子归属的复核权限"),
    }
    store.rows(DELEGATION_TABLE).append(delegation)
    return {"ok": True, "message": f"已登记复核权限 {max_id}", "delegation": delegation}


def revoke_delegation(
    delegation_id: int, operator: str | None = None, reason: str = "",
) -> dict[str, Any]:
    delegation = _find_delegation(delegation_id)
    if delegation is None:
        return {"ok": False, "message": f"复核权限 {delegation_id} 不存在"}
    if operator and operator != delegation.get("委托人"):
        return {"ok": False,
                "message": f"只有委托人 {delegation.get('委托人')} 可以撤销该复核权限"}

    already = delegation.get("status") == REVOKED
    delegation["status"] = REVOKED
    delegation["撤销时间"] = delegation.get("撤销时间") or _now()
    delegation["撤销原因"] = reason or delegation.get("撤销原因", "")
    delegation["pending"] = False
    delegation["abnormal"] = True

    # 已签未返回的提交随权限撤销一并作废，晚到的提交不能再生效。
    # 同一批里另一名签字人已提交在途的，也一并作废（只采纳一份）。
    voided: list[int] = []
    batch_keys = {
        _batch_key(row) for row in store.rows(ACCEPTANCE_TABLE)
        if row.get("delegation_id") == delegation_id
    }
    for acceptance in store.rows(ACCEPTANCE_TABLE):
        if acceptance.get("status") != PENDING_SUBMIT:
            continue
        if (acceptance.get("delegation_id") != delegation_id
                and _batch_key(acceptance) not in batch_keys):
            continue
        acceptance["status"] = REVOKED
        acceptance["pending"] = False
        acceptance["abnormal"] = True
        acceptance["撤销原因"] = "复核权限已撤销，在途提交作废"
        voided.append(int(acceptance.get("id", 0)))
        _log_attempt(
            acceptance, action="撤回", outcome="权限撤销作废",
            delegation=delegation, signer=acceptance.get("signer"),
            qualification="", remark="晚班已签、提交未返回时原专家撤销并重核",
        )

    message = "复核权限已撤销" if not already else "复核权限此前已撤销"
    if voided:
        message += f"，在途受理意见 {voided} 一并作废"
    return {
        "ok": True,
        "message": message,
        "delegation": delegation,
        "voided_acceptances": voided,
    }


def reopen_delegation(
    delegation_id: int, operator: str | None = None, remark: str = "",
) -> dict[str, Any]:
    """原专家撤销后重开：生成新的、仍限于原矿山与监测因子的复核权限。

    旧权限保持已撤销状态，不得复活；重开只用于处理后续批次。
    """
    delegation = _find_delegation(delegation_id)
    if delegation is None:
        return {"ok": False, "message": f"复核权限 {delegation_id} 不存在"}
    if operator and operator != delegation.get("委托人"):
        return {"ok": False,
                "message": f"只有委托人 {delegation.get('委托人')} 可以重开签字页"}
    if delegation.get("status") != REVOKED:
        return {"ok": False, "message": "复核权限仍有效，无需重开"}

    new_id = _next_id(DELEGATION_TABLE)
    reopened = {
        "id": new_id,
        "status": VALID,
        "pending": False,
        "abnormal": False,
        "矿山名称": delegation.get("矿山名称"),
        "mine_id": delegation.get("mine_id"),
        "监测因子": delegation.get("监测因子"),
        "排放类别": delegation.get("排放类别"),
        "委托人": delegation.get("委托人"),
        "受托人": delegation.get("受托人"),
        "单据号": f"{delegation.get('单据号')}-R{new_id}",
        "受理意见": "",
        "签发资格": delegation.get("签发资格"),
        "签发时间": "",
        "批次": str(delegation.get("批次") or "") + f"-R{new_id}",
        "备注说明": remark or f"重核权限，承接已撤销的复核权限 {delegation_id}",
        "承接自": delegation_id,
    }
    store.rows(DELEGATION_TABLE).append(reopened)
    return {
        "ok": True,
        "message": f"已重开复核权限 {new_id}，仅承接原矿山与监测因子，可处理后续批次",
        "delegation": reopened,
    }


# ===========================================================================
# 受理意见
# ===========================================================================

def create_acceptance(values: dict[str, Any]) -> dict[str, Any]:
    mine_id = values.get("mine_id")
    factor = str(values.get("监测因子") or "").strip()
    if not mine_id or not factor:
        return {"ok": False, "message": "缺少必填字段：mine_id、监测因子"}
    mine = store.find("mine_register", int(mine_id))
    if mine is None:
        return {"ok": False, "message": f"矿山 {mine_id} 不存在"}

    delegation = _find_delegation(values.get("delegation_id"))
    category = _category_for(
        factor, values.get("排放类别") or (delegation or {}).get("排放类别"))
    acceptance = {
        "id": _next_id(ACCEPTANCE_TABLE),
        "status": values.get("status") or "草稿",
        "pending": True,
        "abnormal": False,
        "矿山名称": mine.get("矿山名称"),
        "mine_id": int(mine_id),
        "监测因子": factor,
        "排放类别": category,
        "委托人": str(values.get("委托人") or (delegation or {}).get("委托人", "")),
        "受托人": str(values.get("受托人") or (delegation or {}).get("受托人", "")),
        "单据号": str(values.get("单据号") or f"EIA-ACC-M{mine_id}-{_next_id(ACCEPTANCE_TABLE)}"),
        "受理意见": str(values.get("受理意见") or ""),
        "签发资格": str(values.get("签发资格") or (delegation or {}).get("签发资格", "")),
        "签发时间": "",
        "delegation_id": (delegation or {}).get("id"),
        "signer": str(values.get("signer") or (delegation or {}).get("受托人", "")),
        "superseded_by": None,
        "批次": str(values.get("批次") or (delegation or {}).get("批次")
                  or f"B-M{mine_id}-{_next_id(ACCEPTANCE_TABLE)}"),
    }
    store.rows(ACCEPTANCE_TABLE).append(acceptance)
    return {"ok": True, "message": f"已登记环评受理意见 {acceptance['id']}", "acceptance": acceptance}


def _scope_error(
    acceptance: dict[str, Any],
    delegation: dict[str, Any] | None,
    signer: str,
) -> str | None:
    if delegation is None:
        return "未提供复核权限，不能代核"
    if delegation.get("status") != VALID:
        return f"复核权限 {delegation.get('id')} 已撤销，不得继续给新批次代核"
    if int(delegation.get("mine_id") or 0) != int(acceptance.get("mine_id") or 0):
        return (f"复核权限仅对应矿山 {delegation.get('矿山名称')}，"
                f"不得用于矿山 {acceptance.get('矿山名称')}")
    if str(delegation.get("排放类别")) != str(acceptance.get("排放类别")):
        return (f"复核权限仅对应{delegation.get('排放类别')}材料，"
                f"不得用于{acceptance.get('排放类别')}材料（{acceptance.get('监测因子')}）")
    if str(delegation.get("监测因子")) != str(acceptance.get("监测因子")):
        return (f"复核权限仅对应监测因子「{delegation.get('监测因子')}」，"
                f"不得用于「{acceptance.get('监测因子')}」")
    if signer != str(delegation.get("受托人")):
        return f"签字人 {signer} 不在该复核权限的受托范围（受托人：{delegation.get('受托人')}）"
    if not _qualification_covers(
        str(acceptance.get("签发资格") or delegation.get("签发资格")),
        str(acceptance.get("排放类别")), str(acceptance.get("监测因子")),
    ):
        return "签发资格不覆盖该监测因子，不能出具受理意见"
    return None


def sign_acceptance(
    acceptance_id: int, signer: str | None = None, delegation_id: int | None = None,
) -> dict[str, Any]:
    """受托人签字：只把意见置为在途提交，尚未返回结果。"""
    acceptance = _find_acceptance(acceptance_id)
    if acceptance is None:
        return {"ok": False, "message": f"受理意见 {acceptance_id} 不存在"}
    if acceptance.get("status") == VALID:
        return {"ok": True, "already_effective": True,
                "message": "该受理意见已生效，可回查原受理结果",
                "acceptance": acceptance}
    if acceptance.get("status") == REVOKED:
        return {"ok": False, "revoked": True,
                "message": "受理意见已撤销，不能重新签字；请重开复核权限后走新批次",
                "acceptance": acceptance}

    if delegation_id is not None:
        acceptance["delegation_id"] = delegation_id
    delegation = _find_delegation(acceptance.get("delegation_id"))
    signer = signer or str(acceptance.get("signer") or acceptance.get("受托人") or "")
    error = _scope_error(acceptance, delegation, signer)
    if error:
        acceptance["status"] = REJECTED
        acceptance["pending"] = False
        acceptance["abnormal"] = True
        acceptance["驳回原因"] = error
        _log_attempt(acceptance, action="签字", outcome="驳回",
                     delegation=delegation, signer=signer, qualification="",
                     remark=error)
        return {"ok": False, "message": error, "acceptance": acceptance,
                "delegation": _delegation_summary(delegation)}

    acceptance["status"] = PENDING_SUBMIT
    acceptance["pending"] = True
    acceptance["signer"] = signer
    acceptance["受托人"] = str(delegation.get("受托人"))
    acceptance["委托人"] = str(delegation.get("委托人"))
    acceptance["签发资格"] = str(delegation.get("签发资格"))
    _log_attempt(acceptance, action="签字", outcome=PENDING_SUBMIT,
                 delegation=delegation, signer=signer,
                 qualification=acceptance.get("签发资格"))
    return {"ok": True, "message": f"已签字，提交尚未返回（受理意见 {acceptance_id}）",
            "acceptance": acceptance, "delegation": _delegation_summary(delegation)}


def submit_acceptance(
    acceptance_id: int, signer: str | None = None, delegation_id: int | None = None,
) -> dict[str, Any]:
    """提交受理意见：核对权限后原子采纳，同一批材料只采纳一份。"""
    acceptance = _find_acceptance(acceptance_id)
    if acceptance is None:
        return {"ok": False, "message": f"受理意见 {acceptance_id} 不存在"}
    if acceptance.get("status") == VALID:
        return {"ok": True, "already_effective": True,
                "message": "该受理意见此前已采纳，可回查原受理结果",
                "acceptance": acceptance,
                "original": _acceptance_summary(acceptance)}
    if acceptance.get("status") == REVOKED:
        existing = _effective_in_batch(acceptance)
        return {"ok": False, "revoked": True,
                "message": "受理意见已撤销，晚到的提交不生效，不得继续代核",
                "acceptance": acceptance,
                "original": _acceptance_summary(existing)}

    if delegation_id is not None:
        acceptance["delegation_id"] = delegation_id
    delegation = _find_delegation(acceptance.get("delegation_id"))
    signer = signer or str(acceptance.get("signer") or acceptance.get("受托人") or "")
    error = _scope_error(acceptance, delegation, signer)
    if error:
        acceptance["status"] = REJECTED
        acceptance["pending"] = False
        acceptance["abnormal"] = True
        acceptance["驳回原因"] = error
        _log_attempt(acceptance, action="提交", outcome="驳回",
                     delegation=delegation, signer=signer, qualification="",
                     remark=error)
        return {"ok": False, "message": error, "acceptance": acceptance,
                "delegation": _delegation_summary(delegation)}

    existing = _effective_in_batch(acceptance)
    if existing is not None:
        acceptance["status"] = SUPERSEDED
        acceptance["pending"] = False
        acceptance["abnormal"] = True
        acceptance["superseded_by"] = existing.get("id")
        acceptance["替代说明"] = (
            f"同一批材料已采纳受理意见 {existing.get('id')}，本份不重复采纳")
        _log_attempt(acceptance, action="提交", outcome=SUPERSEDED,
                     delegation=delegation, signer=signer,
                     qualification=acceptance.get("签发资格"),
                     remark="两名签字人同时提交，只采纳一份有效意见")
        return {
            "ok": False,
            "duplicate": True,
            "message": (
                f"同一批{acceptance.get('排放类别')}材料已采纳受理意见 "
                f"{existing.get('id')}（签字人 {existing.get('signer')}），"
                "本份不重复采纳，可回查原受理结果"),
            "acceptance": acceptance,
            "original": _acceptance_summary(existing),
        }

    acceptance["status"] = VALID
    acceptance["pending"] = False
    acceptance["abnormal"] = False
    acceptance["signer"] = signer
    acceptance["签发时间"] = acceptance.get("签发时间") or _now()
    acceptance["delegation_id"] = delegation.get("id")
    acceptance["委托范围"] = {
        "delegation_id": delegation.get("id"),
        "mine_id": delegation.get("mine_id"),
        "矿山名称": delegation.get("矿山名称"),
        "监测因子": delegation.get("监测因子"),
        "排放类别": delegation.get("排放类别"),
        "委托人": delegation.get("委托人"),
        "受托人": delegation.get("受托人"),
    }
    _log_attempt(acceptance, action="提交", outcome=VALID,
                 delegation=delegation, signer=signer,
                 qualification=acceptance.get("签发资格"))
    return {"ok": True, "message": f"已采纳受理意见 {acceptance.get('id')}",
            "acceptance": acceptance,
            "original": _acceptance_summary(acceptance),
            "delegation": _delegation_summary(delegation)}


def revoke_acceptance(
    acceptance_id: int, operator: str | None = None, reason: str = "",
) -> dict[str, Any]:
    """撤回受理意见：已采用的意见保留追溯，但此后不得继续代核。"""
    acceptance = _find_acceptance(acceptance_id)
    if acceptance is None:
        return {"ok": False, "message": f"受理意见 {acceptance_id} 不存在"}
    if acceptance.get("status") == REVOKED:
        return {"ok": True, "message": "受理意见此前已撤销", "acceptance": acceptance}

    delegation = _find_delegation(acceptance.get("delegation_id"))
    principal = str((delegation or {}).get("委托人") or acceptance.get("委托人") or "")
    signer = str(acceptance.get("signer") or acceptance.get("受托人") or "")
    if operator and operator not in (principal, signer):
        return {"ok": False,
                "message": f"只有委托人 {principal} 或签字人 {signer} 可以撤回受理意见"}

    acceptance["status"] = REVOKED
    acceptance["pending"] = False
    acceptance["abnormal"] = True
    acceptance["撤销时间"] = _now()
    acceptance["撤销原因"] = reason or "签字人撤销并准备重核"
    acceptance["撤销人"] = operator or signer or principal

    # 无论谁撤回，当前复核权限都不得再给新批次代核；需要继续办理时
    # 由委托人重开签字页（重开只承接原矿山与监测因子）。
    if delegation is not None and delegation.get("status") == VALID:
        delegation["status"] = REVOKED
        delegation["撤销时间"] = _now()
        delegation["撤销原因"] = acceptance["撤销原因"]

    # 同一批里另一名签字人已签未返回的提交一并作废，晚到的提交不能生效。
    voided: list[int] = []
    if delegation is not None:
        batch_keys = {
            _batch_key(row) for row in store.rows(ACCEPTANCE_TABLE)
            if row.get("delegation_id") == delegation.get("id")
        }
        for other in store.rows(ACCEPTANCE_TABLE):
            if other.get("status") != PENDING_SUBMIT:
                continue
            if (other.get("delegation_id") != delegation.get("id")
                    and _batch_key(other) not in batch_keys):
                continue
            other["status"] = REVOKED
            other["pending"] = False
            other["abnormal"] = True
            other["撤销原因"] = "同批已撤销受理意见，在途提交作废"
            voided.append(int(other.get("id", 0)))
            _log_attempt(other, action="撤回", outcome="同批撤销作废",
                         delegation=delegation, signer=other.get("signer"),
                         qualification="", remark="同批另一名签字人已撤销")

    # 已用于闭坑审查的意见被撤回后，闭坑采用结论同步转为待重核。
    affected_closures: list[int] = []
    for closure in store.rows("closure_audit"):
        if closure.get("adopted_acceptance_id") != int(acceptance_id):
            continue
        closure["env_verification_status"] = "待重核"
        closure["env_verification_note"] = (
            f"所采用的受理意见 {acceptance_id} 已于 {acceptance['撤销时间']} 撤销")
        closure["adopted_acceptance_status"] = REVOKED
        affected_closures.append(int(closure.get("id", 0)))

    for remediation in store.rows(REMEDIATION_TABLE):
        if remediation.get("adopted_acceptance_id") != int(acceptance_id):
            continue
        remediation["status"] = "待补正"
        remediation["pending"] = True
        remediation["abnormal"] = True
        remediation["核验结论"] = "受理意见已撤销，需重新交验"
        remediation["缺件说明"] = f"受理意见 {acceptance_id} 已撤销"

    _log_attempt(acceptance, action="撤回", outcome=REVOKED,
                 delegation=delegation, signer=acceptance.get("signer"),
                 qualification=acceptance.get("签发资格"),
                 remark=acceptance["撤销原因"])
    return {
        "ok": True,
        "message": "受理意见已撤销；已采用记录保留签字人与委托范围追溯，"
                   "该权限不得继续给新批次代核",
        "acceptance": acceptance,
        "affected_closures": affected_closures,
        "voided_acceptances": voided,
        "delegation": _delegation_summary(delegation),
    }


def lookup_acceptance(
    mine_id: int, factor: str, category: str | None = None,
) -> dict[str, Any]:
    """按矿山+监测因子回查原受理结果：有效意见、替代关系与签发流水。"""
    category = _category_for(factor, category)
    mine = int(mine_id)
    records = [
        row for row in store.rows(ACCEPTANCE_TABLE)
        if int(row.get("mine_id") or 0) == mine
        and str(row.get("监测因子", "")) == str(factor)
        and str(row.get("排放类别", "")) == category
    ]
    effective = _latest_valid(mine, str(factor), category)
    attempts = [
        row for row in store.rows(ATTEMPT_TABLE)
        if int(row.get("acceptance_id", 0)) in {int(r.get("id", 0)) for r in records}
    ]
    return {
        "ok": effective is not None,
        "mine_id": int(mine_id),
        "监测因子": factor,
        "排放类别": category,
        "message": "已回查原受理结果" if effective else "该批材料尚无有效受理意见",
        "batch": (effective or {}).get("批次") if effective else None,
        "original": _acceptance_summary(effective),
        "acceptances": [_acceptance_summary(row) | {"superseded_by": row.get("superseded_by"),
                                                    "驳回原因": row.get("驳回原因", "")}
                        for row in records],
        "attempts": attempts,
    }


def acceptance_detail(acceptance_id: int) -> dict[str, Any] | None:
    acceptance = _find_acceptance(acceptance_id)
    if acceptance is None:
        return None
    delegation = _find_delegation(acceptance.get("delegation_id"))
    scope = acceptance.get("委托范围") or _delegation_summary(delegation)
    return {
        "acceptance": acceptance,
        "delegation": delegation,
        "scope": scope,
        "attempts": [
            row for row in store.rows(ATTEMPT_TABLE)
            if int(row.get("acceptance_id", 0)) == int(acceptance_id)
        ],
    }


# ===========================================================================
# 闭坑前置核验 + 环境影响补正待办
# ===========================================================================

def _verify_one(
    remediation: dict[str, Any],
    *,
    require_delegation: bool = True,
) -> tuple[
    bool, list[str], dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None
]:
    mine_id = int(remediation.get("mine_id") or 0)
    factor = str(remediation.get("监测因子", ""))
    category = str(remediation.get("排放类别")
                   or _category_for(factor))
    missing: list[str] = []

    batch = str(remediation.get("批次") or "")
    key = _batch_key({**remediation, "mine_id": mine_id})
    candidates = [
        row for row in store.rows(ACCEPTANCE_TABLE)
        if _batch_key(row) == key and row.get("status") == VALID
    ]
    acceptance = max(candidates, key=lambda row: int(row.get("id", 0))) if candidates else None
    if acceptance is None and batch:
        # 补正待办挂的原批次已无有效意见时，允许采用同矿山同因子的重开批次。
        acceptance = _latest_valid(mine_id, factor, category)
    if acceptance is None:
        revoked = [
            row for row in store.rows(ACCEPTANCE_TABLE)
            if _batch_key(row) == key and row.get("status") == REVOKED
        ]
        if revoked:
            missing.append(f"受理意见 {revoked[-1].get('id')} 已撤销，缺有效受理意见")
        else:
            missing.append("缺有效环评受理意见")
        return False, missing, None, None, None

    if int(acceptance.get("mine_id") or 0) != mine_id:
        missing.append("受理意见矿山与补正矿山不一致")
    if str(acceptance.get("监测因子")) != factor:
        missing.append("受理意见监测因子与补正事项不一致")
    if str(acceptance.get("排放类别")) != category:
        missing.append("受理意见排放类别与补正事项不一致")

    delegation = _find_delegation(acceptance.get("delegation_id"))
    scope = _scope_snapshot(acceptance, delegation)
    if delegation is None and require_delegation:
        missing.append("受理意见缺少对应复核权限，无法核对授权人")
    else:
        if delegation is not None:
            if int(delegation.get("mine_id") or 0) != mine_id:
                missing.append("复核权限所属矿山与闭坑矿山不一致")
            if str(delegation.get("监测因子")) != factor:
                missing.append("复核权限监测因子与补正事项不一致")
            if str(delegation.get("排放类别")) != category:
                missing.append("复核权限排放类别与补正事项不一致")
            if delegation.get("status") != VALID:
                missing.append(f"复核权限 {delegation.get('id')} 已撤销")
            if not str(delegation.get("委托人") or "").strip():
                missing.append("复核权限缺授权委托人")
        signer = str(acceptance.get("signer") or acceptance.get("受托人") or "")
        if delegation is not None and signer != str(delegation.get("受托人")):
            missing.append("签字人不在复核权限的受托范围")
        if not _qualification_covers(
            str(acceptance.get("签发资格")),
            category, factor,
        ):
            missing.append("签字人不具备该监测因子的签发资格")

    return (not missing), missing, acceptance, delegation, scope


def verify_closure_environment(
    closure_id: int, factor: str | None = None, operator: str | None = None,
) -> dict[str, Any]:
    """闭坑审查实际核验环评受理意见，并把结论回写环境影响补正待办。"""
    closure = store.find("closure_audit", closure_id)
    if closure is None:
        return {"ok": False, "message": f"闭坑方案 {closure_id} 不存在"}

    mine_id = int(closure.get("mine_id") or 0)
    mine = store.find("mine_register", mine_id) if mine_id else None
    if mine is None:
        return {"ok": False, "message": "闭坑方案未关联有效矿山，无法核验环评受理意见"}

    remediations = [
        row for row in store.rows(REMEDIATION_TABLE)
        if int(row.get("mine_id") or 0) == mine_id
        and (factor is None or str(row.get("监测因子")) == factor)
    ]
    if not remediations:
        return {
            "ok": False,
            "mine_id": mine_id,
            "message": "该矿没有环境影响补正待办，缺件需先登记补正事项",
            "missing": ["缺环境影响补正待办"],
        }

    checks: list[dict[str, Any]] = []
    adopted: list[dict[str, Any]] = []
    all_passed = True
    for remediation in remediations:
        passed, missing, acceptance, delegation, scope = _verify_one(remediation)
        if passed:
            remediation["status"] = "已核验"
            remediation["pending"] = False
            remediation["abnormal"] = False
            remediation["核验结论"] = "通过"
            remediation["核验时间"] = _now()
            remediation["采用受理意见id"] = acceptance.get("id")
            remediation["签字人"] = acceptance.get("signer")
            remediation["委托范围"] = scope
            remediation["缺件说明"] = ""
            adoption = {
                "remediation_id": remediation.get("id"),
                "acceptance_id": acceptance.get("id"),
                "单据号": acceptance.get("单据号"),
                "签字人": acceptance.get("signer"),
                "签发时间": acceptance.get("签发时间"),
                "委托范围": scope,
                "授权人": (delegation or {}).get("委托人"),
                "受托人": (delegation or {}).get("受托人"),
                "delegation_id": (delegation or {}).get("id"),
                "矿山名称": acceptance.get("矿山名称"),
                "监测因子": acceptance.get("监测因子"),
                "排放类别": acceptance.get("排放类别"),
                "签发资格": acceptance.get("签发资格"),
            }
            remediation["adopted_acceptance_id"] = acceptance.get("id")
            # 已采用意见保留有效状态，同时记录闭坑采用范围供追溯。
            acceptance.setdefault("adopted_closure_ids", [])
            if int(closure_id) not in acceptance["adopted_closure_ids"]:
                acceptance["adopted_closure_ids"].append(int(closure_id))
            acceptance["adopted_at"] = _now()
            acceptance["adopted_scope"] = adoption["委托范围"]
            adopted.append(adoption)
        else:
            all_passed = False
            remediation["status"] = "待补正" if any("缺" in item for item in missing) else "核验不通过"
            remediation["pending"] = True
            remediation["abnormal"] = True
            remediation["核验结论"] = "未通过"
            remediation["核验时间"] = _now()
            remediation["缺件说明"] = "；".join(missing)
            remediation["采用受理意见id"] = None
            remediation["签字人"] = ""
            remediation["委托范围"] = None
        checks.append({
            "remediation_id": remediation.get("id"),
            "监测因子": remediation.get("监测因子"),
            "passed": passed,
            "missing": missing,
            "acceptance_id": (acceptance or {}).get("id"),
            "signer": (acceptance or {}).get("signer"),
            "delegation_id": (delegation or {}).get("id"),
        })

    closure["env_verification_status"] = "通过" if all_passed else "未通过"
    closure["env_verification_note"] = (
        "环评受理意见核验通过" if all_passed
        else "环评受理意见核验未通过，已回写补正待办")
    closure["env_verification"] = checks
    closure["env_verified_at"] = _now()
    if all_passed and adopted:
        first = adopted[0]
        closure["adopted_acceptance_id"] = first["acceptance_id"]
        closure["adopted_signer"] = first["签字人"]
        closure["adopted_delegation_id"] = first["delegation_id"]
        closure["adopted_scope"] = first["委托范围"]
        closure["adopted_acceptance_status"] = VALID
        closure["env_adoptions"] = adopted
    elif not all_passed:
        closure["adopted_acceptance_id"] = None
        closure["adopted_signer"] = ""
        closure["adopted_delegation_id"] = None
        closure["adopted_scope"] = None
        closure["adopted_acceptance_status"] = ""
        closure["env_adoptions"] = []

    return {
        "ok": all_passed,
        "mine_id": mine_id,
        "closure_id": closure_id,
        "message": ("环评受理意见核验通过，可用于闭坑审查" if all_passed
                    else "环评受理意见核验未通过，结论已回写环境影响补正待办"),
        "checks": checks,
        "adopted": adopted,
        "remediations": remediations,
        "missing": [item for check in checks for item in check["missing"]],
    }


def resubmit_remediation(
    remediation_id: int, documents: str = "", actor: str | None = None,
) -> dict[str, Any]:
    """补正缺件重新交验：只重置待办，不替代闭坑审查的重新核验。"""
    remediation = store.find(REMEDIATION_TABLE, remediation_id)
    if remediation is None:
        return {"ok": False, "message": f"环境影响补正待办 {remediation_id} 不存在"}
    if remediation.get("status") == "已核验":
        return {"ok": False, "message": "该补正事项已核验通过，无需重新交验"}

    history = remediation.setdefault("交验记录", [])
    history.append({
        "时间": _now(),
        "提交人": actor or remediation.get("负责人", ""),
        "交验材料": documents,
        "原缺件说明": remediation.get("缺件说明", ""),
    })
    remediation["status"] = "待核验"
    remediation["pending"] = True
    remediation["abnormal"] = False
    remediation["核验结论"] = "已重新交验，待闭坑审查核验"
    remediation["交验材料"] = documents
    remediation["缺件说明"] = ""
    return {
        "ok": True,
        "message": f"补正待办 {remediation_id} 已重新交验，可再次办理闭坑前置核验",
        "remediation": remediation,
    }


def adoption_trace(closure_id: int) -> dict[str, Any]:
    """回查闭坑审查采用的是谁的意见、当时的签字人与委托范围。"""
    closure = store.find("closure_audit", closure_id)
    if closure is None:
        return {"ok": False, "message": f"闭坑方案 {closure_id} 不存在"}
    acceptance = _find_acceptance(closure.get("adopted_acceptance_id"))
    delegation = _find_delegation(closure.get("adopted_delegation_id"))
    return {
        "ok": acceptance is not None,
        "closure_id": closure_id,
        "env_verification_status": closure.get("env_verification_status"),
        "adopted_acceptance_id": closure.get("adopted_acceptance_id"),
        "adopted_signer": closure.get("adopted_signer"),
        "adopted_delegation_id": closure.get("adopted_delegation_id"),
        "adopted_scope": closure.get("adopted_scope"),
        "adopted_acceptance_status": closure.get("adopted_acceptance_status"),
        "acceptance": acceptance,
        "delegation": delegation,
        "attempts": [
            row for row in store.rows(ATTEMPT_TABLE)
            if int(row.get("acceptance_id", 0)) == int(closure.get("adopted_acceptance_id") or -1)
        ],
    }


def list_remediations(mine_id: int | None = None, status: str | None = None) -> list[dict[str, Any]]:
    rows = list(store.rows(REMEDIATION_TABLE))
    if mine_id is not None:
        rows = [row for row in rows if int(row.get("mine_id") or 0) == int(mine_id)]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    return rows
