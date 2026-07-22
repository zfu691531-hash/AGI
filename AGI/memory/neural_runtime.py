from __future__ import annotations

import json
import uuid
from datetime import datetime

from AGI.memory.dream_runtime import DreamRuntime, SYNAPSE_TYPE_WHITELIST, normalize_synapse_type
from AGI.models.db.cognitive_memory import AGIMemoryNeuralEvent, AGIMemoryNeuralState, AGIMemorySynapse


REGION_LABELS = {
    "language": "语言网络",
    "thalamus": "丘脑",
    "prefrontal": "前额叶",
    "hippocampus": "海马体",
    "amygdala": "杏仁核",
    "basal_ganglia": "基底节",
    "cerebellum": "小脑",
    "neocortex": "新皮层",
    "default_mode": "默认模式网络",
}


def _clip(value: float) -> float:
    return round(max(0.0, min(1.0, float(value or 0))), 4)


class NeuralMemoryRuntime:
    """Coordinates region-like processors around persisted memory engrams."""

    @staticmethod
    def region_activation(memory_type: str, *, novelty: float = .5, goal_relevance: float = .5,
                          emotional_salience: float = 0, reward_signal: float = 0,
                          prediction_error: float = 0, consolidation: bool = False) -> dict[str, float]:
        activations = {
            "language": .72,
            "thalamus": .64,
            "prefrontal": max(.28, goal_relevance),
            "hippocampus": max(.22, novelty if memory_type in {"working", "episodic"} else novelty * .65),
            "amygdala": max(.12, emotional_salience),
            "basal_ganglia": max(.12, reward_signal),
            "cerebellum": max(.1, prediction_error if memory_type == "procedural" else prediction_error * .55),
            "neocortex": .76 if memory_type in {"semantic", "preference", "procedural"} else .38,
            "default_mode": .9 if consolidation else .12,
        }
        return {key: _clip(value) for key, value in activations.items()}

    def encode(self, record, signals: dict | None = None) -> dict:
        signals = signals or {}
        novelty = _clip(signals.get("novelty", .5))
        goal = _clip(signals.get("goal_relevance", record.importance))
        emotional = _clip(signals.get("emotional_salience", .65 if record.memory_type == "preference" else .15))
        reward = _clip(signals.get("reward_signal", .45 if record.memory_type == "procedural" else .1))
        error = _clip(signals.get("prediction_error", .45 if record.memory_type == "procedural" else .1))
        regions = self.region_activation(
            record.memory_type, novelty=novelty, goal_relevance=goal,
            emotional_salience=emotional, reward_signal=reward, prediction_error=error,
        )
        row = AGIMemoryNeuralState.find_one_by(memory_id=record.memory_id)
        payload = dict(
            user_id=record.user_id, agent_id=record.agent_id, novelty=novelty,
            goal_relevance=goal, emotional_salience=emotional, reward_signal=reward,
            prediction_error=error, regions_json=json.dumps(regions, ensure_ascii=False),
            consolidation_state="cortical" if record.level >= 3 else "hippocampal",
        )
        if row:
            row.update(**payload)
        else:
            AGIMemoryNeuralState(memory_id=record.memory_id, **payload).save()
        self.trace(record.user_id, record.agent_id, record.source_session_id, "encode", [record.memory_id], regions, signals)
        return {"signals": {"novelty": novelty, "goal_relevance": goal, "emotional_salience": emotional,
                            "reward_signal": reward, "prediction_error": error}, "regions": regions,
                "consolidation_state": payload["consolidation_state"]}

    def activate(self, user_id: str, agent_id: str | None, memories: list, *, phase: str,
                 session_uuid: str | None = None, extra_regions: dict | None = None) -> dict:
        aggregate = {key: 0.0 for key in REGION_LABELS}
        memory_ids = []
        now = datetime.now()
        for memory in memories:
            memory_ids.append(memory.memory_id)
            state = AGIMemoryNeuralState.find_one_by(memory_id=memory.memory_id)
            if not state:
                self.encode(memory)
                state = AGIMemoryNeuralState.find_one_by(memory_id=memory.memory_id)
            regions = json.loads(state.regions_json or "{}") if state else self.region_activation(memory.memory_type)
            for key, value in regions.items(): aggregate[key] = max(aggregate.get(key, 0), float(value))
            # Offline replay is synthetic and must never masquerade as proven
            # prompt utility. Only online retrieval/use updates usage counters.
            if state and phase != "offline_replay":
                state.update(activation_count=state.activation_count + 1, last_activated_at=now)
        for key, value in (extra_regions or {}).items(): aggregate[key] = max(aggregate.get(key, 0), float(value))
        aggregate = {key: _clip(value) for key, value in aggregate.items()}
        self.trace(user_id, agent_id, session_uuid, phase, memory_ids, aggregate, {
            "count": len(memory_ids), "synapses_changed": 0,
            "awaiting_outcome_feedback": phase != "offline_replay",
        })
        return {"phase": phase, "regions": aggregate, "memory_ids": memory_ids,
                "synapses_changed": 0, "awaiting_outcome_feedback": phase != "offline_replay"}

    def feedback(
        self, user_id: str, agent_id: str | None, memory_ids: list[str], *,
        outcome: str, session_uuid: str | None = None, reward: float | None = None,
        evidence_pairs: list[dict] | None = None, permission_filter=None,
    ) -> dict:
        """Apply delayed outcome feedback after a recalled answer is evaluated.

        A successful response reinforces only explicitly attributed/evidenced
        pairs. Mere presence in the same answer is deliberately insufficient.
        A correction never creates an edge; it weakens existing paths and
        raises prediction error on the involved engrams.
        """
        if outcome not in {"success", "correction"}:
            raise ValueError("outcome_must_be_success_or_correction")
        ids = list(dict.fromkeys(
            item for item in memory_ids if item and (permission_filter is None or permission_filter(item))
        ))
        changed, details = 0, []
        if outcome == "success":
            # The caller derives these from anchored answer attribution. An
            # empty list means reward was observed but no pairwise relationship
            # was proven, so no synapse is changed.
            for pair in evidence_pairs or []:
                if pair.get("source") not in ids or pair.get("target") not in ids:
                    continue
                result = self._reinforce_pair(user_id, agent_id, pair, reward=reward)
                if result:
                    changed += 1; details.append(result)
            # Explicit user feedback may improve each used Engram's utility
            # signal even when no pairwise relation was proven. It must not
            # synthesize edges between otherwise unrelated memories.
            utility = _clip(.7 if reward is None else reward)
            for memory_id in ids:
                state = AGIMemoryNeuralState.find_one_by(memory_id=memory_id)
                if state and getattr(state, "user_id", user_id) == user_id:
                    state.update(reward_signal=max(float(state.reward_signal or 0), utility))
        else:
            # API callers pass an explicit (possibly empty) list recovered from
            # the answer Trace. ``None`` retains the lower-level legacy behavior
            # for trusted internal callers, while [] deliberately weakens none.
            correction_pairs = evidence_pairs
            if correction_pairs is None:
                correction_pairs = [
                    {"source": source, "target": target}
                    for index, source in enumerate(ids) for target in ids[index + 1:]
                ]
            for pair in correction_pairs:
                source, target = pair.get("source"), pair.get("target")
                if source not in ids or target not in ids or source == target:
                    continue
                result = self._weaken_pair(user_id, agent_id, source, target)
                if result:
                    changed += 1; details.append(result)
            for memory_id in ids:
                state = AGIMemoryNeuralState.find_one_by(memory_id=memory_id)
                if state and getattr(state, "user_id", user_id) == user_id:
                    state.update(prediction_error=_clip(max(state.prediction_error, .8)), reward_signal=0)
        regions = self.region_activation("procedural", reward_signal=reward or (.75 if outcome == "success" else 0),
                                         prediction_error=.9 if outcome == "correction" else .05)
        signals = {"outcome": outcome, "reward": _clip(reward if reward is not None else (1 if outcome == "success" else 0)),
                   "synapses_changed": changed, "changes": details}
        self.trace(user_id, agent_id, session_uuid, "outcome_feedback", ids, regions, signals)
        return {**signals, "memory_ids": ids, "regions": regions}

    def _reinforce_pair(self, user_id: str, agent_id: str | None, pair: dict, *, reward: float | None = None):
        source, target = str(pair.get("source") or ""), str(pair.get("target") or "")
        relation = normalize_synapse_type(pair.get("relation_type") or "CO_ACTIVATED")
        if not source or not target or source == target or relation not in SYNAPSE_TYPE_WHITELIST:
            return None
        left, right = sorted((source, target))
        stored_relation = "coactivated" if relation == "CO_ACTIVATED" else relation.lower()
        filters = {"user_id": user_id, "source_memory_id": left,
                   "target_memory_id": right, "relation_type": stored_relation}
        if agent_id is not None: filters["agent_id"] = agent_id
        row = next((candidate for candidate in AGIMemorySynapse.find_by(limit=10, **filters)
                    if self._same_scope(candidate, user_id, agent_id)), None)
        increment = .02 + .06 * _clip(1 if reward is None else reward)
        if row:
            if not self._same_scope(row, user_id, agent_id): return None
            count = row.coactivation_count + 1
            row.update(coactivation_count=count, weight=min(.98, row.weight + increment),
                       polarity=-1 if relation == "CONTRADICTS" else 1,
                       plasticity_state="stable" if count >= 3 else "labile", last_reinforced_at=datetime.now())
            action = "reinforced"
        else:
            AGIMemorySynapse(
                synapse_id=uuid.uuid4().hex, user_id=user_id, agent_id=agent_id,
                source_memory_id=left, target_memory_id=right, relation_type=stored_relation,
                polarity=-1 if relation == "CONTRADICTS" else 1,
                weight=.44 + increment, coactivation_count=1,
            ).save(); action = "created"
        return {"source": left, "target": right, "relation_type": relation,
                "action": action, "evidence": str(pair.get("evidence") or "outcome_feedback")[:240]}

    def _weaken_pair(self, user_id: str, agent_id: str | None, source: str, target: str):
        left, right = sorted((source, target))
        filters = {"user_id": user_id, "source_memory_id": left, "target_memory_id": right}
        if agent_id is not None: filters["agent_id"] = agent_id
        rows = AGIMemorySynapse.find_by(limit=50, **filters)
        changed = 0
        for row in rows:
            if self._same_scope(row, user_id, agent_id):
                row.update(weight=max(.05, row.weight - .16), plasticity_state="weakening")
                changed += 1
        return {"source": left, "target": right, "action": "weakened", "edge_count": changed} if changed else None

    @staticmethod
    def _same_scope(row, user_id: str, agent_id: str | None) -> bool:
        return getattr(row, "user_id", user_id) == user_id and getattr(row, "agent_id", agent_id) == agent_id

    @staticmethod
    def trace(user_id: str, agent_id: str | None, session_uuid: str | None, phase: str,
              memory_ids: list[str], regions: dict, signals: dict):
        AGIMemoryNeuralEvent(
            event_id=uuid.uuid4().hex, user_id=user_id, agent_id=agent_id, session_uuid=session_uuid,
            phase=phase, regions_json=json.dumps(regions, ensure_ascii=False),
            memory_ids_json=json.dumps(memory_ids, ensure_ascii=False),
            signals_json=json.dumps(signals, ensure_ascii=False, default=str),
        ).save()

    def scope_snapshot(self, user_id: str, agent_id: str | None) -> dict:
        filters = {"user_id": user_id}
        if agent_id: filters["agent_id"] = agent_id
        states = AGIMemoryNeuralState.find_by(limit=500, order_by="updated_at", order="DESC", **filters)
        if agent_id is None: states = [row for row in states if row.agent_id is None]
        aggregate = {key: 0.0 for key in REGION_LABELS}
        items = []
        for row in states:
            regions = json.loads(row.regions_json or "{}")
            for key, value in regions.items(): aggregate[key] = max(aggregate.get(key, 0), float(value))
            items.append({"memory_id": row.memory_id, "signals": {
                "novelty": row.novelty, "goal_relevance": row.goal_relevance,
                "emotional_salience": row.emotional_salience, "reward_signal": row.reward_signal,
                "prediction_error": row.prediction_error,
            }, "regions": regions, "activation_count": row.activation_count,
                "consolidation_state": row.consolidation_state})
        synapses = AGIMemorySynapse.find_by(limit=300, order_by="weight", order="DESC", **filters)
        if agent_id is None: synapses = [row for row in synapses if row.agent_id is None]
        return {"regions": {key: _clip(value) for key, value in aggregate.items()}, "engrams": items,
                "synapses": [{"synapse_id": row.synapse_id, "source": row.source_memory_id,
                              "target": row.target_memory_id, "relation_type": row.relation_type,
                              "polarity": row.polarity, "weight": row.weight,
                              "coactivation_count": row.coactivation_count,
                              "plasticity_state": row.plasticity_state} for row in synapses]}

    def forget(self, user_id: str, agent_id: str | None, memory_id: str) -> dict[str, int]:
        """Remove an engram's neural state and every synapse incident to it.

        Neural events remain as an append-only audit trail, but contain no memory
        content.  This mirrors the product's distinction between deletion and
        operational trace retention.
        """
        self.trace(
            user_id, agent_id, None, "forget", [memory_id],
            {key: 0.0 for key in REGION_LABELS}, {"content_retained": False},
        )
        state = AGIMemoryNeuralState.find_one_by(memory_id=memory_id)
        if state:
            if not state.delete():
                raise RuntimeError("memory_neural_state_delete_failed")
        removed_synapses = 0
        seen: set[int] = set()
        incident = (
            AGIMemorySynapse.find_by(limit=1000, source_memory_id=memory_id)
            + AGIMemorySynapse.find_by(limit=1000, target_memory_id=memory_id)
        )
        for synapse in incident:
            if synapse.id is not None and synapse.id not in seen:
                seen.add(synapse.id)
                if not synapse.delete():
                    raise RuntimeError("memory_synapse_delete_failed")
                removed_synapses += 1
        return {"neural_states": 1 if state else 0, "synapses": removed_synapses}

    def consolidate(self, user_id: str, agent_id: str | None, memories: list) -> dict:
        ranked = []
        for memory in memories:
            state = AGIMemoryNeuralState.find_one_by(memory_id=memory.memory_id)
            if not state:
                self.encode(memory); state = AGIMemoryNeuralState.find_one_by(memory_id=memory.memory_id)
            urgency = memory.importance + (state.novelty if state else .5) + (state.prediction_error if state else 0)
            urgency += .3 if not state or state.activation_count < 2 else 0
            ranked.append((urgency, memory, state))
        replayed = [item[1] for item in sorted(ranked, key=lambda value: value[0], reverse=True)[:24]]
        scope_filter = lambda memory: (
            getattr(memory, "user_id", user_id) == user_id
            and getattr(memory, "agent_id", agent_id) == agent_id
        )
        filters = {"user_id": user_id}
        if agent_id is not None: filters["agent_id"] = agent_id
        existing = AGIMemorySynapse.find_by(limit=500, **filters)
        existing_relations = [{"source": row.source_memory_id, "target": row.target_memory_id,
                               "relation_type": row.relation_type} for row in existing if self._same_scope(row, user_id, agent_id)]
        plan = DreamRuntime().plan(replayed, existing_relations=existing_relations, permission_filter=scope_filter)
        activation = self.activate(
            user_id, agent_id, [memory for memory in replayed if scope_filter(memory)], phase="offline_replay",
            extra_regions={"default_mode": .96, "hippocampus": .88, "neocortex": .82},
        )
        established = []
        for edge in plan["edges"]:
            result = self._reinforce_pair(user_id, agent_id, {
                "source": edge["source_memory_id"], "target": edge["target_memory_id"],
                "relation_type": edge["relation_type"], "evidence": ";".join(edge["evidence"]),
            }, reward=.25)
            if result: established.append(result)
        corticalized = []
        for memory in replayed:
            state = AGIMemoryNeuralState.find_one_by(memory_id=memory.memory_id)
            # Real use, durable hierarchy and confidence are independent
            # evidence. Synthetic replay count alone is never sufficient.
            durable = memory.level >= 3 and memory.confidence >= .72
            proven_use = state and state.activation_count >= 3 and memory.confidence >= .68
            if state and self._same_scope(state, user_id, agent_id) and (durable or proven_use):
                state.update(consolidation_state="cortical")
                corticalized.append(memory.memory_id)
        synapses = AGIMemorySynapse.find_by(limit=500, **filters)
        downscaled = 0
        weakening_trace = []
        for row in synapses:
            if self._same_scope(row, user_id, agent_id) and row.coactivation_count <= 1 and row.weight > .12:
                before = row.weight
                row.update(weight=max(.1, row.weight * .92), plasticity_state="weakening")
                downscaled += 1
                weakening_trace.append({"synapse_id": row.synapse_id, "before": before,
                                         "after": max(.1, before * .92), "reason": "weak_single-use_edge"})
        result = {**activation, "replayed_count": len(replayed), "corticalized_memory_ids": corticalized,
                  "established_synapses": established, "downscaled_synapses": downscaled,
                  "dream_plan": plan, "weakening_trace": weakening_trace}
        self.trace(user_id, agent_id, None, "dream_consolidation", [memory.memory_id for memory in replayed],
                   activation["regions"], {"cluster_count": len(plan["clusters"]),
                   "established_synapses": len(established), "downscaled_synapses": downscaled,
                   "prevented_all_pairs": plan["trace"]["prevented_all_pairs"]})
        return result

    def recent_events(self, user_id: str, agent_id: str | None, limit: int = 30) -> list[dict]:
        filters = {"user_id": user_id}
        if agent_id: filters["agent_id"] = agent_id
        rows = AGIMemoryNeuralEvent.find_by(limit=limit, order_by="created_at", order="DESC", **filters)
        if agent_id is None: rows = [row for row in rows if row.agent_id is None]
        return [{"event_id": row.event_id, "phase": row.phase, "regions": json.loads(row.regions_json or "{}"),
                 "memory_ids": json.loads(row.memory_ids_json or "[]"), "signals": json.loads(row.signals_json or "{}"),
                 "created_at": str(row.created_at) if row.created_at else None} for row in rows]
