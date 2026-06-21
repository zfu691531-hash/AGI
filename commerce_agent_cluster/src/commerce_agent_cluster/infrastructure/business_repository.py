from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any, TypeVar

from pydantic import BaseModel

from commerce_agent_cluster.domain.models import (
    AfterSalesResolution,
    FulfillmentEvent,
    MerchantCampaignEffect,
    MerchantCampaignPlan,
    MerchantItemDraft,
    OrderDraft,
    PlatformGovernanceDecision,
)

ModelT = TypeVar("ModelT", bound=BaseModel)

LEGACY_ENTITY_MODELS: dict[str, type[BaseModel]] = {
    "order": OrderDraft,
    "fulfillment_event": FulfillmentEvent,
    "after_sales": AfterSalesResolution,
    "merchant_item_draft": MerchantItemDraft,
    "merchant_campaign": MerchantCampaignPlan,
    "merchant_campaign_effect": MerchantCampaignEffect,
    "platform_governance": PlatformGovernanceDecision,
}


class BusinessEntityNotFoundError(KeyError):
    pass


class BusinessRepository:
    """Business source-of-truth tables keyed by entity type.

    Trace rows keep a denormalized projection for debugging. Orders, after-sales,
    merchant operations, and platform governance are persisted here first.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        raw_path = path if path is not None else os.getenv("COMMERCE_BUSINESS_STORE_PATH", ".commerce_state/commerce.sqlite")
        self.path = self._sqlite_path(raw_path)
        self._lock = RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()
        self._migrate_legacy_business_records()

    def save_order(self, order: OrderDraft) -> None:
        self._save_order_row(order)

    def get_order(self, order_id: str) -> OrderDraft:
        row = self._fetch_one("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        if row is not None:
            return self._order_from_row(row)
        return self._legacy_get("order", order_id, OrderDraft)

    def get_order_by_idempotency(self, idempotency_key: str) -> OrderDraft | None:
        row = self._fetch_one(
            "SELECT * FROM orders WHERE idempotency_key = ? ORDER BY updated_at DESC LIMIT 1",
            (idempotency_key,),
        )
        if row is not None:
            return self._order_from_row(row)
        return self._legacy_get_by_idempotency("order", idempotency_key, OrderDraft)

    def list_orders(self, tenant_id: str | None = None) -> list[OrderDraft]:
        where = []
        values: list[Any] = []
        if tenant_id:
            where.append("tenant_id = ?")
            values.append(tenant_id)
        rows = self._fetch_all(
            f"""
            SELECT * FROM orders
            {'WHERE ' + ' AND '.join(where) if where else ''}
            ORDER BY updated_at DESC, rowid DESC
            LIMIT 500
            """,
            tuple(values),
        )
        items = [self._order_from_row(row) for row in rows]
        if items:
            return items
        filters = {"tenant_id": tenant_id} if tenant_id else None
        return self._legacy_list("order", OrderDraft, filters=filters)

    def save_fulfillment_event(self, event: FulfillmentEvent) -> None:
        self._save_fulfillment_event_row(event)

    def list_fulfillment_events(self, *, order_id: str | None = None, trace_id: str | None = None) -> list[FulfillmentEvent]:
        where: list[str] = []
        values: list[Any] = []
        if order_id:
            where.append("order_id = ?")
            values.append(order_id)
        if trace_id:
            where.append("trace_id = ?")
            values.append(trace_id)
        rows = self._fetch_all(
            f"""
            SELECT * FROM fulfillment_events
            {'WHERE ' + ' AND '.join(where) if where else ''}
            ORDER BY created_at DESC, rowid DESC
            LIMIT 500
            """,
            tuple(values),
        )
        items = [self._fulfillment_event_from_row(row) for row in rows]
        if items:
            return items
        filters: dict[str, str] = {}
        if order_id:
            filters["parent_id"] = order_id
        if trace_id:
            filters["trace_id"] = trace_id
        return self._legacy_list("fulfillment_event", FulfillmentEvent, filters=filters or None)

    def save_after_sales(self, resolution: AfterSalesResolution) -> None:
        self._save_after_sales_row(resolution)

    def get_after_sales(self, ticket_id: str) -> AfterSalesResolution:
        row = self._fetch_one("SELECT * FROM after_sales WHERE ticket_id = ?", (ticket_id,))
        if row is not None:
            return self._after_sales_from_row(row)
        return self._legacy_get("after_sales", ticket_id, AfterSalesResolution)

    def list_after_sales(self, *, order_id: str | None = None, trace_id: str | None = None) -> list[AfterSalesResolution]:
        where: list[str] = []
        values: list[Any] = []
        if order_id:
            where.append("order_id = ?")
            values.append(order_id)
        if trace_id:
            where.append("trace_id = ?")
            values.append(trace_id)
        rows = self._fetch_all(
            f"""
            SELECT * FROM after_sales
            {'WHERE ' + ' AND '.join(where) if where else ''}
            ORDER BY created_at DESC, rowid DESC
            LIMIT 500
            """,
            tuple(values),
        )
        items = [self._after_sales_from_row(row) for row in rows]
        if items:
            return items
        filters: dict[str, str] = {}
        if order_id:
            filters["parent_id"] = order_id
        if trace_id:
            filters["trace_id"] = trace_id
        return self._legacy_list("after_sales", AfterSalesResolution, filters=filters or None)

    def save_merchant_item_draft(self, draft: MerchantItemDraft) -> None:
        self._save_merchant_item_draft_row(draft)

    def list_merchant_item_drafts(self, *, trace_id: str | None = None) -> list[MerchantItemDraft]:
        rows = self._fetch_all(
            f"""
            SELECT * FROM merchant_item_drafts
            {'WHERE trace_id = ?' if trace_id else ''}
            ORDER BY created_at DESC, rowid DESC
            LIMIT 500
            """,
            (trace_id,) if trace_id else (),
        )
        items = [self._merchant_item_draft_from_row(row) for row in rows]
        if items:
            return items
        filters = {"trace_id": trace_id} if trace_id else None
        return self._legacy_list("merchant_item_draft", MerchantItemDraft, filters=filters)

    def save_merchant_campaign(self, plan: MerchantCampaignPlan) -> None:
        self._save_merchant_campaign_row(plan)

    def get_merchant_campaign(self, campaign_id: str) -> MerchantCampaignPlan:
        row = self._fetch_one("SELECT * FROM merchant_campaign_plans WHERE campaign_id = ?", (campaign_id,))
        if row is not None:
            return self._merchant_campaign_from_row(row)
        return self._legacy_get("merchant_campaign", campaign_id, MerchantCampaignPlan)

    def get_merchant_campaign_by_idempotency(self, idempotency_key: str) -> MerchantCampaignPlan | None:
        row = self._fetch_one(
            "SELECT * FROM merchant_campaign_plans WHERE idempotency_key = ? ORDER BY updated_at DESC LIMIT 1",
            (idempotency_key,),
        )
        if row is not None:
            return self._merchant_campaign_from_row(row)
        return self._legacy_get_by_idempotency("merchant_campaign", idempotency_key, MerchantCampaignPlan)

    def list_merchant_campaigns(self, *, trace_id: str | None = None) -> list[MerchantCampaignPlan]:
        rows = self._fetch_all(
            f"""
            SELECT * FROM merchant_campaign_plans
            {'WHERE trace_id = ?' if trace_id else ''}
            ORDER BY updated_at DESC, rowid DESC
            LIMIT 500
            """,
            (trace_id,) if trace_id else (),
        )
        items = [self._merchant_campaign_from_row(row) for row in rows]
        if items:
            return items
        filters = {"trace_id": trace_id} if trace_id else None
        return self._legacy_list("merchant_campaign", MerchantCampaignPlan, filters=filters)

    def save_merchant_campaign_effect(self, effect: MerchantCampaignEffect) -> None:
        self._save_merchant_campaign_effect_row(effect)

    def get_merchant_campaign_effect_by_idempotency(self, idempotency_key: str) -> MerchantCampaignEffect | None:
        row = self._fetch_one(
            "SELECT * FROM merchant_campaign_effects WHERE idempotency_key = ? ORDER BY created_at DESC LIMIT 1",
            (idempotency_key,),
        )
        if row is not None:
            return self._merchant_campaign_effect_from_row(row)
        return self._legacy_get_by_idempotency("merchant_campaign_effect", idempotency_key, MerchantCampaignEffect)

    def list_merchant_campaign_effects(
        self,
        *,
        campaign_id: str | None = None,
        trace_id: str | None = None,
    ) -> list[MerchantCampaignEffect]:
        where: list[str] = []
        values: list[Any] = []
        if campaign_id:
            where.append("campaign_id = ?")
            values.append(campaign_id)
        if trace_id:
            where.append("trace_id = ?")
            values.append(trace_id)
        rows = self._fetch_all(
            f"""
            SELECT * FROM merchant_campaign_effects
            {'WHERE ' + ' AND '.join(where) if where else ''}
            ORDER BY created_at DESC, rowid DESC
            LIMIT 500
            """,
            tuple(values),
        )
        items = [self._merchant_campaign_effect_from_row(row) for row in rows]
        if items:
            return items
        filters: dict[str, str] = {}
        if campaign_id:
            filters["parent_id"] = campaign_id
        if trace_id:
            filters["trace_id"] = trace_id
        return self._legacy_list("merchant_campaign_effect", MerchantCampaignEffect, filters=filters or None)

    def save_platform_governance(self, decision: PlatformGovernanceDecision) -> None:
        self._save_platform_governance_row(decision)

    def get_platform_governance(self, governance_id: str) -> PlatformGovernanceDecision:
        row = self._fetch_one("SELECT * FROM platform_governance_decisions WHERE governance_id = ?", (governance_id,))
        if row is not None:
            return self._platform_governance_from_row(row)
        return self._legacy_get("platform_governance", governance_id, PlatformGovernanceDecision)

    def list_platform_governance(self, *, trace_id: str | None = None) -> list[PlatformGovernanceDecision]:
        rows = self._fetch_all(
            f"""
            SELECT * FROM platform_governance_decisions
            {'WHERE trace_id = ?' if trace_id else ''}
            ORDER BY created_at DESC, rowid DESC
            LIMIT 500
            """,
            (trace_id,) if trace_id else (),
        )
        items = [self._platform_governance_from_row(row) for row in rows]
        if items:
            return items
        filters = {"trace_id": trace_id} if trace_id else None
        return self._legacy_list("platform_governance", PlatformGovernanceDecision, filters=filters)

    def _sqlite_path(self, raw_path: str | os.PathLike[str] | None) -> Path:
        if raw_path is None or str(raw_path).strip() == "":
            raw_path = ".commerce_state/commerce.sqlite"
        path = Path(raw_path)
        if path.suffix.lower() == ".json":
            path = path.with_suffix(".sqlite")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _init_db(self) -> None:
        with self._lock, self._conn:
            # Legacy compatibility table. New writes go to typed entity tables
            # below; this table is read only during local DB migration/fallback.
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS business_records (
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    tenant_id TEXT,
                    task_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    parent_id TEXT,
                    idempotency_key TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (entity_type, entity_id)
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_business_trace ON business_records(entity_type, trace_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_business_tenant ON business_records(entity_type, tenant_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_business_parent ON business_records(entity_type, parent_id)")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_business_idempotency ON business_records(entity_type, idempotency_key)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    sku_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    merchant_id TEXT NOT NULL,
                    merchant_name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_price REAL NOT NULL,
                    total_price REAL NOT NULL,
                    status TEXT NOT NULL,
                    fulfillment_status TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_trace ON orders(trace_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_tenant ON orders(tenant_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_idempotency ON orders(idempotency_key)")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS fulfillment_events (
                    event_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    delivered_minutes INTEGER,
                    note TEXT NOT NULL,
                    memory_write_status TEXT NOT NULL,
                    memory_result_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_fulfillment_order ON fulfillment_events(order_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_fulfillment_trace ON fulfillment_events(trace_id)")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS after_sales (
                    ticket_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    issue_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    recommendation TEXT NOT NULL,
                    approval_required INTEGER NOT NULL,
                    risk_level TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    memory_write_status TEXT NOT NULL,
                    memory_result_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_after_sales_order ON after_sales(order_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_after_sales_trace ON after_sales(trace_id)")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS merchant_item_drafts (
                    draft_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    merchant_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    selling_points_json TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    memory_write_status TEXT NOT NULL,
                    memory_result_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_merchant_items_trace ON merchant_item_drafts(trace_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_merchant_items_merchant ON merchant_item_drafts(merchant_id)")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS merchant_campaign_plans (
                    campaign_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    merchant_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    audience TEXT NOT NULL,
                    offer TEXT NOT NULL,
                    channels_json TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    memory_write_status TEXT NOT NULL,
                    memory_result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_campaign_plans_trace ON merchant_campaign_plans(trace_id)")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_campaign_plans_idempotency ON merchant_campaign_plans(idempotency_key)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS merchant_campaign_effects (
                    effect_id TEXT PRIMARY KEY,
                    campaign_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    merchant_id TEXT NOT NULL,
                    impressions INTEGER NOT NULL,
                    conversions INTEGER NOT NULL,
                    revenue REAL NOT NULL,
                    cost REAL NOT NULL,
                    conversion_rate REAL NOT NULL,
                    roi REAL NOT NULL,
                    recommendation TEXT NOT NULL,
                    status TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    memory_write_status TEXT NOT NULL,
                    memory_result_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_campaign_effects_campaign ON merchant_campaign_effects(campaign_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_campaign_effects_trace ON merchant_campaign_effects(trace_id)")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_campaign_effects_idempotency ON merchant_campaign_effects(idempotency_key)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS platform_governance_decisions (
                    governance_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    operator_id TEXT NOT NULL,
                    governance_type TEXT NOT NULL,
                    target_scope TEXT NOT NULL,
                    target_ref TEXT NOT NULL,
                    proposal TEXT NOT NULL,
                    action_items_json TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    approval_required INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    memory_write_status TEXT NOT NULL,
                    memory_result_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_governance_trace ON platform_governance_decisions(trace_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_governance_target ON platform_governance_decisions(target_ref)")

    def _migrate_legacy_business_records(self) -> None:
        try:
            rows = self._fetch_all("SELECT entity_type, payload_json FROM business_records", ())
        except sqlite3.OperationalError:
            return
        for row in rows:
            model_cls = LEGACY_ENTITY_MODELS.get(row["entity_type"])
            if model_cls is None:
                continue
            try:
                payload = model_cls.model_validate(json.loads(row["payload_json"]))
                self._save_typed_model(row["entity_type"], payload)
            except Exception:
                continue

    def _save_typed_model(self, entity_type: str, payload: BaseModel) -> None:
        if entity_type == "order":
            self._save_order_row(payload)  # type: ignore[arg-type]
        elif entity_type == "fulfillment_event":
            self._save_fulfillment_event_row(payload)  # type: ignore[arg-type]
        elif entity_type == "after_sales":
            self._save_after_sales_row(payload)  # type: ignore[arg-type]
        elif entity_type == "merchant_item_draft":
            self._save_merchant_item_draft_row(payload)  # type: ignore[arg-type]
        elif entity_type == "merchant_campaign":
            self._save_merchant_campaign_row(payload)  # type: ignore[arg-type]
        elif entity_type == "merchant_campaign_effect":
            self._save_merchant_campaign_effect_row(payload)  # type: ignore[arg-type]
        elif entity_type == "platform_governance":
            self._save_platform_governance_row(payload)  # type: ignore[arg-type]

    def _fetch_one(self, query: str, values: tuple[Any, ...]) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(query, values).fetchone()

    def _fetch_all(self, query: str, values: tuple[Any, ...]) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(query, values).fetchall())

    def _json_dump(self, value: Any) -> str | None:
        if value is None:
            return None
        return json.dumps(value, ensure_ascii=False, default=str)

    def _json_load(self, value: str | None, default: Any) -> Any:
        if not value:
            return default
        return json.loads(value)

    def _save_order_row(self, order: OrderDraft) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO orders (
                    order_id, trace_id, task_id, tenant_id, subject_id, sku_id, title,
                    merchant_id, merchant_name, quantity, unit_price, total_price,
                    status, fulfillment_status, idempotency_key, created_at, updated_at,
                    metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(order_id) DO UPDATE SET
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    tenant_id = excluded.tenant_id,
                    subject_id = excluded.subject_id,
                    sku_id = excluded.sku_id,
                    title = excluded.title,
                    merchant_id = excluded.merchant_id,
                    merchant_name = excluded.merchant_name,
                    quantity = excluded.quantity,
                    unit_price = excluded.unit_price,
                    total_price = excluded.total_price,
                    status = excluded.status,
                    fulfillment_status = excluded.fulfillment_status,
                    idempotency_key = excluded.idempotency_key,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    metadata_json = excluded.metadata_json
                """,
                (
                    order.order_id,
                    order.trace_id,
                    order.task_id,
                    order.tenant_id,
                    order.subject_id,
                    order.sku_id,
                    order.title,
                    order.merchant_id,
                    order.merchant_name,
                    order.quantity,
                    order.unit_price,
                    order.total_price,
                    order.status,
                    order.fulfillment_status,
                    order.idempotency_key,
                    order.created_at.isoformat(),
                    order.updated_at.isoformat(),
                    self._json_dump(order.metadata) or "{}",
                ),
            )

    def _save_fulfillment_event_row(self, event: FulfillmentEvent) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO fulfillment_events (
                    event_id, order_id, trace_id, task_id, status, delivered_minutes,
                    note, memory_write_status, memory_result_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    order_id = excluded.order_id,
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    status = excluded.status,
                    delivered_minutes = excluded.delivered_minutes,
                    note = excluded.note,
                    memory_write_status = excluded.memory_write_status,
                    memory_result_json = excluded.memory_result_json,
                    created_at = excluded.created_at
                """,
                (
                    event.event_id,
                    event.order_id,
                    event.trace_id,
                    event.task_id,
                    event.status,
                    event.delivered_minutes,
                    event.note,
                    event.memory_write_status,
                    self._json_dump(event.memory_result),
                    event.created_at.isoformat(),
                ),
            )

    def _save_after_sales_row(self, resolution: AfterSalesResolution) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO after_sales (
                    ticket_id, trace_id, task_id, order_id, issue_type, status,
                    recommendation, approval_required, risk_level, evidence_refs_json,
                    memory_write_status, memory_result_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ticket_id) DO UPDATE SET
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    order_id = excluded.order_id,
                    issue_type = excluded.issue_type,
                    status = excluded.status,
                    recommendation = excluded.recommendation,
                    approval_required = excluded.approval_required,
                    risk_level = excluded.risk_level,
                    evidence_refs_json = excluded.evidence_refs_json,
                    memory_write_status = excluded.memory_write_status,
                    memory_result_json = excluded.memory_result_json,
                    created_at = excluded.created_at
                """,
                (
                    resolution.ticket_id,
                    resolution.trace_id,
                    resolution.task_id,
                    resolution.order_id,
                    resolution.issue_type,
                    resolution.status,
                    resolution.recommendation,
                    int(resolution.approval_required),
                    resolution.risk_level,
                    self._json_dump(resolution.evidence_refs) or "[]",
                    resolution.memory_write_status,
                    self._json_dump(resolution.memory_result),
                    resolution.created_at.isoformat(),
                ),
            )

    def _save_merchant_item_draft_row(self, draft: MerchantItemDraft) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO merchant_item_drafts (
                    draft_id, trace_id, task_id, tenant_id, merchant_id, title,
                    selling_points_json, tags_json, status, memory_write_status,
                    memory_result_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(draft_id) DO UPDATE SET
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    tenant_id = excluded.tenant_id,
                    merchant_id = excluded.merchant_id,
                    title = excluded.title,
                    selling_points_json = excluded.selling_points_json,
                    tags_json = excluded.tags_json,
                    status = excluded.status,
                    memory_write_status = excluded.memory_write_status,
                    memory_result_json = excluded.memory_result_json,
                    created_at = excluded.created_at
                """,
                (
                    draft.draft_id,
                    draft.trace_id,
                    draft.task_id,
                    draft.tenant_id,
                    draft.merchant_id,
                    draft.title,
                    self._json_dump(draft.selling_points) or "[]",
                    self._json_dump(draft.tags) or "[]",
                    draft.status,
                    draft.memory_write_status,
                    self._json_dump(draft.memory_result),
                    draft.created_at.isoformat(),
                ),
            )

    def _save_merchant_campaign_row(self, plan: MerchantCampaignPlan) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO merchant_campaign_plans (
                    campaign_id, trace_id, task_id, tenant_id, merchant_id, title,
                    goal, audience, offer, channels_json, evidence_refs_json, status,
                    idempotency_key, memory_write_status, memory_result_json,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(campaign_id) DO UPDATE SET
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    tenant_id = excluded.tenant_id,
                    merchant_id = excluded.merchant_id,
                    title = excluded.title,
                    goal = excluded.goal,
                    audience = excluded.audience,
                    offer = excluded.offer,
                    channels_json = excluded.channels_json,
                    evidence_refs_json = excluded.evidence_refs_json,
                    status = excluded.status,
                    idempotency_key = excluded.idempotency_key,
                    memory_write_status = excluded.memory_write_status,
                    memory_result_json = excluded.memory_result_json,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at
                """,
                (
                    plan.campaign_id,
                    plan.trace_id,
                    plan.task_id,
                    plan.tenant_id,
                    plan.merchant_id,
                    plan.title,
                    plan.goal,
                    plan.audience,
                    plan.offer,
                    self._json_dump(plan.channels) or "[]",
                    self._json_dump(plan.evidence_refs) or "[]",
                    plan.status,
                    plan.idempotency_key,
                    plan.memory_write_status,
                    self._json_dump(plan.memory_result),
                    plan.created_at.isoformat(),
                    plan.updated_at.isoformat(),
                ),
            )

    def _save_merchant_campaign_effect_row(self, effect: MerchantCampaignEffect) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO merchant_campaign_effects (
                    effect_id, campaign_id, trace_id, task_id, tenant_id, merchant_id,
                    impressions, conversions, revenue, cost, conversion_rate, roi,
                    recommendation, status, idempotency_key, memory_write_status,
                    memory_result_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(effect_id) DO UPDATE SET
                    campaign_id = excluded.campaign_id,
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    tenant_id = excluded.tenant_id,
                    merchant_id = excluded.merchant_id,
                    impressions = excluded.impressions,
                    conversions = excluded.conversions,
                    revenue = excluded.revenue,
                    cost = excluded.cost,
                    conversion_rate = excluded.conversion_rate,
                    roi = excluded.roi,
                    recommendation = excluded.recommendation,
                    status = excluded.status,
                    idempotency_key = excluded.idempotency_key,
                    memory_write_status = excluded.memory_write_status,
                    memory_result_json = excluded.memory_result_json,
                    created_at = excluded.created_at
                """,
                (
                    effect.effect_id,
                    effect.campaign_id,
                    effect.trace_id,
                    effect.task_id,
                    effect.tenant_id,
                    effect.merchant_id,
                    effect.impressions,
                    effect.conversions,
                    effect.revenue,
                    effect.cost,
                    effect.conversion_rate,
                    effect.roi,
                    effect.recommendation,
                    effect.status,
                    effect.idempotency_key,
                    effect.memory_write_status,
                    self._json_dump(effect.memory_result),
                    effect.created_at.isoformat(),
                ),
            )

    def _save_platform_governance_row(self, decision: PlatformGovernanceDecision) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO platform_governance_decisions (
                    governance_id, trace_id, task_id, tenant_id, operator_id,
                    governance_type, target_scope, target_ref, proposal,
                    action_items_json, evidence_refs_json, risk_level,
                    approval_required, status, memory_write_status,
                    memory_result_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(governance_id) DO UPDATE SET
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    tenant_id = excluded.tenant_id,
                    operator_id = excluded.operator_id,
                    governance_type = excluded.governance_type,
                    target_scope = excluded.target_scope,
                    target_ref = excluded.target_ref,
                    proposal = excluded.proposal,
                    action_items_json = excluded.action_items_json,
                    evidence_refs_json = excluded.evidence_refs_json,
                    risk_level = excluded.risk_level,
                    approval_required = excluded.approval_required,
                    status = excluded.status,
                    memory_write_status = excluded.memory_write_status,
                    memory_result_json = excluded.memory_result_json,
                    created_at = excluded.created_at
                """,
                (
                    decision.governance_id,
                    decision.trace_id,
                    decision.task_id,
                    decision.tenant_id,
                    decision.operator_id,
                    decision.governance_type,
                    decision.target_scope,
                    decision.target_ref,
                    decision.proposal,
                    self._json_dump(decision.action_items) or "[]",
                    self._json_dump(decision.evidence_refs) or "[]",
                    decision.risk_level,
                    int(decision.approval_required),
                    decision.status,
                    decision.memory_write_status,
                    self._json_dump(decision.memory_result),
                    decision.created_at.isoformat(),
                ),
            )

    def _order_from_row(self, row: sqlite3.Row) -> OrderDraft:
        return OrderDraft(
            order_id=row["order_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            tenant_id=row["tenant_id"],
            subject_id=row["subject_id"],
            sku_id=row["sku_id"],
            title=row["title"],
            merchant_id=row["merchant_id"],
            merchant_name=row["merchant_name"],
            quantity=row["quantity"],
            unit_price=row["unit_price"],
            total_price=row["total_price"],
            status=row["status"],
            fulfillment_status=row["fulfillment_status"],
            idempotency_key=row["idempotency_key"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            metadata=self._json_load(row["metadata_json"], {}),
        )

    def _fulfillment_event_from_row(self, row: sqlite3.Row) -> FulfillmentEvent:
        return FulfillmentEvent(
            event_id=row["event_id"],
            order_id=row["order_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            status=row["status"],
            delivered_minutes=row["delivered_minutes"],
            note=row["note"],
            memory_write_status=row["memory_write_status"],
            memory_result=self._json_load(row["memory_result_json"], None),
            created_at=row["created_at"],
        )

    def _after_sales_from_row(self, row: sqlite3.Row) -> AfterSalesResolution:
        return AfterSalesResolution(
            ticket_id=row["ticket_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            order_id=row["order_id"],
            issue_type=row["issue_type"],
            status=row["status"],
            recommendation=row["recommendation"],
            approval_required=bool(row["approval_required"]),
            risk_level=row["risk_level"],
            evidence_refs=self._json_load(row["evidence_refs_json"], []),
            memory_write_status=row["memory_write_status"],
            memory_result=self._json_load(row["memory_result_json"], None),
            created_at=row["created_at"],
        )

    def _merchant_item_draft_from_row(self, row: sqlite3.Row) -> MerchantItemDraft:
        return MerchantItemDraft(
            draft_id=row["draft_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            tenant_id=row["tenant_id"],
            merchant_id=row["merchant_id"],
            title=row["title"],
            selling_points=self._json_load(row["selling_points_json"], []),
            tags=self._json_load(row["tags_json"], []),
            status=row["status"],
            memory_write_status=row["memory_write_status"],
            memory_result=self._json_load(row["memory_result_json"], None),
            created_at=row["created_at"],
        )

    def _merchant_campaign_from_row(self, row: sqlite3.Row) -> MerchantCampaignPlan:
        return MerchantCampaignPlan(
            campaign_id=row["campaign_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            tenant_id=row["tenant_id"],
            merchant_id=row["merchant_id"],
            title=row["title"],
            goal=row["goal"],
            audience=row["audience"],
            offer=row["offer"],
            channels=self._json_load(row["channels_json"], []),
            evidence_refs=self._json_load(row["evidence_refs_json"], []),
            status=row["status"],
            idempotency_key=row["idempotency_key"],
            memory_write_status=row["memory_write_status"],
            memory_result=self._json_load(row["memory_result_json"], None),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _merchant_campaign_effect_from_row(self, row: sqlite3.Row) -> MerchantCampaignEffect:
        return MerchantCampaignEffect(
            effect_id=row["effect_id"],
            campaign_id=row["campaign_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            tenant_id=row["tenant_id"],
            merchant_id=row["merchant_id"],
            impressions=row["impressions"],
            conversions=row["conversions"],
            revenue=row["revenue"],
            cost=row["cost"],
            conversion_rate=row["conversion_rate"],
            roi=row["roi"],
            recommendation=row["recommendation"],
            status=row["status"],
            idempotency_key=row["idempotency_key"],
            memory_write_status=row["memory_write_status"],
            memory_result=self._json_load(row["memory_result_json"], None),
            created_at=row["created_at"],
        )

    def _platform_governance_from_row(self, row: sqlite3.Row) -> PlatformGovernanceDecision:
        return PlatformGovernanceDecision(
            governance_id=row["governance_id"],
            trace_id=row["trace_id"],
            task_id=row["task_id"],
            tenant_id=row["tenant_id"],
            operator_id=row["operator_id"],
            governance_type=row["governance_type"],
            target_scope=row["target_scope"],
            target_ref=row["target_ref"],
            proposal=row["proposal"],
            action_items=self._json_load(row["action_items_json"], []),
            evidence_refs=self._json_load(row["evidence_refs_json"], []),
            risk_level=row["risk_level"],
            approval_required=bool(row["approval_required"]),
            status=row["status"],
            memory_write_status=row["memory_write_status"],
            memory_result=self._json_load(row["memory_result_json"], None),
            created_at=row["created_at"],
        )

    def _legacy_get(self, entity_type: str, entity_id: str, model_cls: type[ModelT]) -> ModelT:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM business_records WHERE entity_type = ? AND entity_id = ?",
                (entity_type, entity_id),
            ).fetchone()
        if row is None:
            raise BusinessEntityNotFoundError(f"{entity_type}:{entity_id}")
        return model_cls.model_validate(json.loads(row["payload_json"]))

    def _legacy_get_by_idempotency(self, entity_type: str, idempotency_key: str, model_cls: type[ModelT]) -> ModelT | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT payload_json
                FROM business_records
                WHERE entity_type = ? AND idempotency_key = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (entity_type, idempotency_key),
            ).fetchone()
        if row is None:
            return None
        return model_cls.model_validate(json.loads(row["payload_json"]))

    def _legacy_list(
        self,
        entity_type: str,
        model_cls: type[ModelT],
        *,
        filters: dict[str, Any] | None = None,
        limit: int = 500,
    ) -> list[ModelT]:
        where = ["entity_type = ?"]
        values: list[Any] = [entity_type]
        for key, value in (filters or {}).items():
            where.append(f"{key} = ?")
            values.append(value)
        values.append(limit)
        query = f"""
            SELECT payload_json
            FROM business_records
            WHERE {' AND '.join(where)}
            ORDER BY updated_at DESC, rowid DESC
            LIMIT ?
        """
        with self._lock:
            rows = self._conn.execute(query, tuple(values)).fetchall()
        items: list[ModelT] = []
        for row in rows:
            try:
                items.append(model_cls.model_validate(json.loads(row["payload_json"])))
            except Exception:
                continue
        return items
