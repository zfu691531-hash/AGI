from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from memory_platform.application.commands import (
    ExtractMemoryCommand,
    MemoryLifecycleCommand,
    RecordFeedbackCommand,
    ReflectMemoryCommand,
)
from memory_platform.application.dto import (
    ChatResponse,
    ExtractMemoryResponse,
    FeedbackResponse,
    MemoryGovernanceRequest,
    MemoryGovernanceResponse,
    MemoryLifecycleResponse,
    NodeWriteResult,
    ReflectResponse,
)
from memory_platform.domain.content_refs import ObjectRef, build_object_ref, content_excerpt
from memory_platform.application.queries import ChatQuery, RecallMemoryQuery
from memory_platform.domain.enums import LogicalPolarity, MemoryLayer, MemoryModality, MemoryStatus, SourceType
from memory_platform.domain.models import (
    Evidence,
    MemoryNode,
    RawMemoryEvent,
    RecallItem,
    RecallResult,
    merge_content_newest_first,
)
from memory_platform.domain.policies import (
    ConfidencePolicy,
    MemoryMergePolicy,
    MemoryStateGate,
    RecallScorer,
    rrf_fusion,
)


class ExtractMemoryHandler:
    def __init__(self, repo, vector_index, extractor, registry, multi_store=None) -> None:
        self.repo = repo
        self.vector_index = vector_index
        self.extractor = extractor
        self.registry = registry
        self.multi_store = multi_store
        self.confidence_policy = ConfidencePolicy()
        self.merge_policy = MemoryMergePolicy()

    def handle(self, command: ExtractMemoryCommand) -> ExtractMemoryResponse:
        plugin = self.registry.get(command.scene)
        if self.repo.raw_event_exists(command.tenant_id, command.user_id, command.source_event_id):
            existing_atoms = self.repo.list_atoms_by_source(
                command.tenant_id, command.user_id, command.source_event_id
            )
            nodes = [
                NodeWriteResult(
                    node_id=node_id,
                    memory_id=node_id,
                    subject_type=plugin.subject_type(atom),
                    subject_id=plugin.subject_id(atom),
                    scope=plugin.memory_scope(atom, atom.suggested_layer or plugin.classify_layer(atom)),
                    layer=atom.suggested_layer.value if atom.suggested_layer else "",
                    function=plugin.memory_function(atom, atom.suggested_layer or plugin.classify_layer(atom)),
                    operation="idempotent",
                    confidence=atom.confidence,
                    trace_id=atom.metadata.get("trace_id"),
                    metadata=atom.metadata,
                )
                for atom, node_id in existing_atoms
            ]
            return ExtractMemoryResponse(
                event_id=command.source_event_id,
                idempotent=True,
                atoms=[atom for atom, _ in existing_atoms],
                nodes=nodes,
                events=["MemoryAlreadyExtracted"],
                trace_id=command.trace_id,
            )

        event = RawMemoryEvent(
            tenant_id=command.tenant_id,
            user_id=command.user_id,
            scene=plugin.scene,
            source_event_id=command.source_event_id,
            source_type=command.source_type,
            content=command.content,
            occurred_at=command.occurred_at,
            metadata=command.metadata,
            trace_id=command.trace_id,
        )
        projection_errors_before = self._projection_error_count()
        raw_event_ref = self._put_raw_event_object(event) if command.write else build_object_ref(event.content)
        event.metadata = self._metadata_with_ref(event.metadata, "raw_event", raw_event_ref)
        atoms = self.extractor.extract(event, plugin)
        node_results: list[NodeWriteResult] = []
        events = ["MemoryRawEventRecorded"]

        if not command.write:
            return ExtractMemoryResponse(
                event_id=event.source_event_id,
                atoms=atoms,
                nodes=[],
                events=["MemoryAtomExtracted"],
                trace_id=event.trace_id,
            )

        self.repo.save_raw_event(event)
        projected_nodes: list[MemoryNode] = []
        evidence_projections: list[tuple[MemoryNode, str, str, ObjectRef]] = []
        for atom in atoms:
            layer = plugin.classify_layer(atom)
            atom.suggested_layer = layer
            unit_metadata = self._unit_metadata(atom, layer, plugin)
            default_key = self.merge_policy.normalized_key(atom, layer)
            key = plugin.normalized_key(atom, layer, default_key)
            node = self.repo.find_node_by_key(
                atom.tenant_id,
                atom.user_id,
                atom.scene,
                layer.value,
                key,
                subject_type=unit_metadata["subject_type"],
                subject_id=unit_metadata["subject_id"],
                scope=unit_metadata["scope"],
                function=unit_metadata["function"],
            )
            confidence_before = node.confidence if node else None
            operation = "update"
            if node is None:
                node = self._create_node(atom, layer, key, plugin)
                events.append("MemoryNodeCreated")
            elif node.status == MemoryStatus.FROZEN:
                self._apply_frozen_skip(node, atom, layer, plugin)
                operation = "frozen_skip"
                events.append("MemoryFrozenWriteSkipped")
            elif atom.logical_polarity == LogicalPolarity.DENY:
                self._ensure_node_contract(node, atom, layer, plugin)
                new_confidence = self.confidence_policy.update(node.confidence, atom, supports=False)
                node.contradict(atom, new_confidence)
                operation = "contradict"
                events.append("MemoryContradicted")
            else:
                self._ensure_node_contract(node, atom, layer, plugin)
                new_confidence = self.confidence_policy.update(node.confidence, atom, supports=True)
                node.merge_atom(atom, new_confidence)
                operation = "consolidate"
                events.append("MemoryNodeMerged")

            self._record_evolution(node, operation, atom, confidence_before)
            if operation != "frozen_skip" and self._should_freeze(node):
                node.status = MemoryStatus.FROZEN
                operation = "freeze"
                self._record_evolution(node, operation, atom, confidence_before)
                events.append("MemoryFrozen")

            node.metadata = self._metadata_with_ref(node.metadata, "raw_event", raw_event_ref)
            evidence = self._evidence_for_atom(node, atom.atom_id)
            if evidence:
                evidence_id = self._evidence_id(evidence)
                evidence_ref = self._put_evidence_object(
                    node,
                    evidence_id,
                    atom.content,
                    {
                        "atom_id": atom.atom_id,
                        "source_event_id": atom.source_event_id,
                        "trace_id": atom.metadata.get("trace_id"),
                    },
                )
                evidence.object_uri = evidence_ref.object_uri
                evidence.content_hash = evidence_ref.content_hash
                evidence.content_excerpt = evidence_ref.content_excerpt
                evidence.content = evidence_ref.content_excerpt
                atom.metadata = self._metadata_with_ref(atom.metadata, "evidence", evidence_ref)
                node.metadata = self._metadata_with_ref(node.metadata, "evidence", evidence_ref, append=True)
                evidence_projections.append((node, evidence_id, atom.content, evidence_ref))

            node_ref = self._put_node_snapshot_object(node, full_content=atom.content)
            node.metadata = self._metadata_with_ref(node.metadata, "node_snapshot", node_ref)
            node.metadata["object_uri"] = node_ref.object_uri
            node.metadata["content_hash"] = node_ref.content_hash
            node.metadata["content_excerpt"] = node_ref.content_excerpt
            self.repo.save_node(node)
            self.repo.save_atom(atom, node.node_id)
            self.vector_index.upsert(node)
            projected_nodes.append(node)
            events.append("MemoryProjectionUpdated")
            node_results.append(self._node_write_result(node, operation))

        self.repo.commit()
        degraded = False
        if self.multi_store and self.multi_store.enabled:
            if not hasattr(self.multi_store, "put_raw_event_object"):
                self.multi_store.project_raw_event(event)
            for node in projected_nodes:
                self.multi_store.project_node(node)
            for node, evidence_id, content, ref in evidence_projections:
                if hasattr(self.multi_store, "project_evidence_chunk"):
                    self.multi_store.project_evidence_chunk(node, evidence_id, content, ref)
            if self._projection_error_count() > projection_errors_before:
                degraded = True
                events.append("MemoryMultiStoreProjectionDegraded")
            events.append("MemoryMultiStoreProjectionUpdated")
        if degraded:
            for node in projected_nodes:
                node.metadata["projection_status"] = "compensating"
                node.metadata["projection_degraded"] = True
                node.metadata["projection_errors"] = getattr(self.multi_store, "projection_errors", [])[-5:] if self.multi_store else []
                self.repo.save_node(node)
            for result in node_results:
                result.metadata["projection_status"] = "compensating"
                result.metadata["projection_degraded"] = True
                result.metadata["projection_errors"] = getattr(self.multi_store, "projection_errors", [])[-5:] if self.multi_store else []
            self.repo.commit()
        return ExtractMemoryResponse(
            event_id=event.source_event_id,
            atoms=atoms,
            nodes=node_results,
            events=list(dict.fromkeys(events)),
            trace_id=event.trace_id,
        )

    def _create_node(self, atom, layer: MemoryLayer, key: str, plugin) -> MemoryNode:
        evidence = Evidence(
            atom_id=atom.atom_id,
            source_event_id=atom.source_event_id,
            content=content_excerpt(atom.content),
            confidence=atom.confidence,
            polarity=atom.logical_polarity,
            trace_id=atom.metadata.get("trace_id"),
        )
        unit_metadata = self._unit_metadata(atom, layer, plugin)
        status = self._memory_status(atom.metadata.get("memory_status"))
        return MemoryNode(
            tenant_id=atom.tenant_id,
            user_id=atom.user_id,
            subject_type=unit_metadata["subject_type"],
            subject_id=unit_metadata["subject_id"],
            scope=unit_metadata["scope"],
            scene=atom.scene,
            layer=layer,
            function=unit_metadata["function"],
            node_type=self._node_type(atom, layer),
            title=self.merge_policy.node_title(atom, layer),
            content=content_excerpt(atom.content),
            summary=content_excerpt(atom.content, 160),
            status=status,
            confidence=atom.confidence,
            activation=0.45 + atom.importance * 0.35,
            normalized_key=key,
            evidence=[evidence],
            trace_id=unit_metadata["trace_id"],
            metadata={
                "entities": [entity.model_dump() for entity in atom.entities],
                "modalities": [item.value for item in atom.modalities],
                "psychological_tags": atom.psychological_tags,
                "status": status.value,
                **unit_metadata,
            },
        )

    def _memory_status(self, value: str | None) -> MemoryStatus:
        if not value:
            return MemoryStatus.ACTIVE
        try:
            return MemoryStatus(str(value))
        except ValueError:
            return MemoryStatus.ACTIVE

    def _ensure_node_contract(self, node: MemoryNode, atom, layer: MemoryLayer, plugin) -> None:
        unit_metadata = self._unit_metadata(atom, layer, plugin)
        node.subject_type = unit_metadata["subject_type"]
        node.subject_id = unit_metadata["subject_id"]
        node.scope = unit_metadata["scope"]
        node.function = unit_metadata["function"]
        node.trace_id = unit_metadata["trace_id"]
        node.metadata = {**node.metadata, **unit_metadata}

    def _unit_metadata(self, atom, layer: MemoryLayer, plugin) -> dict:
        subject_type = plugin.subject_type(atom)
        subject_id = plugin.subject_id(atom)
        scope = plugin.memory_scope(atom, layer)
        function = plugin.memory_function(atom, layer)
        classification = {
            "model_version": plugin.classification_version(),
            "prediction": {
                "subject_type": subject_type,
                "subject_id": subject_id,
                "scope": scope,
                "layer": layer.value,
                "function": function,
            },
            "confidence": atom.confidence,
            "fallback_used": True,
            "fallback": "rule_baseline",
        }
        return {
            "memory_unit_schema": "memory_unit_v1",
            "tenant_id": atom.tenant_id,
            "subject_type": subject_type,
            "subject_id": subject_id,
            "scope": scope,
            "scene": atom.scene,
            "layer": layer.value,
            "function": function,
            "memory_function": function,
            "form": ["symbolic", "vector"],
            "content": content_excerpt(atom.content),
            "confidence": atom.confidence,
            "activation": min(1.0, 0.45 + atom.importance * 0.35),
            "trace_id": atom.metadata.get("trace_id"),
            "source_event_id": atom.source_event_id,
            "source_type": atom.source_type.value,
            "classification": classification,
            "raw_metadata": atom.metadata,
            "review_status": atom.metadata.get("review_status"),
            "memory_status": atom.metadata.get("memory_status"),
        }

    def _node_write_result(self, node: MemoryNode, operation: str) -> NodeWriteResult:
        return NodeWriteResult(
            node_id=node.node_id,
            memory_id=node.node_id,
            subject_type=node.subject_type,
            subject_id=node.subject_id,
            scope=node.scope,
            layer=node.layer.value,
            function=node.function,
            operation=operation,
            content=node.content,
            confidence=node.confidence,
            activation=node.activation,
            version=node.version,
            status=node.status.value if hasattr(node.status, "value") else str(node.status),
            evidence_refs=sorted({evidence.source_event_id or evidence.atom_id for evidence in node.evidence}),
            trace_id=node.trace_id,
            metadata=node.metadata,
        )

    def _record_evolution(
        self,
        node: MemoryNode,
        operation: str,
        atom,
        confidence_before: float | None,
    ) -> None:
        history = list(node.metadata.get("evolution", []))
        history.append(
            {
                "operation": operation,
                "evidence": atom.source_event_id,
                "confidence_before": confidence_before,
                "confidence_after": node.confidence,
                "version": node.version,
                "trace_id": atom.metadata.get("trace_id"),
            }
        )
        node.metadata["evolution"] = history[-20:]
        node.metadata["last_operation"] = operation
        node.metadata["version"] = node.version
        node.metadata["status"] = node.status.value if hasattr(node.status, "value") else str(node.status)

    def _should_freeze(self, node: MemoryNode) -> bool:
        if node.status == MemoryStatus.FROZEN:
            return False
        positive_evidence = [evidence for evidence in node.evidence if evidence.polarity != LogicalPolarity.DENY]
        return node.confidence >= 0.68 and len(positive_evidence) >= 3

    def _apply_frozen_skip(self, node: MemoryNode, atom, layer: MemoryLayer, plugin) -> None:
        unit_metadata = self._unit_metadata(atom, layer, plugin)
        blocked = list(node.metadata.get("blocked_updates", []))
        evidence = Evidence(
            atom_id=atom.atom_id,
            source_event_id=atom.source_event_id,
            content=content_excerpt(atom.content),
            confidence=atom.confidence,
            polarity=atom.logical_polarity,
            trace_id=atom.metadata.get("trace_id"),
        )
        node.evidence.append(evidence)
        node.version += 1
        node.updated_at = datetime.now(timezone.utc)
        blocked.append(
            {
                "reason": "frozen_memory_not_auto_overwritten",
                "source_event_id": atom.source_event_id,
                "trace_id": atom.metadata.get("trace_id"),
                "attempted": unit_metadata,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        node.metadata["blocked_updates"] = blocked[-20:]
        node.metadata["last_operation"] = "frozen_skip"
        node.metadata["status"] = MemoryStatus.FROZEN.value
        node.metadata["memory_status"] = MemoryStatus.FROZEN.value

    def _put_raw_event_object(self, event: RawMemoryEvent) -> ObjectRef:
        if self.multi_store and hasattr(self.multi_store, "put_raw_event_object"):
            return self.multi_store.put_raw_event_object(event)
        return build_object_ref(event.content)

    def _put_evidence_object(self, node: MemoryNode, evidence_id: str, content: str, metadata: dict[str, Any]) -> ObjectRef:
        if self.multi_store and hasattr(self.multi_store, "put_evidence_object"):
            return self.multi_store.put_evidence_object(node, evidence_id, content, metadata)
        return build_object_ref(content)

    def _put_node_snapshot_object(self, node: MemoryNode, full_content: str | None = None) -> ObjectRef:
        if self.multi_store and hasattr(self.multi_store, "put_node_snapshot_object"):
            return self.multi_store.put_node_snapshot_object(node, full_content=full_content)
        return build_object_ref(full_content if full_content is not None else node.content)

    def _metadata_with_ref(
        self,
        metadata: dict[str, Any],
        name: str,
        ref: ObjectRef,
        *,
        append: bool = False,
    ) -> dict[str, Any]:
        object_refs = dict(metadata.get("object_refs", {}))
        if append:
            existing = list(object_refs.get(name, []))
            existing.append(ref.as_dict())
            object_refs[name] = existing
        else:
            object_refs[name] = ref.as_dict()
        return {**metadata, "object_refs": object_refs}

    def _evidence_for_atom(self, node: MemoryNode, atom_id: str) -> Evidence | None:
        for evidence in reversed(node.evidence):
            if evidence.atom_id == atom_id:
                return evidence
        return None

    def _evidence_id(self, evidence: Evidence) -> str:
        return f"{evidence.source_event_id or 'event'}:{evidence.atom_id}"

    def _projection_error_count(self) -> int:
        if self.multi_store and hasattr(self.multi_store, "projection_error_count"):
            return self.multi_store.projection_error_count()
        return 0

    def _node_type(self, atom, layer: MemoryLayer) -> str:
        if layer == MemoryLayer.STATE:
            return "state"
        if layer == MemoryLayer.PREDICTION:
            return "intent"
        if MemoryModality.SUBJECTIVE_OPINION in atom.modalities:
            return "opinion"
        if atom.entities:
            return atom.entities[0].type
        return "memory"


class RecallMemoryHandler:
    def __init__(self, repo, vector_index, registry, multi_store=None, working_memory=None) -> None:
        self.repo = repo
        self.vector_index = vector_index
        self.registry = registry
        self.multi_store = multi_store
        self.working_memory = working_memory
        self.gate = MemoryStateGate()
        self.scorer = RecallScorer()

    def handle(self, query: RecallMemoryQuery, session_id: str | None = None) -> RecallResult:
        plugin = self.registry.get(query.scene)
        policy = plugin.default_recall_policy(query.query, query.context, query.mode)
        policy.token_budget = query.token_budget
        policy.min_confidence = query.min_confidence
        policy.time_window_days = query.time_window_days
        mode = self.gate.decide(policy.mode, query.query, query.context)
        recent_messages = (
            self.repo.list_recent_messages(query.tenant_id, query.user_id, session_id, 8)
            if session_id
            else []
        )

        if mode == "interrupt":
            candidates = self._safety_candidates(query, plugin, policy)
            candidates = self._recallable_candidates(candidates, include_frozen=self._include_frozen(query))
            items = self._rank(query.query, candidates, limit=8, vector=False)
            context_text = plugin.format_context(items, recent_messages, mode)
            return RecallResult(
                trace_id=query.trace_id,
                status="live" if items else "empty",
                mode=mode,
                context_text=context_text,
                items=items,
                groups=self._group_items(items),
                priority_order=["current_input", "working", "private", "shared", "governance"],
                safety_items=items,
                risk_notes=self._risk_notes(query, items, mode),
                usage=self._usage(policy.token_budget, context_text, items),
                fallback_used=not bool(items),
                mock=False,
            )

        self._capture_working_memory(query)
        working_items = self._working_items(query)
        layers = [layer.value for layer in policy.include_layers]
        candidates = self.repo.list_nodes_for_recall(
            query.tenant_id,
            query.user_id,
            scene=plugin.scene,
            layers=layers,
            min_confidence=policy.min_confidence,
            include_shared_scopes=query.context.get("include_shared_scopes", []),
            limit=300,
        )
        candidates = self._recallable_candidates(candidates, include_frozen=self._include_frozen(query))
        candidates = self._within_time_window(candidates, policy.time_window_days)
        if mode == "light":
            light_layers = {MemoryLayer.FACT, MemoryLayer.OPINION, MemoryLayer.STATE, MemoryLayer.PREDICTION}
            candidates = [node for node in candidates if node.layer in light_layers]
            items = self._rank(query.query, candidates, limit=6, vector=policy.allow_vector)
        else:
            items = self._bucket_recall(query.query, candidates, policy)

        items = self._prioritize_items([*working_items, *items])
        items = self._fit_token_budget(items, policy.token_budget)
        context_text = plugin.format_context(items, recent_messages, mode)
        return RecallResult(
            trace_id=query.trace_id,
            status="live" if items else "empty",
            mode=mode,
            context_text=context_text,
            items=items,
            groups=self._group_items(items),
            priority_order=["current_input", "working", "private", "shared", "governance"],
            safety_items=[],
            risk_notes=self._risk_notes(query, items, mode),
            usage=self._usage(policy.token_budget, context_text, items),
            fallback_used=not bool(items),
            mock=False,
        )

    def _include_frozen(self, query: RecallMemoryQuery) -> bool:
        return bool(
            query.context.get("debug_include_frozen")
            or query.context.get("include_frozen")
            or query.context.get("include_frozen_memories")
        )

    def _recallable_candidates(self, candidates: list[MemoryNode], *, include_frozen: bool = False) -> list[MemoryNode]:
        recallable: list[MemoryNode] = []
        for node in candidates:
            if node.status == MemoryStatus.DELETED:
                continue
            if node.status == MemoryStatus.CANDIDATE:
                continue
            if node.status == MemoryStatus.FROZEN and not include_frozen:
                continue
            if self._is_shared_candidate(node):
                continue
            recallable.append(node)
        return recallable

    def _within_time_window(self, candidates: list[MemoryNode], time_window_days: int | None) -> list[MemoryNode]:
        if not time_window_days or time_window_days <= 0:
            return candidates
        cutoff = datetime.now(timezone.utc) - timedelta(days=time_window_days)
        filtered: list[MemoryNode] = []
        for node in candidates:
            updated_at = node.updated_at
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            if updated_at >= cutoff:
                filtered.append(node)
        return filtered

    def _is_shared_candidate(self, node: MemoryNode) -> bool:
        review_status = str(node.metadata.get("review_status") or "")
        memory_status = str(node.metadata.get("memory_status") or "")
        return (
            node.scope == "shared_candidate"
            or node.function == "shared_candidate"
            or memory_status == "candidate"
            or (node.subject_type == "shared" and review_status == "pending")
        )

    def _capture_working_memory(self, query: RecallMemoryQuery) -> None:
        if not self.working_memory:
            return
        payload = query.context.get("working_memory")
        if not payload:
            return
        entries = payload if isinstance(payload, list) else [payload]
        for entry in entries:
            if isinstance(entry, str):
                content = entry
                metadata = {"source": "recall_context"}
                ttl_seconds = 600
            elif isinstance(entry, dict):
                content = str(entry.get("content") or "")
                metadata = {key: value for key, value in entry.items() if key not in {"content", "ttl_seconds"}}
                ttl_seconds = int(entry.get("ttl_seconds", 600) or 600)
            else:
                continue
            if content:
                self.working_memory.put(
                    tenant_id=query.tenant_id,
                    user_id=query.user_id,
                    scene=query.scene,
                    content=content,
                    metadata=metadata,
                    ttl_seconds=ttl_seconds,
                )

    def _working_items(self, query: RecallMemoryQuery) -> list[RecallItem]:
        if not self.working_memory:
            return []
        entries = self.working_memory.list(
            tenant_id=query.tenant_id,
            user_id=query.user_id,
            scene=query.scene,
            limit=5,
        )
        items = []
        for entry in entries:
            items.append(
                RecallItem(
                    node_id=entry.entry_id,
                    memory_id=entry.entry_id,
                    tenant_id=entry.tenant_id,
                    subject_type=str(entry.metadata.get("subject_type", "buyer")),
                    subject_id=str(entry.metadata.get("subject_id", entry.user_id)),
                    scope="working",
                    scene=entry.scene,
                    layer=MemoryLayer.PREDICTION,
                    function="working",
                    title="Current task working memory",
                    content=entry.content,
                    confidence=1.0,
                    activation=1.0,
                    score=1.0,
                    source=["working_memory"],
                    reason="current task hot state from recall context",
                    why_recalled="working memory has priority over persisted private/shared memory",
                    evidence_refs=[entry.entry_id],
                    evidence_details=[
                        {
                            "ref": entry.entry_id,
                            "excerpt": entry.content,
                            "object_uri": None,
                            "content_hash": None,
                            "confidence": 1.0,
                            "trace_id": str(entry.metadata.get("trace_id") or ""),
                        }
                    ],
                    impact={"ranking": True, "filtering": False, "copy": True, "risk": False, "labels": ["ranking", "copy"]},
                    trace_id=str(entry.metadata.get("trace_id") or ""),
                    metadata={
                        **entry.metadata,
                        "created_at": entry.created_at.isoformat(),
                        "expires_at": entry.expires_at.isoformat(),
                    },
                )
            )
        return items

    def _prioritize_items(self, items: list[RecallItem]) -> list[RecallItem]:
        def priority(item: RecallItem) -> tuple[int, float]:
            if item.scope == "working":
                return (0, -item.score)
            if item.function == "governance" or str(item.scope).startswith("governance"):
                return (3, -item.score)
            if str(item.scope).startswith("shared"):
                return (2, -item.score)
            return (1, -item.score)

        return sorted(items, key=priority)

    def _group_items(self, items: list[RecallItem]) -> dict[str, list[RecallItem]]:
        groups = {"working": [], "private": [], "shared": [], "governance": []}
        for item in items:
            if item.scope == "working":
                groups["working"].append(item)
            elif item.function == "governance" or str(item.scope).startswith("governance"):
                groups["governance"].append(item)
            elif str(item.scope).startswith("shared"):
                groups["shared"].append(item)
            else:
                groups["private"].append(item)
        return groups

    def _safety_candidates(self, query: RecallMemoryQuery, plugin, policy) -> list[MemoryNode]:
        layers = [MemoryLayer.STATE.value, MemoryLayer.FACT.value]
        nodes = self.repo.list_nodes(
            query.tenant_id,
            query.user_id,
            scene=plugin.scene,
            layers=layers,
            min_confidence=max(0.1, policy.min_confidence),
            limit=100,
        )
        keywords = plugin.safety_keywords()
        if not keywords:
            return nodes[:10]
        return [node for node in nodes if any(keyword in node.content for keyword in keywords)]

    def _bucket_recall(self, query: str, candidates: list[MemoryNode], policy) -> list[RecallItem]:
        by_layer: dict[str, list[MemoryNode]] = defaultdict(list)
        for node in candidates:
            by_layer[node.layer.value].append(node)
        items: list[RecallItem] = []
        for layer, budget in policy.bucket_budgets.items():
            ranked = self._rank(query, by_layer.get(layer, []), limit=budget, vector=policy.allow_vector)
            items.extend(ranked)
        dedup: dict[str, RecallItem] = {}
        for item in sorted(items, key=lambda row: row.score, reverse=True):
            dedup.setdefault(item.node_id, item)
        return list(dedup.values())[: sum(policy.bucket_budgets.values())]

    def _rank(self, query: str, candidates: list[MemoryNode], limit: int, vector: bool = True) -> list[RecallItem]:
        if not candidates:
            return []
        lexical_sorted = sorted(
            candidates,
            key=lambda node: self.scorer.final_score(query, node, semantic_score=0.0),
            reverse=True,
        )
        vector_hits = []
        vector_source = "vector"
        matched_chunks: dict[str, list[dict[str, Any]]] = defaultdict(list)
        if vector:
            external_hits = (
                self.multi_store.search_vectors(query, candidates, limit=max(limit * 2, 10))
                if self.multi_store
                else []
            )
            if external_hits:
                vector_hits, matched_chunks = self._normalize_vector_hits(external_hits)
                vector_source = "milvus"
            else:
                vector_hits = self.vector_index.search(query, candidates, limit=max(limit * 2, 10))
        vector_scores = dict(vector_hits)
        fused = rrf_fusion(
            [
                [node.node_id for node in lexical_sorted[: max(limit * 2, 10)]],
                [node_id for node_id, _ in vector_hits],
            ]
        )
        by_id = {node.node_id: node for node in candidates}
        ranked_ids = [node_id for node_id, _ in fused if node_id in by_id]
        if not ranked_ids:
            ranked_ids = [node.node_id for node in lexical_sorted]

        items: list[RecallItem] = []
        for node_id in ranked_ids[:limit]:
            node = by_id[node_id]
            score = self.scorer.final_score(query, node, semantic_score=vector_scores.get(node_id, 0.0))
            sources = ["sql"]
            if node_id in vector_scores:
                sources.append(vector_source)
            metadata = self._recall_metadata(node, matched_chunks.get(node_id, []))
            why_recalled = self._why_recalled(query, node, sources)
            risk_notes = self._item_risk_notes(node)
            if node.status == MemoryStatus.CONTRADICTED:
                why_recalled = f"{why_recalled}; status=contradicted and DENY evidence is attached"
            items.append(
                RecallItem(
                    node_id=node.node_id,
                    memory_id=node.node_id,
                    tenant_id=node.tenant_id,
                    subject_type=node.subject_type,
                    subject_id=node.subject_id,
                    scope=node.scope,
                    scene=node.scene,
                    layer=node.layer,
                    function=node.function,
                    title=node.title,
                    content=node.content,
                    status=node.status.value if hasattr(node.status, "value") else str(node.status),
                    confidence=node.confidence,
                    activation=node.activation,
                    score=score,
                    source=sources,
                    reason=why_recalled,
                    why_recalled=why_recalled,
                    evidence_refs=self._evidence_refs(node),
                    evidence=node.evidence,
                    evidence_details=self._evidence_details(node),
                    impact=self._impact(node),
                    risk_notes=risk_notes,
                    trace_id=node.trace_id,
                    metadata=metadata,
                )
            )
        return sorted(items, key=lambda item: item.score, reverse=True)

    def _normalize_vector_hits(self, hits) -> tuple[list[tuple[str, float]], dict[str, list[dict[str, Any]]]]:
        scores: dict[str, float] = {}
        matched_chunks: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for hit in hits:
            if isinstance(hit, tuple) and len(hit) >= 2:
                memory_id = str(hit[0])
                scores[memory_id] = max(scores.get(memory_id, 0.0), float(hit[1]))
                continue
            if not isinstance(hit, dict):
                continue
            memory_id = str(hit.get("memory_id") or hit.get("node_id") or "")
            if not memory_id:
                continue
            score = float(hit.get("score", 0.0) or 0.0)
            scores[memory_id] = max(scores.get(memory_id, 0.0), score)
            chunk = hit.get("chunk")
            if hit.get("kind") == "evidence_chunk" and isinstance(chunk, dict):
                matched_chunks[memory_id].append(chunk)
        vector_hits = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return vector_hits, matched_chunks

    def _recall_metadata(self, node: MemoryNode, matched_chunks: list[dict[str, Any]]) -> dict[str, Any]:
        metadata = dict(node.metadata)
        object_refs = metadata.get("object_refs", {}) if isinstance(metadata.get("object_refs"), dict) else {}
        node_ref = object_refs.get("node_snapshot") if isinstance(object_refs.get("node_snapshot"), dict) else {}
        metadata["object_uri"] = metadata.get("object_uri") or node_ref.get("object_uri")
        metadata["content_hash"] = metadata.get("content_hash") or node_ref.get("content_hash")
        metadata["content_excerpt"] = metadata.get("content_excerpt") or node_ref.get("content_excerpt") or content_excerpt(node.content)
        metadata["matched_chunks"] = matched_chunks
        return metadata

    def _evidence_refs(self, node: MemoryNode) -> list[str]:
        refs = []
        for evidence in node.evidence:
            refs.append(evidence.source_event_id or evidence.atom_id)
        return sorted(set(refs))

    def _evidence_details(self, node: MemoryNode) -> list[dict[str, Any]]:
        details = []
        for evidence in node.evidence:
            details.append(
                {
                    "ref": evidence.source_event_id or evidence.atom_id,
                    "atom_id": evidence.atom_id,
                    "object_uri": evidence.object_uri,
                    "content_hash": evidence.content_hash,
                    "excerpt": evidence.content_excerpt or evidence.content,
                    "confidence": evidence.confidence,
                    "polarity": evidence.polarity.value if hasattr(evidence.polarity, "value") else str(evidence.polarity),
                    "trace_id": evidence.trace_id,
                }
            )
        return details

    def _impact(self, node: MemoryNode) -> dict[str, Any]:
        function = str(node.function)
        scope = str(node.scope)
        content = node.content.lower()
        labels: list[str] = []
        if function in {"preference", "fulfillment_preference", "working", "shared", "shared_candidate"}:
            labels.append("ranking")
        if function in {"preference", "fact"} and any(marker in content for marker in ("import", "imported", "avoid")):
            labels.append("filtering")
        if function in {"experience", "after_sales_experience", "merchant_profile", "strategy"}:
            labels.append("copy")
        if function in {"after_sales_experience", "governance"} or scope.startswith("governance"):
            labels.append("risk")
        if scope.startswith("shared"):
            labels.append("shared_context")
        return {
            "ranking": "ranking" in labels,
            "filtering": "filtering" in labels,
            "copy": "copy" in labels,
            "risk": "risk" in labels,
            "labels": labels,
        }

    def _why_recalled(self, query: str, node: MemoryNode, sources: list[str]) -> str:
        entity_names = [entity.get("name") for entity in node.metadata.get("entities", []) if entity.get("name")]
        matched_entities = [name for name in entity_names if name and name in query]
        via = "+".join(sources)
        if matched_entities:
            return f"{node.scope}/{node.function} memory matched query entities: {', '.join(matched_entities)}; via {via}"
        return f"{node.scope}/{node.function} memory matched the query by lexical/semantic score, confidence, and recency; via {via}"

    def _item_risk_notes(self, node: MemoryNode) -> list[str]:
        notes: list[str] = []
        deny_refs = [evidence.source_event_id or evidence.atom_id for evidence in node.evidence if evidence.polarity == LogicalPolarity.DENY]
        if node.status == MemoryStatus.CONTRADICTED or deny_refs:
            notes.append(
                "contradicted memory: DENY evidence present"
                + (f" ({', '.join(sorted(set(deny_refs)))})" if deny_refs else "")
            )
        if node.confidence < 0.35:
            notes.append("low confidence memory; use as weak context only")
        return notes

    def _fit_token_budget(self, items: list[RecallItem], token_budget: int) -> list[RecallItem]:
        if token_budget <= 0:
            return []
        used = 0
        selected: list[RecallItem] = []
        for item in items:
            estimated = max(12, (len(item.content or "") + len(item.why_recalled or "")) // 2)
            if selected and used + estimated > token_budget:
                continue
            selected.append(item)
            used += estimated
        return selected

    def _risk_notes(self, query: RecallMemoryQuery, items: list[RecallItem], mode: str) -> list[str]:
        notes: list[str] = []
        if mode == "interrupt":
            notes.append("interrupt mode: only safety/state/fact memories are returned")
        if any(item.confidence < 0.35 for item in items):
            notes.append("low-confidence memory present; caller should treat it as weak context")
        if any(item.status == MemoryStatus.CONTRADICTED.value or item.risk_notes for item in items):
            notes.append("contradicted memory present; inspect item-level DENY evidence before use")
        if any(str(item.scope).startswith("shared") for item in items):
            notes.append("shared memory is prior context only; current input and private memory take precedence")
        if not items:
            notes.append("no memory matched the recall policy; downstream should continue with current input/RAG")
        risk_level = query.context.get("risk_level")
        if risk_level in {"p1", "p0"}:
            notes.append(f"high-risk context {risk_level}: avoid using memory as a business fact")
        return notes

    def _usage(self, token_budget: int, context_text: str, items: list[RecallItem]) -> dict[str, int]:
        return {
            "token_budget": token_budget,
            "estimated_tokens": max(1, len(context_text) // 2),
            "items_count": len(items),
        }


class FeedbackHandler:
    def __init__(self, repo, extract_handler: ExtractMemoryHandler) -> None:
        self.repo = repo
        self.extract_handler = extract_handler

    def handle(self, command: RecordFeedbackCommand) -> FeedbackResponse:
        trace_id = command.trace_id or str(uuid4())
        feedback_id = str(uuid4())
        metadata = dict(command.metadata)
        if command.comment:
            comment_ref = self._put_feedback_comment_object(command, feedback_id, trace_id)
            metadata = self.extract_handler._metadata_with_ref(metadata, "feedback_comment", comment_ref)
        feedback_id = self.repo.save_feedback(
            tenant_id=command.tenant_id,
            user_id=command.user_id,
            scene=command.scene,
            target_id=command.target_id,
            accepted=command.accepted,
            score=command.score,
            comment=command.comment,
            trace_id=trace_id,
            metadata=metadata,
            feedback_id=feedback_id,
        )
        self._apply_feedback_to_memory(command, feedback_id, trace_id)
        generated = None
        if command.comment or command.accepted is False or (command.score is not None and command.score < 0.5):
            content = command.comment or f"用户对 {command.target_id} 给出了低质量反馈"
            extraction_metadata = {
                **command.metadata,
                "target_id": command.target_id,
                "feedback_id": feedback_id,
                "accepted": command.accepted,
                "score": command.score,
            }
            generated = self.extract_handler.handle(
                ExtractMemoryCommand(
                    tenant_id=command.tenant_id,
                    user_id=command.user_id,
                    scene=command.scene,
                    source_type=SourceType.FEEDBACK,
                    source_event_id=f"feedback:{feedback_id}",
                    content=content,
                    occurred_at=datetime.now(timezone.utc),
                    metadata=extraction_metadata,
                    trace_id=trace_id,
                    write=True,
                )
            )
        else:
            self.repo.commit()
        return FeedbackResponse(
            feedback_id=feedback_id,
            l1_recorded=True,
            memory_write_status="succeeded",
            generated_memory=generated,
        )

    def _apply_feedback_to_memory(self, command: RecordFeedbackCommand, feedback_id: str, trace_id: str) -> None:
        node = self.repo.get_node(command.target_id)
        if node is None:
            return
        action = str(command.metadata.get("memory_action") or command.metadata.get("action") or "").strip().lower()
        if not action:
            if command.accepted is True or (command.score is not None and command.score >= 0.7):
                action = "boost"
            elif command.accepted is False or (command.score is not None and command.score < 0.5):
                action = "lower"
            else:
                action = "record"

        explicit_override = action in {"correct", "correction", "discard", "delete", "obsolete", "abandon"}
        audit_event = {
            "feedback_id": feedback_id,
            "action": action,
            "accepted": command.accepted,
            "score": command.score,
            "comment": command.comment,
            "trace_id": trace_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "confidence_before": node.confidence,
            "status_before": node.status.value if hasattr(node.status, "value") else str(node.status),
        }
        if node.status == MemoryStatus.FROZEN and not explicit_override:
            blocked = list(node.metadata.get("feedback_blocked", []))
            blocked.append({**audit_event, "reason": "frozen_memory_not_auto_overwritten"})
            node.metadata["feedback_blocked"] = blocked[-20:]
            node.metadata["last_feedback_action"] = "blocked"
            self.repo.save_node(node)
            return

        if action in {"boost", "positive", "accept", "accepted"}:
            delta = 0.08 * (command.score if command.score is not None else 1.0)
            node.confidence = min(0.99, node.confidence + delta)
            node.activation = min(1.0, node.activation + 0.08)
        elif action in {"lower", "negative", "reject", "rejected"}:
            delta = 0.10 * (1.0 - (command.score if command.score is not None else 0.0))
            node.confidence = max(0.01, node.confidence - max(delta, 0.04))
            node.activation = max(0.0, node.activation - 0.08)
            if node.confidence < 0.35:
                node.status = MemoryStatus.CONTRADICTED
        elif action in {"correct", "correction"}:
            replacement = command.metadata.get("corrected_content") or command.comment
            if replacement:
                node.content = content_excerpt(str(replacement))
                node.summary = content_excerpt(str(replacement), 160)
            node.confidence = command.score if command.score is not None else min(0.99, node.confidence + 0.03)
        elif action in {"discard", "delete", "obsolete", "abandon"}:
            node.status = MemoryStatus.DELETED
            node.valid_to = datetime.now(timezone.utc)

        evidence_text = command.comment
        if evidence_text:
            polarity = LogicalPolarity.ASSERT if action in {"boost", "positive", "accept", "accepted", "correct", "correction"} else LogicalPolarity.DENY
            node.evidence.append(
                Evidence(
                    atom_id=f"feedback:{feedback_id}",
                    source_event_id=f"feedback:{feedback_id}",
                    content=content_excerpt(evidence_text),
                    confidence=node.confidence,
                    polarity=polarity,
                    trace_id=trace_id,
                    content_excerpt=content_excerpt(evidence_text),
                )
            )
        node.version += 1
        node.updated_at = datetime.now(timezone.utc)
        feedback_history = list(node.metadata.get("feedback", []))
        audit_event["confidence_after"] = node.confidence
        audit_event["status_after"] = node.status.value if hasattr(node.status, "value") else str(node.status)
        feedback_history.append(audit_event)
        node.metadata = {
            **node.metadata,
            "feedback": feedback_history[-50:],
            "last_feedback_action": action,
            "last_feedback_trace_id": trace_id,
            "confidence": node.confidence,
            "activation": node.activation,
            "status": node.status.value if hasattr(node.status, "value") else str(node.status),
            "memory_status": node.status.value if hasattr(node.status, "value") else str(node.status),
            "version": node.version,
        }
        self.repo.save_node(node)
        self.extract_handler.vector_index.upsert(node)

    def _put_feedback_comment_object(self, command: RecordFeedbackCommand, feedback_id: str, trace_id: str) -> ObjectRef:
        multi_store = self.extract_handler.multi_store
        if multi_store and hasattr(multi_store, "put_feedback_comment_object"):
            return multi_store.put_feedback_comment_object(
                tenant_id=command.tenant_id,
                user_id=command.user_id,
                scene=command.scene,
                feedback_id=feedback_id,
                content=command.comment or "",
                trace_id=trace_id,
                metadata=command.metadata,
            )
        return build_object_ref(command.comment or "")


class ReflectHandler:
    def __init__(self, repo, extract_handler: ExtractMemoryHandler) -> None:
        self.repo = repo
        self.extract_handler = extract_handler

    def handle(self, command: ReflectMemoryCommand) -> ReflectResponse:
        nodes = self.repo.list_nodes_for_reflection(
            command.tenant_id,
            scene=command.scene,
            min_confidence=0.2,
            include_inactive=True,
            limit=500,
        )
        entity_counts: Counter[str] = Counter()
        examples: dict[str, list[str]] = defaultdict(list)
        subjects: dict[str, set[str]] = defaultdict(set)
        for node in nodes:
            for entity in node.metadata.get("entities", []):
                name = entity.get("name")
                if name:
                    entity_counts[name] += 1
                    examples[name].append(node.content)
                    subjects[name].add(f"{node.subject_type}:{node.subject_id}")

        candidates = []
        for entity, count in entity_counts.most_common(8):
            if count >= 2:
                candidates.append(
                    {
                        "entity": entity,
                        "count": count,
                        "subject_count": len(subjects[entity]),
                        "suggested_layer": "G",
                        "scope": "shared_candidate",
                        "status": "candidate",
                        "operation": "shared_candidate",
                        "review_status": "pending",
                        "content": f"{entity} 在近期记忆中重复出现 {count} 次，可能形成稳定偏好或规律。",
                        "examples": examples[entity][:3],
                    }
                )

        written: list[NodeWriteResult] = []
        if command.write:
            for candidate in candidates:
                response = self.extract_handler.handle(
                    ExtractMemoryCommand(
                        tenant_id=command.tenant_id,
                        user_id=command.user_id,
                        scene=command.scene,
                        source_type=SourceType.AGENT_RESULT,
                        source_event_id=f"reflect:{command.trace_id}:{candidate['entity']}",
                        content=candidate["content"],
                        occurred_at=datetime.now(timezone.utc),
                        metadata={
                            "reflect": candidate,
                            "subject_type": "shared",
                            "subject_id": f"{command.scene}:{candidate['entity']}",
                            "scope": "shared_candidate",
                            "function": "shared_candidate",
                            "memory_status": "candidate",
                            "review_status": "pending",
                        },
                        trace_id=command.trace_id,
                        write=True,
                    )
                )
                written.extend(response.nodes)
        return ReflectResponse(candidates=candidates, written=written, trace_id=command.trace_id)


class MemoryGovernanceHandler:
    def __init__(self, repo) -> None:
        self.repo = repo

    def list_candidates(self, *, tenant_id: str, scene: str | None = None, include_resolved: bool = False) -> list[dict[str, Any]]:
        nodes = self.repo.list_nodes_for_reflection(
            tenant_id,
            scene=scene or "ecommerce",
            min_confidence=0.0,
            include_inactive=True,
            limit=500,
        )
        items = []
        for node in nodes:
            has_governance_history = bool(node.metadata.get("governance"))
            if node.scope != "shared_candidate" and node.function != "shared_candidate" and not (include_resolved and has_governance_history):
                continue
            review_status = str(node.metadata.get("review_status") or "pending")
            if review_status not in {"pending", "escalated"} and not include_resolved:
                continue
            items.append(
                {
                    "memory_id": node.node_id,
                    "tenant_id": node.tenant_id,
                    "scene": node.scene,
                    "subject_type": node.subject_type,
                    "subject_id": node.subject_id,
                    "scope": node.scope,
                    "layer": node.layer.value,
                    "function": node.function,
                    "status": node.status.value if hasattr(node.status, "value") else str(node.status),
                    "review_status": review_status,
                    "content": node.content,
                    "confidence": node.confidence,
                    "activation": node.activation,
                    "version": node.version,
                    "evidence_count": self._evidence_count(node),
                    "contradiction_count": self._contradiction_count(node),
                    "evidence_refs": sorted({evidence.source_event_id or evidence.atom_id for evidence in node.evidence}),
                    "trace_id": node.trace_id,
                    "metadata": node.metadata,
                    "updated_at": node.updated_at.isoformat(),
                }
            )
        return sorted(items, key=lambda item: item["updated_at"], reverse=True)

    def govern(self, memory_id: str, request: MemoryGovernanceRequest) -> MemoryGovernanceResponse:
        node = self.repo.get_node(memory_id)
        if node is None:
            raise ValueError(f"memory {memory_id} not found")
        if node.scope != "shared_candidate" and node.function != "shared_candidate" and not node.metadata.get("governance"):
            raise ValueError(f"memory {memory_id} is not a shared candidate")

        previous = {
            "scope": node.scope,
            "status": node.status.value if hasattr(node.status, "value") else str(node.status),
            "review_status": node.metadata.get("review_status", "pending"),
            "memory_status": node.metadata.get("memory_status", node.status.value if hasattr(node.status, "value") else str(node.status)),
            "function": node.function,
        }
        event = {
            "action": request.action,
            "operator_id": request.operator_id,
            "comment": request.comment,
            "trace_id": request.trace_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "previous": previous,
        }

        if request.action in {"publish", "approve"}:
            node.scope = request.published_scope
            node.function = "shared"
            node.status = MemoryStatus.ACTIVE
            review_status = "approved"
            memory_status = "active"
        elif request.action == "reject":
            node.status = MemoryStatus.DELETED
            review_status = "rejected"
            memory_status = "rejected"
        elif request.action == "freeze":
            node.status = MemoryStatus.FROZEN
            review_status = "frozen"
            memory_status = "frozen"
        elif request.action == "escalate":
            node.scope = "shared_candidate"
            node.function = "shared_candidate"
            node.status = MemoryStatus.CANDIDATE
            review_status = "escalated"
            memory_status = "candidate"
        else:
            node.scope = "shared_candidate"
            node.function = "shared_candidate"
            node.status = MemoryStatus.CANDIDATE
            review_status = "pending"
            memory_status = "candidate"

        node.version += 1
        node.updated_at = datetime.now(timezone.utc)
        history = list(node.metadata.get("governance", []))
        history.append(event)
        node.metadata = {
            **node.metadata,
            "subject_type": node.subject_type,
            "subject_id": node.subject_id,
            "scope": node.scope,
            "function": node.function,
            "memory_function": node.function,
            "memory_status": memory_status,
            "review_status": review_status,
            "governance": history[-20:],
            "last_governance_action": request.action,
            "last_governance_trace_id": request.trace_id,
            "published_scope": node.scope if request.action in {"publish", "approve"} else node.metadata.get("published_scope"),
            "version": node.version,
            "status": node.status.value if hasattr(node.status, "value") else str(node.status),
        }
        self.repo.save_node(node)
        self.repo.commit()
        return MemoryGovernanceResponse(
            memory_id=node.node_id,
            action=request.action,
            status=node.status.value if hasattr(node.status, "value") else str(node.status),
            scope=node.scope,
            review_status=review_status,
            memory_status=memory_status,
            evidence_count=self._evidence_count(node),
            contradiction_count=self._contradiction_count(node),
            governance_event=event,
            node=self._node_write_result(node, request.action),
        )

    def _node_write_result(self, node: MemoryNode, operation: str) -> NodeWriteResult:
        return NodeWriteResult(
            node_id=node.node_id,
            memory_id=node.node_id,
            subject_type=node.subject_type,
            subject_id=node.subject_id,
            scope=node.scope,
            layer=node.layer.value,
            function=node.function,
            operation=operation,
            content=node.content,
            confidence=node.confidence,
            activation=node.activation,
            version=node.version,
            status=node.status.value if hasattr(node.status, "value") else str(node.status),
            evidence_refs=sorted({evidence.source_event_id or evidence.atom_id for evidence in node.evidence}),
            trace_id=node.trace_id,
            metadata=node.metadata,
        )

    def _evidence_count(self, node: MemoryNode) -> int:
        return sum(1 for evidence in node.evidence if evidence.polarity != LogicalPolarity.DENY)

    def _contradiction_count(self, node: MemoryNode) -> int:
        return sum(1 for evidence in node.evidence if evidence.polarity == LogicalPolarity.DENY)


class MemoryLifecycleHandler:
    def __init__(self, repo, vector_index=None, multi_store=None) -> None:
        self.repo = repo
        self.vector_index = vector_index
        self.multi_store = multi_store

    def handle(self, command: MemoryLifecycleCommand) -> MemoryLifecycleResponse:
        node = self.repo.get_node(command.memory_id)
        if node is None:
            raise ValueError(f"memory {command.memory_id} not found")

        action = self._canonical_action(command.action)
        previous = {
            "status": node.status.value if hasattr(node.status, "value") else str(node.status),
            "confidence": node.confidence,
            "version": node.version,
            "content": node.content,
            "scope": node.scope,
            "function": node.function,
        }
        version_before = node.version

        if action == "merge":
            self._apply_merge(node, command)
        elif action == "correction":
            self._apply_correction(node, command)
        elif action == "counter-evidence":
            self._apply_counter_evidence(node, command)
        elif action == "freeze":
            node.status = MemoryStatus.FROZEN
        elif action == "unfreeze":
            node.status = MemoryStatus.ACTIVE
            node.valid_to = None
        elif action == "delete":
            node.status = MemoryStatus.DELETED
            node.valid_to = datetime.now(timezone.utc)
        elif action == "restore":
            node.status = MemoryStatus.ACTIVE
            node.valid_to = None
        elif action == "decay":
            self._apply_decay(node, command)
        elif action == "promote":
            self._apply_promote(node, command)
        elif action == "demote":
            self._apply_demote(node, command)
        else:  # pragma: no cover - canonical validation keeps this unreachable.
            raise ValueError(f"unsupported lifecycle action {command.action}")

        node.version += 1
        node.updated_at = datetime.now(timezone.utc)
        if command.trace_id:
            node.trace_id = command.trace_id

        audit_event = self._audit_event(
            node=node,
            action=action,
            command=command,
            previous=previous,
            version_before=version_before,
        )
        self._sync_metadata(node, action, audit_event)
        self.repo.save_node(node)
        if self.vector_index:
            self.vector_index.upsert(node)
        if self.multi_store and self.multi_store.enabled:
            self.multi_store.project_node(node)
        self.repo.commit()
        return MemoryLifecycleResponse(
            memory_id=node.node_id,
            action=action,
            status=node.status.value if hasattr(node.status, "value") else str(node.status),
            version=node.version,
            confidence=node.confidence,
            audit_event=audit_event,
            node=self._node_write_result(node, action),
        )

    def _canonical_action(self, action: str) -> str:
        normalized = action.strip().lower().replace("_", "-")
        aliases = {
            "merge": "merge",
            "correct": "correction",
            "correction": "correction",
            "contradict": "counter-evidence",
            "counter-evidence": "counter-evidence",
            "freeze": "freeze",
            "unfreeze": "unfreeze",
            "delete": "delete",
            "soft-delete": "delete",
            "restore": "restore",
            "decay": "decay",
            "promote": "promote",
            "demote": "demote",
        }
        canonical = aliases.get(normalized)
        if not canonical:
            raise ValueError(f"unsupported lifecycle action {action}")
        return canonical

    def _apply_merge(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        if command.content:
            excerpt = content_excerpt(command.content)
            if excerpt and excerpt not in node.content:
                node.content = merge_content_newest_first(node.content, excerpt)
                node.summary = content_excerpt(node.content, 160)
        delta = command.confidence_delta if command.confidence_delta is not None else 0.06
        node.confidence = command.confidence if command.confidence is not None else min(0.99, node.confidence + delta)
        node.activation = min(1.0, node.activation + 0.08)
        evidence_text = command.evidence_content or command.content or command.comment
        if evidence_text:
            node.evidence.append(self._lifecycle_evidence(command, evidence_text, LogicalPolarity.ASSERT, node.confidence))

    def _apply_correction(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        if command.content:
            node.content = content_excerpt(command.content)
            node.summary = content_excerpt(command.content, 160)
            node.title = node.title or content_excerpt(command.content, 36)
        if command.confidence is not None:
            node.confidence = command.confidence
        else:
            node.confidence = min(0.99, max(node.confidence, node.confidence + 0.03))
        evidence_text = command.evidence_content or command.content or command.comment
        if evidence_text:
            node.evidence.append(self._lifecycle_evidence(command, evidence_text, LogicalPolarity.ASSERT, node.confidence))

    def _apply_counter_evidence(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        delta = command.confidence_delta if command.confidence_delta is not None else 0.22
        node.confidence = command.confidence if command.confidence is not None else max(0.02, node.confidence - delta)
        node.status = MemoryStatus.CONTRADICTED
        evidence_text = command.evidence_content or command.content or command.comment or "Counter-evidence was recorded."
        node.evidence.append(self._lifecycle_evidence(command, evidence_text, LogicalPolarity.DENY, node.confidence))
        risk_notes = list(node.metadata.get("risk_notes", []))
        risk_note = "counter-evidence present; treat this memory as contested"
        if risk_note not in risk_notes:
            risk_notes.append(risk_note)
        node.metadata["risk_notes"] = risk_notes[-20:]

    def _apply_decay(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        delta = command.confidence_delta if command.confidence_delta is not None else 0.08
        node.confidence = command.confidence if command.confidence is not None else max(0.01, node.confidence - delta)
        node.activation = max(0.0, node.activation - max(0.05, delta))
        if node.confidence < 0.2:
            node.metadata["memory_status"] = "decayed"
        evidence_text = command.evidence_content or command.comment
        if evidence_text:
            node.evidence.append(self._lifecycle_evidence(command, evidence_text, LogicalPolarity.UNCERTAIN, node.confidence))

    def _apply_promote(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        node.confidence = command.confidence if command.confidence is not None else min(0.99, node.confidence + 0.05)
        node.activation = min(1.0, node.activation + 0.15)
        node.status = MemoryStatus.ACTIVE if node.status != MemoryStatus.DELETED else node.status
        self._apply_metadata_overrides(node, command)
        evidence_text = command.evidence_content or command.content or command.comment
        if evidence_text:
            node.evidence.append(self._lifecycle_evidence(command, evidence_text, LogicalPolarity.ASSERT, node.confidence))

    def _apply_demote(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        delta = command.confidence_delta if command.confidence_delta is not None else 0.08
        node.confidence = command.confidence if command.confidence is not None else max(0.01, node.confidence - delta)
        node.activation = max(0.0, node.activation - 0.2)
        self._apply_metadata_overrides(node, command)
        evidence_text = command.evidence_content or command.content or command.comment
        if evidence_text:
            node.evidence.append(self._lifecycle_evidence(command, evidence_text, LogicalPolarity.UNCERTAIN, node.confidence))

    def _apply_metadata_overrides(self, node: MemoryNode, command: MemoryLifecycleCommand) -> None:
        scope = command.metadata.get("scope")
        function = command.metadata.get("function") or command.metadata.get("memory_function")
        status = command.metadata.get("status") or command.metadata.get("memory_status")
        if scope:
            node.scope = str(scope)
        if function:
            node.function = str(function)
        if status:
            try:
                node.status = MemoryStatus(str(status))
            except ValueError:
                pass

    def _lifecycle_evidence(
        self,
        command: MemoryLifecycleCommand,
        content: str,
        polarity: LogicalPolarity,
        confidence: float,
    ) -> Evidence:
        source_event_id = (
            command.evidence_refs[0]
            if command.evidence_refs
            else f"lifecycle:{command.trace_id or uuid4()}:{command.action}"
        )
        return Evidence(
            atom_id=f"lifecycle:{uuid4()}",
            source_event_id=source_event_id,
            content=content_excerpt(content),
            confidence=max(0.0, min(1.0, confidence)),
            polarity=polarity,
            trace_id=command.trace_id or None,
            content_excerpt=content_excerpt(content),
        )

    def _audit_event(
        self,
        *,
        node: MemoryNode,
        action: str,
        command: MemoryLifecycleCommand,
        previous: dict[str, Any],
        version_before: int,
    ) -> dict[str, Any]:
        return {
            "audit_event_id": f"audit:{node.node_id}:{node.version}:{uuid4()}",
            "memory_id": node.node_id,
            "action": action,
            "operator_id": command.operator_id,
            "comment": command.comment,
            "trace_id": command.trace_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "previous": previous,
            "version_before": version_before,
            "version_after": node.version,
            "confidence_before": previous["confidence"],
            "confidence_after": node.confidence,
            "evidence_refs": command.evidence_refs,
            "metadata": command.metadata,
        }

    def _sync_metadata(self, node: MemoryNode, action: str, audit_event: dict[str, Any]) -> None:
        audit = list(node.metadata.get("audit", []))
        lifecycle = list(node.metadata.get("lifecycle", []))
        audit.append(audit_event)
        lifecycle.append(audit_event)
        node.metadata = {
            **node.metadata,
            "tenant_id": node.tenant_id,
            "subject_type": node.subject_type,
            "subject_id": node.subject_id,
            "scope": node.scope,
            "scene": node.scene,
            "layer": node.layer.value,
            "function": node.function,
            "memory_function": node.function,
            "content": node.content,
            "confidence": node.confidence,
            "activation": node.activation,
            "version": node.version,
            "status": node.status.value if hasattr(node.status, "value") else str(node.status),
            "memory_status": node.status.value if hasattr(node.status, "value") else str(node.status),
            "last_lifecycle_action": action,
            "last_lifecycle_trace_id": audit_event.get("trace_id"),
            "audit": audit[-50:],
            "lifecycle": lifecycle[-50:],
        }

    def _node_write_result(self, node: MemoryNode, operation: str) -> NodeWriteResult:
        return NodeWriteResult(
            node_id=node.node_id,
            memory_id=node.node_id,
            subject_type=node.subject_type,
            subject_id=node.subject_id,
            scope=node.scope,
            layer=node.layer.value,
            function=node.function,
            operation=operation,
            content=node.content,
            confidence=node.confidence,
            activation=node.activation,
            version=node.version,
            status=node.status.value if hasattr(node.status, "value") else str(node.status),
            evidence_refs=sorted({evidence.source_event_id or evidence.atom_id for evidence in node.evidence}),
            trace_id=node.trace_id,
            metadata=node.metadata,
        )


class ChatHandler:
    def __init__(self, repo, extract_handler, recall_handler, ai_responder) -> None:
        self.repo = repo
        self.extract_handler = extract_handler
        self.recall_handler = recall_handler
        self.ai_responder = ai_responder

    def handle(self, query: ChatQuery) -> ChatResponse:
        trace_id = query.trace_id or str(uuid4())
        user_message_id = str(uuid4())
        user_ref = self._put_chat_message_object(
            query,
            message_id=user_message_id,
            role="user",
            content=query.message,
            trace_id=trace_id,
        )
        self.repo.record_chat_message(
            query.tenant_id,
            query.user_id,
            query.session_id,
            query.scene,
            "user",
            query.message,
            trace_id,
            memory_context={"object_refs": {"chat_message": user_ref.as_dict()}},
            message_id=user_message_id,
        )
        extraction = self.extract_handler.handle(
            ExtractMemoryCommand(
                tenant_id=query.tenant_id,
                user_id=query.user_id,
                scene=query.scene,
                source_type=SourceType.USER_DIALOGUE,
                source_event_id=f"chat:{query.session_id}:{trace_id}:user",
                content=query.message,
                occurred_at=datetime.now(timezone.utc),
                metadata={"session_id": query.session_id},
                trace_id=trace_id,
                write=True,
            )
        )
        recall = self.recall_handler.handle(
            RecallMemoryQuery(
                tenant_id=query.tenant_id,
                user_id=query.user_id,
                scene=query.scene,
                query=query.message,
                trace_id=trace_id,
                context=query.context,
                mode=query.mode,
            ),
            session_id=query.session_id,
        )
        reply = self.ai_responder.generate(query.message, query.scene, recall)
        assistant_message_id = str(uuid4())
        assistant_ref = self._put_chat_message_object(
            query,
            message_id=assistant_message_id,
            role="assistant",
            content=reply,
            trace_id=trace_id,
        )
        memory_context = recall.model_dump(mode="json")
        memory_context["object_refs"] = {"chat_message": assistant_ref.as_dict()}
        self.repo.record_chat_message(
            query.tenant_id,
            query.user_id,
            query.session_id,
            query.scene,
            "assistant",
            reply,
            trace_id,
            memory_context=memory_context,
            message_id=assistant_message_id,
        )
        self.repo.commit()
        return ChatResponse(
            reply=reply,
            session_id=query.session_id,
            trace_id=trace_id,
            memory_context=recall,
            extraction=extraction,
        )

    def _put_chat_message_object(
        self,
        query: ChatQuery,
        *,
        message_id: str,
        role: str,
        content: str,
        trace_id: str,
    ) -> ObjectRef:
        multi_store = self.extract_handler.multi_store
        if multi_store and hasattr(multi_store, "put_chat_message_object"):
            return multi_store.put_chat_message_object(
                tenant_id=query.tenant_id,
                user_id=query.user_id,
                session_id=query.session_id,
                message_id=message_id,
                role=role,
                content=content,
                scene=query.scene,
                trace_id=trace_id,
                metadata=query.context,
            )
        return build_object_ref(content)
