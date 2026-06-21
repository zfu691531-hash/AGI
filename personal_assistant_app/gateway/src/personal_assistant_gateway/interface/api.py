from __future__ import annotations

import asyncio
import base64
import csv
import html as html_lib
import importlib.util
import io
import json
import mimetypes
import os
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Literal
from uuid import uuid4
from xml.etree import ElementTree

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

_HAS_MULTIPART = bool(importlib.util.find_spec("python_multipart") or importlib.util.find_spec("multipart"))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class UpstreamUnavailable(RuntimeError):
    pass


@dataclass
class GatewayConfig:
    memory_base_url: str = os.getenv("MEMORY_PLATFORM_URL", "http://127.0.0.1:8000")
    commerce_base_url: str = os.getenv("COMMERCE_AGENT_URL", "http://127.0.0.1:8010")
    llm_api_key: str = (
        os.getenv("PERSONAL_ASSISTANT_LLM_API_KEY")
        or os.getenv("DEEPSEEK_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("LLM_API_KEY")
        or ""
    )
    llm_base_url: str = (
        os.getenv("PERSONAL_ASSISTANT_LLM_BASE_URL")
        or os.getenv("DEEPSEEK_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or os.getenv("LLM_BASE_URL")
        or ""
    )
    llm_model: str = (
        os.getenv("PERSONAL_ASSISTANT_LLM_MODEL")
        or os.getenv("DEEPSEEK_MODEL")
        or os.getenv("OPENAI_MODEL")
        or os.getenv("LLM_MODEL")
        or ""
    )
    llm_timeout_seconds: float = float(os.getenv("PERSONAL_ASSISTANT_LLM_TIMEOUT", "45"))
    aliyun_api_key: str = (
        os.getenv("PERSONAL_ASSISTANT_ALIYUN_API_KEY")
        or os.getenv("DASHSCOPE_API_KEY")
        or os.getenv("ALIYUN_API_KEY")
        or ""
    )
    aliyun_base_url: str = (
        os.getenv("PERSONAL_ASSISTANT_ALIYUN_BASE_URL")
        or os.getenv("DASHSCOPE_BASE_URL")
        or "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    aliyun_multimodal_model: str = (
        os.getenv("PERSONAL_ASSISTANT_ALIYUN_MULTIMODAL_MODEL")
        or os.getenv("DASHSCOPE_MULTIMODAL_MODEL")
        or "qwen3-vl-plus"
    )
    aliyun_asr_model: str = (
        os.getenv("PERSONAL_ASSISTANT_ALIYUN_ASR_MODEL")
        or os.getenv("DASHSCOPE_ASR_MODEL")
        or "qwen3-asr-flash"
    )
    aliyun_timeout_seconds: float = float(os.getenv("PERSONAL_ASSISTANT_ALIYUN_TIMEOUT", "60"))
    preferences_path: Path = Path(
        os.getenv("PERSONAL_ASSISTANT_PREFS", ".commerce_state/personal_assistant_preferences.json")
    )
    profile_path: Path = Path(
        os.getenv("PERSONAL_ASSISTANT_PROFILE", ".commerce_state/personal_assistant_profile.json")
    )


class UserScopedRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"


class ChatTurnRequest(BaseModel):
    role: Literal["ai", "user"]
    content: str = Field(min_length=1, max_length=2400)


class ChatAttachmentRequest(BaseModel):
    kind: Literal["image", "video", "audio"]
    url: str = Field(min_length=1, max_length=16_000_000)
    name: str = Field(default="", max_length=180)
    mime_type: str = Field(default="", max_length=120)


class FriendChatRequest(UserScopedRequest):
    message: str
    session_id: str = Field(default_factory=lambda: new_id("session"))
    allow_memory_write: bool = True
    chat_mode: Literal["butler", "friend", "assistant", "digital_twin"] = "friend"
    response_mode: Literal["quick", "deep_think", "web_search"] = "quick"
    agent_target: Literal["friend", "work", "learning", "commerce", "profile"] = "friend"
    allow_web_search: bool = False
    conversation_summary: str = Field(default="", max_length=1200)
    conversation_history: list[ChatTurnRequest] = Field(default_factory=list, max_length=16)
    recent_turns: int = Field(default=8, ge=2, le=16)
    attachments: list[ChatAttachmentRequest] = Field(default_factory=list, max_length=4)


class AsrTranscribeRequest(BaseModel):
    audio_url: str | None = Field(default=None, max_length=16_000_000)
    audio_data_url: str | None = Field(default=None, max_length=16_000_000)
    language: str | None = Field(default=None, max_length=16)
    enable_itn: bool = False


class DiaryScheduleRequest(UserScopedRequest):
    enabled: bool = True
    time: str = Field(default="22:30", pattern=r"^\d{2}:\d{2}$")


class WorkGenerateRequest(UserScopedRequest):
    task_type: Literal["reply", "report", "meeting", "task_plan", "advice"] = "reply"
    context: str
    counterpart: str = "同事"
    tone: str = "自然、专业、有结论"
    material: str = ""
    allow_memory_write: bool = True


class LearningAskRequest(UserScopedRequest):
    topic: str = "AI 产品经理"
    question: str
    material: str = ""
    output_mode: Literal["qa", "notes", "mindmap", "plan", "quiz"] = "qa"
    allow_memory_write: bool = True


class LearningDocumentIngestRequest(UserScopedRequest):
    file_name: str = Field(min_length=1, max_length=180)
    content: str = Field(min_length=1, max_length=16_000_000)
    mime_type: str = Field(default="", max_length=120)
    size: int = Field(default=0, ge=0)
    content_encoding: Literal["text", "base64", "data_url"] = "text"
    chunk_size: int = Field(default=900, ge=300, le=2400)
    overlap: int = Field(default=120, ge=0, le=800)


class LearningKnowledgeSearchRequest(UserScopedRequest):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    include_neighbors: bool = True


class LearningPlanItemRequest(BaseModel):
    id: str = Field(default_factory=lambda: new_id("plan"), max_length=64)
    time: str = Field(default="20:30", max_length=16)
    title: str = Field(min_length=1, max_length=80)
    detail: str = Field(default="", max_length=360)
    status: Literal["next", "planned", "done", "auto"] = "planned"


class LearningPlanUpdateRequest(UserScopedRequest):
    items: list[LearningPlanItemRequest] = Field(min_length=1, max_length=16)


class LearningMindmapSettingsRequest(UserScopedRequest):
    enabled: bool = True


class LearningSummaryRequest(UserScopedRequest):
    current_focus: str = Field(default="今天的学习已经完成", max_length=240)
    minutes: int = Field(default=45, ge=1, le=360)


class LearningExerciseSubmitRequest(UserScopedRequest):
    exercise_id: str = Field(min_length=1, max_length=80)
    answer: str = Field(min_length=1, max_length=2000)


class CommerceRecommendRequest(UserScopedRequest):
    text: str = "为 7 月出差升级通勤装备，总预算不超过 1500"
    city: str = "dongguan"


class OrderDraftGatewayRequest(UserScopedRequest):
    trace_id: str
    sku_id: str
    quantity: int = Field(default=1, ge=1, le=99)


class AfterSalesGatewayRequest(UserScopedRequest):
    trace_id: str
    order_id: str
    content: str
    issue_type: Literal["refund", "complaint", "compensation", "exchange"] = "complaint"


class MemoryUpdateRequest(BaseModel):
    content: str
    comment: str = "用户在个人中心修正记忆"


class PreferenceUpdateRequest(BaseModel):
    key: str
    enabled: bool


class ProfileUserRequest(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    title: str = Field(default="个人数字世界", min_length=1, max_length=40)
    days_together: int = Field(default=1, ge=0, le=99999)
    tags: list[str] = Field(default_factory=list, max_length=8)
    avatar: str = Field(default="", max_length=4)


class PersonaItemRequest(BaseModel):
    label: str = Field(min_length=1, max_length=16)
    value: int = Field(ge=0, le=100)


class PersonaUpdateRequest(BaseModel):
    persona: list[PersonaItemRequest] = Field(min_length=3, max_length=8)
    rules: list[str] = Field(default_factory=list, max_length=8)


class KnowledgeFolderUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=160)
    count: int = Field(default=0, ge=0, le=9999)
    scene: str = Field(default="generic_assistant", max_length=80)
    query: str = Field(default="", max_length=80)


class DiaryMessageRequest(BaseModel):
    role: Literal["ai", "user"]
    content: str = Field(min_length=1, max_length=800)


class DiaryCreateRequest(BaseModel):
    title: str = Field(default="我和知伴的新日记", min_length=1, max_length=80)
    summary: str = Field(default="", max_length=240)
    content: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=8)
    messages: list[DiaryMessageRequest] = Field(default_factory=list, max_length=20)


DEFAULT_PREFERENCES = [
    {
        "key": "cross_scene_memory",
        "label": "跨场景共享记忆",
        "description": "工作、学习、生活之间按授权规则调用",
        "enabled": True,
    },
    {
        "key": "sensitive_auto_isolation",
        "label": "敏感信息自动隔离",
        "description": "密码、证件与财务数据不进入长期记忆",
        "enabled": True,
    },
    {
        "key": "document_auto_learning",
        "label": "文档自动学习",
        "description": "投递后由对应 Agent 结构化沉淀",
        "enabled": True,
    },
    {
        "key": "work_memory_write",
        "label": "工作 Agent 写入记忆",
        "description": "允许工作页沉淀沟通规则和表达风格",
        "enabled": True,
    },
    {
        "key": "commerce_memory",
        "label": "消费偏好记忆",
        "description": "用于预算、品牌和售后体验推荐",
        "enabled": True,
    },
]


DEFAULT_LEARNING_WORKSPACE: dict[str, Any] = {
    "topic": "AI 产品经理 · 系统成长路径",
    "stage": "第 2 阶段 / 共 5 阶段",
    "progress_percent": 42,
    "streak_days": 18,
    "daily_minutes": 45,
    "completion_date": "7 月 27 日",
    "current_lesson": {
        "id": "lesson_agent_boundary",
        "title": "如何判断一个需求适合用 Agent，还是传统工作流？",
        "subtitle": "从不确定性、工具调用、反馈闭环和成本边界建立判断框架。",
        "duration_minutes": 38,
        "cases": 3,
        "practice_count": 1,
    },
    "mindmap_enabled": True,
    "documents": [],
    "plan": [
        {
            "id": "learn_plan_review",
            "time": "20:00",
            "title": "回看核心概念",
            "detail": "用 8 分钟复述 Agent 判断框架的四个维度。",
            "status": "next",
        },
        {
            "id": "learn_plan_case",
            "time": "20:12",
            "title": "案例对照练习",
            "detail": "把个人助手中的文档学习、购物推荐、日记整理分别判断成 Agent 或工作流。",
            "status": "planned",
        },
        {
            "id": "learn_plan_quiz",
            "time": "20:32",
            "title": "课后自测",
            "detail": "完成 3 道判断题，错题自动进入错题本。",
            "status": "planned",
        },
    ],
    "mindmap": [
        {
            "id": "map_agent",
            "title": "Agent 产品判断框架",
            "detail": "判断一个功能是否需要 Agent，先看路径是否开放，再看是否需要工具、反馈与成本控制。",
            "progress": 64,
            "children": [
                {
                    "id": "map_uncertainty",
                    "title": "不确定性",
                    "detail": "任务路径不固定，需要根据中间结果改变下一步。",
                    "progress": 70,
                    "children": [
                        {"id": "map_uncertainty_fixed", "title": "固定流程反例", "detail": "每天定时复制数据、发送固定日报，更适合工作流。", "progress": 80, "children": []}
                    ],
                },
                {
                    "id": "map_tools",
                    "title": "工具调用",
                    "detail": "需要检索、写入、下单、发消息等外部动作时，Agent 才有发挥空间。",
                    "progress": 58,
                    "children": [],
                },
                {
                    "id": "map_feedback",
                    "title": "反馈闭环",
                    "detail": "结果可以被评分、复盘，并反过来修正下一次策略。",
                    "progress": 52,
                    "children": [],
                },
                {
                    "id": "map_cost",
                    "title": "成本边界",
                    "detail": "延迟、Token、权限和风险都必须可被约束。",
                    "progress": 46,
                    "children": [],
                },
            ],
        }
    ],
    "flashcards": [
        {
            "id": "card_agent_definition",
            "front": "什么任务更适合 Agent？",
            "back": "目标明确但路径开放，需要根据上下文判断、调用工具并根据反馈修正的任务。",
            "source": "默认课程",
            "mastery": 62,
        },
        {
            "id": "card_agent_antipattern",
            "front": "什么任务不应该包装成 Agent？",
            "back": "重复、固定、可脚本化、输入输出稳定的流程，优先用传统工作流。",
            "source": "默认课程",
            "mastery": 71,
        },
    ],
    "exercises": [
        {
            "id": "ex_agent_choice",
            "question": "客户反馈原因不明，需要系统调查日志、查订单并给解决建议，这更适合 Agent 还是工作流？为什么？",
            "answer": "更适合 Agent，因为路径不固定，需要工具调用、判断原因并通过结果反馈修正。",
            "explanation": "答题时至少要提到路径开放、工具调用和反馈修正中的两个要点。",
            "source": "默认课程",
            "last_score": None,
            "last_answer": "",
        }
    ],
    "mistakes": [],
    "assets": [
        {"title": "Agent 产品设计 · 章节思维导图", "type": "mindmap", "meta": "18 个节点"},
        {"title": "我的易错概念与纠偏记录", "type": "review", "meta": "8 个概念 · 掌握度 71%"},
        {"title": "AI 产品案例知识库", "type": "folder", "meta": "126 个案例 · 已结构化"},
        {"title": "学习周报 · 第 3 周", "type": "journal", "meta": "成长总结与下周计划"},
    ],
    "last_summary": "今天先围绕 Agent 产品判断框架推进，重点是把固定流程和开放任务分清楚。",
}


DEFAULT_PROFILE_STATE: dict[str, Any] = {
    "user": {
        "name": "林屿",
        "title": "个人数字世界",
        "days_together": 128,
        "tags": ["长期主义者", "结构化思考", "产品创造者", "温和而坚定"],
        "avatar": "屿",
    },
    "persona": [
        {"label": "求知欲", "value": 84},
        {"label": "执行力", "value": 78},
        {"label": "共情力", "value": 68},
        {"label": "创造力", "value": 76},
        {"label": "稳定性", "value": 81},
    ],
    "rules": [
        "先判断长期价值，再判断短期效率",
        "面对分歧，先承认风险，再给解决路径",
        "复杂问题必须结构化，不靠情绪推进",
        "重要知识必须沉淀为可复用资产",
    ],
    "diary": [
        {
            "id": "diary_product_problem",
            "title": "我们第一次明确了产品真正想解决的问题",
            "time": "今天 · 19:46",
            "summary": "这次对话把个人 AI 的目标从聊天工具推进到了可持续成长的第二大脑。",
            "content": "你说它不应该只是回答问题，而应该能在工作、学习、生活和消费之间形成连续的理解。知伴把这次对话沉淀为产品原点：记忆由你拥有，画像可以被你修改，AI 的帮助要能解释来源。",
            "tags": ["产品原点", "长期记忆", "个人 AI"],
            "messages": [
                {"role": "user", "content": "我想让它成为真正理解人的个人助手，而不是只会聊天。"},
                {"role": "ai", "content": "那它需要能记住、能解释、能被你纠正，也需要在不同页面里共享同一套个人上下文。"},
            ],
        },
        {
            "id": "diary_work_draft",
            "title": "你第一次把 AI 草稿原样发给同事",
            "time": "6 月 18 日",
            "summary": "工作 Agent 学会了你的表达边界：自然、专业、有结论，但不过度讨好。",
            "content": "那天你保留了 AI 草稿的大部分结构，只修改了语气里的几个硬词。知伴记录下这条规则：对外沟通先给结论，再给风险和下一步。",
            "tags": ["工作表达", "沟通规则"],
            "messages": [
                {"role": "user", "content": "这版可以发，但语气再温和一点。"},
                {"role": "ai", "content": "我会把反对意见改成可选方案，并保留明确的行动建议。"},
            ],
        },
        {
            "id": "diary_learning_streak",
            "title": "连续学习满 18 天",
            "time": "6 月 16 日",
            "summary": "学习页把碎片材料整理成了可复习的概念卡片和导图。",
            "content": "你连续 18 天围绕 Agent 产品设计做输入，知伴已经能识别你的易错概念：把固定流程误判为 Agent、忽略评估闭环、低估工具权限边界。",
            "tags": ["学习轨迹", "Agent 产品"],
            "messages": [
                {"role": "user", "content": "帮我判断这个功能到底该不该做成 Agent。"},
                {"role": "ai", "content": "先看它是否有不确定路径、工具调用、反馈闭环和成本边界。"},
            ],
        },
    ],
    "knowledge_base": [
        {"name": "工作", "count": 3, "description": "项目 · 规则 · 关系", "scene": "generic_assistant", "query": "工作"},
        {"name": "学习", "count": 3, "description": "课程 · 笔记 · 图谱", "scene": "education", "query": "学习"},
        {"name": "生活", "count": 3, "description": "习惯 · 健康 · 日记", "scene": "generic_assistant", "query": "生活"},
        {"name": "灵感", "count": 3, "description": "想法 · 收藏 · 草稿", "scene": "generic_assistant", "query": "灵感"},
    ],
    "knowledge_memories": {
        "工作": [
            {
                "node_id": "kb_work_expression",
                "title": "对外沟通表达规则",
                "content": "先给结论，再说明风险、取舍和下一步；语气自然、专业、不过度防御。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.86,
            },
            {
                "node_id": "kb_work_priority",
                "title": "项目推进偏好",
                "content": "优先完成可验收闭环，再追加复杂能力；避免在第一版堆太多不可解释的自动化。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.82,
            },
            {
                "node_id": "kb_work_review",
                "title": "评审关注点",
                "content": "更在意业务目标、系统边界、数据来源和失败时的降级方案。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.79,
            },
        ],
        "学习": [
            {
                "node_id": "kb_learning_agent",
                "title": "Agent 判断框架",
                "content": "适合 Agent 的任务通常具备不确定路径、工具调用、反馈闭环和明确成本边界。",
                "scene": "education",
                "status": "active",
                "confidence": 0.9,
            },
            {
                "node_id": "kb_learning_notes",
                "title": "学习资料沉淀方式",
                "content": "长材料先整理成概念卡片，再生成导图和自测题，最后回到项目场景复用。",
                "scene": "education",
                "status": "active",
                "confidence": 0.84,
            },
            {
                "node_id": "kb_learning_mistake",
                "title": "易错概念",
                "content": "不要把固定脚本、定时任务或纯复制流程包装成 Agent。",
                "scene": "education",
                "status": "active",
                "confidence": 0.76,
            },
        ],
        "生活": [
            {
                "node_id": "kb_life_energy",
                "title": "下午精力波动",
                "content": "近三周下午容易疲惫，低酸咖啡和短休息比高糖补给更合适。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.74,
            },
            {
                "node_id": "kb_life_commute",
                "title": "通勤体验",
                "content": "通勤时间较长，偏好轻便、稳定、售后可靠的装备。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.78,
            },
            {
                "node_id": "kb_life_privacy",
                "title": "隐私边界",
                "content": "个人证件、密码和财务数据默认不进入长期记忆。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.88,
            },
        ],
        "灵感": [
            {
                "node_id": "kb_idea_second_brain",
                "title": "第二大脑产品方向",
                "content": "个人 AI 应该让用户拥有可持续成长的第二大脑，而不是制造更多信息噪音。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.87,
            },
            {
                "node_id": "kb_idea_memory_control",
                "title": "用户可控记忆",
                "content": "记忆必须可查看、可编辑、可删除，也要能解释影响了哪些推荐或回复。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.91,
            },
            {
                "node_id": "kb_idea_pages",
                "title": "五大页面共享画像",
                "content": "知己、工作、学习、智购、我的五个页面应共享同一个可纠正的用户画像。",
                "scene": "generic_assistant",
                "status": "active",
                "confidence": 0.82,
            },
        ],
    },
    "daily_plan": [
        {"id": "plan_morning_focus", "time": "09:30", "title": "工作深水区", "detail": "先处理需要连续注意力的项目判断。", "status": "next"},
        {"id": "plan_learning_review", "time": "20:30", "title": "学习复盘", "detail": "把今天的输入整理成概念卡和待验证问题。", "status": "planned"},
        {"id": "plan_diary_rollup", "time": "22:30", "title": "知伴日记整理", "detail": "自动汇总当天对话、计划和重要记忆。", "status": "auto"},
    ],
    "learning_workspace": DEFAULT_LEARNING_WORKSPACE,
    "diary_schedule": {"enabled": True, "time": "22:30", "last_run_date": ""},
    "chat_sessions": {},
}


FALLBACK_PRODUCTS = [
    {
        "sku_id": "commute_headphone_pro",
        "title": "轻量降噪头戴式耳机 Pro",
        "merchant_id": "merchant:audio-01",
        "merchant_name": "声境旗舰店",
        "price": 899,
        "delivery_minutes": 120,
        "stock": 36,
        "tags": ["通勤场景最优", "匹配度 96%", "售后稳定"],
        "reasons": ["你每天通勤时间较长", "更在意久戴舒适与稳定降噪", "预算仍在本次方案内"],
        "evidence_refs": ["profile:commute", "memory:durable-first"],
    },
    {
        "sku_id": "low_acid_drip_coffee_30",
        "title": "低酸精品挂耳咖啡 30 包",
        "merchant_id": "merchant:daily-02",
        "merchant_name": "晨间补给社",
        "price": 128,
        "delivery_minutes": 60,
        "stock": 88,
        "tags": ["习惯性消耗品", "正在补货"],
        "reasons": ["根据日记，你近三周下午容易疲惫", "低酸口味与你历史反馈一致"],
        "evidence_refs": ["diary:afternoon-energy", "memory:coffee-low-acid"],
    },
    {
        "sku_id": "adaptive_eye_lamp_s2",
        "title": "智能自适应护眼台灯 S2",
        "merchant_id": "merchant:desk-03",
        "merchant_name": "明作生活",
        "price": 469,
        "delivery_minutes": 180,
        "stock": 24,
        "tags": ["学习升级", "保护晚间专注"],
        "reasons": ["你的深度学习多在 21:00 后", "当前书桌照度偏低"],
        "evidence_refs": ["learning:night-focus", "profile:desk-setup"],
    },
]


def _request_json(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=4.0, trust_env=False) as client:
            response = client.request(method, url, **kwargs)
            response.raise_for_status()
            return response.json()
    except Exception as exc:  # noqa: BLE001 - upstream failures become product-level degraded responses.
        raise UpstreamUnavailable(str(exc)) from exc


def _memory_url(config: GatewayConfig, path: str) -> str:
    return f"{config.memory_base_url.rstrip('/')}{path}"


def _commerce_url(config: GatewayConfig, path: str) -> str:
    return f"{config.commerce_base_url.rstrip('/')}{path}"


def _chat_completions_endpoint(base_url: str) -> str:
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint = f"{endpoint}/chat/completions"
    return endpoint


def _llm_settings(config: GatewayConfig) -> dict[str, str] | None:
    api_key = config.llm_api_key.strip()
    if not api_key:
        return None
    base_url = config.llm_base_url.strip()
    model = config.llm_model.strip()
    if not base_url:
        base_url = (
            "https://api.openai.com/v1"
            if os.getenv("OPENAI_API_KEY")
            and not (os.getenv("DEEPSEEK_API_KEY") or os.getenv("PERSONAL_ASSISTANT_LLM_API_KEY") or os.getenv("LLM_API_KEY"))
            else "https://api.deepseek.com"
        )
    if not model:
        model = "deepseek-v4-flash" if "deepseek" in base_url.lower() else "gpt-4o-mini"
    endpoint = base_url.rstrip("/")
    if "api.openai.com" in endpoint and not endpoint.endswith("/v1") and "/v1/" not in endpoint:
        endpoint = f"{endpoint}/v1"
    endpoint = _chat_completions_endpoint(endpoint)
    provider = "deepseek" if "deepseek" in base_url.lower() or "deepseek" in model.lower() else "openai-compatible"
    return {
        "api_key": api_key,
        "base_url": base_url.rstrip("/"),
        "endpoint": endpoint,
        "model": model,
        "provider": provider,
    }


def _aliyun_settings(config: GatewayConfig, capability: Literal["multimodal", "asr"]) -> dict[str, str] | None:
    api_key = config.aliyun_api_key.strip()
    if not api_key:
        return None
    model = config.aliyun_asr_model if capability == "asr" else config.aliyun_multimodal_model
    return {
        "api_key": api_key,
        "base_url": config.aliyun_base_url.rstrip("/"),
        "endpoint": _chat_completions_endpoint(config.aliyun_base_url),
        "model": model,
        "provider": "aliyun-dashscope",
        "capability": capability,
    }


def _llm_health(config: GatewayConfig) -> dict[str, Any]:
    settings = _llm_settings(config)
    if not settings:
        return {
            "status": "not_configured",
            "message": "Set PERSONAL_ASSISTANT_LLM_API_KEY, DEEPSEEK_API_KEY, OPENAI_API_KEY or LLM_API_KEY.",
        }
    return {
        "status": "configured",
        "provider": settings["provider"],
        "base_url": settings["base_url"],
        "model": settings["model"],
    }


def _aliyun_health(config: GatewayConfig, capability: Literal["multimodal", "asr"]) -> dict[str, Any]:
    settings = _aliyun_settings(config, capability)
    if not settings:
        return {
            "status": "not_configured",
            "provider": "aliyun-dashscope",
            "capability": capability,
            "message": "Set PERSONAL_ASSISTANT_ALIYUN_API_KEY, DASHSCOPE_API_KEY or ALIYUN_API_KEY.",
        }
    return {
        "status": "configured",
        "provider": settings["provider"],
        "capability": capability,
        "base_url": settings["base_url"],
        "model": settings["model"],
    }


def _json_excerpt(value: Any, limit: int = 2200) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else f"{text[:limit]}…"


def _build_llm_messages(
    request: FriendChatRequest,
    context: dict[str, Any],
    memory_sources: list[dict[str, Any]],
) -> list[dict[str, str]]:
    stable = context.get("stable_prefix", {})
    dynamic = context.get("dynamic_tail", {})
    memory_text = "\n".join(
        f"- {item.get('title', '记忆')}: {item.get('content', '')}"
        for item in memory_sources[:5]
        if item.get("content")
    )
    if not memory_text:
        memory_text = "暂无强相关长期记忆。"
    recent_turns = dynamic.get("recent_turns", [])
    system = "\n".join(
        [
            "你是“小知”，一个自然、可靠、有长期记忆能力的个人 AI 伙伴。",
            "你要像真正理解用户的人一样回答，而不是解释系统链路。",
            "硬性规则：不要暴露或复述“召回、prefix cache、context_strategy、memory_context、API key、上游服务”等实现细节。",
            "如果使用了长期记忆，只自然地说“我记得/我注意到/这和你之前的偏好一致”，不要把检索过程写出来。",
            "先直接回应用户当下的问题，再给少量可执行下一步；不要空泛重复口号。",
            _mode_instruction(request.chat_mode),
            _response_instruction(request.response_mode, request.allow_web_search),
        ]
    )
    user = "\n\n".join(
        [
            f"用户当前消息：{request.message}",
            f"最近对话：{_json_excerpt(recent_turns, 1800)}",
            f"用户画像：{_json_excerpt(stable.get('user_profile', {}), 900)}",
            f"用户规则：{_json_excerpt(stable.get('rules', []), 900)}",
            f"今日计划：{_json_excerpt(stable.get('daily_plan', []), 900)}",
            f"可用长期记忆：\n{memory_text}",
        ]
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _llm_payload(request: FriendChatRequest, settings: dict[str, str], messages: list[dict[str, str]], stream: bool) -> dict[str, Any]:
    max_tokens = 1400 if request.response_mode == "deep_think" else 900
    temperature = 0.45 if request.response_mode == "deep_think" else 0.65
    return {
        "model": settings["model"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
    }


def _llm_headers(settings: dict[str, str]) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings['api_key']}",
        "Content-Type": "application/json",
    }


def _extract_llm_content(data: dict[str, Any]) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return str(message.get("content") or choices[0].get("text") or "")


def _extract_llm_annotations(data: dict[str, Any]) -> list[dict[str, Any]]:
    choices = data.get("choices") or []
    if not choices:
        return []
    message = choices[0].get("message") or {}
    annotations = message.get("annotations") or []
    return annotations if isinstance(annotations, list) else []


def _audio_format_from_mime(mime_type: str) -> str | None:
    mime = mime_type.lower()
    if "wav" in mime:
        return "wav"
    if "mpeg" in mime or "mp3" in mime:
        return "mp3"
    if "mp4" in mime or "m4a" in mime:
        return "m4a"
    if "webm" in mime:
        return "webm"
    if "ogg" in mime:
        return "ogg"
    if "flac" in mime:
        return "flac"
    return None


def _transcribe_audio_source(
    config: GatewayConfig,
    audio_source: str,
    *,
    mime_type: str = "",
    language: str | None = None,
    enable_itn: bool = False,
) -> dict[str, Any]:
    settings = _aliyun_settings(config, "asr")
    if not settings:
        raise UpstreamUnavailable("Aliyun ASR API key is not configured")
    input_audio: dict[str, Any] = {"data": audio_source}
    audio_format = _audio_format_from_mime(mime_type)
    if audio_format:
        input_audio["format"] = audio_format
    payload: dict[str, Any] = {
        "model": settings["model"],
        "messages": [
            {
                "role": "user",
                "content": [{"type": "input_audio", "input_audio": input_audio}],
            }
        ],
    }
    asr_options: dict[str, Any] = {}
    if language:
        asr_options["language"] = language
    if enable_itn:
        asr_options["enable_itn"] = True
    if asr_options:
        payload["asr_options"] = asr_options
    try:
        with httpx.Client(timeout=config.aliyun_timeout_seconds, trust_env=False) as client:
            response = client.post(settings["endpoint"], headers=_llm_headers(settings), json=payload)
            response.raise_for_status()
            body = response.json()
    except Exception as exc:  # noqa: BLE001
        raise UpstreamUnavailable(f"Aliyun ASR request failed: {exc}") from exc
    text = _extract_llm_content(body).strip()
    if not text:
        raise UpstreamUnavailable("Aliyun ASR returned an empty transcript")
    return {
        "text": text,
        "annotations": _extract_llm_annotations(body),
        "model": settings["model"],
        "provider": settings["provider"],
    }


def _transcribe_audio_attachment(config: GatewayConfig, attachment: ChatAttachmentRequest) -> dict[str, Any]:
    return _transcribe_audio_source(
        config,
        attachment.url,
        mime_type=attachment.mime_type,
        enable_itn=True,
    )


def _visual_attachments(request: FriendChatRequest) -> list[ChatAttachmentRequest]:
    return [attachment for attachment in request.attachments if attachment.kind in {"image", "video"}]


def _audio_attachments(request: FriendChatRequest) -> list[ChatAttachmentRequest]:
    return [attachment for attachment in request.attachments if attachment.kind == "audio"]


def _attachment_label(attachment: ChatAttachmentRequest) -> str:
    return attachment.name or attachment.mime_type or attachment.kind


def _multimodal_user_text(
    request: FriendChatRequest,
    memory_sources: list[dict[str, Any]],
    transcripts: list[dict[str, Any]],
) -> str:
    memory_text = "\n".join(
        f"- {item.get('title', 'memory')}: {item.get('content', '')}"
        for item in memory_sources[:5]
        if item.get("content")
    )
    transcript_text = "\n".join(
        f"- {_attachment_label(item['attachment'])}: {item['text']}"
        for item in transcripts
        if item.get("text")
    )
    attachment_names = ", ".join(_attachment_label(item) for item in request.attachments)
    sections = [
        "Reply in the same language as the user. Do not reveal implementation details or API keys.",
        f"User message: {request.message}",
        f"Agent target: {request.agent_target}",
        f"Attachments: {attachment_names or 'none'}",
    ]
    if transcript_text:
        sections.append(f"Audio transcripts:\n{transcript_text}")
    if request.conversation_summary:
        sections.append(f"Conversation summary: {request.conversation_summary}")
    if memory_text:
        sections.append(f"Relevant long-term memory:\n{memory_text}")
    return "\n\n".join(sections)


def _generate_multimodal_reply(
    config: GatewayConfig,
    request: FriendChatRequest,
    visual_attachments: list[ChatAttachmentRequest],
    memory_sources: list[dict[str, Any]],
    transcripts: list[dict[str, Any]],
) -> str:
    settings = _aliyun_settings(config, "multimodal")
    if not settings:
        raise UpstreamUnavailable("Aliyun multimodal API key is not configured")
    content: list[dict[str, Any]] = []
    for attachment in visual_attachments:
        if attachment.kind == "image":
            content.append({"type": "image_url", "image_url": {"url": attachment.url}})
        elif attachment.kind == "video":
            content.append({"type": "video_url", "video_url": {"url": attachment.url}})
    content.append({"type": "text", "text": _multimodal_user_text(request, memory_sources, transcripts)})
    payload = {
        "model": settings["model"],
        "messages": [
            {
                "role": "system",
                "content": "You are XiaoZhi, a careful personal AI companion with long-term memory.",
            },
            {"role": "user", "content": content},
        ],
        "temperature": 0.45,
        "max_tokens": 1200,
    }
    try:
        with httpx.Client(timeout=config.aliyun_timeout_seconds, trust_env=False) as client:
            response = client.post(settings["endpoint"], headers=_llm_headers(settings), json=payload)
            response.raise_for_status()
            reply = _extract_llm_content(response.json())
    except Exception as exc:  # noqa: BLE001
        raise UpstreamUnavailable(f"Aliyun multimodal request failed: {exc}") from exc
    if not reply.strip():
        raise UpstreamUnavailable("Aliyun multimodal model returned an empty reply")
    return _sanitize_assistant_reply(reply, request)


def _sanitize_assistant_reply(reply: str, request: FriendChatRequest | None = None) -> str:
    cleaned = (reply or "").strip()
    replacements = {
        "我会把已召回的记忆放进回答里：": "我记得一些相关背景：",
        "我会把召回的记忆放在回答里：": "我记得一些相关背景：",
        "已召回的记忆": "相关背景",
        "召回的记忆": "相关背景",
        "deepseek-style-prefix-cache": "长期记忆",
        "prefix-cache": "上下文",
        "context_strategy": "上下文状态",
        "memory_context": "相关背景",
    }
    for old, new in replacements.items():
        cleaned = cleaned.replace(old, new)
    cleaned = re.sub(r"(?im)^.*(?:api key|prefix cache|context_strategy|memory_context).*$", "", cleaned).strip()
    if cleaned:
        return cleaned
    if request is not None:
        return _local_friend_reply(request, [])
    return "我理解你的意思。我们先把目标说清楚，再拆成一个能马上推进的小动作。"


def _generate_llm_reply(config: GatewayConfig, request: FriendChatRequest, context: dict[str, Any], memory_sources: list[dict[str, Any]]) -> str:
    settings = _llm_settings(config)
    if not settings:
        raise UpstreamUnavailable("LLM API key is not configured")
    messages = _build_llm_messages(request, context, memory_sources)
    payload = _llm_payload(request, settings, messages, stream=False)
    try:
        with httpx.Client(timeout=config.llm_timeout_seconds, trust_env=False) as client:
            response = client.post(settings["endpoint"], headers=_llm_headers(settings), json=payload)
            response.raise_for_status()
            reply = _extract_llm_content(response.json())
    except Exception as exc:  # noqa: BLE001 - model failures should fall back gracefully.
        raise UpstreamUnavailable(f"LLM request failed: {exc}") from exc
    if not reply.strip():
        raise UpstreamUnavailable("LLM returned an empty reply")
    return _sanitize_assistant_reply(reply, request)


async def _stream_llm_reply(
    config: GatewayConfig,
    request: FriendChatRequest,
    context: dict[str, Any],
    memory_sources: list[dict[str, Any]],
) -> AsyncIterator[str]:
    settings = _llm_settings(config)
    if not settings:
        raise UpstreamUnavailable("LLM API key is not configured")
    messages = _build_llm_messages(request, context, memory_sources)
    payload = _llm_payload(request, settings, messages, stream=True)
    timeout = httpx.Timeout(config.llm_timeout_seconds, connect=10.0, read=config.llm_timeout_seconds)
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            async with client.stream("POST", settings["endpoint"], headers=_llm_headers(settings), json=payload) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    raise UpstreamUnavailable(f"LLM stream failed: HTTP {response.status_code} {body[:300]!r}")
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    chunk = delta.get("content") or choices[0].get("text") or ""
                    if chunk:
                        yield str(chunk)
    except UpstreamUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise UpstreamUnavailable(f"LLM stream failed: {exc}") from exc


def _source_items(recall: dict[str, Any], limit: int = 4) -> list[dict[str, Any]]:
    items = recall.get("items") or []
    return [
        {
            "id": item.get("node_id") or item.get("memory_id"),
            "title": item.get("title", "记忆"),
            "content": item.get("content", ""),
            "scene": item.get("scene", ""),
            "confidence": item.get("confidence", 0),
            "reason": item.get("why_recalled") or item.get("reason", ""),
        }
        for item in items[:limit]
    ]


def _memory_context_summary(recall: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(recall, dict):
        return {"status": "unknown", "item_count": 0, "fallback_used": False}
    return {
        "status": recall.get("status", "unknown"),
        "mode": recall.get("mode", "auto"),
        "item_count": len(recall.get("items") or []),
        "fallback_used": bool(recall.get("fallback_used")),
    }


def _fallback_recall(query: str) -> dict[str, Any]:
    return {
        "status": "degraded",
        "mode": "local",
        "context_text": "记忆服务暂不可用，已使用本地产品规则生成。",
        "items": [
            {
                "node_id": "local_memory_expression",
                "title": "表达风格",
                "content": "用户偏好自然、具体、不过度正式的表达。",
                "scene": "generic_assistant",
                "confidence": 0.72,
                "why_recalled": f"本地兜底匹配：{query[:24]}",
            }
        ],
        "fallback_used": True,
    }


def _recall_memory(config: GatewayConfig, tenant_id: str, user_id: str, scene: str, query: str) -> dict[str, Any]:
    try:
        return _request_json(
            "POST",
            _memory_url(config, "/v1/memories/recall"),
            json={
                "tenant_id": tenant_id,
                "user_id": user_id,
                "scene": scene,
                "query": query,
                "policy": {"mode": "auto", "token_budget": 1400, "min_confidence": 0.15},
            },
        )
    except UpstreamUnavailable:
        return _fallback_recall(query)


def _ingest_memory(
    config: GatewayConfig,
    tenant_id: str,
    user_id: str,
    scene: str,
    content: str,
    metadata: dict[str, Any],
) -> str:
    try:
        body = _request_json(
            "POST",
            _memory_url(config, "/v1/events/ingest"),
            json={
                "tenant_id": tenant_id,
                "user_id": user_id,
                "scene": scene,
                "content": content,
                "metadata": metadata,
                "trace_id": metadata.get("trace_id") or new_id("trace"),
                "write": True,
            },
        )
        return "succeeded" if body.get("nodes") else "no_candidate"
    except UpstreamUnavailable:
        return "failed"


def _load_preferences(config: GatewayConfig) -> list[dict[str, Any]]:
    if not config.preferences_path.exists():
        return [item.copy() for item in DEFAULT_PREFERENCES]
    try:
        stored = json.loads(config.preferences_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [item.copy() for item in DEFAULT_PREFERENCES]
    defaults = {item["key"]: item.copy() for item in DEFAULT_PREFERENCES}
    for item in stored:
        if item.get("key") in defaults:
            defaults[item["key"]].update({"enabled": bool(item.get("enabled", True))})
    return list(defaults.values())


def _save_preferences(config: GatewayConfig, preferences: list[dict[str, Any]]) -> None:
    config.preferences_path.parent.mkdir(parents=True, exist_ok=True)
    config.preferences_path.write_text(json.dumps(preferences, ensure_ascii=False, indent=2), encoding="utf-8")


def _copy_default_profile_state() -> dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_PROFILE_STATE, ensure_ascii=False))


def _load_profile_state(config: GatewayConfig) -> dict[str, Any]:
    state = _copy_default_profile_state()
    if not config.profile_path.exists():
        return state
    try:
        stored = json.loads(config.profile_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return state
    if not isinstance(stored, dict):
        return state
    for key in (
        "user",
        "persona",
        "rules",
        "diary",
        "knowledge_base",
        "knowledge_memories",
        "daily_plan",
        "learning_workspace",
        "diary_schedule",
        "chat_sessions",
    ):
        if key not in stored:
            continue
        if isinstance(state.get(key), dict) and isinstance(stored[key], dict):
            state[key].update(stored[key])
        else:
            state[key] = stored[key]
    user = state.setdefault("user", {})
    if not user.get("avatar"):
        user["avatar"] = str(user.get("name", "我"))[:1] or "我"
    _sanitize_profile_state(state)
    return state


def _save_profile_state(config: GatewayConfig, state: dict[str, Any]) -> None:
    config.profile_path.parent.mkdir(parents=True, exist_ok=True)
    config.profile_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _default_learning_workspace() -> dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_LEARNING_WORKSPACE, ensure_ascii=False))


def _looks_like_binary_text(text: str) -> bool:
    sample = text[:4000]
    if not sample.strip():
        return True
    if "PK\x03\x04" in sample or sample.startswith("%PDF"):
        return True
    replacement_count = sample.count("\ufffd")
    control_count = sum(1 for char in sample if ord(char) < 32 and char not in "\n\r\t")
    return replacement_count > 2 or control_count / max(len(sample), 1) > 0.02


def _learning_workspace_has_binary_noise(workspace: dict[str, Any]) -> bool:
    texts: list[str] = [
        str(workspace.get("last_summary", "")),
        str(workspace.get("current_lesson", {}).get("subtitle", "")),
    ]
    for document in workspace.get("documents", []):
        texts.extend([str(document.get("summary", "")), str(document.get("name", ""))])
    for item in workspace.get("plan", []):
        texts.extend([str(item.get("title", "")), str(item.get("detail", ""))])
    for item in workspace.get("flashcards", []):
        texts.extend([str(item.get("front", "")), str(item.get("back", "")), str(item.get("source", ""))])
    for item in workspace.get("exercises", []):
        texts.extend([str(item.get("question", "")), str(item.get("answer", "")), str(item.get("source", ""))])
    return any(_looks_like_binary_text(text) for text in texts if text)


def _sanitize_profile_state(state: dict[str, Any]) -> None:
    workspace = state.get("learning_workspace")
    if isinstance(workspace, dict) and _learning_workspace_has_binary_noise(workspace):
        state["learning_workspace"] = _default_learning_workspace()

    knowledge_memories = state.get("knowledge_memories")
    if not isinstance(knowledge_memories, dict):
        return
    cleaned_memories: dict[str, list[dict[str, Any]]] = {}
    for folder_name, items in knowledge_memories.items():
        if not isinstance(items, list):
            continue
        readable_items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            item_texts = [str(item.get("title", "")), str(item.get("content", ""))]
            if any(text and _looks_like_binary_text(text) for text in item_texts):
                continue
            readable_items.append(item)
        if readable_items:
            cleaned_memories[str(folder_name)] = readable_items[:80]
    state["knowledge_memories"] = cleaned_memories


def _learning_workspace(state: dict[str, Any]) -> dict[str, Any]:
    workspace = _default_learning_workspace()
    stored = state.get("learning_workspace")
    if isinstance(stored, dict):
        for key, value in stored.items():
            workspace[key] = value
    if _learning_workspace_has_binary_noise(workspace):
        workspace = _default_learning_workspace()
    workspace.setdefault("documents", [])
    workspace.setdefault("plan", [])
    workspace.setdefault("mindmap", _default_learning_workspace()["mindmap"])
    workspace.setdefault("flashcards", [])
    workspace.setdefault("exercises", [])
    workspace.setdefault("mistakes", [])
    workspace.setdefault("assets", [])
    state["learning_workspace"] = workspace
    return workspace


LEARNING_DOCUMENT_MEMORY_WRITE_LIMIT = int(os.getenv("LEARNING_DOCUMENT_MEMORY_WRITE_LIMIT", "64"))
SUPPORTED_LEARNING_FILE_HINTS = [
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".tsv",
    ".json",
    ".html",
    ".htm",
    ".docx",
    ".xlsx",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
]


class LearningDocumentParseError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 400, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


@dataclass
class ParsedLearningDocument:
    text: str
    parser: str
    mime_type: str
    warnings: list[str]
    metadata: dict[str, Any]


def _data_url_parts(value: str) -> tuple[str, bytes] | None:
    if not value.startswith("data:") or "," not in value:
        return None
    header, payload = value.split(",", 1)
    mime = header[5:].split(";", 1)[0] or "application/octet-stream"
    try:
        if ";base64" in header:
            return mime, base64.b64decode(payload, validate=False)
        return mime, payload.encode("utf-8")
    except Exception as exc:  # noqa: BLE001
        raise LearningDocumentParseError("INVALID_DATA_URL", f"无法解析 data URL：{exc}") from exc


def _guess_mime_type(file_name: str, mime_type: str = "") -> str:
    if mime_type:
        return mime_type.split(";", 1)[0].strip().lower()
    guessed, _ = mimetypes.guess_type(file_name)
    return (guessed or "text/plain").lower()


def _file_suffix(file_name: str) -> str:
    return Path(file_name or "").suffix.lower()


def _decode_text_bytes(data: bytes, *, preferred: str = "") -> tuple[str, str]:
    encodings = [preferred] if preferred else []
    encodings.extend(["utf-8-sig", "utf-8", "gb18030", "latin-1"])
    seen: set[str] = set()
    for encoding in encodings:
        if not encoding or encoding in seen:
            continue
        seen.add(encoding)
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), "utf-8-replace"


def _clean_document_text(content: str) -> str:
    text = content.replace("\r\n", "\n").replace("\r", "\n")
    text = html_lib.unescape(text)
    text = text.replace("\ufffd", "")
    text = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", " ", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_html_document(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</(p|div|section|article|h[1-6]|li|tr|table)>", "\n", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    return _clean_document_text(text)


def _delimited_table_to_text(text: str, *, delimiter: str | None = None, max_rows: int = 2000) -> str:
    sample = text[:4096]
    if delimiter is None:
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
            delimiter = dialect.delimiter
        except csv.Error:
            delimiter = "\t" if "\t" in sample else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    rows = rows[:max_rows]
    if not rows:
        return ""
    headers = [str(cell).strip() for cell in rows[0]]
    has_header = any(headers) and len(rows) > 1
    lines = ["表格资料："]
    if has_header:
        lines.append("字段：" + " | ".join(header or f"列{index + 1}" for index, header in enumerate(headers)))
        data_rows = rows[1:]
    else:
        data_rows = rows
    for row_index, row in enumerate(data_rows, start=1):
        cells = [str(cell).strip() for cell in row]
        if not any(cells):
            continue
        if has_header:
            pairs = [
                f"{(headers[index] or f'列{index + 1}')}={cells[index]}"
                for index in range(min(len(headers), len(cells)))
                if cells[index]
            ]
            lines.append(f"第 {row_index} 行：" + "；".join(pairs))
        else:
            lines.append(f"第 {row_index} 行：" + " | ".join(cells))
    return "\n".join(lines)


def _xml_text(element: ElementTree.Element) -> str:
    return "".join(element.itertext()).strip()


def _xlsx_to_text(data: bytes, *, max_rows: int = 2000) -> tuple[str, dict[str, Any]]:
    try:
        workbook = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise LearningDocumentParseError("INVALID_XLSX", "无法读取 xlsx 文件结构。") from exc

    namespace = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared_strings: list[str] = []
    if "xl/sharedStrings.xml" in workbook.namelist():
        root = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
        for item in root.findall(".//m:si", namespace):
            shared_strings.append(_xml_text(item))

    lines: list[str] = []
    sheet_count = 0
    row_count = 0
    for name in sorted(item for item in workbook.namelist() if item.startswith("xl/worksheets/sheet") and item.endswith(".xml")):
        sheet_count += 1
        lines.append(f"工作表 {sheet_count}:")
        root = ElementTree.fromstring(workbook.read(name))
        for row in root.findall(".//m:sheetData/m:row", namespace):
            if row_count >= max_rows:
                break
            values: list[str] = []
            for cell in row.findall("m:c", namespace):
                value_node = cell.find("m:v", namespace)
                inline_node = cell.find("m:is", namespace)
                if value_node is None and inline_node is None:
                    values.append("")
                    continue
                value = _xml_text(inline_node) if inline_node is not None else (value_node.text or "")
                if cell.attrib.get("t") == "s":
                    try:
                        value = shared_strings[int(value)]
                    except (ValueError, IndexError):
                        pass
                values.append(value.strip())
            if any(values):
                row_count += 1
                lines.append(f"第 {row_count} 行：" + " | ".join(values))
        if row_count >= max_rows:
            lines.append("表格过长，已截断到解析上限。")
            break
    return "\n".join(lines), {"sheet_count": sheet_count, "row_count": row_count}


def _docx_to_text(data: bytes) -> tuple[str, dict[str, Any]]:
    try:
        document = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise LearningDocumentParseError("INVALID_DOCX", "无法读取 docx 文件结构。") from exc
    if "word/document.xml" not in document.namelist():
        raise LearningDocumentParseError("INVALID_DOCX", "docx 内没有正文 document.xml。")
    namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    root = ElementTree.fromstring(document.read("word/document.xml"))
    paragraphs = []
    for para in root.findall(".//w:p", namespace):
        text = "".join(node.text or "" for node in para.findall(".//w:t", namespace)).strip()
        if text:
            paragraphs.append(text)
    return "\n\n".join(paragraphs), {"paragraph_count": len(paragraphs)}


def _pdf_to_text(data: bytes) -> tuple[str, dict[str, Any]]:
    reader_cls = None
    try:
        from pypdf import PdfReader  # type: ignore

        reader_cls = PdfReader
    except Exception:
        try:
            from PyPDF2 import PdfReader  # type: ignore

            reader_cls = PdfReader
        except Exception as exc:
            raise LearningDocumentParseError(
                "PDF_PARSER_UNAVAILABLE",
                "当前环境缺少 PDF 解析库。请安装 pypdf，或通过 multipart 接口上传可复制文本版本。",
                status_code=503,
            ) from exc
    try:
        reader = reader_cls(io.BytesIO(data))
        page_texts = []
        for index, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                page_texts.append(f"第 {index} 页\n{text.strip()}")
        return "\n\n".join(page_texts), {"page_count": len(reader.pages)}
    except Exception as exc:  # noqa: BLE001
        raise LearningDocumentParseError("PDF_PARSE_FAILED", f"PDF 文本提取失败：{exc}") from exc


def _json_to_text(text: str) -> str:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text
    return json.dumps(parsed, ensure_ascii=False, indent=2)


def _image_to_learning_text(config: GatewayConfig, file_name: str, data: bytes, mime_type: str) -> str:
    if not _aliyun_settings(config, "multimodal"):
        raise LearningDocumentParseError(
            "IMAGE_TEXT_EXTRACTION_UNAVAILABLE",
            "图片资料需要配置 DASHSCOPE_API_KEY 或 PERSONAL_ASSISTANT_ALIYUN_API_KEY 后才能抽取文字和视觉内容。",
            status_code=503,
        )
    encoded = base64.b64encode(data).decode("ascii")
    data_url = f"data:{mime_type or 'image/png'};base64,{encoded}"
    request = FriendChatRequest(
        message="请提取这张学习图片里的所有可读文字、公式、图表含义和关键知识点，用中文分条输出，保留原始术语。",
        attachments=[ChatAttachmentRequest(kind="image", url=data_url, name=file_name, mime_type=mime_type)],
        agent_target="learning",
    )
    return _generate_multimodal_reply(config, request, request.attachments, [], [])


def _parse_learning_document_bytes(
    config: GatewayConfig,
    *,
    file_name: str,
    data: bytes,
    mime_type: str = "",
) -> ParsedLearningDocument:
    suffix = _file_suffix(file_name)
    mime = _guess_mime_type(file_name, mime_type)
    warnings: list[str] = []
    metadata: dict[str, Any] = {"suffix": suffix, "input_mime_type": mime_type or "", "detected_mime_type": mime}
    text = ""
    parser = "text"

    if mime == "application/pdf" or suffix == ".pdf" or data.startswith(b"%PDF"):
        text, extra = _pdf_to_text(data)
        parser = "pdf:pypdf"
        metadata.update(extra)
    elif suffix == ".xlsx" or mime in {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}:
        text, extra = _xlsx_to_text(data)
        parser = "xlsx:zip-xml"
        metadata.update(extra)
    elif suffix == ".docx" or mime in {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}:
        text, extra = _docx_to_text(data)
        parser = "docx:zip-xml"
        metadata.update(extra)
    elif mime.startswith("image/") or suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
        text = _image_to_learning_text(config, file_name, data, mime)
        parser = "image:aliyun-vl"
    else:
        decoded, encoding = _decode_text_bytes(data)
        metadata["encoding"] = encoding
        if suffix == ".json" or mime == "application/json":
            text = _json_to_text(decoded)
            parser = "json"
        elif suffix in {".csv", ".tsv"} or mime in {"text/csv", "text/tab-separated-values"}:
            delimiter = "\t" if suffix == ".tsv" or mime == "text/tab-separated-values" else None
            text = _delimited_table_to_text(decoded, delimiter=delimiter)
            parser = "table:delimited"
        elif suffix in {".html", ".htm"} or mime == "text/html":
            text = _strip_html_document(decoded)
            parser = "html"
        else:
            text = decoded
            parser = "text"

    text = _clean_document_text(text)
    if not text:
        raise LearningDocumentParseError("EMPTY_DOCUMENT", "文档没有可读取文本。")
    if _looks_like_binary_text(text):
        raise LearningDocumentParseError("UNREADABLE_DOCUMENT", "文档文本包含过多乱码或控制字符，已拒绝写入学习知识库。")
    return ParsedLearningDocument(text=text, parser=parser, mime_type=mime, warnings=warnings, metadata=metadata)


def _parse_learning_document_content(
    config: GatewayConfig,
    request: LearningDocumentIngestRequest,
) -> ParsedLearningDocument:
    content = request.content
    data_url = _data_url_parts(content) if request.content_encoding == "data_url" or content.startswith("data:") else None
    if data_url:
        mime, data = data_url
        return _parse_learning_document_bytes(config, file_name=request.file_name, data=data, mime_type=request.mime_type or mime)
    if request.content_encoding == "base64":
        try:
            data = base64.b64decode(content, validate=False)
        except Exception as exc:  # noqa: BLE001
            raise LearningDocumentParseError("INVALID_BASE64", f"base64 文档内容解析失败：{exc}") from exc
        return _parse_learning_document_bytes(config, file_name=request.file_name, data=data, mime_type=request.mime_type)

    mime = _guess_mime_type(request.file_name, request.mime_type)
    text = content
    parser = "text"
    if mime == "application/json" or _file_suffix(request.file_name) == ".json":
        text = _json_to_text(text)
        parser = "json"
    elif mime == "text/html" or _file_suffix(request.file_name) in {".html", ".htm"}:
        text = _strip_html_document(text)
        parser = "html"
    elif mime in {"text/csv", "text/tab-separated-values"} or _file_suffix(request.file_name) in {".csv", ".tsv"}:
        delimiter = "\t" if mime == "text/tab-separated-values" or _file_suffix(request.file_name) == ".tsv" else None
        text = _delimited_table_to_text(text, delimiter=delimiter)
        parser = "table:delimited"
    if _looks_like_binary_text(text):
        raise LearningDocumentParseError(
            "UNREADABLE_DOCUMENT",
            "这份文件不像可读文本。请使用 multipart 上传原始 PDF/表格/图片，或传入 base64/data URL。",
        )
    text = _clean_document_text(text)
    if not text:
        raise LearningDocumentParseError("EMPTY_DOCUMENT", "文档没有可读取文本。")
    return ParsedLearningDocument(
        text=text,
        parser=parser,
        mime_type=mime,
        warnings=[],
        metadata={"suffix": _file_suffix(request.file_name), "detected_mime_type": mime},
    )


def _heading_level(line: str) -> int | None:
    stripped = line.strip()
    if not stripped:
        return None
    markdown = re.match(r"^(#{1,6})\s+(.+)$", stripped)
    if markdown:
        return len(markdown.group(1))
    if re.match(r"^(第[一二三四五六七八九十百千万0-9]+[章节篇讲课]|[一二三四五六七八九十0-9]+[\.、]\s*)", stripped):
        return 2
    if len(stripped) <= 42 and not re.search(r"[。！？；;]$", stripped) and re.search(r"[\u4e00-\u9fffA-Za-z0-9]", stripped):
        return 3
    return None


def _clean_heading_title(line: str) -> str:
    stripped = line.strip().strip("#").strip()
    stripped = re.sub(r"^[一二三四五六七八九十0-9]+[\.、]\s*", "", stripped)
    return stripped[:80] or "未命名章节"


def _split_document_sections(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    char_pos = 0
    for line in lines:
        level = _heading_level(line)
        if level is not None:
            if current and current["lines"]:
                sections.append(current)
            current = {
                "id": new_id("section"),
                "index": len(sections) + 1,
                "title": _clean_heading_title(line),
                "level": level,
                "lines": [],
                "start_char": char_pos,
            }
        else:
            if current is None:
                current = {
                    "id": new_id("section"),
                    "index": 1,
                    "title": "正文",
                    "level": 1,
                    "lines": [],
                    "start_char": char_pos,
                }
            current["lines"].append(line)
        char_pos += len(line) + 1
    if current and current["lines"]:
        sections.append(current)

    if not sections:
        sections = [{"id": new_id("section"), "index": 1, "title": "正文", "level": 1, "lines": [text], "start_char": 0}]
    normalized = []
    for index, section in enumerate(sections, start=1):
        content = _clean_document_text("\n".join(section.pop("lines", [])))
        if not content:
            continue
        start_char = int(section.get("start_char", 0))
        normalized.append(
            {
                **section,
                "index": index,
                "content": content,
                "end_char": start_char + len(content),
                "summary": _short_summary(content, section.get("title", "正文")),
            }
        )
    return normalized or [{"id": new_id("section"), "index": 1, "title": "正文", "level": 1, "content": text, "start_char": 0, "end_char": len(text), "summary": _short_summary(text, "正文")}]


def _window_slices(text: str, chunk_size: int, overlap: int) -> list[tuple[int, int, str]]:
    text = _clean_document_text(text)
    if not text:
        return []
    if len(text) <= chunk_size:
        return [(0, len(text), text)]
    slices: list[tuple[int, int, str]] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            boundary = max(text.rfind("\n\n", start + max(120, chunk_size // 2), end), text.rfind("。", start + max(120, chunk_size // 2), end))
            if boundary > start:
                end = boundary + 1
        chunk_text = text[start:end].strip()
        if chunk_text:
            slices.append((start, end, chunk_text))
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return slices


def _chunk_document_text(content: str, chunk_size: int = 900, overlap: int = 120) -> list[dict[str, Any]]:
    text = _clean_document_text(content)
    if not text:
        return []
    sections = _split_document_sections(text)
    chunks: list[dict[str, Any]] = []
    doc_summary = _short_summary(text, "资料已进入学习知识库。")
    chunks.append(
        {
            "id": new_id("chunk"),
            "index": 1,
            "chunk_type": "document_summary",
            "content": doc_summary,
            "retrieval_text": f"文档概要：{doc_summary}",
            "tokens_estimate": max(1, len(doc_summary) // 2),
            "parent_id": None,
            "section_id": None,
            "section_title": "全文概要",
            "section_index": 0,
            "section_path": ["全文概要"],
            "char_start": 0,
            "char_end": min(len(text), len(doc_summary)),
            "summary": doc_summary,
        }
    )
    for section in sections:
        parent_id = section["id"]
        section_summary = section["summary"]
        chunks.append(
            {
                "id": new_id("chunk"),
                "index": len(chunks) + 1,
                "chunk_type": "section_summary",
                "content": section_summary,
                "retrieval_text": f"章节概要：{section['title']}\n{section_summary}",
                "tokens_estimate": max(1, len(section_summary) // 2),
                "parent_id": parent_id,
                "section_id": parent_id,
                "section_title": section["title"],
                "section_index": section["index"],
                "section_path": [section["title"]],
                "char_start": section["start_char"],
                "char_end": min(section["end_char"], section["start_char"] + len(section_summary)),
                "summary": section_summary,
                "child_chunk_ids": [],
            }
        )
        summary_chunk = chunks[-1]
        for local_index, (start, end, chunk_text) in enumerate(_window_slices(section["content"], chunk_size, overlap), start=1):
            chunk_id = new_id("chunk")
            summary_chunk.setdefault("child_chunk_ids", []).append(chunk_id)
            chunks.append(
                {
                    "id": chunk_id,
                    "index": len(chunks) + 1,
                    "local_index": local_index,
                    "chunk_type": "leaf",
                    "content": chunk_text,
                    "retrieval_text": f"章节：{section['title']}\n章节概要：{section_summary}\n片段：{chunk_text}",
                    "tokens_estimate": max(1, len(chunk_text) // 2),
                    "parent_id": parent_id,
                    "section_id": parent_id,
                    "section_title": section["title"],
                    "section_index": section["index"],
                    "section_path": [section["title"]],
                    "char_start": section["start_char"] + start,
                    "char_end": section["start_char"] + end,
                    "summary": section_summary,
                    "overlap_chars": overlap,
                }
            )
    leaf_indexes = [index for index, chunk in enumerate(chunks) if chunk.get("chunk_type") == "leaf"]
    for position, chunk_index in enumerate(leaf_indexes):
        chunk = chunks[chunk_index]
        chunk["prev_chunk_id"] = chunks[leaf_indexes[position - 1]]["id"] if position > 0 else None
        chunk["next_chunk_id"] = chunks[leaf_indexes[position + 1]]["id"] if position + 1 < len(leaf_indexes) else None
    for index, chunk in enumerate(chunks, start=1):
        chunk["index"] = index
    return chunks


def _sentence_candidates(text: str, limit: int = 8) -> list[str]:
    segments = [
        segment.strip(" \t-#*·:：0123456789.、")
        for segment in re.split(r"[。！？；;，,\n\r]+", text)
    ]
    picked: list[str] = []
    seen: set[str] = set()
    for segment in segments:
        if not (6 <= len(segment) <= 70):
            continue
        key = segment[:32]
        if key in seen:
            continue
        seen.add(key)
        picked.append(segment)
        if len(picked) >= limit:
            break
    return picked


def _short_summary(text: str, fallback: str) -> str:
    candidates = _sentence_candidates(text, 1)
    if candidates:
        return candidates[0][:120]
    return fallback[:120]


def _append_learning_memory(state: dict[str, Any], document: dict[str, Any], chunks: list[dict[str, Any]]) -> None:
    knowledge_memories = state.setdefault("knowledge_memories", {})
    learning_items = knowledge_memories.setdefault("学习", [])
    for chunk in reversed(chunks[:160]):
        metadata_keys = [
            "chunk_type",
            "parent_id",
            "section_id",
            "section_title",
            "section_index",
            "section_path",
            "summary",
            "prev_chunk_id",
            "next_chunk_id",
            "child_chunk_ids",
            "char_start",
            "char_end",
            "tokens_estimate",
            "overlap_chars",
        ]
        chunk_metadata = {key: chunk.get(key) for key in metadata_keys if key in chunk}
        learning_items.insert(
            0,
            {
                "node_id": f"kb_{document['id']}_{chunk['index']}",
                "title": f"{document['name']} · 片段 {chunk['index']}",
                "content": chunk["content"][:1600],
                "scene": "education",
                "status": "active",
                "confidence": 0.78,
                "source_document_id": document["id"],
                "source_file_name": document["file_name"],
                "parser": document.get("parser"),
                "chunk_index": chunk["index"],
                "chunk_id": chunk["id"],
                "metadata": chunk_metadata,
            },
        )
    knowledge_memories["学习"] = learning_items[:240]


def _text_terms(text: str) -> set[str]:
    lowered = text.lower()
    terms = set(re.findall(r"[a-z0-9_]{2,}", lowered))
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    terms.update(cjk)
    terms.update("".join(pair) for pair in zip(cjk, cjk[1:]))
    return {term for term in terms if term}


def _lexical_match_score(query: str, text: str) -> float:
    query_terms = _text_terms(query)
    text_terms = _text_terms(text)
    if not query_terms or not text_terms:
        return 0.0
    overlap = len(query_terms & text_terms)
    containment = 1.0 if query.strip() and query.strip().lower() in text.lower() else 0.0
    return min(1.0, overlap / max(3, len(query_terms)) + containment * 0.25)


def _learning_knowledge_items(state: dict[str, Any]) -> list[dict[str, Any]]:
    items = state.get("knowledge_memories", {}).get("学习", [])
    return [item for item in items if isinstance(item, dict)]


def _search_learning_knowledge_items(
    state: dict[str, Any],
    query: str,
    *,
    top_k: int = 8,
    include_neighbors: bool = True,
) -> list[dict[str, Any]]:
    items = _learning_knowledge_items(state)
    by_chunk_id = {str(item.get("chunk_id") or item.get("metadata", {}).get("chunk_id")): item for item in items}
    scored: list[tuple[float, dict[str, Any]]] = []
    for item in items:
        metadata = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
        text = "\n".join(
            [
                str(item.get("title", "")),
                str(item.get("content", "")),
                str(metadata.get("section_title", "")),
                str(metadata.get("summary", "")),
            ]
        )
        score = _lexical_match_score(query, text)
        if score <= 0:
            continue
        scored.append((score + float(item.get("confidence", 0.0)) * 0.08, item))
    scored.sort(key=lambda row: row[0], reverse=True)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for score, item in scored[:top_k]:
        chunk_id = str(item.get("chunk_id") or "")
        metadata = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
        result = {
            **item,
            "score": round(score, 4),
            "reason": "learning_knowledge_local_match",
            "neighbors": [],
        }
        if include_neighbors:
            for neighbor_key in ("prev_chunk_id", "next_chunk_id"):
                neighbor_id = metadata.get(neighbor_key)
                neighbor = by_chunk_id.get(str(neighbor_id)) if neighbor_id else None
                if neighbor:
                    result["neighbors"].append(
                        {
                            "chunk_id": neighbor.get("chunk_id"),
                            "title": neighbor.get("title"),
                            "content": neighbor.get("content", "")[:500],
                            "relation": neighbor_key,
                        }
                    )
        if chunk_id and chunk_id in seen:
            continue
        seen.add(chunk_id)
        results.append(result)
    return results


def _upsert_learning_asset(workspace: dict[str, Any], asset: dict[str, str]) -> None:
    assets = [item for item in workspace.setdefault("assets", []) if item.get("title") != asset["title"]]
    workspace["assets"] = [asset, *assets][:12]


def _add_document_to_mindmap(workspace: dict[str, Any], document: dict[str, Any], concepts: list[str]) -> None:
    root_nodes = workspace.setdefault("mindmap", _default_learning_workspace()["mindmap"])
    if not root_nodes:
        root_nodes.append(_default_learning_workspace()["mindmap"][0])
    root = root_nodes[0]
    children = root.setdefault("children", [])
    children = [child for child in children if child.get("id") != f"map_{document['id']}"]
    children.append(
        {
            "id": f"map_{document['id']}",
            "title": document["name"][:22],
            "detail": document["summary"],
            "progress": 10,
            "children": [
                {
                    "id": f"map_{document['id']}_{index}",
                    "title": concept[:18],
                    "detail": concept,
                    "progress": 0,
                    "children": [],
                }
                for index, concept in enumerate(concepts[:5], start=1)
            ],
        }
    )
    root["children"] = children[-10:]
    root["progress"] = min(100, int(root.get("progress", 0)) + 3)


def _add_cards_and_exercises(workspace: dict[str, Any], document: dict[str, Any], concepts: list[str]) -> None:
    cards = workspace.setdefault("flashcards", [])
    exercises = workspace.setdefault("exercises", [])
    for index, concept in enumerate(concepts[:5], start=1):
        card_id = f"card_{document['id']}_{index}"
        exercise_id = f"ex_{document['id']}_{index}"
        cards.insert(
            0,
            {
                "id": card_id,
                "front": f"《{document['name']}》关键点 {index} 是什么？",
                "back": concept,
                "source": document["name"],
                "mastery": 0,
            },
        )
        exercises.insert(
            0,
            {
                "id": exercise_id,
                "question": f"请用自己的话解释：{concept[:48]}",
                "answer": concept,
                "explanation": "好的答案要能复述核心概念，并说明它在实际场景里的用途。",
                "source": document["name"],
                "last_score": None,
                "last_answer": "",
            },
        )
    workspace["flashcards"] = cards[:24]
    workspace["exercises"] = exercises[:18]


def _learning_chunk_memory_content(document: dict[str, Any], chunk: dict[str, Any]) -> str:
    prefix = [
        f"学习资料《{document['name']}》",
        f"chunk_type={chunk.get('chunk_type')}",
        f"section={chunk.get('section_title') or '全文'}",
    ]
    if chunk.get("summary"):
        prefix.append(f"summary={chunk['summary']}")
    return "\n".join([*prefix, "", chunk.get("retrieval_text") or chunk.get("content", "")])


def _ingest_learning_document_chunks(
    config: GatewayConfig,
    *,
    tenant_id: str,
    user_id: str,
    document: dict[str, Any],
    chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    write_limit = max(0, LEARNING_DOCUMENT_MEMORY_WRITE_LIMIT)
    statuses: list[str] = []
    written = 0
    for chunk in chunks[:write_limit]:
        metadata = {
            "category": "learning_document_chunk",
            "agent": "learning_agent",
            "source": "learning_upload",
            "document_id": document["id"],
            "document_name": document["name"],
            "file_name": document["file_name"],
            "parser": document.get("parser"),
            "chunk_id": chunk["id"],
            "chunk_index": chunk["index"],
            "chunk_type": chunk.get("chunk_type"),
            "parent_id": chunk.get("parent_id"),
            "section_id": chunk.get("section_id"),
            "section_title": chunk.get("section_title"),
            "section_index": chunk.get("section_index"),
            "section_path": chunk.get("section_path", []),
            "prev_chunk_id": chunk.get("prev_chunk_id"),
            "next_chunk_id": chunk.get("next_chunk_id"),
            "child_chunk_ids": chunk.get("child_chunk_ids", []),
            "char_start": chunk.get("char_start"),
            "char_end": chunk.get("char_end"),
            "tokens_estimate": chunk.get("tokens_estimate"),
            "overlap_chars": chunk.get("overlap_chars"),
            "rag_strategy": document.get("rag_strategy"),
            "subject_type": "user",
            "subject_id": user_id,
            "scope": "private",
            "function": "knowledge_chunk",
            "layer": "F",
        }
        status = _ingest_memory(
            config,
            tenant_id,
            user_id,
            "education",
            _learning_chunk_memory_content(document, chunk),
            metadata,
        )
        statuses.append(status)
        if status == "succeeded":
            written += 1
    if not chunks:
        overall = "no_chunks"
    elif not statuses:
        overall = "skipped"
    elif any(status == "succeeded" for status in statuses):
        overall = "succeeded"
    elif all(status == "failed" for status in statuses):
        overall = "failed"
    else:
        overall = "partial"
    return {
        "status": overall,
        "attempted": len(statuses),
        "written": written,
        "limit": write_limit,
        "skipped": max(0, len(chunks) - len(statuses)),
    }


def _store_learning_document(
    config: GatewayConfig,
    *,
    tenant_id: str,
    user_id: str,
    file_name: str,
    mime_type: str,
    size: int,
    parsed: ParsedLearningDocument,
    chunk_size: int,
    overlap: int,
) -> dict[str, Any]:
    state = _load_profile_state(config)
    workspace = _learning_workspace(state)
    chunks = _chunk_document_text(parsed.text, chunk_size=chunk_size, overlap=overlap)
    if not chunks:
        raise LearningDocumentParseError("EMPTY_DOCUMENT", "文档没有可读取文本。")
    display_name = Path(file_name).stem or file_name
    summary = _short_summary(parsed.text, f"{display_name} 已完成切块并进入学习知识库。")
    section_count = len({chunk.get("section_id") for chunk in chunks if chunk.get("section_id")})
    rag_strategy = {
        "version": "learning_rag_v2",
        "chunk_size": chunk_size,
        "overlap": overlap,
        "splitting": ["document_summary", "heading_sections", "section_summary", "sliding_window"],
        "indexing": ["parent_child", "prev_next_neighbors", "metadata_filters", "memory_vector_projection"],
    }
    document = {
        "id": new_id("doc"),
        "name": display_name[:80],
        "file_name": file_name,
        "mime_type": parsed.mime_type or mime_type,
        "size": size,
        "uploaded_at": utc_now().isoformat(),
        "status": "ready",
        "parser": parsed.parser,
        "chunk_count": len(chunks),
        "section_count": section_count,
        "knowledge_count": len(chunks),
        "summary": summary,
        "parse_warnings": parsed.warnings,
        "rag_strategy": rag_strategy,
        "metadata": parsed.metadata,
    }
    for chunk in chunks:
        chunk["document_id"] = document["id"]
        chunk["document_name"] = document["name"]
        chunk["source_file_name"] = file_name

    workspace.setdefault("documents", []).insert(0, document)
    workspace["documents"] = workspace["documents"][:12]
    concepts = [
        chunk["content"]
        for chunk in chunks
        if chunk.get("chunk_type") == "section_summary" and chunk.get("content")
    ][:8]
    concepts = concepts or _sentence_candidates(parsed.text, 8) or [summary]
    _append_learning_memory(state, document, chunks)
    _add_document_to_mindmap(workspace, document, concepts)
    _add_cards_and_exercises(workspace, document, concepts)
    workspace["current_lesson"] = {
        "id": f"lesson_{document['id']}",
        "title": f"精读《{document['name']}》",
        "subtitle": summary,
        "duration_minutes": min(90, max(18, len(chunks) * 4)),
        "cases": min(5, len(concepts)),
        "practice_count": min(5, len(concepts)),
    }
    workspace.setdefault("plan", []).insert(
        0,
        {
            "id": new_id("plan"),
            "time": "现在",
            "title": f"精读《{document['name']}》",
            "detail": f"后端已切成 {len(chunks)} 个 RAG 片段，按章节、概要、父子索引和滑动重叠组织。",
            "status": "next",
        },
    )
    workspace["plan"] = workspace["plan"][:16]
    workspace["last_summary"] = f"已读取《{document['name']}》：{summary}"
    workspace["progress_percent"] = min(100, int(workspace.get("progress_percent", 0)) + 2)
    _upsert_learning_asset(
        workspace,
        {
            "title": f"《{document['name']}》学习包",
            "type": "document",
            "meta": f"{len(chunks)} 个 RAG 片段 · {section_count} 个章节 · {len(concepts)} 张卡片/练习",
        },
    )
    state["learning_workspace"] = workspace
    _save_profile_state(config, state)
    memory_projection = _ingest_learning_document_chunks(
        config,
        tenant_id=tenant_id,
        user_id=user_id,
        document=document,
        chunks=chunks,
    )
    return {
        "workspace": workspace,
        "document": document,
        "chunks": chunks,
        "memory_projection": memory_projection,
        "memory_write_status": memory_projection["status"],
    }


def _advance_learning_plan(workspace: dict[str, Any], summary: str) -> None:
    plan = workspace.setdefault("plan", [])
    has_next = False
    for item in plan:
        if item.get("status") == "next" and not has_next:
            item["status"] = "done"
            has_next = True
        elif has_next and item.get("status") == "planned":
            item["status"] = "next"
            has_next = False
            break
    if not any(item.get("status") == "next" for item in plan):
        plan.append(
            {
                "id": new_id("plan"),
                "time": "明天",
                "title": "从总结进入下一轮练习",
                "detail": summary[:160],
                "status": "next",
            }
        )


def _score_learning_answer(answer: str, expected: str) -> tuple[int, bool, list[str]]:
    answer_text = answer.strip().lower()
    expected_text = expected.strip().lower()
    expected_terms = [
        term
        for term in re.split(r"[\s,，。；;、]+", expected_text)
        if len(term) >= 2
    ][:12]
    hits = sum(1 for term in expected_terms if term and term in answer_text)
    base = 45 if len(answer_text) >= 18 else 25
    score = min(100, base + hits * 11)
    if expected_text[:24] and expected_text[:24] in answer_text:
        score = max(score, 92)
    feedback = []
    if score >= 85:
        feedback.append("概念复述完整，能抓住核心判断点。")
    elif score >= 70:
        feedback.append("方向正确，但还可以补上更多条件或应用场景。")
    else:
        feedback.append("这题需要回到卡片复习，尤其是定义、条件和反例。")
    missing = [term for term in expected_terms if term not in answer_text][:4]
    if missing:
        feedback.append(f"建议补充关键词：{'、'.join(missing)}。")
    return score, score >= 70, feedback


def _diary_time_label() -> str:
    return f"今天 · {utc_now().astimezone().strftime('%H:%M')}"


def _today_key() -> str:
    return utc_now().astimezone().strftime("%Y-%m-%d")


def _recent_turns(history: list[ChatTurnRequest], limit: int) -> list[dict[str, str]]:
    return [turn.model_dump() for turn in history[-limit:]]


def _stable_memory_digest(state: dict[str, Any], limit: int = 8) -> list[dict[str, str]]:
    digest: list[dict[str, str]] = []
    for folder_name, items in state.get("knowledge_memories", {}).items():
        if not isinstance(items, list):
            continue
        for item in items:
            digest.append(
                {
                    "folder": str(folder_name),
                    "title": str(item.get("title", "记忆")),
                    "content": str(item.get("content", ""))[:180],
                }
            )
            if len(digest) >= limit:
                return digest
    return digest


def _mode_instruction(chat_mode: str) -> str:
    return {
        "butler": "管家模式：主动、稳妥、提前提醒风险和下一步。",
        "friend": "朋友模式：自然、真诚、先理解感受，再一起把事情想清楚。",
        "assistant": "助手模式：简洁、结构化、直接给出可执行步骤。",
        "digital_twin": "数字分身模式：尽量沿用用户的判断框架和表达风格，帮助用户代为思考。",
    }.get(chat_mode, "朋友模式：自然、真诚、先理解感受，再一起把事情想清楚。")


def _response_instruction(response_mode: str, allow_web_search: bool) -> str:
    if response_mode == "deep_think":
        return "深度思考：先拆解目标、约束和风险，再给结论与行动方案。"
    if response_mode == "web_search" or allow_web_search:
        return "联网搜索：需要外部事实时先标记检索意图，优先给可核验结论；当前网关以搜索任务方式转交。"
    return "快速：优先短答、抓重点，必要时给 1-3 个下一步。"


def _local_friend_reply(request: FriendChatRequest, memory_sources: list[dict[str, Any]]) -> str:
    memory_hint = ""
    if memory_sources:
        anchors = "；".join(str(item.get("content", "")) for item in memory_sources[:2] if item.get("content"))
        if anchors:
            memory_hint = f"我记得一些相关背景：{anchors}\n\n"
    if request.response_mode == "deep_think":
        return (
            memory_hint
            + f"我先把「{request.message}」拆开看：你真正要的不是一句泛泛回答，而是判断方向、风险和下一步。\n\n"
            + "我的建议是先确认目标，再把它压成一个今天能验证的小动作。这样既能保留长期判断，也不会让事情停在概念层。"
        )
    if request.response_mode == "web_search" or request.allow_web_search:
        return (
            memory_hint
            + f"这件事可能需要外部事实支撑。关于「{request.message}」，我先给出当前可判断的部分；"
            + "涉及最新价格、政策、新闻或资料时，需要接入联网检索后再下结论。"
        )
    return (
        memory_hint
        + f"我明白。关于「{request.message}」，先抓最重要的一点：把它变成一个可执行的小步骤，比继续扩展想法更有价值。\n\n"
        + "你可以先告诉我想要的结果形态，我再帮你拆成今天能做的版本。"
    )


def _prepare_friend_turn(config: GatewayConfig, request: FriendChatRequest) -> dict[str, Any]:
    _maybe_roll_daily_diary(config, request.tenant_id, request.user_id)
    preferences = _load_preferences(config)
    state = _load_profile_state(config)
    recall = _recall_memory(config, request.tenant_id, request.user_id, "generic_assistant", request.message)
    context = _build_chat_context(state, preferences, request, recall)
    return {
        "preferences": preferences,
        "state": state,
        "recall": recall,
        "context": context,
        "trace_id": new_id("trace"),
        "agent_actions": _agent_actions_for(request),
    }


def _ingest_chat_user_message(config: GatewayConfig, request: FriendChatRequest, trace_id: str) -> tuple[list[dict[str, Any]], str]:
    if not request.allow_memory_write:
        return [], "paused"
    try:
        body = _request_json(
            "POST",
            _memory_url(config, "/v1/events/ingest"),
            json={
                "tenant_id": request.tenant_id,
                "user_id": request.user_id,
                "scene": "generic_assistant",
                "source_type": "user_dialogue",
                "source_event_id": f"chat:{request.session_id}:{trace_id}:user",
                "content": request.message,
                "metadata": {"session_id": request.session_id, "source": "friend_chat"},
                "trace_id": trace_id,
                "write": True,
            },
        )
        nodes = body.get("nodes") or []
        return nodes, "succeeded" if nodes else "no_candidate"
    except UpstreamUnavailable:
        return [], "failed"


def _build_chat_context(
    state: dict[str, Any],
    preferences: list[dict[str, Any]],
    request: FriendChatRequest,
    recall: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stable_prefix = {
        "cache_policy": {
            "name": "stable-prefix-context-cache",
            "principle": "把稳定的画像、规则和长期记忆摘要放在上下文前缀；把最近轮次、本轮输入和检索结果放在动态尾部，提升前缀缓存命中。",
        },
        "user_profile": state.get("user", DEFAULT_PROFILE_STATE["user"]),
        "rules": state.get("rules", DEFAULT_PROFILE_STATE["rules"]),
        "preferences": [
            {"key": item.get("key"), "enabled": item.get("enabled")}
            for item in preferences
        ],
        "long_term_memory_digest": _stable_memory_digest(state),
        "daily_plan": state.get("daily_plan", DEFAULT_PROFILE_STATE["daily_plan"]),
    }
    dynamic_tail = {
        "conversation_summary": request.conversation_summary,
        "recent_turns": _recent_turns(request.conversation_history, request.recent_turns),
        "short_term_memory": {
            "session_id": request.session_id,
            "latest_user_message": request.message,
            "agent_target": request.agent_target,
            "response_mode": request.response_mode,
        },
        "recalled_long_term_memory": (recall or {}).get("items", []),
        "mode_instruction": _mode_instruction(request.chat_mode),
        "response_instruction": _response_instruction(request.response_mode, request.allow_web_search),
    }
    return {
        "agent": "friend_agent",
        "product": "personal_ai_os",
        "cache_hint": "stable-memory-context",
        "stable_prefix": stable_prefix,
        "dynamic_tail": dynamic_tail,
    }


def _context_strategy(context: dict[str, Any]) -> dict[str, Any]:
    stable_prefix = context.get("stable_prefix", {})
    dynamic_tail = context.get("dynamic_tail", {})
    return {
        "stable_prefix_sections": list(stable_prefix.keys()),
        "dynamic_tail_sections": list(dynamic_tail.keys()),
        "recent_turns": len(dynamic_tail.get("recent_turns", [])),
        "cache_hint": context.get("cache_hint"),
    }


def _append_chat_session(
    config: GatewayConfig,
    request: FriendChatRequest,
    reply: str,
    trace_id: str,
) -> None:
    state = _load_profile_state(config)
    sessions = state.setdefault("chat_sessions", {})
    session = sessions.setdefault(
        request.session_id,
        {
            "id": request.session_id,
            "title": request.message.strip()[:28] or "新的对话",
            "summary": request.conversation_summary,
            "messages": [],
            "updated_at": utc_now().isoformat(),
        },
    )
    if not session.get("title") or session.get("title") == "新的对话":
        session["title"] = request.message.strip()[:28] or "新的对话"
    session["summary"] = request.conversation_summary or session.get("summary", "")
    session.setdefault("messages", []).extend(
        [
            {"role": "user", "content": request.message, "time": utc_now().isoformat(), "trace_id": trace_id},
            {"role": "ai", "content": reply, "time": utc_now().isoformat(), "trace_id": trace_id},
        ]
    )
    session["messages"] = session["messages"][-80:]
    session["updated_at"] = utc_now().isoformat()
    _save_profile_state(config, state)


def _maybe_roll_daily_diary(config: GatewayConfig, tenant_id: str, user_id: str) -> bool:
    state = _load_profile_state(config)
    schedule = state.get("diary_schedule", DEFAULT_PROFILE_STATE["diary_schedule"])
    if not schedule.get("enabled", True):
        return False
    now = utc_now().astimezone()
    today = now.strftime("%Y-%m-%d")
    if schedule.get("last_run_date") == today or now.strftime("%H:%M") < str(schedule.get("time", "22:30")):
        return False
    messages: list[dict[str, Any]] = []
    for session in state.get("chat_sessions", {}).values():
        for message in session.get("messages", []):
            if str(message.get("time", "")).startswith(today):
                messages.append(message)
    if not messages:
        return False
    user_points = [message["content"] for message in messages if message.get("role") == "user"][-5:]
    ai_points = [message["content"] for message in messages if message.get("role") == "ai"][-3:]
    summary = "；".join(item[:60] for item in user_points) or "今天的对话已经整理完成。"
    entry = {
        "id": new_id("diary"),
        "title": f"{now.strftime('%m 月 %d 日')}的知伴整理",
        "time": _diary_time_label(),
        "summary": summary[:220],
        "content": "今天的重要输入：\n" + "\n".join(f"- {item[:160]}" for item in user_points + ai_points),
        "tags": ["自动整理", "每日复盘"],
        "messages": [
            {"role": "user", "content": item[:800]} for item in user_points[-3:]
        ],
    }
    state.setdefault("diary", []).insert(0, entry)
    state["diary_schedule"] = {**schedule, "last_run_date": today}
    _save_profile_state(config, state)
    _ingest_memory(
        config,
        tenant_id,
        user_id,
        "generic_assistant",
        f"每日知伴整理：{entry['summary']}",
        {"category": "daily_diary", "source": "auto_rollup", "diary_id": entry["id"]},
    )
    return True


def _agent_actions_for(request: FriendChatRequest) -> list[dict[str, str]]:
    target_map = {
        "friend": ("知伴对话", "继续在当前会话中回应，并写入可控记忆候选。", "friend"),
        "work": ("工作智能体", "把指令转成工作草稿、项目推进或沟通建议。", "work"),
        "learning": ("学习智能体", "把问题转成讲解、笔记、计划或测验。", "learning"),
        "commerce": ("电商智能体", "把需求转成交互式选品、比价和订单草稿任务。", "commerce"),
        "profile": ("我的智能体", "把内容转入画像、日记、计划或记忆管理。", "profile"),
    }
    name, detail, route = target_map.get(request.agent_target, target_map["friend"])
    return [{"target": name, "detail": detail, "route": route, "status": "ready"}]


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _stream_text(text: str):
    chunk = ""
    for char in text:
        chunk += char
        if len(chunk) >= 6 or char in "\n。！？；，":
            yield chunk
            chunk = ""
            await asyncio.sleep(0.015)
    if chunk:
        yield chunk


def _generate_work_output(request: WorkGenerateRequest, memory_sources: list[dict[str, Any]]) -> dict[str, Any]:
    memory_hint = "；".join(source["content"] for source in memory_sources[:2]) or "偏好自然、清晰、有结论的表达"
    if request.task_type == "report":
        draft = (
            "本周进展：\n"
            f"1. 围绕「{request.context}」完成关键材料整理和风险拆解。\n"
            "2. 当前阻塞主要集中在信息确认、责任边界和交付节奏。\n"
            "3. 下周建议先锁定优先级，再推进可验收的小版本。\n\n"
            "需要支持：请确认优先级是否以用户可见价值为第一顺位。"
        )
        reasons = ["汇报结构采用进展、风险、下一步、支持请求", "结论前置，方便上级快速判断"]
    elif request.task_type == "task_plan":
        draft = (
            f"任务拆解：{request.context}\n"
            "01 明确目标和验收标准\n"
            "02 列出依赖材料和责任人\n"
            "03 做第一版可验证产物\n"
            "04 收集反馈并修正风险\n"
            "05 固化流程和复盘记录"
        )
        reasons = ["先拆验收，再拆动作", "每一步都保留可检查结果"]
    elif request.task_type == "advice":
        draft = (
            f"沟通建议：面对「{request.counterpart}」时，建议先给结论，再解释取舍。\n"
            "可以表达为：我倾向于先推进低风险版本，同时保留第二方案。这样既不阻塞进度，也能控制后续返工。"
        )
        reasons = ["降低语气冲突", "把不同意见转成可选择方案"]
    elif request.task_type == "meeting":
        draft = (
            "会议纪要：\n"
            f"主题：{request.context}\n"
            "共识：先完成当前版本闭环，再追加复杂能力。\n"
            "待确认：接口边界、时间节点、验收样例。\n"
            "下一步：今天内给出负责人和检查点。"
        )
        reasons = ["纪要聚焦共识、待确认和下一步", "避免把讨论内容写成流水账"]
    else:
        draft = (
            f"{request.counterpart}，我理解这个事情的重点是「{request.context}」。\n\n"
            "我的建议是先按当前结论推进一版，同时把可能影响结果的风险列出来。"
            "如果你这边认可，我今天先把第一版整理出来，再同步给你确认。"
        )
        reasons = ["语气保持协作，不抢结论", "保留明确行动和确认节点"]
    return {
        "draft": draft,
        "copy_version": draft.replace("\n\n", "\n"),
        "reasons": [*reasons, f"已参考工作记忆：{memory_hint}"],
        "risks": ["如涉及敏感公司信息，默认不写入长期记忆", "发送前建议核对事实、数字和责任人"],
    }


def _generate_learning_output(request: LearningAskRequest, memory_sources: list[dict[str, Any]]) -> dict[str, Any]:
    source_title = "上传材料片段" if request.material else "当前学习路径"
    material_excerpt = (request.material or "暂无外部材料，基于学习目标和通用知识生成。").strip()[:220]
    if request.output_mode == "notes":
        answer = (
            f"结构化笔记：{request.topic}\n"
            "一、核心概念：Agent 适合处理路径不完全固定、需要工具调用和反馈修正的任务。\n"
            "二、判断维度：不确定性、外部执行、评估反馈、成本边界。\n"
            "三、易错点：不要把定时脚本、固定复制流程包装成 Agent。\n"
            "四、复习问题：这个任务是否需要根据中间结果改变下一步？"
        )
    elif request.output_mode == "mindmap":
        answer = (
            "mindmap\n"
            "  root((Agent 产品判断框架))\n"
            "    不确定性\n"
            "      任务路径是否固定\n"
            "    工具调用\n"
            "      是否需要外部执行\n"
            "    反馈闭环\n"
            "      结果能否持续评估\n"
            "    成本边界\n"
            "      延迟、Token 与风险"
        )
    elif request.output_mode == "plan":
        answer = (
            f"学习计划：{request.topic}\n"
            "第 1 阶段：建立概念边界和反例。\n"
            "第 2 阶段：阅读 3 个案例并标注决策理由。\n"
            "第 3 阶段：把自己的项目改写成 Agent/工作流对照表。\n"
            "第 4 阶段：用测验暴露薄弱点并复盘。"
        )
    elif request.output_mode == "quiz":
        answer = (
            "快速测验：哪个场景更适合 Agent？\n"
            "A. 每天固定时间发送同一份日报\n"
            "B. 根据客户反馈自主调查原因并提出解决建议\n"
            "C. 把表格 A 的固定列复制到表格 B\n"
            "推荐答案：B。因为它需要理解反馈、选择工具、形成判断并可被后续结果校正。"
        )
    else:
        answer = (
            f"我的判断：{request.question}\n\n"
            "如果任务的路径固定、输入输出稳定，用传统工作流更合适；如果任务需要根据上下文做判断、调用工具、"
            "并根据反馈调整下一步，就更接近 Agent 场景。\n\n"
            f"材料依据：{material_excerpt}"
        )
    return {
        "answer": answer,
        "sources": [
            {"title": source_title, "excerpt": material_excerpt, "score": 0.86},
            *[
                {"title": source["title"], "excerpt": source["content"], "score": source.get("confidence", 0.7)}
                for source in memory_sources[:2]
            ],
        ],
        "next_steps": ["整理成卡片复习", "生成 Mermaid 思维导图", "加入本周学习计划"],
    }


def _profile_from_memories(
    memories: list[dict[str, Any]],
    preferences: list[dict[str, Any]],
    state: dict[str, Any],
) -> dict[str, Any]:
    active = [memory for memory in memories if memory.get("status") != "deleted"]
    work = [memory for memory in active if "工作" in memory.get("content", "") or memory.get("scene") == "work"]
    learning = [memory for memory in active if memory.get("scene") == "education" or "学习" in memory.get("content", "")]
    commerce = [memory for memory in active if memory.get("scene") == "ecommerce" or "预算" in memory.get("content", "")]
    seeded_memories = state.get("knowledge_memories", {})
    seeded_count = sum(len(items) for items in seeded_memories.values() if isinstance(items, list))
    learning_workspace = _learning_workspace(state)
    folders = []
    for folder in state.get("knowledge_base", []):
        folder_copy = dict(folder)
        folder_copy["count"] = max(int(folder_copy.get("count", 0)), len(seeded_memories.get(folder_copy.get("name"), [])))
        folders.append(folder_copy)
    return {
        "user": state.get("user", DEFAULT_PROFILE_STATE["user"]),
        "stats": {
            "memory_count": max(len(active), seeded_count, 1),
            "milestones": max(len(state.get("diary", [])), 1),
            "profile_score": round(
                sum(item.get("value", 0) for item in state.get("persona", [])) / max(len(state.get("persona", [])), 1)
            ),
            "work_rules": len(work) or 4,
            "learning_assets": max(len(learning), len(learning_workspace.get("assets", [])), 1),
            "commerce_memories": len(commerce) or 37,
        },
        "persona": state.get("persona", DEFAULT_PROFILE_STATE["persona"]),
        "rules": state.get("rules", DEFAULT_PROFILE_STATE["rules"]),
        "diary": state.get("diary", DEFAULT_PROFILE_STATE["diary"]),
        "knowledge_base": folders,
        "preferences": preferences,
        "daily_plan": state.get("daily_plan", DEFAULT_PROFILE_STATE["daily_plan"]),
        "diary_schedule": state.get("diary_schedule", DEFAULT_PROFILE_STATE["diary_schedule"]),
    }


def _run_target_agent(
    config: GatewayConfig,
    request: FriendChatRequest,
    memory_sources: list[dict[str, Any]],
) -> tuple[str, str]:
    if request.agent_target == "work":
        work_request = WorkGenerateRequest(
            tenant_id=request.tenant_id,
            user_id=request.user_id,
            task_type="advice" if request.response_mode == "deep_think" else "reply",
            context=request.message,
            counterpart="来自知伴聊天框",
            tone=_mode_instruction(request.chat_mode),
            material="",
            allow_memory_write=request.allow_memory_write,
        )
        output = _generate_work_output(work_request, memory_sources)
        status = "paused"
        if request.allow_memory_write:
            status = _ingest_memory(
                config,
                request.tenant_id,
                request.user_id,
                "generic_assistant",
                f"用户在知伴聊天框调度工作智能体：{request.message}",
                {"category": "agent_dispatch", "agent": "work_agent", "source": "friend_chat"},
            )
        return f"我已把这条指令交给工作智能体。\n\n{output['draft']}", status
    if request.agent_target == "learning":
        learning_request = LearningAskRequest(
            tenant_id=request.tenant_id,
            user_id=request.user_id,
            topic="知伴聊天框调度",
            question=request.message,
            material="",
            output_mode="plan" if request.response_mode == "deep_think" else "qa",
            allow_memory_write=request.allow_memory_write,
        )
        output = _generate_learning_output(learning_request, memory_sources)
        status = "paused"
        if request.allow_memory_write:
            status = _ingest_memory(
                config,
                request.tenant_id,
                request.user_id,
                "education",
                f"用户在知伴聊天框调度学习智能体：{request.message}",
                {"category": "agent_dispatch", "agent": "learning_agent", "source": "friend_chat"},
            )
        return f"学习智能体已接手。\n\n{output['answer']}", status
    if request.agent_target == "commerce":
        try:
            body = _request_json(
                "POST",
                _commerce_url(config, "/v1/recommendations"),
                json={
                    "text": request.message,
                    "tenant_id": "demo",
                    "subject_id": "buyer:001",
                    "city": "dongguan",
                },
            )
            summary = body.get("summary", "已完成个性化推荐。")
            products = body.get("recommendations") or FALLBACK_PRODUCTS
        except UpstreamUnavailable:
            summary = "电商集群暂不可用，我先用本地商品流生成可操作方案。"
            products = FALLBACK_PRODUCTS
        picks = "\n".join(f"- {item['title']}：{item['price']} 元，{'; '.join(item.get('reasons', [])[:2])}" for item in products[:3])
        status = "paused"
        if request.allow_memory_write:
            status = _ingest_memory(
                config,
                request.tenant_id,
                request.user_id,
                "ecommerce",
                f"用户在知伴聊天框调度电商智能体：{request.message}",
                {"category": "agent_dispatch", "agent": "commerce_agent", "source": "friend_chat"},
            )
        return f"电商智能体已开始处理。\n\n{summary}\n{picks}", status
    if request.agent_target == "profile":
        status = "paused"
        if request.allow_memory_write:
            status = _ingest_memory(
                config,
                request.tenant_id,
                request.user_id,
                "generic_assistant",
                f"用户要求我的智能体更新个人档案或计划：{request.message}",
                {"category": "profile_agent", "agent": "profile_agent", "source": "friend_chat"},
            )
        return (
            "我的智能体已接到这条指令。我会优先判断它应该进入画像、长期记忆、日记还是今日计划；"
            "如果涉及隐私或重要规则，会等你确认后再沉淀。\n\n"
            f"本次待处理内容：{request.message}"
        ), status
    return "", "paused"


def _run_multimodal_friend_chat(config: GatewayConfig, request: FriendChatRequest, *, prefer_llm: bool = True) -> dict[str, Any]:
    audio_attachments = _audio_attachments(request)
    visual_attachments = _visual_attachments(request)
    transcripts: list[dict[str, Any]] = []
    for attachment in audio_attachments:
        transcript = _transcribe_audio_attachment(config, attachment)
        transcripts.append({"attachment": attachment, **transcript})

    transcript_text = "\n".join(
        f"{_attachment_label(item['attachment'])}: {item['text']}"
        for item in transcripts
        if item.get("text")
    ).strip()
    message_parts = [request.message.strip()]
    if transcript_text:
        message_parts.append(f"Audio transcript:\n{transcript_text}")
    if request.attachments:
        names = ", ".join(_attachment_label(attachment) for attachment in request.attachments)
        message_parts.append(f"Attachments: {names}")
    augmented_message = "\n\n".join(part for part in message_parts if part)
    text_request = request.model_copy(update={"message": augmented_message or request.message, "attachments": []})

    if not visual_attachments:
        payload = _run_friend_chat(config, text_request, prefer_llm=prefer_llm)
        payload["asr"] = {
            "status": "configured",
            "items": [
                {
                    "name": _attachment_label(item["attachment"]),
                    "text": item["text"],
                    "model": item["model"],
                    "provider": item["provider"],
                }
                for item in transcripts
            ],
        }
        return payload

    turn = _prepare_friend_turn(config, text_request)
    recall = turn["recall"]
    context = turn["context"]
    trace_id = turn["trace_id"]
    agent_actions = turn["agent_actions"]
    memory_sources = _source_items(recall)
    nodes, memory_write_status = _ingest_chat_user_message(config, text_request, trace_id)
    try:
        reply = _generate_multimodal_reply(config, text_request, visual_attachments, memory_sources, transcripts)
        payload = {
            "reply": reply,
            "session_id": request.session_id,
            "trace_id": trace_id,
            "memory_context": _memory_context_summary(recall),
            "memory_candidates": nodes,
            "memory_write_status": memory_write_status,
            "context_strategy": _context_strategy(context),
            "agent_actions": agent_actions,
            "multimodal": _aliyun_health(config, "multimodal"),
        }
        if transcripts:
            payload["asr"] = {
                "status": "configured",
                "items": [
                    {
                        "name": _attachment_label(item["attachment"]),
                        "text": item["text"],
                        "model": item["model"],
                        "provider": item["provider"],
                    }
                    for item in transcripts
                ],
            }
        _append_chat_session(config, text_request, reply, trace_id)
        return payload
    except UpstreamUnavailable:
        reply = _local_friend_reply(text_request, memory_sources)
        payload = {
            "reply": reply,
            "session_id": request.session_id,
            "trace_id": trace_id,
            "memory_context": _memory_context_summary(recall),
            "memory_candidates": nodes,
            "memory_write_status": memory_write_status,
            "context_strategy": _context_strategy(context),
            "agent_actions": agent_actions,
            "multimodal": {"status": "unavailable"},
        }
        _append_chat_session(config, text_request, reply, trace_id)
        return payload


def _run_friend_chat(config: GatewayConfig, request: FriendChatRequest, *, prefer_llm: bool = True) -> dict[str, Any]:
    if request.attachments:
        return _run_multimodal_friend_chat(config, request, prefer_llm=prefer_llm)

    turn = _prepare_friend_turn(config, request)
    recall = turn["recall"]
    context = turn["context"]
    trace_id = turn["trace_id"]
    agent_actions = turn["agent_actions"]
    memory_sources = _source_items(recall)

    if request.agent_target != "friend":
        reply, memory_write_status = _run_target_agent(config, request, memory_sources)
        reply = _sanitize_assistant_reply(reply, request)
        payload = {
            "reply": reply,
            "session_id": request.session_id,
            "trace_id": trace_id,
            "memory_context": _memory_context_summary(recall),
            "memory_candidates": [],
            "memory_write_status": memory_write_status,
            "context_strategy": _context_strategy(context),
            "agent_actions": agent_actions,
        }
        _append_chat_session(config, request, reply, trace_id)
        return payload

    if prefer_llm and _llm_settings(config):
        try:
            nodes, memory_write_status = _ingest_chat_user_message(config, request, trace_id)
            reply = _generate_llm_reply(config, request, context, memory_sources)
            payload = {
                "reply": reply,
                "session_id": request.session_id,
                "trace_id": trace_id,
                "memory_context": _memory_context_summary(recall),
                "memory_candidates": nodes,
                "memory_write_status": memory_write_status,
                "context_strategy": _context_strategy(context),
                "agent_actions": agent_actions,
                "llm": _llm_health(config),
            }
            _append_chat_session(config, request, reply, trace_id)
            return payload
        except UpstreamUnavailable:
            pass

    if not request.allow_memory_write:
        reply = _local_friend_reply(request, memory_sources)
        payload = {
            "reply": reply,
            "session_id": request.session_id,
            "trace_id": trace_id,
            "memory_context": _memory_context_summary(recall),
            "memory_candidates": [],
            "memory_write_status": "paused",
            "context_strategy": _context_strategy(context),
            "agent_actions": agent_actions,
        }
        _append_chat_session(config, request, reply, trace_id)
        return payload

    try:
        body = _request_json(
            "POST",
            _memory_url(config, "/v1/chat"),
            json={
                "tenant_id": request.tenant_id,
                "user_id": request.user_id,
                "scene": "generic_assistant",
                "session_id": request.session_id,
                "message": request.message,
                "context": context,
                "policy": {"mode": request.response_mode},
            },
        )
        nodes = (body.get("extraction") or {}).get("nodes") or []
        reply = _sanitize_assistant_reply(body.get("reply", ""), request)
        payload = {
            "reply": reply,
            "session_id": body.get("session_id", request.session_id),
            "trace_id": body.get("trace_id") or trace_id,
            "memory_context": _memory_context_summary(body.get("memory_context")),
            "memory_candidates": nodes,
            "memory_write_status": "succeeded" if nodes else "no_candidate",
            "context_strategy": _context_strategy(context),
            "agent_actions": agent_actions,
        }
        _append_chat_session(config, request, reply, payload["trace_id"])
        return payload
    except UpstreamUnavailable:
        reply = _local_friend_reply(request, memory_sources)
        payload = {
            "reply": reply,
            "session_id": request.session_id,
            "trace_id": trace_id,
            "memory_context": _memory_context_summary(recall),
            "memory_candidates": [],
            "memory_write_status": "failed",
            "context_strategy": _context_strategy(context),
            "agent_actions": agent_actions,
        }
        _append_chat_session(config, request, reply, trace_id)
        return payload


def create_app(config: GatewayConfig | None = None) -> FastAPI:
    config = config or GatewayConfig()
    app = FastAPI(title="Personal Assistant Gateway", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    def index():
        return {
            "name": "personal_assistant_gateway",
            "memory_base_url": config.memory_base_url,
            "commerce_base_url": config.commerce_base_url,
        }

    @app.on_event("startup")
    async def start_daily_diary_scheduler():
        async def diary_loop():
            while True:
                try:
                    _maybe_roll_daily_diary(config, "personal", "me")
                except Exception:
                    pass
                await asyncio.sleep(60)

        app.state.daily_diary_task = asyncio.create_task(diary_loop())

    @app.on_event("shutdown")
    async def stop_daily_diary_scheduler():
        task = getattr(app.state, "daily_diary_task", None)
        if task:
            task.cancel()

    @app.get("/health")
    def health():
        upstreams = {}
        for name, base_url in {"memory": config.memory_base_url, "commerce": config.commerce_base_url}.items():
            try:
                upstreams[name] = _request_json("GET", f"{base_url.rstrip('/')}/health")
            except UpstreamUnavailable as exc:
                upstreams[name] = {"status": "unavailable", "error": str(exc)}
        upstreams["llm"] = _llm_health(config)
        upstreams["multimodal"] = _aliyun_health(config, "multimodal")
        upstreams["asr"] = _aliyun_health(config, "asr")
        return {"status": "ok", "upstreams": upstreams}

    @app.post("/v1/friend/chat")
    def friend_chat(request: FriendChatRequest):
        return _run_friend_chat(config, request)

    @app.post("/v1/multimodal/chat")
    def multimodal_chat(request: FriendChatRequest):
        if not request.attachments:
            raise HTTPException(status_code=400, detail={"code": "ATTACHMENT_REQUIRED"})
        return _run_friend_chat(config, request)

    @app.post("/v1/asr/transcribe")
    def asr_transcribe(request: AsrTranscribeRequest):
        audio_source = request.audio_data_url or request.audio_url
        if not audio_source:
            raise HTTPException(status_code=400, detail={"code": "AUDIO_REQUIRED"})
        try:
            return _transcribe_audio_source(
                config,
                audio_source,
                language=request.language,
                enable_itn=request.enable_itn,
            )
        except UpstreamUnavailable as exc:
            raise HTTPException(status_code=503, detail={"code": "ASR_UNAVAILABLE", "message": str(exc)}) from exc

    @app.post("/v1/friend/chat/stream")
    async def friend_chat_stream(request: FriendChatRequest):
        async def events():
            yield _sse(
                "meta",
                {
                    "session_id": request.session_id,
                    "chat_mode": request.chat_mode,
                    "response_mode": request.response_mode,
                    "agent_target": request.agent_target,
                    "status": "context_building",
                },
            )
            try:
                if request.attachments:
                    payload = _run_friend_chat(config, request)
                    yield _sse("meta", {"status": "streaming", "context_strategy": payload.get("context_strategy", {})})
                    async for chunk in _stream_text(payload.get("reply", "")):
                        yield _sse("token", {"delta": chunk})
                    done_payload = {key: value for key, value in payload.items() if key != "reply"}
                    yield _sse("done", done_payload)
                    return

                if request.agent_target == "friend" and _llm_settings(config):
                    turn = _prepare_friend_turn(config, request)
                    recall = turn["recall"]
                    context = turn["context"]
                    trace_id = turn["trace_id"]
                    agent_actions = turn["agent_actions"]
                    memory_sources = _source_items(recall)
                    yield _sse(
                        "meta",
                        {
                            "status": "streaming",
                            "context_strategy": _context_strategy(context),
                            "llm": _llm_health(config),
                        },
                    )
                    nodes, memory_write_status = _ingest_chat_user_message(config, request, trace_id)
                    chunks: list[str] = []
                    sent_any = False
                    try:
                        async for chunk in _stream_llm_reply(config, request, context, memory_sources):
                            sent_any = True
                            chunks.append(chunk)
                            yield _sse("token", {"delta": chunk})
                    except UpstreamUnavailable:
                        if sent_any:
                            raise
                        payload = _run_friend_chat(config, request, prefer_llm=False)
                        yield _sse("meta", {"status": "streaming", "context_strategy": payload.get("context_strategy", {})})
                        async for chunk in _stream_text(payload.get("reply", "")):
                            yield _sse("token", {"delta": chunk})
                        done_payload = {key: value for key, value in payload.items() if key != "reply"}
                        yield _sse("done", done_payload)
                        return
                    reply = _sanitize_assistant_reply("".join(chunks), request)
                    if not reply:
                        raise UpstreamUnavailable("LLM returned an empty stream")
                    _append_chat_session(config, request, reply, trace_id)
                    yield _sse(
                        "done",
                        {
                            "session_id": request.session_id,
                            "trace_id": trace_id,
                            "memory_context": _memory_context_summary(recall),
                            "memory_candidates": nodes,
                            "memory_write_status": memory_write_status,
                            "context_strategy": _context_strategy(context),
                            "agent_actions": agent_actions,
                            "llm": _llm_health(config),
                        },
                    )
                    return

                payload = _run_friend_chat(config, request, prefer_llm=False)
                yield _sse("meta", {"status": "streaming", "context_strategy": payload.get("context_strategy", {})})
                async for chunk in _stream_text(payload.get("reply", "")):
                    yield _sse("token", {"delta": chunk})
                done_payload = {key: value for key, value in payload.items() if key != "reply"}
                yield _sse("done", done_payload)
            except Exception as exc:  # noqa: BLE001 - stream must surface product-level errors.
                yield _sse("error", {"message": str(exc)})

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.post("/v1/work/generate")
    def work_generate(request: WorkGenerateRequest):
        recall = _recall_memory(
            config,
            request.tenant_id,
            request.user_id,
            "generic_assistant",
            f"工作 {request.task_type} {request.context} {request.tone}",
        )
        memory_sources = _source_items(recall)
        output = _generate_work_output(request, memory_sources)
        memory_write_status = "paused"
        if request.allow_memory_write:
            memory_write_status = _ingest_memory(
                config,
                request.tenant_id,
                request.user_id,
                "generic_assistant",
                f"工作场景中，用户希望{request.tone}；当前任务：{request.context}",
                {"category": "work_memory", "agent": "work_agent", "source": "work_page"},
            )
        return {
            **output,
            "memory_sources": memory_sources,
            "memory_write_status": memory_write_status,
            "trace_id": new_id("trace"),
        }

    @app.post("/v1/learning/ask")
    def learning_ask(request: LearningAskRequest):
        recall = _recall_memory(config, request.tenant_id, request.user_id, "education", request.question)
        state = _load_profile_state(config)
        kb_sources = _search_learning_knowledge_items(state, request.question, top_k=4, include_neighbors=False)
        memory_sources = [
            *[
                {
                    "id": item.get("chunk_id") or item.get("node_id"),
                    "title": item.get("title", "学习资料片段"),
                    "content": item.get("content", ""),
                    "scene": "education",
                    "confidence": item.get("confidence", item.get("score", 0.7)),
                    "reason": item.get("reason", "learning_knowledge_local_match"),
                }
                for item in kb_sources
            ],
            *_source_items(recall),
        ][:8]
        output = _generate_learning_output(request, memory_sources)
        memory_write_status = "paused"
        if request.allow_memory_write:
            memory_write_status = _ingest_memory(
                config,
                request.tenant_id,
                request.user_id,
                "education",
                f"学习目标或疑问：{request.topic} - {request.question}",
                {"category": "learning_memory", "agent": "learning_agent", "source": "learning_page"},
            )
        return {**output, "memory_sources": memory_sources, "memory_write_status": memory_write_status}

    @app.get("/v1/learning/workspace")
    def learning_workspace():
        state = _load_profile_state(config)
        workspace = _learning_workspace(state)
        _save_profile_state(config, state)
        return workspace

    @app.post("/v1/learning/knowledge/search")
    def learning_knowledge_search(request: LearningKnowledgeSearchRequest):
        state = _load_profile_state(config)
        local_items = _search_learning_knowledge_items(
            state,
            request.query,
            top_k=request.top_k,
            include_neighbors=request.include_neighbors,
        )
        recall = _recall_memory(config, request.tenant_id, request.user_id, "education", request.query)
        return {
            "query": request.query,
            "items": local_items,
            "memory_sources": _source_items(recall, limit=request.top_k),
            "memory_context": _memory_context_summary(recall),
            "total": len(local_items),
        }

    @app.post("/v1/learning/documents")
    def learning_document_ingest(request: LearningDocumentIngestRequest):
        try:
            parsed = _parse_learning_document_content(config, request)
            return _store_learning_document(
                config,
                tenant_id=request.tenant_id,
                user_id=request.user_id,
                file_name=request.file_name,
                mime_type=request.mime_type,
                size=request.size or len(request.content.encode("utf-8")),
                parsed=parsed,
                chunk_size=request.chunk_size,
                overlap=min(request.overlap, request.chunk_size - 1),
            )
        except LearningDocumentParseError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message, **exc.details},
            ) from exc

    if _HAS_MULTIPART:

        @app.post("/v1/learning/documents/upload")
        async def learning_document_upload(
            file: UploadFile = File(...),
            tenant_id: str = Form("personal"),
            user_id: str = Form("me"),
            chunk_size: int = Form(900),
            overlap: int = Form(120),
        ):
            data = await file.read()
            if not data:
                raise HTTPException(status_code=400, detail={"code": "EMPTY_DOCUMENT", "message": "文档没有内容。"})
            if len(data) > 25_000_000:
                raise HTTPException(status_code=413, detail={"code": "DOCUMENT_TOO_LARGE", "message": "单个学习资料暂不超过 25MB。"})
            try:
                parsed = _parse_learning_document_bytes(
                    config,
                    file_name=file.filename or "learning-document",
                    data=data,
                    mime_type=file.content_type or "",
                )
                return _store_learning_document(
                    config,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    file_name=file.filename or "learning-document",
                    mime_type=file.content_type or parsed.mime_type,
                    size=len(data),
                    parsed=parsed,
                    chunk_size=max(300, min(2400, int(chunk_size))),
                    overlap=max(0, min(int(overlap), int(chunk_size) - 1)),
                )
            except LearningDocumentParseError as exc:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail={"code": exc.code, "message": exc.message, **exc.details},
                ) from exc

    else:

        @app.post("/v1/learning/documents/upload")
        async def learning_document_upload_unavailable():
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "MULTIPART_UNAVAILABLE",
                    "message": "当前环境缺少 python-multipart，无法接收原始文件上传；请使用 /v1/learning/documents 的 text/base64/data_url JSON 上传。",
                    "supported_suffixes": SUPPORTED_LEARNING_FILE_HINTS,
                },
            )

    @app.put("/v1/learning/plan")
    def learning_plan_update(request: LearningPlanUpdateRequest):
        state = _load_profile_state(config)
        workspace = _learning_workspace(state)
        workspace["plan"] = [item.model_dump() for item in request.items]
        state["learning_workspace"] = workspace
        _save_profile_state(config, state)
        return workspace

    @app.put("/v1/learning/mindmap-settings")
    def learning_mindmap_settings(request: LearningMindmapSettingsRequest):
        state = _load_profile_state(config)
        workspace = _learning_workspace(state)
        workspace["mindmap_enabled"] = request.enabled
        state["learning_workspace"] = workspace
        _save_profile_state(config, state)
        return workspace

    @app.post("/v1/learning/summarize")
    def learning_summarize(request: LearningSummaryRequest):
        state = _load_profile_state(config)
        workspace = _learning_workspace(state)
        lesson = workspace.get("current_lesson", {})
        summary = (
            f"今天学习 {request.minutes} 分钟，围绕「{lesson.get('title', workspace.get('topic', '当前主题'))}」完成复盘。"
            f"你的自述重点是：{request.current_focus}"
        )
        workspace["last_summary"] = summary
        workspace["progress_percent"] = min(100, int(workspace.get("progress_percent", 0)) + 6)
        workspace["streak_days"] = int(workspace.get("streak_days", 0)) + 1
        _advance_learning_plan(workspace, summary)
        root = (workspace.get("mindmap") or [{}])[0]
        root["progress"] = min(100, int(root.get("progress", 0)) + 6)
        root.setdefault("children", []).append(
            {
                "id": new_id("map"),
                "title": "今日总结",
                "detail": summary,
                "progress": 100,
                "children": [],
            }
        )
        root["children"] = root["children"][-10:]
        workspace["mindmap"] = [root]
        workspace.setdefault("flashcards", []).insert(
            0,
            {
                "id": new_id("card"),
                "front": "今天结束学习后，最应该记住什么？",
                "back": request.current_focus or summary,
                "source": "今日总结",
                "mastery": 0,
            },
        )
        workspace["flashcards"] = workspace["flashcards"][:24]
        workspace.setdefault("exercises", []).insert(
            0,
            {
                "id": new_id("ex"),
                "question": "请把今天的核心知识点用自己的项目举一个例子。",
                "answer": request.current_focus or summary,
                "explanation": "练习目标是把概念迁移到真实项目，而不是只背定义。",
                "source": "今日总结",
                "last_score": None,
                "last_answer": "",
            },
        )
        workspace["exercises"] = workspace["exercises"][:18]
        _upsert_learning_asset(workspace, {"title": "今日学习总结", "type": "journal", "meta": "已更新计划、导图、卡片和课后题"})
        state["learning_workspace"] = workspace
        _save_profile_state(config, state)
        _ingest_memory(
            config,
            request.tenant_id,
            request.user_id,
            "education",
            f"学习总结：{summary}",
            {"category": "learning_daily_summary", "agent": "learning_agent", "source": "learning_summary"},
        )
        return {"workspace": workspace, "summary": summary}

    @app.post("/v1/learning/exercises/submit")
    def learning_exercise_submit(request: LearningExerciseSubmitRequest):
        state = _load_profile_state(config)
        workspace = _learning_workspace(state)
        exercise = next((item for item in workspace.get("exercises", []) if item.get("id") == request.exercise_id), None)
        if not exercise:
            raise HTTPException(status_code=404, detail={"code": "EXERCISE_NOT_FOUND", "exercise_id": request.exercise_id})
        score, correct, feedback = _score_learning_answer(request.answer, str(exercise.get("answer", "")))
        exercise["last_score"] = score
        exercise["last_answer"] = request.answer
        exercise["last_result"] = "correct" if correct else "wrong"
        result = {
            "exercise_id": request.exercise_id,
            "score": score,
            "correct": correct,
            "feedback": feedback,
            "expected_answer": exercise.get("answer", ""),
        }
        if not correct:
            mistake = {
                "id": new_id("mistake"),
                "exercise_id": request.exercise_id,
                "question": exercise.get("question", ""),
                "user_answer": request.answer,
                "correct_answer": exercise.get("answer", ""),
                "explanation": exercise.get("explanation", ""),
                "score": score,
                "created_at": utc_now().isoformat(),
                "status": "open",
            }
            workspace.setdefault("mistakes", []).insert(0, mistake)
            workspace["mistakes"] = workspace["mistakes"][:24]
            _upsert_learning_asset(workspace, {"title": "错题本", "type": "review", "meta": f"{len(workspace['mistakes'])} 道待复习"})
        state["learning_workspace"] = workspace
        _save_profile_state(config, state)
        return {"workspace": workspace, "result": result}

    @app.get("/v1/learning/assets")
    def learning_assets():
        state = _load_profile_state(config)
        workspace = _learning_workspace(state)
        return {"items": workspace.get("assets", DEFAULT_LEARNING_WORKSPACE["assets"])}

    @app.get("/v1/commerce/home")
    def commerce_home():
        return {
            "products": FALLBACK_PRODUCTS,
            "categories": ["为你精选", "智能数码", "品质生活", "居家补给", "学习办公", "健康管理"],
            "agent_steps": [
                {"name": "需求理解 Agent", "status": "done", "detail": "读取画像与近期行程，形成约束"},
                {"name": "全网搜索 Agent", "status": "done", "detail": "对比候选商品与履约风险"},
                {"name": "决策评估 Agent", "status": "running", "detail": "验证评价、价格和售后"},
                {"name": "下单与售后 Agent", "status": "pending", "detail": "确认后生成订单草案"},
            ],
        }

    @app.post("/v1/commerce/recommend")
    def commerce_recommend(request: CommerceRecommendRequest):
        try:
            body = _request_json(
                "POST",
                _commerce_url(config, "/v1/recommendations"),
                json={
                    "text": request.text,
                    "tenant_id": "demo",
                    "subject_id": "buyer:001",
                    "city": request.city,
                },
            )
            products = body.get("recommendations") or []
            if not products:
                products = FALLBACK_PRODUCTS
            return {
                "trace_id": body.get("trace_id"),
                "summary": body.get("summary", "已完成个性化推荐。"),
                "products": products,
                "fallback": body.get("fallback", {}),
                "decision_id": body.get("decision_id"),
            }
        except UpstreamUnavailable:
            return {
                "trace_id": new_id("trace"),
                "summary": "电商集群暂不可用，已用本地商品流生成可操作方案。",
                "products": FALLBACK_PRODUCTS,
                "fallback": {"commerce_service": True},
                "decision_id": new_id("decision"),
            }

    @app.post("/v1/commerce/orders/drafts")
    def commerce_order_draft(request: OrderDraftGatewayRequest):
        try:
            return _request_json(
                "POST",
                _commerce_url(config, "/v1/orders/drafts"),
                json={"trace_id": request.trace_id, "sku_id": request.sku_id, "quantity": request.quantity},
            )
        except UpstreamUnavailable:
            product = next((item for item in FALLBACK_PRODUCTS if item["sku_id"] == request.sku_id), FALLBACK_PRODUCTS[0])
            return {
                "order_id": new_id("order"),
                "trace_id": request.trace_id,
                "task_id": new_id("task"),
                "tenant_id": request.tenant_id,
                "subject_id": request.user_id,
                "sku_id": product["sku_id"],
                "title": product["title"],
                "merchant_id": product["merchant_id"],
                "merchant_name": product["merchant_name"],
                "quantity": request.quantity,
                "unit_price": product["price"],
                "total_price": product["price"] * request.quantity,
                "status": "draft",
                "fulfillment_status": "not_started",
                "idempotency_key": new_id("idem"),
                "created_at": utc_now().isoformat(),
                "updated_at": utc_now().isoformat(),
                "metadata": {"fallback": True},
            }

    @app.post("/v1/commerce/after-sales")
    def commerce_after_sales(request: AfterSalesGatewayRequest):
        try:
            return _request_json(
                "POST",
                _commerce_url(config, "/v1/after-sales"),
                json={
                    "trace_id": request.trace_id,
                    "order_id": request.order_id,
                    "issue_type": request.issue_type,
                    "content": request.content,
                },
            )
        except UpstreamUnavailable:
            return {
                "ticket_id": new_id("ticket"),
                "trace_id": request.trace_id,
                "task_id": new_id("task"),
                "order_id": request.order_id,
                "issue_type": request.issue_type,
                "status": "waiting_review",
                "recommendation": "建议先保留证据并发起人工复核；若确认履约异常，优先退款或补偿券。",
                "approval_required": True,
                "risk_level": "p2",
                "evidence_refs": ["fallback:local_after_sales"],
                "memory_write_status": "failed",
                "created_at": utc_now().isoformat(),
            }

    @app.get("/v1/memories")
    def list_memories(
        tenant_id: str = "personal",
        user_id: str = "me",
        scene: str | None = None,
        query: str | None = None,
        limit: int = 100,
        include_inactive: bool = True,
    ):
        try:
            return _request_json(
                "GET",
                _memory_url(config, "/v1/memories"),
                params={
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "scene": scene,
                    "query": query,
                    "limit": limit,
                    "include_inactive": include_inactive,
                },
            )
        except UpstreamUnavailable:
            return {
                "items": [
                    {
                        "node_id": "local_memory_expression",
                        "title": "表达风格",
                        "content": "用户偏好自然、具体、不过度正式的表达。",
                        "scene": "generic_assistant",
                        "status": "active",
                        "confidence": 0.72,
                        "updated_at": utc_now().isoformat(),
                    }
                ],
                "total": 1,
                "fallback": True,
            }

    @app.post("/v1/memories/{memory_id}/update")
    def update_memory(memory_id: str, request: MemoryUpdateRequest):
        try:
            return _request_json(
                "POST",
                _memory_url(config, f"/v1/memories/{memory_id}/lifecycle"),
                json={
                    "action": "correction",
                    "content": request.content,
                    "comment": request.comment,
                    "operator_id": "user:personal_center",
                    "evidence_content": request.comment or request.content,
                },
            )
        except UpstreamUnavailable as exc:
            raise HTTPException(status_code=503, detail={"code": "MEMORY_SERVICE_UNAVAILABLE", "message": str(exc)})

    @app.delete("/v1/memories/{memory_id}")
    def delete_memory(memory_id: str):
        try:
            return _request_json(
                "DELETE",
                _memory_url(config, f"/v1/memories/{memory_id}"),
                params={"operator_id": "user:personal_center", "comment": "用户在个人中心删除记忆"},
            )
        except UpstreamUnavailable as exc:
            raise HTTPException(status_code=503, detail={"code": "MEMORY_SERVICE_UNAVAILABLE", "message": str(exc)})

    def dashboard_payload(tenant_id: str = "personal", user_id: str = "me") -> dict[str, Any]:
        _maybe_roll_daily_diary(config, tenant_id, user_id)
        preferences = _load_preferences(config)
        state = _load_profile_state(config)
        memories_response = list_memories(tenant_id=tenant_id, user_id=user_id, include_inactive=True)
        memories = memories_response.get("items", [])
        return _profile_from_memories(memories, preferences, state)

    @app.get("/v1/profile/dashboard")
    def profile_dashboard(tenant_id: str = "personal", user_id: str = "me"):
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.put("/v1/profile/me")
    def update_profile_user(request: ProfileUserRequest, tenant_id: str = "personal", user_id: str = "me"):
        state = _load_profile_state(config)
        user = request.model_dump()
        user["tags"] = [tag.strip() for tag in user["tags"] if tag.strip()][:8]
        user["avatar"] = (user.get("avatar") or user["name"][:1] or "我")[:2]
        state["user"] = user
        _save_profile_state(config, state)
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.put("/v1/profile/persona")
    def update_profile_persona(request: PersonaUpdateRequest, tenant_id: str = "personal", user_id: str = "me"):
        state = _load_profile_state(config)
        state["persona"] = [item.model_dump() for item in request.persona]
        state["rules"] = [rule.strip() for rule in request.rules if rule.strip()][:8]
        _save_profile_state(config, state)
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.get("/v1/profile/diary")
    def profile_diary():
        return {"items": _load_profile_state(config).get("diary", [])}

    @app.put("/v1/profile/diary/schedule")
    def update_diary_schedule(request: DiaryScheduleRequest, tenant_id: str = "personal", user_id: str = "me"):
        state = _load_profile_state(config)
        previous = state.get("diary_schedule", DEFAULT_PROFILE_STATE["diary_schedule"])
        state["diary_schedule"] = {**previous, "enabled": request.enabled, "time": request.time}
        _save_profile_state(config, state)
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.post("/v1/profile/diary")
    def create_diary(request: DiaryCreateRequest, tenant_id: str = "personal", user_id: str = "me"):
        state = _load_profile_state(config)
        content = request.content.strip()
        summary = request.summary.strip() or content[:120] or "这是一篇你与知伴共同沉淀的新日记。"
        entry = {
            "id": new_id("diary"),
            "title": request.title.strip(),
            "time": _diary_time_label(),
            "summary": summary,
            "content": content or summary,
            "tags": [tag.strip() for tag in request.tags if tag.strip()][:8],
            "messages": [message.model_dump() for message in request.messages],
        }
        state.setdefault("diary", []).insert(0, entry)
        _save_profile_state(config, state)
        _ingest_memory(
            config,
            tenant_id,
            user_id,
            "generic_assistant",
            f"知伴日记：{entry['title']}。{entry['summary']}",
            {"category": "diary", "source": "profile_diary", "diary_id": entry["id"]},
        )
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.put("/v1/profile/diary/{entry_id}")
    def update_diary(entry_id: str, request: DiaryCreateRequest, tenant_id: str = "personal", user_id: str = "me"):
        state = _load_profile_state(config)
        diary = state.setdefault("diary", [])
        entry = next((item for item in diary if item.get("id") == entry_id), None)
        if not entry:
            raise HTTPException(status_code=404, detail={"code": "DIARY_NOT_FOUND", "entry_id": entry_id})
        content = request.content.strip()
        summary = request.summary.strip() or content[:120] or entry.get("summary", "")
        entry.update(
            {
                "title": request.title.strip(),
                "summary": summary,
                "content": content or summary,
                "tags": [tag.strip() for tag in request.tags if tag.strip()][:8],
                "messages": [message.model_dump() for message in request.messages],
            }
        )
        _save_profile_state(config, state)
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.delete("/v1/profile/diary/{entry_id}")
    def delete_diary(entry_id: str, tenant_id: str = "personal", user_id: str = "me"):
        state = _load_profile_state(config)
        diary = state.setdefault("diary", [])
        next_diary = [item for item in diary if item.get("id") != entry_id]
        if len(next_diary) == len(diary):
            raise HTTPException(status_code=404, detail={"code": "DIARY_NOT_FOUND", "entry_id": entry_id})
        state["diary"] = next_diary
        _save_profile_state(config, state)
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.put("/v1/profile/knowledge-base/{folder_name}")
    def update_knowledge_folder(
        folder_name: str,
        request: KnowledgeFolderUpdateRequest,
        tenant_id: str = "personal",
        user_id: str = "me",
    ):
        state = _load_profile_state(config)
        folders = state.setdefault("knowledge_base", [])
        folder_index = next((index for index, item in enumerate(folders) if item.get("name") == folder_name), None)
        if folder_index is None:
            raise HTTPException(status_code=404, detail={"code": "KNOWLEDGE_FOLDER_NOT_FOUND", "folder": folder_name})
        previous = dict(folders[folder_index])
        next_folder = request.model_dump()
        next_folder["name"] = next_folder["name"].strip()
        next_folder["description"] = next_folder["description"].strip()
        next_folder["scene"] = next_folder["scene"].strip() or previous.get("scene") or "generic_assistant"
        next_folder["query"] = next_folder["query"].strip() or next_folder["name"]
        folders[folder_index] = next_folder
        memories_by_folder = state.setdefault("knowledge_memories", {})
        if folder_name != next_folder["name"] and folder_name in memories_by_folder and next_folder["name"] not in memories_by_folder:
            memories_by_folder[next_folder["name"]] = memories_by_folder.pop(folder_name)
        _save_profile_state(config, state)
        return dashboard_payload(tenant_id=tenant_id, user_id=user_id)

    @app.get("/v1/knowledge-base/{folder_name}/memories")
    def knowledge_base_memories(
        folder_name: str,
        tenant_id: str = "personal",
        user_id: str = "me",
        limit: int = 80,
    ):
        state = _load_profile_state(config)
        folder = next((item for item in state.get("knowledge_base", []) if item.get("name") == folder_name), None)
        if not folder:
            raise HTTPException(status_code=404, detail={"code": "KNOWLEDGE_FOLDER_NOT_FOUND", "folder": folder_name})
        service_response = list_memories(
            tenant_id=tenant_id,
            user_id=user_id,
            scene=folder.get("scene"),
            query=folder.get("query") or folder_name,
            limit=limit,
            include_inactive=True,
        )
        service_items = service_response.get("items", []) if not service_response.get("fallback") else []
        seeded_items = state.get("knowledge_memories", {}).get(folder_name, [])
        items = service_items or seeded_items
        folder_payload = dict(folder)
        folder_payload["count"] = len(items)
        return {"folder": folder_payload, "items": items}

    @app.get("/v1/preferences")
    def get_preferences():
        return {"items": _load_preferences(config)}

    @app.put("/v1/preferences")
    def update_preference(request: PreferenceUpdateRequest):
        preferences = _load_preferences(config)
        found = False
        for item in preferences:
            if item["key"] == request.key:
                item["enabled"] = request.enabled
                found = True
                break
        if not found:
            raise HTTPException(status_code=404, detail={"code": "PREFERENCE_NOT_FOUND", "key": request.key})
        _save_preferences(config, preferences)
        return {"items": preferences}

    return app


app = create_app()
