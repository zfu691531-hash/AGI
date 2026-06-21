from __future__ import annotations

import json
import sys
import urllib.request
from uuid import uuid4


def request_json(method: str, url: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def first_memory(trace: dict) -> dict:
    require(bool(trace.get("memory")), "trace has no memory recall log")
    return trace["memory"][0]


def first_imported_sku(recommendations: list[dict]) -> str | None:
    for item in recommendations:
        if item.get("origin") == "imported" or "imported" in item.get("tags", []):
            return item.get("sku_id")
    return None


def avoid_imported_applied(trace: dict) -> bool:
    for result in trace.get("agent_results", []):
        if result.get("agent_id") == "product_inventory_agent":
            if result.get("result", {}).get("avoid_imported_applied") is True:
                return True
    return False


def main() -> None:
    base_url = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
    subject_id = f"buyer:smoke_{uuid4().hex[:8]}"
    request_text = "今晚100元以内生鲜，30分钟能送到"

    recommendation = request_json(
        "POST",
        f"{base_url}/v1/recommendations",
        {"text": request_text, "tenant_id": "demo", "subject_id": subject_id},
    )
    trace_id = recommendation["trace_id"]
    trace = request_json("GET", f"{base_url}/v1/traces/{trace_id}")
    memory = first_memory(trace)
    imported_sku_id = first_imported_sku(recommendation["recommendations"])

    require(memory["status"] == "live", f"expected first memory status live, got {memory['status']}")
    require(memory["fallback_used"] is False, "first memory recall unexpectedly used fallback")
    require(memory["mock"] is False, "first memory recall unexpectedly used mock data")
    require(imported_sku_id is not None, "first recommendation should include an imported candidate before feedback")

    feedback_payloads = [
        {
            "trace_id": trace_id,
            "feedback_type": "rejected",
            "content": "拒绝进口牛肉火锅套装，以后生鲜不要进口品牌，优先国产和本地商家。",
            "magnitude": 0.95,
            "selected_sku_id": imported_sku_id,
        },
        {
            "trace_id": trace_id,
            "feedback_type": "rejected",
            "content": "再次拒绝进口品牌生鲜，预算内国产、本地商家的方案更合适。",
            "magnitude": 0.9,
            "selected_sku_id": imported_sku_id,
        },
    ]
    feedbacks = [request_json("POST", f"{base_url}/v1/feedback", payload) for payload in feedback_payloads]
    for feedback in feedbacks:
        require(feedback["memory_write_status"] == "succeeded", f"feedback writeback failed: {feedback}")

    updated_trace = request_json("GET", f"{base_url}/v1/traces/{trace_id}")
    memory_results = [item["memory_result"] for item in updated_trace["feedback"][-len(feedbacks):]]
    for memory_result in memory_results:
        require(memory_result["status"] == "succeeded", f"trace feedback status is not succeeded: {memory_result}")
        require(memory_result["response"]["generated_memory"]["nodes"], "feedback generated no memory nodes")

    second_recommendation = request_json(
        "POST",
        f"{base_url}/v1/recommendations",
        {"text": request_text, "tenant_id": "demo", "subject_id": subject_id},
    )
    second_trace_id = second_recommendation["trace_id"]
    second_trace = request_json("GET", f"{base_url}/v1/traces/{second_trace_id}")
    second_memory = first_memory(second_trace)
    second_origins = [item["origin"] for item in second_recommendation["recommendations"]]
    recalled_text = "\n".join(item.get("content", "") for item in second_memory.get("items", []))

    require(second_memory["status"] == "live", f"expected second memory status live, got {second_memory['status']}")
    require(second_memory["fallback_used"] is False, "second memory recall unexpectedly used fallback")
    require(second_memory["mock"] is False, "second memory recall unexpectedly used mock data")
    require(second_memory["items"], "second recall did not return the feedback memory")
    require("进口" in recalled_text, f"second recall did not include import preference: {recalled_text}")
    require(avoid_imported_applied(second_trace), "product agent did not apply avoid_imported from recalled memory")
    require("imported" not in second_origins, f"second recommendation still includes imported origin: {second_origins}")

    result = {
        "trace_id": trace_id,
        "subject_id": subject_id,
        "recommendation_count": len(recommendation["recommendations"]),
        "step_count": len(trace["steps"]),
        "memory_status": memory["status"],
        "memory_mock": memory["mock"],
        "feedback_statuses": [feedback["memory_write_status"] for feedback in feedbacks],
        "feedback_count": len(feedbacks),
        "generated_node_count": sum(
            len(memory_result["response"]["generated_memory"]["nodes"]) for memory_result in memory_results
        ),
        "second_trace_id": second_trace_id,
        "second_memory_status": second_memory["status"],
        "second_memory_items": len(second_memory["items"]),
        "avoid_imported_applied": avoid_imported_applied(second_trace),
        "second_origins": second_origins,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
