import sqlite3
from datetime import timedelta

from fastapi.testclient import TestClient

from memory_platform.domain.enums import MemoryLayer
from memory_platform.domain.models import MemoryNode, utc_now
from memory_platform.infrastructure.repositories import SqlAlchemyMemoryRepository
from memory_platform.interface.api import create_app


def test_extract_is_idempotent_and_recall_finds_memory(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'memory.db'}")
    client = TestClient(app)

    payload = {
        "tenant_id": "personal",
        "user_id": "me",
        "scene": "education",
        "source_event_id": "edu-1",
        "content": "我总是做错二次函数最值题，觉得自己不适合学数学。",
    }
    first = client.post("/v1/memories/extract", json=payload)
    assert first.status_code == 200
    body = first.json()
    assert body["idempotent"] is False
    assert body["atoms"]
    assert body["nodes"]

    second = client.post("/v1/memories/extract", json=payload)
    assert second.status_code == 200
    assert second.json()["idempotent"] is True

    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "education",
            "query": "学生又说自己不适合学数学，怎么回应？",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )
    assert recall.status_code == 200
    recalled = recall.json()
    assert recalled["mode"] == "deep"
    assert recalled["items"]
    assert recalled["status"] == "live"
    assert recalled["mock"] is False
    assert recalled["fallback_used"] is False
    assert "二次函数" in recalled["context_text"]
    assert recalled["items"][0]["why_recalled"]
    assert recalled["items"][0]["evidence_refs"]


def test_app_container_handler_factory_reuses_startup_dependencies(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'factory.db'}")
    container = app.state.container

    assert container.handlers is not None
    assert container.handlers.container is container
    with container.session_factory() as session:
        repo = container.handlers.repository(session)
        extract_handler = container.handlers.extract(repo)
        recall_handler = container.handlers.recall(repo)

    assert extract_handler.registry is container.registry
    assert extract_handler.extractor is container.extractor
    assert recall_handler.registry is container.registry


def test_event_ingest_writes_memory_and_exposes_evidence(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'events.db'}")
    client = TestClient(app)

    ingest = client.post(
        "/v1/events/ingest",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-events",
            "scene": "ecommerce",
            "source_type": "agent_result",
            "source_event_id": "order:events:fulfilled",
            "trace_id": "trace_events_001",
            "content": "用户购买同城生鲜套餐后反馈准时送达，后续可以优先推荐本地商家。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-events", "scope": "private"},
        },
    )
    assert ingest.status_code == 200
    node = ingest.json()["nodes"][0]
    memory_id = node["memory_id"]

    detail = client.get(f"/v1/memories/{memory_id}")
    assert detail.status_code == 200
    assert detail.json()["trace_id"] == "trace_events_001"
    assert detail.json()["scope"] == "private"

    evidence = client.get(f"/v1/memories/{memory_id}/evidence")
    assert evidence.status_code == 200
    body = evidence.json()
    assert body["memory_id"] == memory_id
    assert body["items"]
    assert body["items"][0]["trace_id"] == "trace_events_001"


def test_strategy_decision_ingest_creates_shared_candidate(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'strategy_decision.db'}")
    client = TestClient(app)

    ingest = client.post(
        "/v1/events/ingest",
        json={
            "tenant_id": "demo",
            "user_id": "fresh_food",
            "scene": "ecommerce",
            "source_type": "strategy.decision_made",
            "source_event_id": "platform_governance:strategy:001",
            "trace_id": "trace_strategy_decision_001",
            "content": "平台治理策略候选：晚间生鲜优先扶持30分钟达和售后保障明确的本地商家。",
            "metadata": {
                "subject_type": "shared",
                "subject_id": "fresh_food",
                "scope": "shared_candidate",
                "function": "shared_candidate",
                "memory_status": "candidate",
                "review_status": "pending",
                "layer": "G",
            },
        },
    )

    assert ingest.status_code == 200
    node = ingest.json()["nodes"][0]
    assert node["subject_type"] == "shared"
    assert node["subject_id"] == "fresh_food"
    assert node["scope"] == "shared_candidate"
    assert node["layer"] == "G"
    assert node["function"] == "shared_candidate"
    assert node["status"] == "candidate"

    candidates = client.get("/v1/memories/shared-candidates", params={"tenant_id": "demo", "scene": "ecommerce"})
    assert candidates.status_code == 200
    assert any(item["memory_id"] == node["memory_id"] and item["review_status"] == "pending" for item in candidates.json()["items"])


def test_chat_extracts_then_responds_with_recalled_context(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'chat.db'}")
    client = TestClient(app)

    response = client.post(
        "/v1/chat",
        json={
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "education",
            "session_id": "s-1",
            "message": "以后提醒我先复盘错题，再做同型题。",
            "policy": {"mode": "auto"},
            "context": {"risk_level": "normal"},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"]
    assert body["extraction"]["atoms"]
    assert body["memory_context"]["items"]


def test_elder_care_interrupt_returns_safety_minimum(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'care.db'}")
    client = TestClient(app)

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "elder_care",
            "source_event_id": "care-1",
            "content": "奶奶对青霉素过敏，紧急联系人是妈妈。",
        },
    )
    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "elder_care",
            "query": "老人跌倒了怎么办？",
            "context": {"risk_level": "p1"},
            "policy": {"mode": "auto"},
        },
    )
    assert recall.status_code == 200
    body = recall.json()
    assert body["mode"] == "interrupt"
    assert body["safety_items"]
    assert "青霉素" in body["context_text"]


def test_ecommerce_scene_recalls_preferences_and_purchase_intent(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'commerce.db'}")
    client = TestClient(app)

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "personal",
            "user_id": "buyer-1",
            "scene": "ecommerce",
            "source_event_id": "commerce-1",
            "content": "我买生鲜预算控制在100以内，优先同城配送，以后帮我避开太贵的进口品牌。",
        },
    )
    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "personal",
            "user_id": "buyer-1",
            "scene": "ecommerce",
            "query": "帮我推荐今晚能送到的生鲜套餐",
            "context": {"has_multi_intent": True},
            "policy": {"mode": "auto", "token_budget": 1200},
        },
    )

    assert recall.status_code == 200
    body = recall.json()
    assert body["mode"] == "deep"
    assert body["items"]
    first_item = body["items"][0]
    assert first_item["scope"] == "private"
    assert first_item["function"] in {"preference", "working", "experience"}
    assert first_item["evidence_refs"]
    assert "生鲜" in body["context_text"]
    assert "预算" in body["context_text"]


def test_ecommerce_extract_keeps_segment_semantics_and_readable_key(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'commerce_semantics.db'}")
    client = TestClient(app)

    response = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-semantics",
            "scene": "ecommerce",
            "source_event_id": "commerce-semantics-1",
            "content": "以后帮我避开进口品牌，下次优先国产。进口也可以时我会明确说。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-semantics", "scope": "private"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["atoms"]) == 2
    assert body["atoms"][0]["modalities"] == ["subjective_opinion", "action_intent"]
    memory_id = body["nodes"][0]["memory_id"]
    detail = client.get(f"/v1/memories/{memory_id}").json()
    assert detail["normalized_key"].startswith("ecom:ecommerce:O:brand_origin:imported:")


def test_ecommerce_feedback_generates_memory_unit_contract(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'feedback.db'}")
    client = TestClient(app)

    response = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "001",
            "scene": "ecommerce",
            "target_id": "decision_001",
            "accepted": False,
            "score": 0.3,
            "comment": "用户拒绝了进口牛肉推荐，表示更喜欢国产品牌且预算不超过100元。",
            "trace_id": "trace_feedback_001",
            "metadata": {"subject_type": "buyer", "subject_id": "001", "scope": "private", "feedback_type": "rejected"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["memory_write_status"] == "succeeded"
    generated = body["generated_memory"]
    assert generated["trace_id"] == "trace_feedback_001"
    assert generated["nodes"]
    node = generated["nodes"][0]
    assert node["subject_type"] == "buyer"
    assert node["subject_id"] == "001"
    assert node["scope"] == "private"
    assert node["function"] == "preference"
    assert node["metadata"]["classification"]["model_version"] == "ecommerce-memory-rule-baseline-v1"
    assert node["metadata"]["classification"]["fallback_used"] is True


def test_ecommerce_feedback_extracts_commerce_specific_entities_and_functions(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'commerce_feedback.db'}")
    client = TestClient(app)

    response = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-entity",
            "scene": "ecommerce",
            "target_id": "decision_entity",
            "accepted": False,
            "score": 0.2,
            "comment": "拒绝进口牛肉火锅套装，以后生鲜不要进口品牌，预算控制在100元以内，优先国产、本地商家和30分钟同城配送；全球肉铺售后退款慢，商家服务不好。",
            "trace_id": "trace_feedback_entity",
            "metadata": {
                "subject_type": "buyer",
                "subject_id": "buyer-entity",
                "scope": "private",
                "feedback_type": "rejected",
            },
        },
    )

    assert response.status_code == 200
    generated = response.json()["generated_memory"]
    assert generated["nodes"]

    nodes = generated["nodes"]
    preference_nodes = [node for node in nodes if node["layer"] == "O" and node["function"] == "preference"]
    after_sales_nodes = [node for node in nodes if node["layer"] == "E" and node["function"] == "after_sales_experience"]
    assert preference_nodes
    assert after_sales_nodes

    entities = [
        entity
        for atom in generated["atoms"]
        for entity in atom["entities"]
    ]
    entity_pairs = {(entity["name"], entity["type"], entity["role"]) for entity in entities}
    assert ("100元", "budget_amount", "constraint") in entity_pairs
    assert ("30分钟", "delivery_sla", "constraint") in entity_pairs
    assert ("进口品牌", "brand_origin", "avoid") in entity_pairs
    assert ("国产/本地", "brand_origin", "prefer") in entity_pairs
    assert any(entity["type"] == "merchant" and "全球肉铺" in entity["name"] for entity in entities)

    tags = {tag for atom in generated["atoms"] for tag in atom["psychological_tags"]}
    assert "budget_preference" in tags
    assert "brand_aversion_imported" in tags
    assert "fulfillment_preference" in tags
    assert "after_sales_experience" in tags
    assert "merchant_profile" in tags


def test_ecommerce_evolution_consolidates_and_freezes_repeated_preference(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'evolution.db'}")
    client = TestClient(app)

    comments = [
        "拒绝进口牛肉火锅套装，以后生鲜不要进口品牌。",
        "再次拒绝进口品牌生鲜，更喜欢国产和本地商家。",
        "以后帮我避开进口生鲜，预算内国产品牌更合适。",
    ]
    nodes = []
    for index, comment in enumerate(comments, start=1):
        response = client.post(
            "/v1/memories/feedback",
            json={
                "tenant_id": "demo",
                "user_id": "buyer-evolution",
                "scene": "ecommerce",
                "target_id": f"decision_{index}",
                "accepted": False,
                "score": 0.2,
                "comment": comment,
                "trace_id": f"trace_evolution_{index}",
                "metadata": {
                    "subject_type": "buyer",
                    "subject_id": "buyer-evolution",
                    "scope": "private",
                    "feedback_type": "rejected",
                },
            },
        )
        assert response.status_code == 200
        nodes.append(response.json()["generated_memory"]["nodes"][-1])

    assert nodes[0]["operation"] == "update"
    assert nodes[1]["operation"] == "consolidate"
    assert nodes[2]["operation"] == "freeze"
    assert nodes[0]["memory_id"] == nodes[1]["memory_id"] == nodes[2]["memory_id"]
    assert nodes[2]["version"] == 3
    assert nodes[2]["status"] == "frozen"
    assert len(nodes[2]["evidence_refs"]) == 3
    assert [item["operation"] for item in nodes[2]["metadata"]["evolution"]][-2:] == ["consolidate", "freeze"]


def test_ecommerce_evolution_marks_counter_evidence_as_contradiction(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'contradict.db'}")
    client = TestClient(app)

    support = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-contradict",
            "scene": "ecommerce",
            "target_id": "decision_support",
            "accepted": False,
            "score": 0.2,
            "comment": "拒绝进口牛肉推荐，以后不要进口品牌。",
            "trace_id": "trace_support",
            "metadata": {
                "subject_type": "buyer",
                "subject_id": "buyer-contradict",
                "scope": "private",
                "feedback_type": "rejected",
            },
        },
    ).json()["generated_memory"]["nodes"][-1]

    contradiction = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-contradict",
            "scene": "ecommerce",
            "target_id": "decision_contradict",
            "accepted": True,
            "score": 0.8,
            "comment": "这次可以接受进口品牌牛肉，进口也可以。",
            "trace_id": "trace_contradict",
            "metadata": {
                "subject_type": "buyer",
                "subject_id": "buyer-contradict",
                "scope": "private",
                "feedback_type": "accepted",
            },
        },
    ).json()["generated_memory"]["nodes"][-1]

    assert contradiction["operation"] == "contradict"
    assert contradiction["memory_id"] == support["memory_id"]
    assert contradiction["confidence"] < support["confidence"]
    assert contradiction["version"] == 2
    assert contradiction["metadata"]["last_operation"] == "contradict"


def test_reflect_write_creates_reviewable_shared_candidate(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'reflect.db'}")
    client = TestClient(app)

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-reflect",
            "scene": "ecommerce",
            "source_event_id": "reflect-source-1",
            "content": "我买生鲜预算控制在100元以内。",
        },
    )
    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-reflect",
            "scene": "ecommerce",
            "source_event_id": "reflect-source-2",
            "content": "以后帮我找生鲜套餐。",
        },
    )

    response = client.post(
        "/v1/memories/reflect",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-reflect",
            "scene": "ecommerce",
            "write": True,
            "trace_id": "trace_reflect_candidate",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["candidates"]
    candidate = body["candidates"][0]
    assert candidate["scope"] == "shared_candidate"
    assert candidate["review_status"] == "pending"
    assert body["written"]
    written = body["written"][0]
    assert written["subject_type"] == "shared"
    assert written["scope"] == "shared_candidate"
    assert written["function"] == "shared_candidate"
    assert written["status"] == "candidate"
    assert written["metadata"]["review_status"] == "pending"

    candidates = client.get("/v1/memories/shared-candidates", params={"tenant_id": "demo", "scene": "ecommerce"})
    assert candidates.status_code == 200
    queue = candidates.json()["items"]
    assert any(item["memory_id"] == written["memory_id"] and item["review_status"] == "pending" for item in queue)

    published = client.post(
        f"/v1/memories/{written['memory_id']}/govern",
        json={
            "action": "publish",
            "operator_id": "operator:test",
            "comment": "跨任务复现，发布为品类共享记忆。",
            "published_scope": "shared_category",
            "trace_id": "trace_govern_publish",
        },
    )
    assert published.status_code == 200
    published_body = published.json()
    assert published_body["scope"] == "shared_category"
    assert published_body["review_status"] == "approved"
    assert published_body["memory_status"] == "active"
    assert published_body["node"]["function"] == "shared"
    assert published_body["node"]["metadata"]["governance"]

    hidden = client.get("/v1/memories/shared-candidates", params={"tenant_id": "demo", "scene": "ecommerce"})
    assert hidden.status_code == 200
    assert all(item["memory_id"] != written["memory_id"] for item in hidden.json()["items"])

    resolved = client.get(
        "/v1/memories/shared-candidates",
        params={"tenant_id": "demo", "scene": "ecommerce", "include_resolved": True},
    )
    assert resolved.status_code == 200
    assert any(item["memory_id"] == written["memory_id"] and item["review_status"] == "approved" for item in resolved.json()["items"])

    rollback = client.post(
        f"/v1/memories/{written['memory_id']}/govern",
        json={"action": "rollback", "operator_id": "operator:test", "comment": "演示回滚。"},
    )
    assert rollback.status_code == 200
    assert rollback.json()["scope"] == "shared_candidate"
    assert rollback.json()["review_status"] == "pending"


def test_reflect_aggregates_shared_candidates_across_subjects(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'reflect_multi_subject.db'}")
    client = TestClient(app)

    for user_id in ["buyer-reflect-a", "buyer-reflect-b"]:
        client.post(
            "/v1/memories/extract",
            json={
                "tenant_id": "demo",
                "user_id": user_id,
                "scene": "ecommerce",
                "source_event_id": f"{user_id}-source",
                "content": "我买生鲜预算控制在100元以内，优先国产品牌。",
                "metadata": {"subject_type": "buyer", "subject_id": user_id, "scope": "private"},
            },
        )

    response = client.post(
        "/v1/memories/reflect",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-reflect-a",
            "scene": "ecommerce",
            "write": False,
            "trace_id": "trace_reflect_multi_subject",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["written"] == []
    candidates = body["candidates"]
    assert candidates
    assert any(candidate["entity"] == "生鲜" and candidate["subject_count"] >= 2 for candidate in candidates)


def test_working_memory_api_feeds_hot_state_into_recall(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'working_memory_api.db'}")
    client = TestClient(app)

    written = client.post(
        "/v1/working-memory",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-hot",
            "scene": "ecommerce",
            "content": "当前任务：只看30分钟内送达的国产蔬果。",
            "ttl_seconds": 600,
            "trace_id": "trace_working_api",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-hot", "source": "api"},
        },
    )
    assert written.status_code == 200
    entry = written.json()
    assert entry["entry_id"].startswith("working_")
    assert entry["remaining_ttl_seconds"] > 0
    assert entry["metadata"]["trace_id"] == "trace_working_api"

    listed = client.get(
        "/v1/working-memory",
        params={"tenant_id": "demo", "user_id": "buyer-hot", "scene": "ecommerce"},
    )
    assert listed.status_code == 200
    assert listed.json()["items"][0]["entry_id"] == entry["entry_id"]

    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-hot",
            "scene": "ecommerce",
            "query": "今晚推荐生鲜",
            "policy": {"mode": "deep", "token_budget": 1200},
        },
    )
    assert recall.status_code == 200
    body = recall.json()
    assert body["groups"]["working"]
    assert body["items"][0]["memory_id"] == entry["entry_id"]
    assert body["items"][0]["scope"] == "working"
    assert body["items"][0]["metadata"]["source"] == "api"

    deleted = client.delete(f"/v1/working-memory/{entry['entry_id']}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    remaining = client.get(
        "/v1/working-memory",
        params={"tenant_id": "demo", "user_id": "buyer-hot", "scene": "ecommerce"},
    )
    assert remaining.json()["items"] == []


def test_recall_groups_working_private_and_shared_by_priority(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'working.db'}")
    client = TestClient(app)

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-working",
            "scene": "ecommerce",
            "source_event_id": "working-private",
            "content": "我买生鲜预算控制在100元以内，优先国产品牌。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-working", "scope": "private"},
        },
    )
    shared_candidate = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "shared-city",
            "scene": "ecommerce",
            "source_event_id": "working-shared",
            "content": "东莞同城生鲜晚间订单优先选择库存充足的本地商家。",
            "metadata": {
                "subject_type": "shared",
                "subject_id": "ecommerce:dongguan",
                "scope": "shared_candidate",
                "function": "shared_candidate",
                "memory_status": "candidate",
                "review_status": "pending",
            },
        },
    )
    shared_memory_id = shared_candidate.json()["nodes"][0]["memory_id"]
    published = client.post(
        f"/v1/memories/{shared_memory_id}/govern",
        json={
            "action": "publish",
            "operator_id": "operator:test",
            "comment": "发布城市共享记忆供召回使用。",
            "published_scope": "shared_city",
        },
    )
    assert published.status_code == 200

    response = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-working",
            "scene": "ecommerce",
            "query": "今晚推荐100元以内生鲜",
            "context": {
                "include_shared_scopes": ["shared_city"],
                "working_memory": {
                    "content": "当前任务：今晚只看30分钟内送达的国产蔬果。",
                    "ttl_seconds": 60,
                    "subject_type": "buyer",
                    "subject_id": "buyer-working",
                },
            },
            "policy": {"mode": "deep", "token_budget": 1200},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["priority_order"] == ["current_input", "working", "private", "shared", "governance"]
    assert body["groups"]["working"]
    assert body["groups"]["private"]
    assert body["groups"]["shared"]
    assert body["items"][0]["scope"] == "working"
    scopes = [item["scope"] for item in body["items"]]
    assert scopes.index("private") < scopes.index("shared_city")


def test_memory_lifecycle_correction_counter_evidence_freeze_delete_restore(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'lifecycle.db'}")
    client = TestClient(app)

    created = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life",
            "scene": "ecommerce",
            "source_event_id": "life:create",
            "trace_id": "trace_life_create",
            "content": "我买生鲜优先国产品牌，预算控制在100元以内。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-life", "scope": "private"},
        },
    )
    assert created.status_code == 200
    memory_id = created.json()["nodes"][0]["memory_id"]

    corrected = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={
            "action": "correction",
            "operator_id": "operator:test",
            "comment": "用户澄清为国产生鲜优先。",
            "content": "用户购买生鲜时优先国产和本地商家，预算通常不超过100元。",
            "evidence_refs": ["correction:life:001"],
            "trace_id": "trace_life_correct",
        },
    )
    assert corrected.status_code == 200
    corrected_body = corrected.json()
    assert corrected_body["memory_id"] == memory_id
    assert corrected_body["action"] == "correction"
    assert corrected_body["version"] == 2
    assert "国产和本地商家" in corrected_body["node"]["content"]
    assert corrected_body["audit_event"]["action"] == "correction"
    assert corrected_body["node"]["metadata"]["audit"]

    counter = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={
            "action": "counter-evidence",
            "operator_id": "operator:test",
            "comment": "最近一次反馈接受进口品牌。",
            "evidence_content": "用户在 trace_life_counter 中明确表示这次可以接受进口品牌。",
            "evidence_refs": ["counter:life:001"],
            "confidence_delta": 0.1,
            "trace_id": "trace_life_counter",
        },
    )
    assert counter.status_code == 200
    counter_body = counter.json()
    assert counter_body["status"] == "contradicted"
    assert counter_body["version"] == 3
    detail = client.get(f"/v1/memories/{memory_id}").json()
    assert any(item["polarity"] == "deny" and item["source_event_id"] == "counter:life:001" for item in detail["evidence"])
    assert "counter-evidence present" in detail["metadata"]["risk_notes"][0]

    contradicted_recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life",
            "scene": "ecommerce",
            "query": "国产生鲜和进口品牌怎么推荐",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )
    assert contradicted_recall.status_code == 200
    contradicted_body = contradicted_recall.json()
    recalled_item = next(item for item in contradicted_body["items"] if item["memory_id"] == memory_id)
    assert recalled_item["status"] == "contradicted"
    assert recalled_item["risk_notes"]
    assert any(item["polarity"] == "deny" for item in recalled_item["evidence"])
    assert "DENY evidence" in recalled_item["why_recalled"]
    assert any("contradicted memory present" in note for note in contradicted_body["risk_notes"])

    frozen = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={"action": "freeze", "operator_id": "operator:test", "comment": "争议待复核。"},
    )
    assert frozen.status_code == 200
    assert frozen.json()["status"] == "frozen"

    frozen_recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life",
            "scene": "ecommerce",
            "query": "国产生鲜预算",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    ).json()
    assert all(item["memory_id"] != memory_id for item in frozen_recall["items"])

    debug_recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life",
            "scene": "ecommerce",
            "query": "国产生鲜预算",
            "context": {"debug_include_frozen": True},
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    ).json()
    assert any(item["memory_id"] == memory_id for item in debug_recall["items"])

    deleted = client.delete(f"/v1/memories/{memory_id}", params={"operator_id": "operator:test", "comment": "用户要求遗忘。"})
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"

    deleted_recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life",
            "scene": "ecommerce",
            "query": "国产生鲜预算",
            "context": {"debug_include_frozen": True},
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    ).json()
    assert all(item["memory_id"] != memory_id for item in deleted_recall["items"])

    restored = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={"action": "restore", "operator_id": "operator:test", "comment": "用户撤销遗忘。"},
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"

    restored_recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life",
            "scene": "ecommerce",
            "query": "国产生鲜预算",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    ).json()
    assert any(item["memory_id"] == memory_id for item in restored_recall["items"])


def test_shared_candidate_is_not_recalled_before_publish(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'candidate_recall.db'}")
    client = TestClient(app)

    created = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "shared-category",
            "scene": "ecommerce",
            "source_event_id": "candidate:no-auto-publish",
            "trace_id": "trace_candidate_no_auto_publish",
            "content": "东莞晚间生鲜优先推荐30分钟达本地商家。",
            "metadata": {
                "subject_type": "shared",
                "subject_id": "category:fresh_food",
                "scope": "shared_candidate",
                "function": "shared_candidate",
                "memory_status": "candidate",
                "review_status": "pending",
                "layer": "G",
            },
        },
    )
    assert created.status_code == 200
    memory_id = created.json()["nodes"][0]["memory_id"]

    before_publish = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-candidate",
            "scene": "ecommerce",
            "query": "东莞晚间生鲜怎么推荐",
            "context": {"include_shared_scopes": ["shared_candidate", "shared_category"]},
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.0},
        },
    )
    assert before_publish.status_code == 200
    assert all(item["memory_id"] != memory_id for item in before_publish.json()["items"])

    published = client.post(
        f"/v1/memories/{memory_id}/govern",
        json={
            "action": "publish",
            "operator_id": "operator:test",
            "comment": "候选证据通过，发布为品类共享记忆。",
            "published_scope": "shared_category",
        },
    )
    assert published.status_code == 200
    assert published.json()["scope"] == "shared_category"

    after_publish = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-candidate",
            "scene": "ecommerce",
            "query": "东莞晚间生鲜怎么推荐",
            "context": {"include_shared_scopes": ["shared_category"]},
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.0},
        },
    )
    assert after_publish.status_code == 200
    assert any(item["memory_id"] == memory_id and item["scope"] == "shared_category" for item in after_publish.json()["items"])


def test_recall_empty_and_low_confidence_filter_return_degraded_context(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'empty_low_conf.db'}")
    client = TestClient(app)

    empty = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-empty",
            "scene": "ecommerce",
            "query": "今晚推荐生鲜",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )
    assert empty.status_code == 200
    empty_body = empty.json()
    assert empty_body["status"] == "empty"
    assert empty_body["fallback_used"] is True
    assert empty_body["mock"] is False
    assert empty_body["items"] == []
    assert any("no memory matched" in note for note in empty_body["risk_notes"])

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-empty",
            "scene": "ecommerce",
            "source_event_id": "low-confidence-1",
            "content": "也许用户可能会考虑进口品牌，但不确定。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-empty", "scope": "private"},
        },
    )
    filtered = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-empty",
            "scene": "ecommerce",
            "query": "进口品牌",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.5},
        },
    )
    assert filtered.status_code == 200
    assert filtered.json()["items"] == []
    assert filtered.json()["status"] == "empty"


def test_recall_filters_private_user_in_sql_before_limit(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'visibility.db'}")
    container = app.state.container
    now = utc_now()
    with container.session_factory() as session:
        repo = SqlAlchemyMemoryRepository(session)
        for index in range(310):
            repo.save_node(
                MemoryNode(
                    tenant_id="demo",
                    user_id=f"other-{index}",
                    scene="ecommerce",
                    layer=MemoryLayer.FACT,
                    title=f"other private {index}",
                    content="其他用户的私有生鲜偏好",
                    confidence=0.8,
                    activation=0.5,
                    normalized_key=f"test:other:{index}",
                    updated_at=now,
                )
            )
        current = MemoryNode(
            tenant_id="demo",
            user_id="buyer-sql-filter",
            scene="ecommerce",
            layer=MemoryLayer.FACT,
            title="current buyer local fresh food",
            content="buyer-sql-filter prefers local fresh food",
            confidence=0.8,
            activation=0.5,
            normalized_key="test:current:buyer-sql-filter",
            updated_at=now - timedelta(days=1),
        )
        repo.save_node(current)
        repo.commit()

    client = TestClient(app)
    response = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-sql-filter",
            "scene": "ecommerce",
            "query": "local fresh food",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )

    assert response.status_code == 200
    assert any(item["memory_id"] == current.node_id for item in response.json()["items"])


def test_recall_time_window_filters_stale_memory(tmp_path):
    db_path = tmp_path / "time_window.db"
    app = create_app(f"sqlite:///{db_path}")
    client = TestClient(app)

    created = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-time",
            "scene": "ecommerce",
            "source_event_id": "time-window-1",
            "content": "用户买生鲜预算控制在100元以内。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-time", "scope": "private"},
        },
    )
    assert created.status_code == 200
    with sqlite3.connect(db_path) as conn:
        conn.execute("update memory_nodes set updated_at = '2000-01-01 00:00:00.000000'")
        conn.commit()

    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-time",
            "scene": "ecommerce",
            "query": "100元以内生鲜",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2, "time_window_days": 1},
        },
    )
    assert recall.status_code == 200
    assert recall.json()["status"] == "empty"
    assert recall.json()["items"] == []


def test_frozen_memory_keeps_content_when_auto_extract_hits_same_key(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'frozen_auto.db'}")
    client = TestClient(app)

    comments = [
        "用户买生鲜预算控制在100元以内，优先国产品牌。",
        "用户买生鲜预算控制在100元以内，继续优先国产品牌。",
        "用户买生鲜预算控制在100元以内，国产品牌更合适。",
    ]
    memory_id = ""
    frozen_content = ""
    for index, content in enumerate(comments, start=1):
        body = client.post(
            "/v1/memories/extract",
            json={
                "tenant_id": "demo",
                "user_id": "buyer-frozen-auto",
                "scene": "ecommerce",
                "source_event_id": f"frozen-auto-{index}",
                "content": content,
                "metadata": {"subject_type": "buyer", "subject_id": "buyer-frozen-auto", "scope": "private"},
            },
        ).json()
        memory_id = body["nodes"][0]["memory_id"]
        frozen_content = body["nodes"][0]["content"]
    assert client.get(f"/v1/memories/{memory_id}").json()["status"] == "frozen"

    skipped = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-frozen-auto",
            "scene": "ecommerce",
            "source_event_id": "frozen-auto-4",
            "content": "用户买生鲜预算提高到300元以内，仍然优先国产品牌。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-frozen-auto", "scope": "private"},
        },
    )
    assert skipped.status_code == 200
    node = skipped.json()["nodes"][0]
    assert node["operation"] == "frozen_skip"
    detail = client.get(f"/v1/memories/{memory_id}").json()
    assert detail["content"] == frozen_content
    assert detail["status"] == "frozen"
    assert detail["metadata"]["blocked_updates"]


def test_feedback_updates_target_memory_confidence_and_can_discard(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'feedback_target.db'}")
    client = TestClient(app)

    created = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-feedback-target",
            "scene": "ecommerce",
            "source_event_id": "feedback-target-create",
            "content": "用户买生鲜时优先国产品牌。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-feedback-target", "scope": "private"},
        },
    )
    memory_id = created.json()["nodes"][0]["memory_id"]
    before = client.get(f"/v1/memories/{memory_id}").json()["confidence"]

    positive = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-feedback-target",
            "scene": "ecommerce",
            "target_id": memory_id,
            "accepted": True,
            "score": 0.9,
            "trace_id": "trace_feedback_positive",
        },
    )
    assert positive.status_code == 200
    boosted = client.get(f"/v1/memories/{memory_id}").json()
    assert boosted["confidence"] > before
    assert boosted["metadata"]["last_feedback_action"] == "boost"

    negative = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-feedback-target",
            "scene": "ecommerce",
            "target_id": memory_id,
            "accepted": False,
            "score": 0.1,
            "comment": "这条偏好不再准确。",
            "trace_id": "trace_feedback_negative",
        },
    )
    assert negative.status_code == 200
    lowered = client.get(f"/v1/memories/{memory_id}").json()
    assert lowered["confidence"] < boosted["confidence"]
    assert lowered["metadata"]["feedback"]

    discarded = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-feedback-target",
            "scene": "ecommerce",
            "target_id": memory_id,
            "score": 0.0,
            "comment": "用户要求废弃这条记忆。",
            "metadata": {"memory_action": "discard"},
        },
    )
    assert discarded.status_code == 200
    assert client.get(f"/v1/memories/{memory_id}").json()["status"] == "deleted"


def test_lifecycle_extended_actions_merge_unfreeze_decay_promote_demote(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'lifecycle_extended.db'}")
    client = TestClient(app)

    memory_id = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "buyer-life-extended",
            "scene": "ecommerce",
            "source_event_id": "life-extended-create",
            "content": "用户买生鲜时优先同城配送。",
            "metadata": {"subject_type": "buyer", "subject_id": "buyer-life-extended", "scope": "private"},
        },
    ).json()["nodes"][0]["memory_id"]

    merged = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={"action": "merge", "content": "也要求30分钟内送达。", "operator_id": "operator:test"},
    )
    assert merged.status_code == 200
    assert merged.json()["action"] == "merge"
    assert "30分钟" in merged.json()["node"]["content"]

    frozen = client.post(f"/v1/memories/{memory_id}/lifecycle", json={"action": "freeze"})
    assert frozen.status_code == 200
    assert frozen.json()["status"] == "frozen"
    unfrozen = client.post(f"/v1/memories/{memory_id}/lifecycle", json={"action": "unfreeze"})
    assert unfrozen.status_code == 200
    assert unfrozen.json()["status"] == "active"

    before_decay = unfrozen.json()["confidence"]
    decayed = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={"action": "decay", "confidence_delta": 0.1, "comment": "近期未再出现。"},
    )
    assert decayed.status_code == 200
    assert decayed.json()["confidence"] < before_decay

    promoted = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={"action": "promote", "metadata": {"function": "strategy"}, "comment": "提升为策略上下文。"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["node"]["function"] == "strategy"

    demoted = client.post(
        f"/v1/memories/{memory_id}/lifecycle",
        json={"action": "demote", "confidence_delta": 0.05, "comment": "策略适用性下降。"},
    )
    assert demoted.status_code == 200
    assert demoted.json()["confidence"] < promoted.json()["confidence"]
    assert demoted.json()["node"]["metadata"]["audit"]


def test_governance_supports_approve_reject_and_escalate(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'govern_extended.db'}")
    client = TestClient(app)

    def create_candidate(source_event_id: str) -> str:
        response = client.post(
            "/v1/events/ingest",
            json={
                "tenant_id": "demo",
                "user_id": source_event_id,
                "scene": "ecommerce",
                "source_type": "strategy.decision_made",
                "source_event_id": source_event_id,
                "content": f"平台治理策略候选：{source_event_id} 晚间生鲜优先本地商家。",
                "metadata": {
                    "subject_type": "shared",
                    "subject_id": source_event_id,
                    "scope": "shared_candidate",
                    "function": "shared_candidate",
                    "memory_status": "candidate",
                    "review_status": "pending",
                    "layer": "G",
                },
            },
        )
        assert response.status_code == 200
        return response.json()["nodes"][0]["memory_id"]

    approved_id = create_candidate("candidate-approve")
    approved = client.post(
        f"/v1/memories/{approved_id}/govern",
        json={"action": "approve", "published_scope": "shared_category", "operator_id": "operator:test"},
    )
    assert approved.status_code == 200
    assert approved.json()["review_status"] == "approved"
    assert approved.json()["scope"] == "shared_category"

    rejected_id = create_candidate("candidate-reject")
    rejected = client.post(f"/v1/memories/{rejected_id}/govern", json={"action": "reject", "operator_id": "operator:test"})
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "rejected"
    assert rejected.json()["status"] == "deleted"

    escalated_id = create_candidate("candidate-escalate")
    escalated = client.post(
        f"/v1/memories/{escalated_id}/govern",
        json={"action": "escalate", "operator_id": "operator:test", "comment": "需要更多证据。"},
    )
    assert escalated.status_code == 200
    assert escalated.json()["review_status"] == "escalated"
    queue = client.get("/v1/memories/shared-candidates", params={"tenant_id": "demo", "scene": "ecommerce"}).json()["items"]
    assert any(item["memory_id"] == escalated_id and item["review_status"] == "escalated" for item in queue)


def test_governance_scope_is_grouped_separately_in_recall(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'governance_recall.db'}")
    client = TestClient(app)

    created = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "operator-1",
            "scene": "ecommerce",
            "source_event_id": "governance-recall-1",
            "content": "治理规则：高风险售后投诉必须保留证据并进入人工复核。",
            "metadata": {
                "subject_type": "operator",
                "subject_id": "operator-1",
                "scope": "governance_platform",
                "function": "governance",
                "layer": "G",
            },
        },
    )
    assert created.status_code == 200
    memory_id = created.json()["nodes"][0]["memory_id"]
    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "operator-1",
            "scene": "ecommerce",
            "query": "售后投诉人工复核证据",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )
    assert recall.status_code == 200
    body = recall.json()
    assert body["groups"]["governance"]
    assert body["groups"]["governance"][0]["memory_id"] == memory_id
    assert "risk" in body["groups"]["governance"][0]["impact"]["labels"]
