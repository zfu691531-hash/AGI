from fastapi import APIRouter, Depends, HTTPException

from AGI.api.dependencies import get_sophie_local_user_id
from AGI.memory.schemas import AnswerFeedbackRequest, DreamRequest, MemoryCreate, MemoryGrant, MemoryUpdate, ProposalDecision, RecallRequest
from AGI.memory.service import CognitiveMemoryService

router = APIRouter(prefix="/memory/cognitive", tags=["Sophie Cognitive Memory"])


def get_memory_service(): return CognitiveMemoryService()


def fail(exc: Exception):
    if isinstance(exc, KeyError): raise HTTPException(404, "memory_not_found") from exc
    if isinstance(exc, ValueError): raise HTTPException(422, str(exc)) from exc
    raise HTTPException(503, str(exc)) from exc


@router.get("")
def list_memories(agent_id: str | None = None, status: str = "active", user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": [item.model_dump() for item in service.list(user_id, agent_id, status)]}


@router.post("")
def create_memory(request: MemoryCreate, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try: return {"data": service.create(user_id, request).model_dump()}
    except Exception as exc: fail(exc)


@router.post("/bootstrap")
def bootstrap_memories(agent_id: str | None = None, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try: return {"data": [item.model_dump() for item in service.bootstrap_defaults(user_id, agent_id)]}
    except Exception as exc: fail(exc)


@router.patch("/{memory_id}")
def update_memory(memory_id: str, request: MemoryUpdate, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try: return {"data": service.update(user_id, memory_id, request).model_dump()}
    except Exception as exc: fail(exc)


@router.delete("/{memory_id}")
def delete_memory(memory_id: str, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    if not service.delete(user_id, memory_id): raise HTTPException(404, "memory_not_found")
    return {"data": {"deleted": True, "mode": "soft", "recoverable_history_retained": True}}


@router.delete("/{memory_id}/hard")
def hard_forget_memory(memory_id: str, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try: return {"data": service.hard_forget(user_id, memory_id)}
    except Exception as exc: fail(exc)


@router.get("/proposals/pending")
def proposals(agent_id: str | None = None, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": [item.model_dump() for item in service.proposals(user_id, agent_id)]}


@router.post("/proposals/{proposal_id}/decide")
def decide_proposal(proposal_id: str, request: ProposalDecision, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try:
        item = service.decide(user_id, proposal_id, request.accept, request.edited_content)
        return {"data": item.model_dump() if item else {"accepted": False}}
    except Exception as exc: fail(exc)


@router.put("/grants")
def set_grant(request: MemoryGrant, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    service.set_grant(user_id, request.agent_id, request.category, request.enabled)
    return {"data": request.model_dump()}


@router.get("/grants/{agent_id}")
def grants(agent_id: str, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": list(service.grants(user_id, agent_id))}


@router.post("/recall")
def recall(request: RecallRequest, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    items, trace = service.recall(user_id, request.query, request.agent_id, request.mode, request.limit)
    return {"data": {"items": [item.model_dump() for item in items], "trace": trace}}


@router.post("/feedback/{message_uuid}")
def answer_feedback(message_uuid: str, request: AnswerFeedbackRequest,
                    user_id: str = Depends(get_sophie_local_user_id),
                    service: CognitiveMemoryService = Depends(get_memory_service)):
    try:
        return {"data": service.answer_feedback(user_id, message_uuid, request.outcome)}
    except Exception as exc:
        fail(exc)


@router.post("/dreams")
def dream(request: DreamRequest, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": service.dream(user_id, request.agent_id, request.limit)}


@router.post("/dreams/{run_id}/suggestions/{suggestion_index}/accept")
def accept_dream(run_id: str, suggestion_index: int, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try: return {"data": service.accept_dream(user_id, run_id, suggestion_index)}
    except Exception as exc: fail(exc)


@router.post("/dreams/{run_id}/suggestions/{suggestion_index}/reject")
def reject_dream(run_id: str, suggestion_index: int, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    try: return {"data": service.reject_dream(user_id, run_id, suggestion_index)}
    except Exception as exc: fail(exc)


@router.get("/okf")
def okf(agent_id: str | None = None, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": service.okf_bundle(user_id, agent_id)}


@router.post("/indexes/retry")
def retry_indexes(user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": {"processed": service.indexer.retry_pending()}}


@router.get("/neural/snapshot")
def neural_snapshot(agent_id: str | None = None, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    from AGI.models.db.cognitive_memory import AGIMemoryNeuralState
    for memory in service.list(user_id, agent_id, limit=500):
        if not AGIMemoryNeuralState.find_one_by(memory_id=memory.memory_id): service.neural.encode(memory)
    return {"data": service.neural.scope_snapshot(user_id, agent_id)}


@router.get("/neural/events")
def neural_events(agent_id: str | None = None, limit: int = 30, user_id: str = Depends(get_sophie_local_user_id), service: CognitiveMemoryService = Depends(get_memory_service)):
    return {"data": service.neural.recent_events(user_id, agent_id, max(1, min(limit, 100)))}
