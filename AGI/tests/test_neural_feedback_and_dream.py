from types import SimpleNamespace

from AGI.memory.dream_runtime import DreamRuntime, SYNAPSE_TYPE_WHITELIST
from AGI.memory.neural_runtime import NeuralMemoryRuntime
from AGI.models.db.cognitive_memory import (
    AGIMemoryNeuralEvent,
    AGIMemoryNeuralState,
    AGIMemorySynapse,
)


def memory(memory_id, title, content, *, memory_type="semantic", agent_id=None, entities=()):
    return SimpleNamespace(
        memory_id=memory_id, user_id="u1", agent_id=agent_id, title=title,
        content=content, memory_type=memory_type, importance=.7,
        confidence=.8, level=2, entities=entities,
    )


class State:
    def __init__(self, memory_id, agent_id=None):
        self.memory_id = memory_id; self.user_id = "u1"; self.agent_id = agent_id
        self.regions_json = "{}"; self.activation_count = 0
        self.prediction_error = .1; self.reward_signal = .1

    def update(self, **fields):
        self.__dict__.update(fields)
        return True


class Edge:
    def __init__(self, source="m1", target="m2", *, agent_id=None, weight=.6):
        self.synapse_id = "edge-1"; self.user_id = "u1"; self.agent_id = agent_id
        self.source_memory_id = source; self.target_memory_id = target
        self.relation_type = "co_activated"; self.polarity = 1
        self.weight = weight; self.coactivation_count = 2; self.plasticity_state = "labile"

    def update(self, **fields):
        self.__dict__.update(fields)
        return True


def test_six_unrelated_memories_do_not_form_fifteen_dream_edges():
    memories = [
        memory("m1", "早餐偏好", "早晨喝无糖豆浆"),
        memory("m2", "部署区域", "服务运行在法兰克福"),
        memory("m3", "宠物信息", "家里养了一只橘猫"),
        memory("m4", "阅读进度", "正在阅读海边的卡夫卡"),
        memory("m5", "交通安排", "周五乘坐高铁去苏州"),
        memory("m6", "界面颜色", "控制台使用深蓝配色"),
    ]

    plan = DreamRuntime().plan(memories)

    assert plan["edges"] == []
    assert plan["clusters"] == []
    assert plan["trace"]["prevented_all_pairs"] == 15
    assert plan["isolated_memory_ids"] == ["m1", "m2", "m3", "m4", "m5", "m6"]


def test_dream_clusters_only_evidenced_local_pairs_and_uses_whitelist():
    memories = [
        memory("m1", "项目北辰部署", "项目北辰部署使用灰度发布", entities=("项目北辰",)),
        memory("m2", "项目北辰复盘", "项目北辰灰度发布降低故障", entities=("项目北辰",)),
        memory("m3", "午餐", "今天午餐吃面条"),
    ]

    plan = DreamRuntime().plan(memories)

    assert len(plan["edges"]) == 1
    assert {plan["edges"][0]["source_memory_id"], plan["edges"][0]["target_memory_id"]} == {"m1", "m2"}
    assert plan["edges"][0]["relation_type"] in SYNAPSE_TYPE_WHITELIST
    assert plan["clusters"][0]["memory_ids"] == ("m1", "m2")
    assert plan["isolated_memory_ids"] == ["m3"]


def test_legacy_coactivation_alone_cannot_recreate_an_all_pairs_cluster():
    memories = [
        memory("m1", "早餐偏好", "早晨喝无糖豆浆"),
        memory("m2", "部署区域", "服务运行在法兰克福"),
        memory("m3", "宠物信息", "家里养了一只橘猫"),
    ]
    legacy = [
        {"source": left.memory_id, "target": right.memory_id, "relation_type": "CO_ACTIVATED"}
        for index, left in enumerate(memories) for right in memories[index + 1:]
    ]

    plan = DreamRuntime().plan(memories, existing_relations=legacy)

    assert plan["edges"] == []
    assert plan["clusters"] == []
    assert plan["trace"]["prevented_all_pairs"] == 3


def test_generic_lexical_overlap_alone_is_not_dream_evidence():
    memories = [
        memory("m1", "主动整理", "模型会主动整理对话中的稳定信息"),
        memory("m2", "主动建议", "模型会主动整理工作中的临时信息"),
    ]

    plan = DreamRuntime().plan(memories)

    assert plan["edges"] == []


def test_recall_activation_records_usage_but_does_not_reinforce_wrong_result(monkeypatch):
    states = {"m1": State("m1"), "m2": State("m2")}
    synapse_queries = []
    monkeypatch.setattr(AGIMemoryNeuralState, "find_one_by", lambda **kwargs: states.get(kwargs["memory_id"]))
    monkeypatch.setattr(AGIMemorySynapse, "find_one_by", lambda **kwargs: synapse_queries.append(kwargs))
    monkeypatch.setattr(AGIMemorySynapse, "find_by", lambda **kwargs: synapse_queries.append(kwargs) or [])
    monkeypatch.setattr(AGIMemoryNeuralEvent, "save", lambda self: 1)

    result = NeuralMemoryRuntime().activate(
        "u1", None, [memory("m1", "a", "a"), memory("m2", "b", "b")], phase="quick_recall",
    )

    assert result["synapses_changed"] == 0
    assert result["awaiting_outcome_feedback"] is True
    assert synapse_queries == []
    assert states["m1"].activation_count == states["m2"].activation_count == 1


def test_success_feedback_reinforces_but_correction_weakens_and_sets_prediction_error(monkeypatch):
    states = {"m1": State("m1"), "m2": State("m2")}
    edge = Edge()
    monkeypatch.setattr(AGIMemoryNeuralState, "find_one_by", lambda **kwargs: states.get(kwargs["memory_id"]))
    monkeypatch.setattr(AGIMemorySynapse, "find_one_by", lambda **_kwargs: edge)
    monkeypatch.setattr(AGIMemorySynapse, "find_by", lambda **_kwargs: [edge])
    monkeypatch.setattr(AGIMemoryNeuralEvent, "save", lambda self: 1)
    runtime = NeuralMemoryRuntime()

    success = runtime.feedback(
        "u1", None, ["m1", "m2"], outcome="success", reward=.8,
        evidence_pairs=[{"source": "m1", "target": "m2", "relation_type": "CO_ACTIVATED",
                         "evidence": "both memories cited in successful answer"}],
    )
    reinforced_weight = edge.weight
    correction = runtime.feedback("u1", None, ["m1", "m2"], outcome="correction")

    assert success["synapses_changed"] == 1
    assert reinforced_weight > .6
    assert correction["synapses_changed"] == 1
    assert edge.weight < reinforced_weight
    assert edge.plasticity_state == "weakening"
    assert states["m1"].prediction_error == states["m2"].prediction_error == .8
    assert states["m1"].reward_signal == states["m2"].reward_signal == 0


def test_success_without_pair_attribution_does_not_build_a_clique(monkeypatch):
    queries = []
    monkeypatch.setattr(AGIMemorySynapse, "find_by", lambda **kwargs: queries.append(kwargs) or [])
    monkeypatch.setattr(AGIMemoryNeuralEvent, "save", lambda self: 1)

    result = NeuralMemoryRuntime().feedback(
        "u1", "writer", ["m1", "m2", "m3"], outcome="success", reward=1,
        permission_filter=lambda memory_id: memory_id != "m3",
    )

    assert result["memory_ids"] == ["m1", "m2"]
    assert result["synapses_changed"] == 0
    assert queries == []


def test_offline_replay_does_not_increment_real_usage(monkeypatch):
    state = State("m1")
    monkeypatch.setattr(AGIMemoryNeuralState, "find_one_by", lambda **_kwargs: state)
    monkeypatch.setattr(AGIMemoryNeuralEvent, "save", lambda self: 1)

    NeuralMemoryRuntime().activate("u1", None, [memory("m1", "a", "a")], phase="offline_replay")

    assert state.activation_count == 0
