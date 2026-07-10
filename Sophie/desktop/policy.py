from pathlib import Path

from Sophie.desktop.contracts import DesktopAction, DesktopActionType


class DesktopPermissionPolicy:
    DEFAULT_ALLOWED_APPS = frozenset({"com.tencent.xinWeChat"})

    def __init__(
        self,
        home: Path | None = None,
        allowed_apps: set[str] | frozenset[str] | None = None,
    ):
        self.home = (home or Path.home()).expanduser().resolve()
        self.allowed_roots = tuple(
            (self.home / name).resolve() for name in ("", "Desktop", "Documents", "Downloads")
        )
        self.allowed_apps = frozenset(allowed_apps or self.DEFAULT_ALLOWED_APPS)

    def validate(self, action: DesktopAction) -> DesktopAction:
        if action.action_type is DesktopActionType.OPEN_APP:
            if action.target not in self.allowed_apps:
                raise PermissionError("应用不在 Sophie 的允许列表中")
            return action

        if action.action_type is DesktopActionType.OPEN_BROWSER:
            return action

        if action.action_type is DesktopActionType.OPEN_PATH:
            target = self._validated_home_path(action.target)
            if not target.exists():
                raise ValueError("要打开的文件或目录不存在")
            return action.with_target(str(target))

        if action.action_type is DesktopActionType.CREATE_DIRECTORY:
            target = self._validated_home_path(action.target)
            relative = target.relative_to(self.home)
            if any(part.startswith(".") for part in relative.parts):
                raise PermissionError("不允许创建隐藏目录")
            if not target.parent.exists() or not target.parent.is_dir():
                raise ValueError("目标父目录不存在")
            if target.exists() and not target.is_dir():
                raise ValueError("目标位置已存在同名文件")
            return action.with_target(str(target))

        raise PermissionError("Sophie 不支持这个桌面动作")

    def _validated_home_path(self, value: str) -> Path:
        if not (value or "").strip():
            raise ValueError("路径不能为空")
        target = Path(value).expanduser().resolve(strict=False)
        if not self._is_under(target, self.home):
            raise PermissionError("路径超出 Sophie 允许访问的用户目录")
        return target

    @staticmethod
    def _is_under(target: Path, root: Path) -> bool:
        try:
            target.relative_to(root)
            return True
        except ValueError:
            return False
