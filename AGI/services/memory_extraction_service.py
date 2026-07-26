import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Optional

from AGI.config import agi_settings
from AGI.memory.safety import inspect_memory_payload, inspect_text
from AGI.prompts.memory_extraction_prompt import build_extraction_messages, build_jury_messages
from AGI.registry.runtime import registry_runtime
from AGI.registry.stage_prompt_resolver import StagePromptResolver
from AGI.providers.chat_provider import QwenChatProvider
from AGI.providers.provider_factory import create_chat_provider

logger = logging.getLogger(__name__)
_JSON_RE = re.compile(r"\{[\s\S]*\}")
_VERDICTS = {"ACCEPT", "PROVISIONAL", "REJECT", "ABSTAIN"}
_FEATURE_WEIGHTS = {
    "future_utility": .25, "goal_impact": .20, "stability": .20,
    "explicitness": .15, "consequence": .10, "repetition": .05,
    "emotional_salience": .05,
}


def _unit(value, default=0.0) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class JuryVote:
    role: str
    verdict: str
    reason: str = ""
    provider: str = "unknown"
    model: str = "unknown"
    eligible: bool = True
    degradation_reason: str = ""

    @property
    def model_identity(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass
class JuryRoute:
    role: str
    provider_name: str
    model_name: str
    provider: object | None
    degradation_reason: str = ""


@dataclass
class MemoryCandidate:
    should_remember: bool
    intent: str = "none"
    memory_type: str = "episodic"
    level: int = 1
    title: str = ""
    content: str = ""
    evidence_spans: list[str] = field(default_factory=list)
    features: dict[str, float] = field(default_factory=dict)
    importance: float = 0.0
    confidence: float = 0.0
    confidence_components: dict[str, float] = field(default_factory=dict)
    verdict: str = "ABSTAIN"
    review_status: str = "pending"
    jury_votes: list[JuryVote] = field(default_factory=list)
    hard_rejection_reason: str = ""
    novelty: float = 0.0
    goal_relevance: float = 0.0
    emotional_salience: float = 0.0
    reward_signal: float = 0.0
    prediction_error: float = 0.0
    prompt_versions: dict[str, str] = field(default_factory=dict)

    @property
    def requires_review(self) -> bool:
        return self.review_status in {"pending", "provisional"}

    def jury_trace(self) -> dict:
        eligible_models = {vote.model_identity for vote in self.jury_votes if vote.eligible}
        degraded = [vote.degradation_reason for vote in self.jury_votes if vote.degradation_reason]
        return {
            "verdict": self.verdict, "status": self.review_status,
            "requires_review": self.requires_review,
            "hard_rejection_reason": self.hard_rejection_reason or None,
            "heterogeneous_model_count": len(eligible_models),
            "jury_degraded": len(eligible_models) < 3,
            "degradation_reasons": degraded,
            "votes": [asdict(vote) for vote in self.jury_votes],
            "evidence_spans": self.evidence_spans,
            "features": self.features,
            "importance": self.importance,
            "confidence": {**self.confidence_components, "final": self.confidence},
            "prompt_versions": self.prompt_versions,
        }


class MemoryExtractionService:
    """Evidence-bound extraction with a fail-closed, three-role jury."""

    def __init__(
        self,
        chat_provider: QwenChatProvider = None,
        jury_providers: dict[str, object] | None = None,
        jury_routes: dict[str, tuple[str, str]] | None = None,
        stage_prompt_snapshot=None,
    ):
        """Build a three-model jury.

        ``jury_providers`` is primarily an injection seam for tests/deployments. A
        legacy ``chat_provider`` is used only for the extractor; verifier and critic
        still follow their independently configured routes.
        """
        # Pin the published stage-prompt snapshot before extracting.  The
        # asynchronous jury therefore cannot mix Prompt versions mid-review.
        self.stage_prompt_snapshot = stage_prompt_snapshot
        configured = jury_routes or {
            "extractor": (agi_settings.memory_jury_extractor_provider, agi_settings.memory_jury_extractor_model),
            "verifier": (agi_settings.memory_jury_verifier_provider, agi_settings.memory_jury_verifier_model),
            "critic": (agi_settings.memory_jury_critic_provider, agi_settings.memory_jury_critic_model),
        }
        injected = dict(jury_providers or {})
        if chat_provider is not None and "extractor" not in injected:
            configured_family = configured["extractor"][0].lower()
            actual_family = self._infer_provider_name(chat_provider)
            # Reuse the already-live chat provider only when it is the configured
            # extractor family. Search/fallback routing must not silently replace
            # the required Qwen juror with DeepSeek or local.
            if actual_family == configured_family:
                injected["extractor"] = chat_provider
        self.routes: dict[str, JuryRoute] = {}
        for role in ("extractor", "verifier", "critic"):
            provider_name, model_name = configured[role]
            provider = injected.get(role)
            degradation = ""
            if provider is None:
                try:
                    provider = create_chat_provider(provider_name, model_name or None)
                except Exception as exc:
                    degradation = f"provider_initialization_failed:{type(exc).__name__}"
                    logger.warning("Memory jury %s provider initialization failed: %s", role, exc)
            effective_model = self._safe_model_name(provider, model_name)
            self.routes[role] = JuryRoute(role, provider_name, effective_model, provider, degradation)

    def extract(self, user_text: str, assistant_text: str) -> Optional[MemoryCandidate]:
        if not user_text or not user_text.strip():
            return None
        # The memory jury is a secondary processing path and must never receive
        # credentials copied into chat. Prompt-injection directives are removed
        # while leaving ordinary surrounding prose available for extraction.
        safe_user = inspect_text(user_text, field="user_message")
        if safe_user.action == "reject":
            candidate = MemoryCandidate(
                should_remember=False, verdict="REJECT", review_status="rejected",
                hard_rejection_reason="sensitive_information",
            )
            candidate.confidence_components = self._confidence_components(candidate, 0.0, [])
            candidate.confidence = self._combine_confidence(candidate.confidence_components)
            return candidate
        safe_assistant = inspect_text(
            assistant_text or "", field="assistant_message", sensitive_policy="redact",
        )
        user_text = safe_user.sanitized
        assistant_text = safe_assistant.sanitized
        stage_prompts = StagePromptResolver(self.stage_prompt_snapshot or registry_runtime.pin_request())
        prompt_trace: dict[str, str] = {}
        try:
            route = self.routes["extractor"]
            if route.provider is None:
                logger.warning("AGI memory extractor unavailable; chat continues without write: %s", route.degradation_reason)
                return self._degraded_without_candidate(route.degradation_reason or "provider_unavailable")
            extractor_prompt = stage_prompts.resolve("memory-extractor-policy", __import__("AGI.prompts.memory_extraction_prompt", fromlist=["MEMORY_EXTRACTION_PROMPT"]).MEMORY_EXTRACTION_PROMPT)
            prompt_trace = stage_prompts.trace(extractor_prompt)
            raw = route.provider.chat(build_extraction_messages(user_text, assistant_text or "", extractor_prompt.content), enable_thinking=False, enable_search=False)
            candidate = self._parse(raw, user_text=user_text)
            if not candidate:
                return self._degraded_without_candidate("invalid_extractor_response")
        except Exception as exc:
            logger.warning("AGI memory extractor unavailable; chat continues without write: %s", exc)
            return self._degraded_without_candidate(f"provider_call_failed:{type(exc).__name__}")

        extractor_route = self.routes["extractor"]
        votes = [JuryVote("extractor", candidate.verdict, self._extract_reason(raw),
                          extractor_route.provider_name, extractor_route.model_name)]
        review_payload = self._candidate_payload(candidate)
        # The two independent reviewers run in parallel; extraction remains the
        # prerequisite because both reviewers must inspect the same frozen candidate.
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="memory-jury") as executor:
            futures = {role: executor.submit(self._review, role, user_text, review_payload, stage_prompts) for role in ("verifier", "critic")}
            for role in ("verifier", "critic"):
                vote, resolved_prompt = futures[role].result()
                votes.append(vote)
                prompt_trace.update(stage_prompts.trace(resolved_prompt))
        self._adjudicate(candidate, votes)
        candidate.prompt_versions = dict(prompt_trace)
        return candidate

    def _degraded_without_candidate(self, reason: str) -> MemoryCandidate:
        votes: list[JuryVote] = []
        for role in ("extractor", "verifier", "critic"):
            route = self.routes[role]
            role_reason = reason if role == "extractor" else "missing_extractor_candidate"
            votes.append(JuryVote(role, "ABSTAIN", role_reason, route.provider_name,
                                  route.model_name, False, role_reason))
        candidate = MemoryCandidate(
            should_remember=False, verdict="PROVISIONAL", review_status="provisional",
            jury_votes=votes,
        )
        candidate.confidence_components = self._confidence_components(candidate, 0.0, votes)
        candidate.confidence = self._combine_confidence(candidate.confidence_components)
        return candidate

    def _review(self, role: str, user_text: str, review_payload: dict, stage_prompts: StagePromptResolver):
        route = self.routes[role]
        if route.provider is None:
            from AGI.prompts.memory_extraction_prompt import JURY_ROLE_PROMPTS
            return JuryVote(role, "ABSTAIN", "provider_unavailable", route.provider_name,
                            route.model_name, False, route.degradation_reason or "provider_unavailable"), stage_prompts.resolve(f"memory-{role}-policy", JURY_ROLE_PROMPTS[role])
        try:
            from AGI.prompts.memory_extraction_prompt import JURY_ROLE_PROMPTS
            prompt = stage_prompts.resolve(f"memory-{role}-policy", JURY_ROLE_PROMPTS[role])
            review_raw = route.provider.chat(build_jury_messages(role, user_text, review_payload, prompt.content), enable_thinking=False, enable_search=False)
            return self._parse_vote(role, review_raw, route), prompt
        except Exception as exc:
            logger.warning("Memory jury role %s unavailable; recorded ABSTAIN: %s", role, exc)
            return JuryVote(role, "ABSTAIN", "provider_unavailable", route.provider_name,
                            route.model_name, False, f"provider_call_failed:{type(exc).__name__}"), stage_prompts.resolve(f"memory-{role}-policy", JURY_ROLE_PROMPTS[role])

    @staticmethod
    def _safe_model_name(provider: object | None, configured_model: str) -> str:
        if provider is None:
            return configured_model or "unknown"
        try:
            value = getattr(provider, "model_name", None)
            return str(value or configured_model or "unknown")
        except Exception:
            return configured_model or "unknown"

    @staticmethod
    def _infer_provider_name(provider: object) -> str:
        explicit = getattr(provider, "provider_name", None)
        if explicit:
            return str(explicit).lower()
        name = provider.__class__.__name__.lower()
        if "deepseek" in name:
            return "deepseek"
        if "qwen" in name:
            return "qwen"
        if "openai" in name or "ollama" in name or "local" in name:
            return "local"
        return "unknown"

    @staticmethod
    def _json(raw: str) -> dict | None:
        if not raw:
            return None
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
            text = re.sub(r"\n?```$", "", text).strip()
        match = _JSON_RE.search(text)
        if not match:
            return None
        try:
            value = json.loads(match.group(0))
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None

    @classmethod
    def _parse(cls, raw: str, user_text: str | None = None) -> Optional[MemoryCandidate]:
        data = cls._json(raw)
        if data is None:
            return None
        should = data.get("should_remember") is True or str(data.get("should_remember", "")).lower() == "true"
        intent = str(data.get("intent", "store" if should else "none") or "none").lower()
        if intent not in {"store", "correct", "forget", "none"}: intent = "none"
        memory_type = str(data.get("memory_type", "episodic") or "episodic").lower()
        if memory_type not in {"working", "episodic", "semantic", "preference", "procedural"}: memory_type = "semantic"
        try: level = max(0, min(4, int(data.get("level", 1))))
        except (TypeError, ValueError): level = 1

        supplied_spans = data.get("evidence_spans") if isinstance(data.get("evidence_spans"), list) else []
        supplied_spans = [str(item).strip()[:500] for item in supplied_spans if str(item).strip()]
        spans = list(dict.fromkeys(item for item in supplied_spans if user_text is None or item in user_text))
        evidence_ratio = len(spans) / len(supplied_spans) if supplied_spans else 0.0
        feature_data = data.get("features") if isinstance(data.get("features"), dict) else data
        features = {key: _unit(feature_data.get(key, 0)) for key in _FEATURE_WEIGHTS}
        importance = round(sum(features[key] * weight for key, weight in _FEATURE_WEIGHTS.items()), 4)
        # Compatibility is deliberately limited to direct parser callers; production always
        # supplies user_text and therefore never trusts model-reported final scores.
        if user_text is None and not any(key in feature_data for key in _FEATURE_WEIGHTS):
            importance = _unit(data.get("importance", 0))
        verdict = str(data.get("verdict", "ACCEPT" if should else "REJECT")).upper()
        if verdict not in _VERDICTS: verdict = "ABSTAIN"
        safety = inspect_memory_payload({
            "title": str(data.get("title", "") or "")[:255],
            "content": str(data.get("content", "") or "")[:12000],
            "evidence_spans": spans,
        })
        safe_payload = safety.sanitized
        hard_rejection_reason = ""
        if user_text is not None and should and not spans:
            verdict = "REJECT"
            hard_rejection_reason = "missing_valid_user_evidence"
        elif safety.action == "reject":
            verdict = "REJECT"
            hard_rejection_reason = "sensitive_information"
        signals = {key: _unit(data.get(key, features.get(key, 0))) for key in ("novelty", "goal_relevance", "emotional_salience", "reward_signal", "prediction_error")}
        candidate = MemoryCandidate(
            should_remember=False, intent=intent, memory_type=memory_type, level=level,
            title=safe_payload["title"], content=safe_payload["content"],
            evidence_spans=safe_payload["evidence_spans"], features=features, importance=importance, verdict=verdict,
            hard_rejection_reason=hard_rejection_reason, **signals,
        )
        # Before jury adjudication, this represents only the extractor's proposal.
        candidate.should_remember = should and intent in {"store", "correct"} and verdict == "ACCEPT" and (user_text is None or bool(spans))
        candidate.confidence_components = cls._confidence_components(candidate, evidence_ratio, [JuryVote("extractor", verdict)])
        candidate.confidence = cls._combine_confidence(candidate.confidence_components)
        if user_text is None and not any(key in feature_data for key in _FEATURE_WEIGHTS) and "confidence" in data:
            candidate.confidence = _unit(data.get("confidence"))
        return candidate

    @staticmethod
    def _parse_vote(role: str, raw: str, route: JuryRoute | None = None) -> JuryVote:
        data = MemoryExtractionService._json(raw)
        provider_name = route.provider_name if route else "unknown"
        model_name = route.model_name if route else "unknown"
        if not data:
            return JuryVote(role, "ABSTAIN", "invalid_response", provider_name, model_name,
                            False, "invalid_response")
        verdict = str(data.get("verdict", "ABSTAIN")).upper()
        if verdict not in _VERDICTS: verdict = "ABSTAIN"
        eligible = verdict != "ABSTAIN"
        reason = inspect_text(
            str(data.get("reason", "") or "")[:1000],
            field="jury_reason", sensitive_policy="redact",
        ).sanitized
        return JuryVote(role, verdict, reason,
                        provider_name, model_name, eligible,
                        "" if eligible else "model_abstained")

    @staticmethod
    def _extract_reason(raw: str) -> str:
        data = MemoryExtractionService._json(raw) or {}
        return inspect_text(
            str(data.get("reason", "") or "")[:1000],
            field="jury_reason", sensitive_policy="redact",
        ).sanitized

    @staticmethod
    def _candidate_payload(candidate: MemoryCandidate) -> dict:
        return {"intent": candidate.intent, "memory_type": candidate.memory_type, "level": candidate.level,
                "title": candidate.title, "content": candidate.content, "evidence_spans": candidate.evidence_spans,
                "features": candidate.features}

    @classmethod
    def _adjudicate(cls, candidate: MemoryCandidate, votes: list[JuryVote]) -> None:
        # A model identity may cast at most one eligible vote. Repeating one model
        # with three prompts improves role diversity, but is not a three-model jury.
        seen: set[str] = set()
        normalized_votes: list[JuryVote] = []
        for vote in votes:
            if not vote.eligible:
                normalized_votes.append(vote)
                continue
            if vote.model_identity in seen:
                normalized_votes.append(JuryVote(
                    vote.role, vote.verdict, vote.reason, vote.provider, vote.model,
                    False, "duplicate_physical_model",
                ))
                continue
            seen.add(vote.model_identity)
            normalized_votes.append(vote)
        votes = normalized_votes
        candidate.jury_votes = votes
        if candidate.hard_rejection_reason:
            candidate.verdict = "REJECT"
            candidate.review_status = "rejected"
            candidate.should_remember = False
            candidate.confidence_components = cls._confidence_components(candidate, 1.0 if candidate.evidence_spans else 0.0, votes)
            candidate.confidence = cls._combine_confidence(candidate.confidence_components)
            return
        eligible_votes = [vote for vote in votes if vote.eligible]
        if len(eligible_votes) < 3 or len({vote.model_identity for vote in eligible_votes}) < 3:
            candidate.verdict = "PROVISIONAL"
            candidate.review_status = "provisional"
            candidate.should_remember = False
            evidence_ratio = 1.0 if candidate.evidence_spans else 0.0
            candidate.confidence_components = cls._confidence_components(candidate, evidence_ratio, votes)
            candidate.confidence = cls._combine_confidence(candidate.confidence_components)
            return
        counts = Counter(vote.verdict for vote in eligible_votes)
        majority = next((verdict for verdict, count in counts.items() if count >= 2), None)
        candidate.verdict = majority or "ABSTAIN"
        candidate.review_status = {"ACCEPT": "accepted", "PROVISIONAL": "provisional", "REJECT": "rejected"}.get(candidate.verdict, "pending")
        candidate.should_remember = candidate.verdict == "ACCEPT" and candidate.intent in {"store", "correct"} and bool(candidate.evidence_spans) and bool(candidate.content.strip())
        evidence_ratio = 1.0 if candidate.evidence_spans else 0.0
        candidate.confidence_components = cls._confidence_components(candidate, evidence_ratio, votes)
        candidate.confidence = cls._combine_confidence(candidate.confidence_components)

    @staticmethod
    def _confidence_components(candidate: MemoryCandidate, evidence_ratio: float, votes: list[JuryVote]) -> dict[str, float]:
        eligible = [v for v in votes if v.eligible]
        agreement = max(Counter(v.verdict for v in eligible).values(), default=0) / 3
        verifier = next((v.verdict for v in eligible if v.role == "verifier"), "ABSTAIN")
        extraction = {"ACCEPT": 1.0, "PROVISIONAL": .6, "REJECT": .15, "ABSTAIN": .3}[verifier]
        return {
            "source": 1.0 if candidate.evidence_spans else 0.0,
            "extraction": round(extraction * evidence_ratio, 4),
            "fact": round(.6 * candidate.features.get("stability", 0) + .4 * candidate.features.get("explicitness", 0), 4),
            "jury": round(agreement, 4),
            "evidence": round(evidence_ratio, 4),
        }

    @staticmethod
    def _combine_confidence(parts: dict[str, float]) -> float:
        weights = {"source": .30, "extraction": .25, "fact": .15, "jury": .20, "evidence": .10}
        return round(sum(parts.get(key, 0) * weight for key, weight in weights.items()), 4)
