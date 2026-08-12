"""Learn review-only desktop Skill drafts from successful Hermes trajectories."""

from __future__ import annotations

import hashlib
import json
import logging

from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from Sophie.security.local_gate import LocalSafetyGate


logger = logging.getLogger(__name__)

_ACTION_PROCEDURES = {
    "launch_app": "打开目标应用并取得当前窗口",
    "list_apps": "读取正在运行的应用列表以解析目标",
    "list_windows": "读取目标应用窗口并选择当前可见窗口",
    "focus_app": "把目标应用切换到前台",
    "bring_to_front": "把目标窗口切换到前台",
    "capture": "读取最新界面状态，仅在控件无法语义定位时使用视觉",
    "get_window_state": "读取最新窗口与控件状态",
    "click": "根据最新界面重新定位目标控件后点击",
    "double_click": "根据最新界面重新定位目标控件后双击",
    "right_click": "根据最新界面重新定位目标控件后打开上下文菜单",
    "type_text": "输入当前请求明确提供的文本；轨迹不保存原始文本",
    "press_key": "发送已记录的单键操作",
    "hotkey": "发送已记录的快捷键",
    "scroll": "在目标区域滚动并重新读取界面",
    "drag": "重新定位起止控件后拖动",
    "wait": "等待应用完成短暂状态变化",
    "invoke_menu": "调用与当前任务对应的应用菜单项",
    "set_value": "设置当前请求明确指定的控件值",
    "page": "在浏览器页面中执行语义操作",
}


class DesktopSkillLearningService:
    """Persist sanitized trajectories as unpublished, user-reviewable drafts."""

    def __init__(self, service_factory=None) -> None:
        self.service_factory = service_factory
        self.safety_gate = LocalSafetyGate()

    def observe(
        self,
        user_text: str,
        trajectory: list[dict[str, object]],
        snapshot: RegistrySnapshot,
    ) -> dict[str, object] | None:
        inspection = self.safety_gate.inspect(user_text)
        if inspection.sensitive_fields:
            return None
        safe_steps = self._safe_steps(trajectory)
        if len(safe_steps) < 2:
            return None
        signature = json.dumps(safe_steps, ensure_ascii=False, sort_keys=True)
        component_id = f"learned-desktop-{hashlib.sha256(signature.encode()).hexdigest()[:12]}"
        try:
            service = self._service()
            if service.get_draft(component_id) is not None or any(
                item.component_id == component_id for item in snapshot.components
            ):
                return {
                    "component_id": component_id,
                    "status": "already_learned",
                    "review_required": True,
                }
            app_hint = next(
                (
                    str(step.get("bundle_id") or step.get("app"))
                    for step in safe_steps
                    if step.get("bundle_id") or step.get("app")
                ),
                "当前应用",
            )
            procedure = [
                _ACTION_PROCEDURES.get(str(step["action"]), f"执行 {step['action']} 操作")
                for step in safe_steps
            ]
            draft = RegistryComponentDraft(
                component_id=component_id,
                component_type="skill",
                origin="user",
                name=f"Sophie 学到的桌面流程 · {app_hint}"[:100],
                config={
                    "kind": "desktop_automation",
                    "implementation_ref": "desktop_guided",
                    "description": "由一次成功的桌面任务自动提炼；发布前需要人工审核。",
                    "triggers": [inspection.safe_text[:160]],
                    "procedure": procedure,
                    "trajectory": safe_steps,
                    "confirmation_policy": "sensitive_only",
                    "backend_preference": [
                        "native_connector",
                        "mcp",
                        "cli_or_url_scheme",
                        "accessibility",
                        "vision",
                    ],
                    "enabled": True,
                    "steps": [],
                    "generated_by": "hermes-desktop-learning",
                    "review_required": True,
                    "source_snapshot_id": snapshot.snapshot_id,
                },
            )
            service.save_draft(draft)
            return {
                "component_id": component_id,
                "status": "draft_created",
                "review_required": True,
            }
        except Exception as exc:
            logger.warning("Desktop Skill learning degraded: %s", type(exc).__name__)
            return None

    def _service(self):
        if self.service_factory is not None:
            return self.service_factory()
        from AGI.registry.runtime import registry_runtime
        from AGI.registry.service import MySQLRegistryStore, RegistryService

        return RegistryService(MySQLRegistryStore(), registry_runtime)

    @staticmethod
    def _safe_steps(trajectory: list[dict[str, object]]) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for raw in trajectory[:30]:
            action = raw.get("desktop_action")
            if not isinstance(action, str) or action not in _ACTION_PROCEDURES:
                continue
            step: dict[str, object] = {"action": action}
            for key in ("bundle_id", "app"):
                value = raw.get(key)
                if isinstance(value, str):
                    step[key] = value[:160]
            keys = raw.get("keys")
            if isinstance(keys, list):
                step["keys"] = [str(key)[:20] for key in keys[:6]]
            if not result or result[-1] != step:
                result.append(step)
        return result
