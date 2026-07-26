import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PURE_PACKAGES = (ROOT / "Sophie" / "contracts", ROOT / "Sophie" / "ports")
FORBIDDEN_ROOTS = {"AGI", "Base", "fastapi", "pymysql", "redis", "pymilvus", "sqlalchemy"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_runtime_contracts_and_ports_are_infrastructure_free():
    files = [path for package in PURE_PACKAGES for path in package.glob("*.py")]
    violations = {str(path.relative_to(ROOT)): sorted(_imports(path) & FORBIDDEN_ROOTS) for path in files if _imports(path) & FORBIDDEN_ROOTS}
    assert not violations


def test_repository_map_documents_legacy_adapter_boundary():
    content = (ROOT / "docs" / "architecture" / "REPOSITORY_MAP.md").read_text(encoding="utf-8")
    assert "AGIChatService" in content
    assert "SSE" in content


def test_multi_developer_boundaries_are_documented():
    collaboration_rules = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    architecture = (
        ROOT
        / "docs"
        / "architecture"
        / "PHASE2_MULTI_DEVELOPER_ARCHITECTURE.md"
    ).read_text(encoding="utf-8")

    assert "一个变更只选择一个主模块" in collaboration_rules
    assert "模块化单体" in architecture
    assert "AGI/services/chat_service.py" in architecture
    assert "Sophie/contracts/runtime.py" in architecture
