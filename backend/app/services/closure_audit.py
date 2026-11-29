"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ClosureAuditService(BaseModuleService):
    MODULE = "closure_audit"
    ENTITY = "闭坑方案"
    OPERATION_TERM = "审核闭坑"
    LIST_FIELDS = ["闭坑范围", "回填方案", "复垦面积", "验收标准", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["闭坑范围", "回填方案", "复垦面积"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"审核闭坑": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """闭坑审查采用环评受理意见前，必须先对本矿做前置核验。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is not None and action == "审核闭坑":
            if not entry.get("mine_id"):
                return None, "闭坑方案未关联矿山，无法办理本矿环评前置核验"
            if entry.get("adopted_acceptance_status") == "已撤销":
                return None, "闭坑采用的环评受理意见已撤销，须重新核验后再审"
            if entry.get("env_verification_status") != "通过":
                return None, ("闭坑审查前必须用有效环评受理意见核验本矿矿山、"
                              "监测因子与授权签发资格；请先办理前置核验")
            if entry.get("adopted_acceptance_status") != "有效":
                return None, "闭坑采用的环评受理意见已失效，须重新核验后再审"
            if entry.get("adopted_acceptance_id") is None:
                return None, "闭坑审查未采用任何环评受理意见，不能审核闭坑"
        return super().run_action(entry_id, action)
