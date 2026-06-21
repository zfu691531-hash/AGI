from enum import Enum


class MemoryLayer(str, Enum):
    RAW = "R"
    FACT = "F"
    EXPERIENCE = "E"
    GENERALIZATION = "G"
    OPINION = "O"
    STATE = "S"
    PREDICTION = "P"


_MEMORY_LAYER_ALIASES = {
    "R": MemoryLayer.RAW,
    "RAW": MemoryLayer.RAW,
    "F": MemoryLayer.FACT,
    "FACT": MemoryLayer.FACT,
    "W": MemoryLayer.FACT,
    "WORKING": MemoryLayer.PREDICTION,
    "E": MemoryLayer.EXPERIENCE,
    "EXPERIENCE": MemoryLayer.EXPERIENCE,
    "G": MemoryLayer.GENERALIZATION,
    "GENERALIZATION": MemoryLayer.GENERALIZATION,
    "O": MemoryLayer.OPINION,
    "OPINION": MemoryLayer.OPINION,
    "S": MemoryLayer.STATE,
    "STATE": MemoryLayer.STATE,
    "P": MemoryLayer.PREDICTION,
    "PREDICTION": MemoryLayer.PREDICTION,
    "M": MemoryLayer.PREDICTION,
    "INTENT": MemoryLayer.PREDICTION,
}


def coerce_memory_layer(value: MemoryLayer | str) -> MemoryLayer:
    if isinstance(value, MemoryLayer):
        return value
    key = str(value).strip().upper()
    if key in _MEMORY_LAYER_ALIASES:
        return _MEMORY_LAYER_ALIASES[key]
    return MemoryLayer(value)


class MemoryStateMode(str, Enum):
    AUTO = "auto"
    LIGHT = "light"
    DEEP = "deep"
    INTERRUPT = "interrupt"


class LogicalPolarity(str, Enum):
    ASSERT = "assert"
    DENY = "deny"
    UNCERTAIN = "uncertain"


class MemoryModality(str, Enum):
    OBJECTIVE_FACT = "objective_fact"
    SUBJECTIVE_OPINION = "subjective_opinion"
    ACTION_INTENT = "action_intent"
    AGENT_EXPERIENCE = "agent_experience"
    OBSERVATION = "observation"


class SourceType(str, Enum):
    USER_DIALOGUE = "user_dialogue"
    AGENT_RESULT = "agent_result"
    STRATEGY_DECISION = "strategy.decision_made"
    SENSOR_EVENT = "sensor_event"
    TOOL_RESULT = "tool_result"
    FEEDBACK = "feedback"


class MemoryStatus(str, Enum):
    ACTIVE = "active"
    CANDIDATE = "candidate"
    CONTRADICTED = "contradicted"
    FROZEN = "frozen"
    DELETED = "deleted"
    DEGRADED = "degraded"
