"""环评代核 / 闭坑前置核验 集成测试。

覆盖需求中的真实办理顺序：
晚班已签未返回 → 原专家撤销并重核 → 两名签字人交错提交 → 闭坑审查立即办理 →
核验回写补正待办 → 撤销后不得继续代核 → 晚班重开签字页处理下一批。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from fastapi.testclient import TestClient

from app.main import app
from app.services import eia_acceptance as eia
from app.store import store

client = TestClient(app)


def _reload_store():
    import importlib

    import app.seed

    importlib.reload(app.seed)
    store._tables = {name: [dict(row) for row in rows] for name, rows in app.seed.SEED_ROWS.items()}
    return store


def _delegation(delegation_id: int) -> dict:
    return store.find(eia.DELEGATION_TABLE, delegation_id)


def _acceptance(acceptance_id: int) -> dict:
    return store.find(eia.ACCEPTANCE_TABLE, acceptance_id)


# ===========================================================================
# 权限归属：矿山 + 监测因子 + 受托人
# ===========================================================================

class TestDelegationScope:
    def test_delegation_is_scoped_to_mine_factor_and_trustee(self):
        _reload_store()
        result = eia.create_delegation({
            "mine_id": 1, "监测因子": "地表水污染",
            "委托人": "陈专家", "受托人": "赵工程师",
        })
        assert result["ok"] is True
        delegation = result["delegation"]
        assert delegation["mine_id"] == 1
        assert delegation["监测因子"] == "地表水污染"
        assert delegation["排放类别"] == "排水"
        assert delegation["status"] == "有效"

    def test_other_mine_cannot_reuse_delegation(self):
        _reload_store()
        other = eia.create_acceptance({
            "mine_id": 2, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": 1, "signer": "赵工程师",
            "受理意见": "误用西山权限的青峰材料",
        })
        signed = eia.sign_acceptance(other["acceptance"]["id"], signer="赵工程师")
        assert signed["ok"] is False
        assert "仅对应矿山" in signed["message"]
        submitted = eia.submit_acceptance(other["acceptance"]["id"], signer="赵工程师")
        assert submitted["ok"] is False
        assert "仅对应矿山" in submitted["message"]

    def test_dust_material_cannot_reuse_drainage_delegation(self):
        _reload_store()
        dust = eia.create_acceptance({
            "mine_id": 1, "监测因子": "扬尘", "排放类别": "粉尘",
            "delegation_id": 1, "signer": "赵工程师",
            "受理意见": "扬尘材料",
        })
        signed = eia.sign_acceptance(dust["acceptance"]["id"], signer="赵工程师")
        assert signed["ok"] is False
        assert "排水" in signed["message"]

    def test_signer_outside_delegation_rejected(self):
        _reload_store()
        foreign = eia.create_acceptance({
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": 1, "signer": "钱工程师",
            "受理意见": "非受托人签字",
        })
        result = eia.sign_acceptance(foreign["acceptance"]["id"], signer="钱工程师")
        assert result["ok"] is False
        assert "受托范围" in result["message"]

    def test_missing_qualification_rejected(self):
        _reload_store()
        acceptance = eia.create_acceptance({
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": 1, "signer": "赵工程师",
            "受理意见": "",
            "签发资格": "",
        })
        acceptance["acceptance"]["签发资格"] = ""
        # 清空权限上的签发资格，模拟无签发资格
        _delegation(1)["签发资格"] = ""
        result = eia.submit_acceptance(acceptance["acceptance"]["id"], signer="赵工程师")
        assert result["ok"] is False
        assert "签发资格" in result["message"]


# ===========================================================================
# 同一批排水材料：两名签字人、只采纳一份、重复签发回查
# ===========================================================================

class TestSameBatchSingleAdoption:
    def test_seed_batch_has_one_effective_opinion(self):
        _reload_store()
        effective = [
            row for row in store.rows(eia.ACCEPTANCE_TABLE)
            if row["mine_id"] == 1 and row["监测因子"] == "地表水污染" and row["status"] == "有效"
        ]
        assert len(effective) == 1

    def test_second_signer_duplicate_submit_not_adopted(self):
        _reload_store()
        result = eia.submit_acceptance(2, signer="钱工程师")
        assert result["ok"] is False
        assert result["duplicate"] is True
        assert result["original"]["acceptance_id"] == 1
        assert _acceptance(2)["status"] == "已替代"
        assert _acceptance(2)["superseded_by"] == 1

    def test_lookup_returns_original_result(self):
        _reload_store()
        lookup = eia.lookup_acceptance(1, "地表水污染")
        assert lookup["ok"] is True
        assert lookup["original"]["acceptance_id"] == 1
        assert lookup["original"]["signer"] == "赵工程师"
        attempts = {row["acceptance_id"] for row in lookup["attempts"]}
        assert {1, 2}.issubset(attempts)

    def test_repeated_submit_returns_original_not_new_adoption(self):
        _reload_store()
        first = eia.submit_acceptance(1, signer="赵工程师")
        assert first["ok"] is True
        assert first["already_effective"] is True
        again = eia.submit_acceptance(1, signer="赵工程师")
        assert again["ok"] is True
        assert again["original"]["acceptance_id"] == 1
        effective = [
            row for row in store.rows(eia.ACCEPTANCE_TABLE)
            if row["mine_id"] == 1 and row["监测因子"] == "地表水污染" and row["status"] == "有效"
        ]
        assert len(effective) == 1


# ===========================================================================
# 晚班已签未返回 → 原专家撤销 → 交错提交 → 重开下一批
# ===========================================================================

class TestLateShiftInterleaving:
    def test_late_signed_before_revoke_then_revoke_voids_inflight(self):
        _reload_store()
        assert _acceptance(2)["status"] == "提交中"

        signed = eia.sign_acceptance(2, signer="钱工程师")
        assert signed["ok"] is True
        assert _acceptance(2)["status"] == "提交中"

        revoked = eia.revoke_delegation(1, operator="陈专家", reason="记录可能关联错矿")
        assert revoked["ok"] is True
        assert _delegation(1)["status"] == "已撤销"
        assert 2 in revoked["voided_acceptances"]
        assert _acceptance(2)["status"] == "已撤销"

        late = eia.submit_acceptance(2, signer="钱工程师")
        assert late["ok"] is False
        assert late["revoked"] is True
        assert late["original"]["acceptance_id"] == 1

    def test_revoked_delegation_cannot_process_new_batch(self):
        _reload_store()
        eia.revoke_delegation(1, operator="陈专家", reason="关联错矿")
        new_batch = eia.create_acceptance({
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": 1, "signer": "赵工程师",
            "受理意见": "下一批排水材料",
        })
        result = eia.submit_acceptance(new_batch["acceptance"]["id"], signer="赵工程师")
        assert result["ok"] is False
        assert "已撤销" in result["message"]

    def test_submit_and_revoke_interleave_race(self):
        """提交与撤回交错：先提交则采纳一份；先撤回则晚到提交不生效。"""
        _reload_store()
        # 先提交：同批有效意见为 1，晚班提交 2 被替代
        first = eia.submit_acceptance(1, signer="赵工程师")
        assert first["ok"] is True
        late = eia.submit_acceptance(2, signer="钱工程师")
        assert late["duplicate"] is True

        # 再换一种交错：晚班先签，撤销先到，提交晚到
        _reload_store()
        eia.sign_acceptance(2, signer="钱工程师")
        revoked = eia.revoke_acceptance(2, operator="钱工程师", reason="关联错矿")
        assert revoked["ok"] is True
        assert _acceptance(2)["status"] == "已撤销"
        assert _acceptance(1)["status"] == "有效"  # 原受理仍在，可用于回查
        late_submit = eia.submit_acceptance(2, signer="钱工程师")
        assert late_submit["ok"] is False
        assert late_submit["revoked"] is True
        assert late_submit["original"]["acceptance_id"] == 1

    def test_accepted_opinion_revoke_invalidates_next_batch(self):
        """采用后撤销：追溯保留，但该权限不得继续给新批次代核。"""
        _reload_store()
        adopted = eia.submit_acceptance(1, signer="赵工程师")
        assert adopted["ok"] is True
        revoked = eia.revoke_acceptance(1, operator="陈专家", reason="关联错矿")
        assert revoked["ok"] is True
        assert _delegation(1)["status"] == "已撤销"

        trace = eia.acceptance_detail(1)
        # 原采用结果仍可回查当时签字人
        assert trace["acceptance"]["signer"] == "赵工程师"

        new_batch = eia.create_acceptance({
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": 1, "signer": "赵工程师",
            "受理意见": "撤销后新批次",
        })
        result = eia.submit_acceptance(new_batch["acceptance"]["id"], signer="赵工程师")
        assert result["ok"] is False
        assert "已撤销" in result["message"]

    def test_reopen_accepts_next_batch_only(self):
        _reload_store()
        eia.revoke_delegation(1, operator="陈专家", reason="关联错矿")
        reopened = eia.reopen_delegation(1, operator="陈专家", remark="晚班重开签字页")
        assert reopened["ok"] is True
        new_delegation = reopened["delegation"]
        assert new_delegation["status"] == "有效"
        assert new_delegation["mine_id"] == 1
        assert new_delegation["监测因子"] == "地表水污染"
        assert new_delegation["受托人"] == "赵工程师"
        assert new_delegation["id"] != 1

        new_batch = eia.create_acceptance({
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": new_delegation["id"], "signer": "赵工程师",
            "受理意见": "重核后下一批排水材料",
        })
        submitted = eia.submit_acceptance(new_batch["acceptance"]["id"], signer="赵工程师")
        # 重开后的权限只承接原矿山与因子，但批次独立：下一批可以正常采纳
        assert submitted["ok"] is True
        assert submitted["original"]["acceptance_id"] == new_batch["acceptance"]["id"]
        assert _acceptance(new_batch["acceptance"]["id"])["delegation_id"] == new_delegation["id"]
        assert _acceptance(new_batch["acceptance"]["id"])["批次"] != _acceptance(1)["批次"]

    def test_reopen_requires_original_principal(self):
        _reload_store()
        eia.revoke_delegation(1, operator="陈专家")
        result = eia.reopen_delegation(1, operator="钱工程师")
        assert result["ok"] is False
        assert "委托人" in result["message"]

    def test_reopen_only_after_revoke(self):
        _reload_store()
        result = eia.reopen_delegation(1, operator="陈专家")
        assert result["ok"] is False
        assert "仍有效" in result["message"]


# ===========================================================================
# 闭坑审查实际核验 + 回写补正待办 + 缺件重新交验
# ===========================================================================

class TestClosureVerification:
    def test_closure_verify_passes_with_valid_scope(self):
        _reload_store()
        result = eia.verify_closure_environment(1, operator="陈专家")
        assert result["ok"] is True
        remediation = store.find(eia.REMEDIATION_TABLE, 1)
        assert remediation["status"] == "已核验"
        assert remediation["核验结论"] == "通过"
        assert remediation["采用受理意见id"] == 1
        assert remediation["签字人"] == "赵工程师"
        closure = store.find("closure_audit", 1)
        assert closure["env_verification_status"] == "通过"
        assert closure["adopted_acceptance_id"] == 1

    def test_closure_without_verification_is_blocked(self):
        _reload_store()
        from app.services.closure_audit import ClosureAuditService

        svc = ClosureAuditService()
        entry, message = svc.run_action(1, "审核闭坑")
        assert entry is None
        assert "前置核验" in message

        eia.verify_closure_environment(1, operator="陈专家")
        entry, message = svc.run_action(1, "审核闭坑")
        assert entry is not None
        assert entry["status"] == "已确认"

    def test_closure_verify_rejects_noncompliant_mine(self):
        _reload_store()
        result = eia.verify_closure_environment(2, operator="陈专家")
        # 青峰铁矿的受理意见由孙工程师签发但无对应复核权限：缺授权人
        assert result["ok"] is False
        remediation = store.find(eia.REMEDIATION_TABLE, 2)
        assert remediation["status"] in ("待补正", "核验不通过")
        assert "复核权限" in remediation["缺件说明"]

    def test_verify_trace_records_signer_and_scope(self):
        _reload_store()
        eia.verify_closure_environment(1, operator="陈专家")
        trace = eia.adoption_trace(1)
        assert trace["ok"] is True
        assert trace["adopted_signer"] == "赵工程师"
        assert trace["adopted_scope"]["矿山名称"] == "西山煤业一号矿"
        assert trace["adopted_scope"]["监测因子"] == "地表水污染"
        assert trace["adopted_scope"]["受托人"] == "赵工程师"

    def test_revoked_opinion_downgrades_closure_and_remediation(self):
        _reload_store()
        eia.verify_closure_environment(1, operator="陈专家")
        revoked = eia.revoke_acceptance(1, operator="陈专家", reason="关联错矿")
        assert revoked["ok"] is True
        assert 1 in revoked["affected_closures"]
        closure = store.find("closure_audit", 1)
        assert closure["env_verification_status"] == "待重核"
        remediation = store.find(eia.REMEDIATION_TABLE, 1)
        assert remediation["status"] == "待补正"
        assert "撤销" in remediation["核验结论"]
        entry, message = ClosureAuditService_run(1)
        assert entry is None
        assert "撤销" in message

    def test_missing_document_can_be_resubmitted(self):
        _reload_store()
        result = eia.verify_closure_environment(2, operator="陈专家")
        assert result["ok"] is False
        remediation = store.find(eia.REMEDIATION_TABLE, 2)
        resubmitted = eia.resubmit_remediation(
            remediation["id"], documents="补充尾矿库渗漏治理报告")
        assert resubmitted["ok"] is True
        assert remediation["status"] == "待核验"
        assert len(remediation["交验记录"]) == 1

        # 缺件仍未补齐：再次核验仍然不通过，但不再是“缺有效意见”
        second = eia.verify_closure_environment(2, operator="陈专家")
        assert second["ok"] is False
        assert any("复核权限" in item for item in second["missing"])

    def test_verified_remediation_cannot_resubmit(self):
        _reload_store()
        eia.verify_closure_environment(1, operator="陈专家")
        result = eia.resubmit_remediation(1, documents="多余材料")
        assert result["ok"] is False


def ClosureAuditService_run(closure_id: int):
    from app.services.closure_audit import ClosureAuditService

    return ClosureAuditService().run_action(closure_id, "审核闭坑")


# ===========================================================================
# HTTP 端点
# ===========================================================================

class TestEndpoints:
    def test_health_still_reports_18_modules(self):
        _reload_store()
        resp = client.get("/api/health")
        assert resp.json()["modules"] == 18

    def test_legacy_all_snapshots_unchanged(self):
        resp = client.get("/api/cross/all-snapshots")
        assert len(resp.json()) == 18

    def test_acceptance_lifecycle_endpoints(self):
        _reload_store()
        # 1) 晚班签字提交：同一批已有有效意见，只采纳一份并回查原受理
        late = client.post("/api/eia/acceptances/2/submit", json={
            "signer": "钱工程师"}).json()
        assert late["duplicate"] is True
        assert late["original"]["acceptance_id"] == 1

        lookup = client.get(
            "/api/eia/acceptances/lookup?mine_id=1&factor=地表水污染").json()
        assert lookup["original"]["acceptance_id"] == 1

        # 2) 新开权限处理独立批次，签字→提交生效
        create = client.post("/api/eia/delegations", json={
            "mine_id": 1, "监测因子": "地表水污染",
            "委托人": "陈专家", "受托人": "赵工程师",
        }).json()
        assert create["ok"] is True
        delegation_id = create["entry"]["id"]

        acceptance = client.post("/api/eia/acceptances", json={
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": delegation_id, "signer": "赵工程师",
            "受理意见": "独立批次的受理意见",
        }).json()
        acceptance_id = acceptance["entry"]["id"]
        assert acceptance["ok"] is True

        sign = client.post(f"/api/eia/acceptances/{acceptance_id}/sign", json={
            "signer": "赵工程师"}).json()
        assert sign["ok"] is True
        assert sign["acceptance"]["status"] == "提交中"

        submit = client.post(f"/api/eia/acceptances/{acceptance_id}/submit", json={
            "signer": "赵工程师"}).json()
        assert submit["ok"] is True
        assert submit["original"]["acceptance_id"] == acceptance_id

        detail = client.get(f"/api/eia/acceptances/{acceptance_id}").json()
        assert detail["ok"] is True
        assert detail["scope"]["受托人"] == "赵工程师"

        trace = client.get("/api/eia/closures/1/trace").json()
        assert trace["ok"] is False  # 尚未核验

        verified = client.post("/api/eia/closures/1/verify", json={}).json()
        assert verified["ok"] is True
        trace = client.get("/api/eia/closures/1/trace").json()
        assert trace["ok"] is True
        assert trace["adopted_signer"] == "赵工程师"


class TestPersonaEntry:
    def test_expert_group_has_eia_workflow_entry(self):
        from app import business_rules as br

        workflows = br.persona_workflows("技术专家组")
        assert [item["key"] for item in workflows] == ["eia_acceptance"]
        assert br.check_workflow_access("技术专家组", "eia_acceptance") is True
        assert br.check_workflow_access("矿长", "eia_acceptance") is False

    def test_module_count_contract_unchanged(self):
        from app import business_rules as br

        assert len(br.persona_modules("技术专家组")) == 4
        total = set(
            br.persona_modules("安监员")
            + br.persona_modules("矿长")
            + br.persona_modules("技术专家组")
        )
        assert len(total) == 18

    def test_persona_check_endpoint_accepts_workflow(self):
        resp = client.get(
            "/api/cross/persona-check?persona=技术专家组&module=eia_acceptance")
        assert resp.json()["access"] is True
        resp = client.get(
            "/api/cross/persona-check?persona=技术专家组&module=license_mgr")
        assert resp.json()["access"] is False

    def test_persona_modules_endpoint_exposes_workflow(self):
        resp = client.get("/api/cross/persona-modules?persona=技术专家组")
        data = resp.json()
        assert data["count"] == 4
        assert data["workflows"][0]["key"] == "eia_acceptance"


class TestRevokePaths:
    """撤销后的路径：任何状态都能核验并明确缺件，不抛异常。"""

    def test_verify_after_revoke_reports_missing_opinion(self):
        _reload_store()
        eia.verify_closure_environment(1, operator="陈专家")
        eia.revoke_acceptance(1, operator="陈专家", reason="关联错矿")
        again = eia.verify_closure_environment(1, operator="陈专家")
        assert again["ok"] is False
        assert any("已撤销" in item for item in again["missing"])

    def test_verify_on_draft_remediation_without_opinion(self):
        _reload_store()
        # 清空该批有效意见，模拟只有撤销件
        _acceptance(1)["status"] = "已撤销"
        result = eia.verify_closure_environment(1, operator="陈专家")
        assert result["ok"] is False
        assert any("已撤销" in item for item in result["missing"])


class TestNextBatchAfterReopen:
    """撤销后重开签字页：下一批能办理，闭坑还能用新批次的意见重新核验。"""

    def test_next_batch_replaces_revoked_one_for_closure(self):
        _reload_store()
        eia.verify_closure_environment(1, operator="陈专家")
        revoked = eia.revoke_acceptance(1, operator="陈专家", reason="关联错矿")
        assert 1 in revoked["affected_closures"]

        # 意见 1 由权限 1 签出；撤回后重开该权限处理补正批次
        reopened = eia.reopen_delegation(1, operator="陈专家", remark="晚班重开签字页")
        delegation = reopened["delegation"]
        assert delegation["受托人"] == "赵工程师"
        next_batch = eia.create_acceptance({
            "mine_id": 1, "监测因子": "地表水污染", "排放类别": "排水",
            "delegation_id": delegation["id"], "signer": "赵工程师",
            "受理意见": "重核后下一批意见",
        })
        submitted = eia.submit_acceptance(next_batch["acceptance"]["id"], signer="赵工程师")
        assert submitted["ok"] is True

        remediation = store.find(eia.REMEDIATION_TABLE, 1)
        re = eia.resubmit_remediation(remediation["id"], documents="重核材料")
        assert re["ok"] is True

        verified = eia.verify_closure_environment(1, operator="陈专家")
        assert verified["ok"] is True
        adopted_id = next_batch["acceptance"]["id"]
        assert remediation["采用受理意见id"] == adopted_id
        assert remediation["签字人"] == "赵工程师"

        trace = eia.adoption_trace(1)
        assert trace["adopted_signer"] == "赵工程师"
        assert trace["adopted_scope"]["受托人"] == "赵工程师"
        assert trace["adopted_scope"]["delegation_id"] == delegation["id"]

        # 重开后仍只限原矿山与因子：粉尘或其他矿山不能沿用
        dust = eia.create_acceptance({
            "mine_id": 1, "监测因子": "扬尘", "排放类别": "粉尘",
            "delegation_id": delegation["id"], "signer": "赵工程师",
        })
        blocked = eia.sign_acceptance(dust["acceptance"]["id"], signer="赵工程师")
        assert blocked["ok"] is False
        assert "排水" in blocked["message"]
