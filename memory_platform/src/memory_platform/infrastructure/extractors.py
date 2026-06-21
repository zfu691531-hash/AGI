from __future__ import annotations

import re

from memory_platform.domain.enums import LogicalPolarity, MemoryModality
from memory_platform.domain.models import EmotionSpectrum, EntityMention, MemoryAtom, RawMemoryEvent


class RuleBasedExtractor:
    opinion_keywords = ("觉得", "认为", "喜欢", "不喜欢", "讨厌", "适合", "不适合", "偏好", "希望")
    intent_keywords = ("想", "计划", "提醒", "需要", "明天", "下次", "待办", "安排", "以后")
    observation_keywords = ("总是", "经常", "容易", "反复", "多次")
    deny_keywords = ("不是", "并不是", "没有", "从未", "取消", "不要再记", "纠正")
    uncertain_keywords = ("可能", "也许", "好像", "不确定", "听说")
    negative_keywords = ("焦虑", "难过", "崩溃", "害怕", "不适合", "学不会", "讨厌", "失败")
    positive_keywords = ("开心", "喜欢", "完成", "擅长", "顺利", "满意")
    arousal_keywords = ("崩溃", "生气", "急", "非常", "特别", "马上")

    def extract(self, event: RawMemoryEvent, plugin) -> list[MemoryAtom]:
        segments = [segment.strip() for segment in re.split(r"[。！？!?；;\n]+", event.content) if segment.strip()]
        if not segments:
            segments = [event.content.strip()]

        atoms: list[MemoryAtom] = []
        for segment in segments:
            modalities = self._dedupe_modalities([*self._modalities(segment), *plugin.extra_modalities(segment)])
            modalities = self._dedupe_modalities(plugin.normalize_modalities(segment, modalities))
            atom = MemoryAtom(
                tenant_id=event.tenant_id,
                user_id=event.user_id,
                scene=event.scene,
                source_event_id=event.source_event_id,
                content=segment,
                occurred_at=event.occurred_at,
                recorded_at=event.recorded_at,
                source_type=event.source_type,
                modalities=modalities,
                logical_polarity=plugin.adjust_polarity(segment, self._polarity(segment)),
                emotion=self._emotion(segment),
                psychological_tags=self._dedupe_strings([*self._psychological_tags(segment), *plugin.extra_tags(segment)]),
                entities=self._dedupe_entities([*self._entities(segment, plugin), *plugin.extra_entities(segment)]),
                confidence=self._confidence(segment, modalities),
                importance=self._importance(segment, plugin),
                metadata={
                    **event.metadata,
                    "extractor": "rule_based",
                    "extractor_granularity": "segment",
                    "trace_id": event.trace_id,
                },
            )
            atoms.append(atom)
        return atoms

    def _dedupe_modalities(self, modalities: list[MemoryModality]) -> list[MemoryModality]:
        deduped: list[MemoryModality] = []
        for modality in modalities:
            if modality not in deduped:
                deduped.append(modality)
        return deduped

    def _dedupe_strings(self, values: list[str]) -> list[str]:
        return list(dict.fromkeys(value for value in values if value))

    def _dedupe_entities(self, entities: list[EntityMention]) -> list[EntityMention]:
        deduped: dict[tuple[str, str, str], EntityMention] = {}
        for entity in entities:
            key = (entity.name, entity.type, entity.role)
            deduped.setdefault(key, entity)
        return list(deduped.values())

    def _modalities(self, text: str) -> list[MemoryModality]:
        modalities: list[MemoryModality] = []
        if any(word in text for word in self.opinion_keywords):
            modalities.append(MemoryModality.SUBJECTIVE_OPINION)
        if any(word in text for word in self.intent_keywords):
            modalities.append(MemoryModality.ACTION_INTENT)
        if any(word in text for word in self.observation_keywords):
            modalities.append(MemoryModality.OBSERVATION)
        if not modalities:
            modalities.append(MemoryModality.OBJECTIVE_FACT)
        return modalities

    def _polarity(self, text: str) -> LogicalPolarity:
        if any(word in text for word in self.deny_keywords):
            return LogicalPolarity.DENY
        if any(word in text for word in self.uncertain_keywords):
            return LogicalPolarity.UNCERTAIN
        return LogicalPolarity.ASSERT

    def _emotion(self, text: str) -> EmotionSpectrum:
        valence = "neutral"
        if any(word in text for word in self.negative_keywords):
            valence = "negative"
        if any(word in text for word in self.positive_keywords):
            valence = "positive"
        arousal = "medium" if valence != "neutral" else "calm"
        if any(word in text for word in self.arousal_keywords):
            arousal = "excited"
        if "生气" in text:
            arousal = "angry"
        return EmotionSpectrum(valence=valence, arousal=arousal)

    def _psychological_tags(self, text: str) -> list[str]:
        tags: list[str] = []
        if any(word in text for word in ("不适合", "学不会", "没用", "失败")):
            tags.append("self_doubt")
        if any(word in text for word in ("焦虑", "害怕", "紧张")):
            tags.append("anxiety")
        if any(word in text for word in ("希望", "想", "计划")):
            tags.append("intent")
        return tags

    def _entities(self, text: str, plugin) -> list[EntityMention]:
        entities: list[EntityMention] = []
        for keyword, entity_type in plugin.entity_keywords().items():
            if keyword in text:
                entities.append(EntityMention(name=keyword, type=entity_type))
        english_terms = re.findall(r"[A-Za-z][A-Za-z0-9_+-]{2,}", text)
        for term in english_terms[:5]:
            entities.append(EntityMention(name=term, type="term"))
        return entities

    def _confidence(self, text: str, modalities: list[MemoryModality]) -> float:
        if any(word in text for word in self.uncertain_keywords):
            return 0.32
        scores = []
        for modality in modalities:
            if modality == MemoryModality.OBJECTIVE_FACT:
                scores.append(0.70)
            elif modality == MemoryModality.ACTION_INTENT:
                scores.append(0.62)
            elif modality == MemoryModality.OBSERVATION:
                scores.append(0.52)
            else:
                scores.append(0.55)
        return max(scores or [0.55])

    def _importance(self, text: str, plugin) -> float:
        score = 0.42
        if any(word in text for word in ("总是", "经常", "以后", "提醒", "紧急", "过敏", "跌倒")):
            score += 0.28
        if any(word in text for word in plugin.safety_keywords()):
            score += 0.24
        if any(word in text for word in ("不适合", "学不会", "焦虑")):
            score += 0.14
        return min(1.0, score)
