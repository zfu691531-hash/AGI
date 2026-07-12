"""Sophie 的正式本地启动入口。"""

from __future__ import annotations

from scripts.start_sophie import main as sophie_main


def main(argv: list[str] | None = None) -> int:
    """启动 Sophie，或在 ``--check`` 模式检查已运行的服务。"""
    return sophie_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
