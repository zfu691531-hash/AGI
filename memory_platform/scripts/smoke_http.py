import json
import sys
import urllib.request


def post_json(url: str, payload: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    base_url = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    chat = post_json(
        f"{base_url}/v1/chat",
        {
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "education",
            "session_id": "script-smoke",
            "message": "我总是做错二次函数最值题，觉得自己不适合学数学。",
            "context": {"risk_level": "normal"},
            "policy": {"mode": "deep", "token_budget": 1800, "min_confidence": 0.2},
        },
    )
    recall = post_json(
        f"{base_url}/v1/memories/recall",
        {
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "education",
            "query": "学生又说自己不适合学数学，怎么回应？",
            "policy": {"mode": "deep", "token_budget": 1800, "min_confidence": 0.2},
        },
    )
    result = {
        "chat_reply_has_memory": "二次函数" in chat["reply"],
        "chat_items": len(chat["memory_context"]["items"]),
        "recall_mode": recall["mode"],
        "recall_items": len(recall["items"]),
        "recall_has_memory": "二次函数" in recall["context_text"],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not all(
        [
            result["chat_reply_has_memory"],
            result["chat_items"] >= 1,
            result["recall_mode"] == "deep",
            result["recall_items"] >= 1,
            result["recall_has_memory"],
        ]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
