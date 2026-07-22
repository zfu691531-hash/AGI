from pathlib import Path
import subprocess

import pytest

from AGI.agents.schemas import AgentDraft, AgentVersion
from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.registry.validation import safe_draft_test, validate_draft
from AGI.services.agent_runtime import ResolvedAgent
from AGI.services.tool_gateway import PendingToolConfirmation, ToolGateway
from Sophie.mcp.client import client_for


def mcp_component(root: Path, policy: str = "confirm_writes"):
    return RegistryComponentDraft(
        component_id="files-mcp", component_type="mcp", origin="user", name="本地文件",
        config={"server_definition_id": "sophie-local-files", "root_path": str(root),
                "enabled_tools": ["list_files", "read_text", "search_files", "file_info", "create_folder", "write_text"],
                "confirmation_policy": policy, "timeout_ms": 10000, "test_cases": []},
    )


def resolved(snapshot):
    draft = AgentDraft(agent_id="files-agent", name="文件助手", personality={"instructions": "安全处理文件"},
                       mcp_tool_version_ids=("mcp-v1",), test_cases=("列出文件",))
    version = AgentVersion(**draft.model_dump(), version_id="agent-v1", version_number=1,
                           component_versions={"files-mcp": "mcp-v1"}, published_at="2026-07-21T00:00:00Z")
    return ResolvedAgent(version, (), (), (), ("files-mcp",), {"agent_id": "files-agent"}, snapshot)


def resolved_with(snapshot, *, tools=(), mcps=()):
    draft = AgentDraft(agent_id="capability-agent", name="能力助手", personality={"instructions": "使用获准能力"},
                       tool_version_ids=tuple(f"{item}-v1" for item in tools),
                       mcp_tool_version_ids=tuple(f"{item}-v1" for item in mcps), test_cases=("验收能力",))
    versions = {item: f"{item}-v1" for item in (*tools, *mcps)}
    version = AgentVersion(**draft.model_dump(), version_id="agent-v1", version_number=1,
                           component_versions=versions, published_at="2026-07-21T00:00:00Z")
    return ResolvedAgent(version, (), (), tuple(tools), tuple(mcps), {"agent_id": "capability-agent"}, snapshot)


def test_mcp_validation_rejects_arbitrary_server(tmp_path):
    draft = mcp_component(tmp_path).model_copy(deep=True)
    draft.config["server_definition_id"] = "run-any-command"
    assert validate_draft(draft, {})[0].code == "unsupported_mcp_server"


def test_mcp_connection_test_discovers_catalogued_tools(tmp_path):
    result = safe_draft_test(mcp_component(tmp_path), {})
    assert result["ok"] is True
    assert {item["name"] for item in result["discovered_tools"]} == {"list_files", "read_text", "search_files", "file_info", "create_folder", "write_text"}


def test_mcp_discovery_does_not_create_configured_root(tmp_path):
    missing_root = tmp_path / "not-created-by-discovery"
    tools = client_for("sophie-local-files", str(missing_root)).discover()
    assert {item["name"] for item in tools} >= {"list_files", "read_text"}
    assert not missing_root.exists()


def test_readonly_mcp_executes_inside_authorized_root(tmp_path):
    (tmp_path / "hello.txt").write_text("hello", encoding="utf-8")
    component = mcp_component(tmp_path)
    snapshot = RegistrySnapshot(snapshot_id="s1", components=(component,), component_versions={"files-mcp": "mcp-v1"})
    result = ToolGateway().plan_mcp("u1", "s1", "m1", "列出目录里的文件", resolved(snapshot), snapshot, {})
    assert "hello.txt" in result.answer
    with pytest.raises(ValueError, match="路径超出授权目录"):
        ToolGateway._safe_target(tmp_path, "../outside")


def test_write_mcp_requires_one_time_confirmation(tmp_path):
    component = mcp_component(tmp_path)
    snapshot = RegistrySnapshot(snapshot_id="s1", components=(component,), component_versions={"files-mcp": "mcp-v1"})
    gateway = ToolGateway()
    pending = gateway.plan_mcp("u1", "s1", "m1", "创建名为“验收目录”的文件夹", resolved(snapshot), snapshot, {})
    assert isinstance(pending, PendingToolConfirmation)
    _, result = gateway.resolve(pending.confirmation_id, "u1", True, snapshot)
    assert result.skill_runs[0]["status"] == "success"
    assert (tmp_path / "验收目录").is_dir()
    with pytest.raises(ValueError, match="tool_confirmation_expired"):
        gateway.resolve(pending.confirmation_id, "u1", True, snapshot)


def test_denied_confirmation_is_an_explicit_failed_result(tmp_path):
    component = mcp_component(tmp_path)
    snapshot = RegistrySnapshot(snapshot_id="s1", components=(component,), component_versions={"files-mcp": "mcp-v1"})
    gateway = ToolGateway()
    pending = gateway.plan_mcp("u1", "s1", "m1", "创建名为“不会创建”的文件夹", resolved(snapshot), snapshot, {})

    _, result = gateway.resolve(pending.confirmation_id, "u1", False, snapshot)

    assert result.success is False
    assert result.skill_runs[0]["status"] == "denied"
    assert not (tmp_path / "不会创建").exists()


def test_confirmation_rejects_component_version_or_config_change(tmp_path):
    component = mcp_component(tmp_path)
    snapshot = RegistrySnapshot(
        snapshot_id="s1",
        components=(component,),
        component_versions={"files-mcp": "mcp-v1"},
    )
    gateway = ToolGateway()
    pending = gateway.plan_mcp(
        "u1", "s1", "m1", "创建名为“不可换版”的文件夹",
        resolved(snapshot), snapshot, {},
    )
    changed = mcp_component(tmp_path / "other-root")
    changed_snapshot = RegistrySnapshot(
        snapshot_id="s2",
        components=(changed,),
        component_versions={"files-mcp": "mcp-v2"},
    )

    with pytest.raises(ValueError, match="tool_confirmation_configuration_changed"):
        gateway.resolve(pending.confirmation_id, "u1", True, changed_snapshot)
    assert not (tmp_path / "不可换版").exists()
    assert not (tmp_path / "other-root" / "不可换版").exists()


def test_mcp_search_info_and_safe_new_text_file(tmp_path):
    (tmp_path / "project-notes.md").write_text("hello", encoding="utf-8")
    component = mcp_component(tmp_path)
    snapshot = RegistrySnapshot(snapshot_id="s1", components=(component,), component_versions={"files-mcp": "mcp-v1"})
    gateway = ToolGateway()

    found = gateway.plan_mcp("u1", "s1", "m1", "查找文件“notes”", resolved(snapshot), snapshot, {})
    assert "project-notes.md" in found.answer
    info = gateway.plan_mcp("u1", "s1", "m2", "文件信息“project-notes.md”", resolved(snapshot), snapshot, {})
    assert "大小：5 字节" in info.answer
    pending = gateway.plan_mcp("u1", "s1", "m3", "写入文件“answer.md”：由 Sophie 创建", resolved(snapshot), snapshot, {})
    assert isinstance(pending, PendingToolConfirmation)
    _, written = gateway.resolve(pending.confirmation_id, "u1", True, snapshot)
    assert written.skill_runs[0]["status"] == "success"
    assert (tmp_path / "answer.md").read_text(encoding="utf-8") == "由 Sophie 创建"


def test_git_mcp_discovers_and_executes_only_readonly_tools(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "README.md").write_text("hello", encoding="utf-8")
    component = RegistryComponentDraft(
        component_id="git-mcp", component_type="mcp", origin="user", name="Git 只读",
        config={"server_definition_id": "sophie-git-readonly", "root_path": str(tmp_path),
                "enabled_tools": ["git_status", "git_log", "git_branches", "git_diff_summary"],
                "confirmation_policy": "auto", "timeout_ms": 10000, "test_cases": []},
    )
    tested = safe_draft_test(component, {})
    assert {item["name"] for item in tested["discovered_tools"]} == {"git_status", "git_log", "git_branches", "git_diff_summary"}
    snapshot = RegistrySnapshot(snapshot_id="s1", components=(component,), component_versions={"git-mcp": "git-mcp-v1"})
    result = ToolGateway().plan_mcp("u1", "s1", "m1", "查看 Git 仓库状态", resolved_with(snapshot, mcps=("git-mcp",)), snapshot, {})
    assert "README.md" in result.answer
    assert result.skill_runs[0]["title"] == "MCP · git_status"


def test_registered_calculator_and_datetime_tools_execute_with_trace():
    calculator = RegistryComponentDraft(component_id="calculator-tool", component_type="tool", origin="system", name="计算",
                                        config={"implementation_ref": "calculator", "read_only": True, "confirmation_policy": "auto", "timeout_ms": 3000})
    clock = RegistryComponentDraft(component_id="datetime-tool", component_type="tool", origin="system", name="时间",
                                   config={"implementation_ref": "datetime", "read_only": True, "confirmation_policy": "auto", "timeout_ms": 3000})
    snapshot = RegistrySnapshot(snapshot_id="s1", components=(calculator, clock),
                                component_versions={"calculator-tool": "calculator-tool-v1", "datetime-tool": "datetime-tool-v1"})
    agent = resolved_with(snapshot, tools=("calculator-tool", "datetime-tool"))
    calculated = ToolGateway().plan_tool("u1", "s1", "m1", "计算：(2 + 3) * 4", agent, snapshot)
    assert calculated.answer.endswith("= 20")
    assert calculated.skill_runs[0]["title"] == "Tool · calculator"
    current = ToolGateway().plan_tool("u1", "s1", "m2", "现在几点", agent, snapshot)
    assert "当前时间" in current.answer
