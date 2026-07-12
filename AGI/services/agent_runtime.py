from dataclasses import dataclass

from AGI.agents.runtime import AgentRuntime
from AGI.agents.schemas import AgentVersion
from AGI.registry.schemas import RegistrySnapshot


@dataclass(frozen=True)
class ResolvedAgent:
    agent_version: AgentVersion | None
    prompt_component_ids: tuple[str, ...]
    skill_component_ids: tuple[str, ...]
    trace: dict[str, object]


class AgentRequestRuntime:
    def __init__(self, agent_runtime: AgentRuntime):
        self.agent_runtime = agent_runtime

    def resolve(self, agent_id: str | None, snapshot: RegistrySnapshot) -> ResolvedAgent:
        if agent_id is None:
            return ResolvedAgent(None, (), (), {})
        try:
            version = self.agent_runtime.pin(agent_id)
        except KeyError as exc:
            raise ValueError("agent_not_published") from exc

        version_to_component = {
            version_id: component_id
            for component_id, version_id in snapshot.component_versions.items()
        }
        requested = version.prompt_version_ids + version.skill_version_ids
        if any(version_id not in version_to_component for version_id in requested):
            raise ValueError("component_version_missing")

        prompts = tuple(version_to_component[item] for item in version.prompt_version_ids)
        skills = tuple(version_to_component[item] for item in version.skill_version_ids)
        trace = {
            "agent_id": version.agent_id,
            "agent_name": version.name,
            "agent_version_id": version.version_id,
            "agent_version_number": version.version_number,
            "component_versions": version.component_versions,
        }
        return ResolvedAgent(version, prompts, skills, trace)

    @staticmethod
    def apply_to_messages(
        messages: list[dict], resolved: ResolvedAgent,
    ) -> list[dict]:
        if resolved.agent_version is None:
            return messages
        version = resolved.agent_version
        personality = version.personality
        instruction = (
            f"Agent: {version.name}\n{personality.instructions}\n"
            f"Tone: {personality.tone}; answer density: {personality.answer_density}"
        )
        return [{"role": "system", "content": instruction}, *messages]
