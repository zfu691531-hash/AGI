from threading import RLock

from AGI.agents.schemas import AgentVersion


class AgentRuntime:
    def __init__(self):
        self._versions: dict[str, AgentVersion] = {}
        self._lock = RLock()

    def load(self, version: AgentVersion) -> None:
        with self._lock:
            self._versions[version.agent_id] = version.model_copy(deep=True)

    def remove(self, agent_id: str) -> None:
        with self._lock:
            self._versions.pop(agent_id, None)

    def pin(self, agent_id: str) -> AgentVersion:
        with self._lock:
            return self._versions[agent_id].model_copy(deep=True)

    def published(self) -> tuple[AgentVersion, ...]:
        with self._lock:
            return tuple(version.model_copy(deep=True) for version in self._versions.values())


agent_runtime = AgentRuntime()
