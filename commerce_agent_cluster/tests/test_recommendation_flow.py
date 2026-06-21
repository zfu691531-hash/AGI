import sqlite3

from fastapi.testclient import TestClient

from commerce_agent_cluster.domain.models import MemoryRecallLog, Step, Task, TraceRecord, utc_now
from commerce_agent_cluster.interface.api import create_app


def test_recommendation_creates_trace_and_feedback(tmp_path):
    client = TestClient(create_app(str(tmp_path / "traces.json")))

    response = client.post(
        "/v1/recommendations",
        json={"text": "今晚100元以内生鲜，30分钟能送到", "tenant_id": "demo", "subject_id": "buyer:001"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["trace_id"]
    assert body["recommendations"]
    assert body["recommendations"][0]["price"] <= 100
    assert body["recommendations"][0]["title"] in body["summary"]
    assert body["summary"] != "已按预算、30分钟履约、同城配送偏好和进口品牌规避策略选出可售生鲜候选。"
    summaries = client.get("/v1/traces").json()["items"]
    assert "buyer_agent" in summaries[0]["agent_ids"]
    assert "product_inventory_agent" in summaries[0]["agent_ids"]

    trace = client.get(f"/v1/traces/{body['trace_id']}")
    assert trace.status_code == 200
    trace_body = trace.json()
    assert trace_body["predictions"][0]["model_version"] == "intent-risk-rule-baseline-v1"
    assert any(prediction["model_version"] == "memory-context-rule-baseline-v1" for prediction in trace_body["predictions"])
    assert trace_body["memory"]
    assert trace_body["memory"][0]["status"] in {"live", "mock_fallback"}
    assert trace_body["observability"]["sections"]
    section_titles = {section["title"] for section in trace_body["observability"]["sections"]}
    assert {"Memory Recall", "RAG", "Tool", "Decision", "Feedback"}.issubset(section_titles)
    if trace_body["memory"][0]["items"]:
        first_memory = trace_body["memory"][0]["items"][0]
        assert first_memory["why_recalled"]
        assert first_memory["evidence_refs"]
        assert first_memory["impact"]["labels"]
        assert first_memory["evidence_details"]
    else:
        assert trace_body["memory"][0]["risk_notes"]
    assert trace_body["rag"]
    assert trace_body["tools"]
    agent_contracts = {
        result["agent_id"]: result["result"].get("confidence_basis", {}).get("contract")
        for result in trace_body["agent_results"]
    }
    assert agent_contracts["buyer_agent"] == "DemandParseOutput"
    assert agent_contracts["product_inventory_agent"] == "CandidateGenerationOutput"
    assert agent_contracts["strategy_agent"] == "CandidateFilterOutput"
    assert trace_body["tools"][0]["permission"]["allowed"] is True
    assert trace_body["tools"][0]["permission"]["required_permission"] == "commerce.catalog.read"
    assert trace_body["tools"][0]["audit_log_id"]
    assert any(
        log["action"] == "tool_call.succeeded" and log["target_id"] == trace_body["tools"][0]["tool_call_id"]
        for log in trace_body["audit_logs"]
    )
    assert trace_body["decisions"]

    feedback = client.post(
        "/v1/feedback",
        json={
            "trace_id": body["trace_id"],
            "feedback_type": "accepted",
            "content": "接受第二个国产蔬果安心包，价格合适。",
            "magnitude": 0.9,
            "selected_sku_id": body["recommendations"][0]["sku_id"],
        },
    )
    assert feedback.status_code == 200
    assert feedback.json()["memory_write_status"] in {"succeeded", "compensating"}

    updated_trace = client.get(f"/v1/traces/{body['trace_id']}").json()
    assert updated_trace["feedback"]
    memory_result = updated_trace["feedback"][0]["memory_result"]
    assert memory_result["response"]["generated_memory"]["nodes"]
    assert updated_trace["task"]["status"] == "feedback_recorded"

    training = client.get(f"/v1/traces/{body['trace_id']}/training-samples")
    assert training.status_code == 200
    sample = training.json()["items"][0]
    assert sample["sample_type"] == "recommendation_decision"
    assert sample["dataset_version_id"] == "trace-derived-mvp"
    assert sample["task_family"] == "recommendation_decision"
    assert sample["source_ref"] == f"trace:{body['trace_id']}"
    assert sample["split"] in {"train", "validation", "test"}
    assert sample["metadata"]["desensitized"] is True
    assert sample["features"]["intent"] == "recommendation"
    assert "risk_level" in sample["features"]
    assert sample["features"]["prediction_ids"]
    if sample["features"]["memory"]:
        memory_features = sample["features"]["memory"][0]
        assert {"function", "layer", "scope"}.issubset(memory_features)

    pool = client.get("/v1/training-samples")
    assert pool.status_code == 200
    pool_body = pool.json()
    assert any(item["sample_id"] == sample["sample_id"] for item in pool_body["items"])
    assert pool_body["dataset_version"]["dataset_version_id"] == "trace-derived-mvp"
    assert pool_body["dataset_version"]["sample_counts"][sample["split"]] >= 1

    denied_label = client.post(
        f"/v1/training-samples/{sample['sample_id']}/labels",
        headers={"x-operator-role": "viewer", "x-operator-id": "operator:viewer"},
        json={"label_type": "quality", "value": {"status": "bad_case"}},
    )
    assert denied_label.status_code == 403
    assert denied_label.json()["detail"]["required_permission"] == "training.label.write"

    label = client.post(
        f"/v1/training-samples/{sample['sample_id']}/labels",
        json={
            "label_type": "quality",
            "value": {"status": "bad_case", "correction": "推荐解释需要更明确"},
            "source": "human",
            "confidence": 0.95,
            "reviewer_id": "operator:test",
            "comment": "前端标注回流训练样本池。",
        },
    )
    assert label.status_code == 200
    assert label.json()["sample_id"] == sample["sample_id"]

    labeled_trace = client.get(f"/v1/traces/{body['trace_id']}").json()
    assert labeled_trace["training_labels"][0]["label_type"] == "quality"
    assert any(log["action"] == "training_label.created" for log in labeled_trace["audit_logs"])

    labeled_sample = client.get(f"/v1/traces/{body['trace_id']}/training-samples").json()["items"][0]
    assert labeled_sample["labels"][0]["value"]["status"] == "bad_case"
    bad_cases = client.get("/v1/training-samples", params={"only_bad_cases": True}).json()["items"]
    assert any(item["sample_id"] == sample["sample_id"] for item in bad_cases)
    dataset = client.get("/v1/training-datasets/trace-derived-mvp")
    assert dataset.status_code == 200
    assert dataset.json()["label_counts"]["quality"] >= 1


def test_recommendation_trace_preserves_empty_memory_recall_degradation(tmp_path):
    app = create_app(str(tmp_path / "traces.json"))
    app.state.container.orchestrator.memory_client = _EmptyMemoryClient()
    client = TestClient(app)

    response = client.post(
        "/v1/recommendations",
        json={"text": "今晚推荐100元以内生鲜", "tenant_id": "demo", "subject_id": "buyer:empty"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["fallback"]["memory"] is True
    trace = client.get(f"/v1/traces/{body['trace_id']}").json()
    assert trace["memory"][0]["status"] == "empty"
    assert trace["memory"][0]["fallback_used"] is True
    assert trace["memory"][0]["mock"] is False
    assert trace["memory"][0]["risk_notes"]


def test_order_fulfillment_after_sales_and_merchant_ops_flow(tmp_path):
    client = TestClient(create_app(str(tmp_path / "traces.json")))

    recommendation = client.post(
        "/v1/recommendations",
        json={"text": "今晚100元以内生鲜，30分钟能送到", "tenant_id": "demo", "subject_id": "buyer:001"},
    ).json()
    sku_id = recommendation["recommendations"][0]["sku_id"]

    order_response = client.post(
        "/v1/orders/drafts",
        json={"trace_id": recommendation["trace_id"], "sku_id": sku_id, "quantity": 2},
    )
    assert order_response.status_code == 200
    order = order_response.json()
    assert order["sku_id"] == sku_id
    assert order["status"] == "draft"
    assert order["total_price"] == order["unit_price"] * 2

    orders = client.get("/v1/orders", params={"tenant_id": "demo"})
    assert orders.status_code == 200
    assert any(item["order"]["order_id"] == order["order_id"] for item in orders.json()["items"])

    order_detail = client.get(f"/v1/orders/{order['order_id']}")
    assert order_detail.status_code == 200
    assert order_detail.json()["refund_eligible"] is True
    assert "未履约" in order_detail.json()["refund_reason"]

    denied_refund = client.post(
        f"/v1/orders/{order['order_id']}/refund-suggestions",
        headers={"x-operator-role": "viewer", "x-operator-id": "operator:viewer"},
        json={"content": "用户申请未履约退款。"},
    )
    assert denied_refund.status_code == 403
    assert denied_refund.json()["detail"]["required_permission"] == "commerce.refund_suggestion.write"

    refund_suggestion = client.post(
        f"/v1/orders/{order['order_id']}/refund-suggestions",
        json={"content": "用户申请未履约退款。", "operator_id": "operator:test"},
    )
    assert refund_suggestion.status_code == 200
    assert refund_suggestion.json()["issue_type"] == "refund"
    assert refund_suggestion.json()["status"] == "auto_resolved"
    assert "未履约退款" in refund_suggestion.json()["recommendation"]

    fulfillment_response = client.post(
        f"/v1/orders/{order['order_id']}/fulfillment-events",
        json={
            "trace_id": recommendation["trace_id"],
            "status": "fulfilled",
            "delivered_minutes": 24,
            "note": "用户反馈配送准时。",
        },
    )
    assert fulfillment_response.status_code == 200
    fulfillment = fulfillment_response.json()
    assert fulfillment["status"] == "fulfilled"
    assert fulfillment["memory_write_status"] in {"succeeded", "compensating"}
    assert fulfillment["memory_result"]["payload"]["source_event_id"].startswith(f"order:{order['order_id']}:fulfillment")
    assert fulfillment["memory_result"]["payload"]["metadata"]["function"] == "experience"

    after_sales_response = client.post(
        "/v1/after-sales",
        json={
            "trace_id": recommendation["trace_id"],
            "order_id": order["order_id"],
            "issue_type": "complaint",
            "content": "包装有破损，希望客服复核。",
        },
    )
    assert after_sales_response.status_code == 200
    after_sales = after_sales_response.json()
    assert after_sales["order_id"] == order["order_id"]
    assert after_sales["status"] in {"auto_resolved", "waiting_review"}
    assert after_sales["memory_write_status"] in {"succeeded", "compensating"}
    assert after_sales["approval_required"] is True
    assert after_sales["memory_result"]["payload"]["source_type"] == "feedback"
    assert after_sales["memory_result"]["payload"]["metadata"]["function"] == "after_sales_experience"

    reviews = client.get("/v1/reviews")
    assert reviews.status_code == 200
    review_items = reviews.json()["items"]
    assert any(item["target_id"] == after_sales["ticket_id"] and item["status"] == "pending" for item in review_items)

    review_decision = client.post(
        f"/v1/reviews/after_sales/{after_sales['ticket_id']}/resolve",
        json={"action": "approve", "comment": "证据充分，客服通过补偿方案。", "operator_id": "operator:test"},
    )
    assert review_decision.status_code == 200
    assert review_decision.json()["status"] == "approved"

    trace = client.get(f"/v1/traces/{recommendation['trace_id']}").json()
    assert trace["order_drafts"]
    assert trace["fulfillment_events"]
    assert trace["after_sales"]
    assert trace["after_sales"][0]["status"] == "auto_resolved"
    assert trace["review_decisions"]
    assert trace["audit_logs"]
    assert any(log["action"] == "review.approve" for log in trace["audit_logs"])
    assert any(log["action"] == "refund_suggestion.created" for log in trace["audit_logs"])
    assert any(log["action"] == "after_sales.resolved" for log in trace["audit_logs"])
    assert any(log["action"].startswith("tool_call.") for log in trace["audit_logs"])
    section_titles = {section["title"] for section in trace["observability"]["sections"]}
    assert {"Order / Fulfillment", "After Sales", "Human Review", "Audit Log"}.issubset(section_titles)

    training = client.get(f"/v1/traces/{recommendation['trace_id']}/training-samples").json()["items"][0]
    assert training["features"]["order_ids"] == [order["order_id"]]
    assert training["features"]["fulfillment_statuses"] == ["fulfilled"]
    assert training["features"]["after_sales_ticket_ids"]
    assert training["features"]["review_decision_ids"]
    assert training["features"]["audit_log_ids"]

    merchant_response = client.post(
        "/v1/merchant/items/drafts",
        json={
            "tenant_id": "demo",
            "merchant_id": "merchant:local-001",
            "content": "同城生鲜蔬果套餐，30分钟配送，国产本地商家，支持售后退款。",
        },
    )
    assert merchant_response.status_code == 200
    merchant = merchant_response.json()
    assert merchant["title"]
    assert "fresh_food" in merchant["tags"]
    assert merchant["memory_write_status"] in {"succeeded", "compensating"}
    assert merchant["memory_result"]["payload"]["metadata"]["subject_type"] == "merchant"
    assert merchant["memory_result"]["payload"]["metadata"]["function"] == "strategy"

    merchant_trace = client.get(f"/v1/traces/{merchant['trace_id']}").json()
    assert merchant_trace["merchant_drafts"]
    assert merchant_trace["task"]["task_type"] == "merchant_ops"

    campaign_response = client.post(
        "/v1/merchant/campaigns/plans",
        json={
            "tenant_id": "demo",
            "merchant_id": "merchant:local-001",
            "goal": "提升晚间生鲜转化",
            "content": "同城生鲜蔬果套餐，30分钟配送，强调国产本地商家和售后退款保障。",
        },
    )
    assert campaign_response.status_code == 200
    campaign = campaign_response.json()
    assert campaign["title"]
    assert campaign["channels"]
    assert campaign["memory_write_status"] in {"succeeded", "compensating"}

    effect_response = client.post(
        f"/v1/merchant/campaigns/{campaign['campaign_id']}/effects",
        json={
            "trace_id": campaign["trace_id"],
            "impressions": 500,
            "conversions": 48,
            "revenue": 2688,
            "cost": 300,
            "feedback": "晚间时段转化较好，用户更关注30分钟送达。",
        },
    )
    assert effect_response.status_code == 200
    effect = effect_response.json()
    assert effect["campaign_id"] == campaign["campaign_id"]
    assert effect["conversion_rate"] > 0
    assert effect["roi"] > 0
    assert effect["memory_write_status"] in {"succeeded", "compensating"}
    assert effect["memory_result"]["payload"]["metadata"]["function"] == "strategy"
    assert effect["memory_result"]["payload"]["metadata"]["campaign_id"] == campaign["campaign_id"]

    campaign_trace = client.get(f"/v1/traces/{campaign['trace_id']}").json()
    assert campaign_trace["merchant_campaigns"]
    assert campaign_trace["merchant_campaign_effects"]
    assert campaign_trace["merchant_campaigns"][0]["status"] == "completed"
    assert any(tool["tool_name"] == "mock_merchant.record_campaign_effect" for tool in campaign_trace["tools"])
    assert any(log["action"].startswith("tool_call.") for log in campaign_trace["audit_logs"])
    campaign_sample = client.get(f"/v1/traces/{campaign['trace_id']}/training-samples").json()["items"][0]
    assert campaign_sample["features"]["merchant_campaign_ids"] == [campaign["campaign_id"]]
    assert campaign_sample["features"]["merchant_campaign_effect_ids"] == [effect["effect_id"]]

    governance_response = client.post(
        "/v1/platform/governance/decisions",
        json={
            "tenant_id": "demo",
            "operator_id": "operator:ops",
            "governance_type": "category_support",
            "target_scope": "shared_category",
            "target_ref": "fresh_food",
            "proposal": "东莞晚间生鲜优先扶持30分钟达和售后保障明确的本地商家。",
            "risk_level": "p1",
            "evidence_refs": [campaign["campaign_id"], effect["effect_id"]],
        },
    )
    assert governance_response.status_code == 200
    governance = governance_response.json()
    assert governance["status"] == "waiting_review"
    assert governance["approval_required"] is True
    assert governance["memory_write_status"] in {"succeeded", "compensating"}

    governance_trace = client.get(f"/v1/traces/{governance['trace_id']}").json()
    assert governance_trace["task"]["task_type"] == "platform_governance"
    assert governance_trace["platform_governance"][0]["target_scope"] == "shared_category"
    assert governance_trace["platform_governance"][0]["memory_result"]["payload"]["source_type"] == "strategy.decision_made"
    assert governance_trace["platform_governance"][0]["memory_result"]["payload"]["metadata"]["scope"] == "shared_candidate"
    assert governance["governance_id"] in client.get(f"/v1/traces/{governance['trace_id']}/training-samples").json()["items"][0]["features"]["platform_governance_ids"]

    governance_reviews = client.get("/v1/reviews").json()["items"]
    assert any(item["target_id"] == governance["governance_id"] and item["target_type"] == "platform_governance" for item in governance_reviews)

    governance_decision = client.post(
        f"/v1/reviews/platform_governance/{governance['governance_id']}/resolve",
        json={"action": "approve", "comment": "证据充分，进入共享候选治理。", "operator_id": "operator:ops"},
    )
    assert governance_decision.status_code == 200
    assert governance_decision.json()["status"] == "approved"
    approved_trace = client.get(f"/v1/traces/{governance['trace_id']}").json()
    assert approved_trace["platform_governance"][0]["status"] == "approved"
    assert any(log["action"] == "review.approve" and log["target_type"] == "platform_governance" for log in approved_trace["audit_logs"])

    replay = client.post(f"/v1/tasks/{recommendation['task_id']}/replay", json={"dry_run": True})
    assert replay.status_code == 200
    assert replay.json()["trace_id"] == recommendation["trace_id"]
    assert replay.json()["replayable_steps"]

    dlq = client.get("/v1/dlq")
    assert dlq.status_code == 200
    assert "items" in dlq.json()

    knowledge = client.get("/v1/knowledge/search", params={"query": "生鲜履约异常怎么处理"})
    assert knowledge.status_code == 200
    assert knowledge.json()["chunks"]

    evaluation = client.get("/v1/evaluations/eval_mvp")
    assert evaluation.status_code == 200
    assert evaluation.json()["metrics"]["prediction_count"] >= 1
    assert "intent-risk-rule-baseline-v1" in evaluation.json()["model_versions"]

    prediction_id = client.get(f"/v1/traces/{recommendation['trace_id']}/predictions").json()["items"][0]["prediction_id"]
    annotation = client.post(
        f"/v1/traces/{recommendation['trace_id']}/annotations",
        json={
            "target_type": "prediction",
            "target_id": prediction_id,
            "label": "wrong_prediction",
            "comment": "测试标记：分类结果需要人工复核。",
        },
    )
    assert annotation.status_code == 200
    assert annotation.json()["target_id"] == prediction_id

    annotated_trace = client.get(f"/v1/traces/{recommendation['trace_id']}").json()
    assert annotated_trace["annotations"]
    annotated_sample = client.get(f"/v1/traces/{recommendation['trace_id']}/training-samples").json()["items"][0]
    assert "wrong_prediction" in annotated_sample["features"]["annotation_labels"]

    annotated_evaluation = client.get("/v1/evaluations/eval_mvp").json()
    assert prediction_id in annotated_evaluation["bad_case_refs"]

    health = client.get("/v1/agents/health")
    assert health.status_code == 200
    agent_ids = {item["agent_id"] for item in health.json()["items"]}
    assert {"buyer_agent", "product_inventory_agent", "strategy_agent"}.issubset(agent_ids)


class _EmptyMemoryClient:
    def recall(self, *, trace_id, tenant_id, subject_id, query, task_type, risk_level, city):
        return MemoryRecallLog(
            trace_id=trace_id,
            request={"tenant_id": tenant_id, "subject_id": subject_id, "query": query},
            status="empty",
            mode="deep",
            context_text="[memory] No reliable memory has been recalled yet.",
            items=[],
            groups={"working": [], "private": [], "shared": [], "governance": []},
            priority_order=["current_input", "working", "private", "shared", "governance"],
            risk_notes=["no memory matched the recall policy; downstream should continue with current input/RAG"],
            usage={"token_budget": 1200, "estimated_tokens": 24, "items_count": 0},
            fallback_used=True,
            mock=False,
        )

    def write_feedback(self, *, trace, feedback, selected_sku_id):
        return {"status": "succeeded", "mock": False, "payload": {}, "response": {"generated_memory": {"nodes": []}}}

    def extract_event(self, *, trace_id, tenant_id, subject_id, scene, source_type, source_event_id, content, metadata):
        return {
            "status": "succeeded",
            "mock": False,
            "payload": {
                "trace_id": trace_id,
                "tenant_id": tenant_id,
                "subject_id": subject_id,
                "scene": scene,
                "source_type": source_type,
                "source_event_id": source_event_id,
                "content": content,
                "metadata": metadata,
            },
            "response": {"event_id": source_event_id, "nodes": []},
        }


def test_business_records_are_persisted_outside_trace_projection(tmp_path):
    trace_store = tmp_path / "traces.json"
    client = TestClient(create_app(str(trace_store)))

    recommendation = client.post(
        "/v1/recommendations",
        json={"text": "今晚 100元以内 生鲜 30分钟", "tenant_id": "demo", "subject_id": "buyer:001"},
    ).json()
    sku_id = recommendation["recommendations"][0]["sku_id"]
    order = client.post(
        "/v1/orders/drafts",
        json={
            "trace_id": recommendation["trace_id"],
            "sku_id": sku_id,
            "quantity": 1,
            "idempotency_key": "order-idempotency-restart",
        },
    ).json()

    sqlite_path = trace_store.with_suffix(".sqlite")
    with sqlite3.connect(sqlite_path) as conn:
        order_row = conn.execute(
            """
            SELECT tenant_id, subject_id, sku_id, quantity, total_price, status, fulfillment_status
            FROM orders
            WHERE order_id = ?
            """,
            (order["order_id"],),
        ).fetchone()
        order_columns = {row[1] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
        legacy_business_count = conn.execute(
            "SELECT COUNT(*) FROM business_records WHERE entity_type = 'order' AND entity_id = ?",
            (order["order_id"],),
        ).fetchone()[0]
        trace_count = conn.execute(
            "SELECT COUNT(*) FROM trace_records WHERE trace_id = ?",
            (recommendation["trace_id"],),
        ).fetchone()[0]
    assert order_row == ("demo", "buyer:001", sku_id, 1, order["total_price"], "draft", "not_started")
    assert "payload_json" not in order_columns
    assert legacy_business_count == 0
    assert trace_count == 1

    restarted = TestClient(create_app(str(trace_store)))
    order_detail = restarted.get(f"/v1/orders/{order['order_id']}")
    assert order_detail.status_code == 200
    assert order_detail.json()["order"]["idempotency_key"] == "order-idempotency-restart"

    duplicate = restarted.post(
        "/v1/orders/drafts",
        json={
            "trace_id": recommendation["trace_id"],
            "sku_id": sku_id,
            "quantity": 3,
            "idempotency_key": "order-idempotency-restart",
        },
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["order_id"] == order["order_id"]
    assert duplicate.json()["quantity"] == 1


def test_model_prediction_apis_persist_prediction_logs(tmp_path):
    client = TestClient(create_app(str(tmp_path / "traces.json")))

    intent = client.post(
        "/v1/models/intent-classify",
        json={
            "trace_id": "trace_model_api_001",
            "tenant_id": "demo",
            "subject_id": "buyer:001",
            "text": "今晚100元以内生鲜，30分钟能送到，不想要进口品牌",
            "context": {"scene": "ecommerce"},
        },
    )
    assert intent.status_code == 200
    intent_body = intent.json()
    assert intent_body["model_version"] == "intent-risk-rule-baseline-v1"
    assert intent_body["prediction"]["intent"] == "recommendation"
    assert intent_body["prediction"]["slots"]["avoid_imported"] is True
    assert intent_body["prediction_id"]

    memory = client.post(
        "/v1/models/memory-classify",
        json={
            "trace_id": "trace_model_api_001",
            "tenant_id": "demo",
            "source_event_id": "recommendation.rejected:abc",
            "content": "用户不喜欢进口牛肉，更喜欢国产品牌，预算不超过100元。",
            "context": {"subject_type": "buyer", "subject_id": "001", "scene": "ecommerce"},
        },
    )
    assert memory.status_code == 200
    memory_body = memory.json()
    assert memory_body["model_version"] == "memory-cls-rule-baseline-v1"
    assert memory_body["prediction"]["function"] == "preference"
    assert memory_body["prediction"]["layer"] == "O"
    assert memory_body["prediction"]["scope"] == "private"

    rerank = client.post(
        "/v1/models/rerank",
        json={
            "trace_id": "trace_model_api_001",
            "tenant_id": "demo",
            "query": "推荐今晚能送到的生鲜套餐",
            "candidates": [
                {"candidate_id": "chunk_001", "type": "rag_chunk", "text": "售后规则和退款说明"},
                {"candidate_id": "mem_001", "type": "memory", "text": "用户优先同城配送生鲜套餐"},
            ],
            "context": {"task_type": "recommendation", "risk_level": "normal"},
        },
    )
    assert rerank.status_code == 200
    rerank_body = rerank.json()
    assert rerank_body["model_version"] == "reranker-rule-baseline-v1"
    assert rerank_body["results"][0]["candidate_id"] == "mem_001"

    predictions = client.get("/v1/traces/trace_model_api_001/predictions")
    assert predictions.status_code == 200
    model_versions = {item["model_version"] for item in predictions.json()["items"]}
    assert {
        "intent-risk-rule-baseline-v1",
        "memory-cls-rule-baseline-v1",
        "reranker-rule-baseline-v1",
    }.issubset(model_versions)

    trace = client.get("/v1/traces/trace_model_api_001").json()
    assert trace["task"]["task_type"] == "model_prediction"
    assert len(trace["steps"]) == 3
    assert all(step["status"] == "succeeded" for step in trace["steps"])


def test_failed_step_can_be_dry_run_and_queued_for_retry(tmp_path):
    app = create_app(str(tmp_path / "traces.json"))
    client = TestClient(app)
    container = app.state.container

    task = Task(
        trace_id="trace_retry_001",
        tenant_id="demo",
        subject_id="buyer:retry",
        task_type="recommendation",
        status="failed",
        input={"text": "重试测试"},
    )
    step = Step(
        trace_id=task.trace_id,
        task_id=task.task_id,
        step_type="tool_call",
        owner_agent="product_inventory_agent",
        status="failed",
        started_at=utc_now(),
        ended_at=utc_now(),
        input={"idempotency_key": f"{task.task_id}:candidate_search:v1", "payload": {"category": "fresh_food"}},
        result={"error": "inventory api timeout"},
        error_code="TOOL_TIMEOUT",
    )
    trace = TraceRecord(trace_id=task.trace_id, task=task, steps=[step])
    container.trace_repository.save(trace)
    with sqlite3.connect(tmp_path / "traces.sqlite") as conn:
        projected = conn.execute(
            "SELECT status, owner_agent, error_code FROM trace_steps WHERE step_id = ?",
            (step.step_id,),
        ).fetchone()
    assert projected == ("failed", "product_inventory_agent", "TOOL_TIMEOUT")

    dlq = client.get("/v1/dlq")
    assert dlq.status_code == 200
    assert dlq.json()["items"][0]["original_message_id"] == step.step_id

    dry_run = client.post(f"/v1/tasks/{task.task_id}/steps/{step.step_id}/retry", json={"dry_run": True})
    assert dry_run.status_code == 200
    assert dry_run.json()["status"] == "dry_run_ready"
    assert dry_run.json()["retry_count"] == 0
    assert dry_run.json()["idempotency_key"] == f"{task.task_id}:candidate_search:v1"

    queued = client.post(f"/v1/tasks/{task.task_id}/steps/{step.step_id}/retry", json={"dry_run": False})
    assert queued.status_code == 200
    assert queued.json()["status"] == "queued"
    assert queued.json()["retry_count"] == 1

    detail = client.get(f"/v1/traces/{task.trace_id}").json()
    retried_step = detail["steps"][0]
    assert detail["task"]["status"] == "retrying"
    assert retried_step["status"] == "retrying"
    assert retried_step["retry_count"] == 1
    assert retried_step["result"]["retry"]["previous_error_code"] == "TOOL_TIMEOUT"
