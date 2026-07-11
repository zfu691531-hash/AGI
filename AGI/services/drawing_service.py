import json
import logging
from datetime import datetime

from AGI.config import agi_settings
from AGI.models.db.drawing import AGIDrawingOutput, AGIDrawingTask
from AGI.models.schemas import DrawingRequest
from AGI.providers.image_provider import DashScopeQwenImageProvider
from AGI.providers.storage_provider import MinIOImageStorageProvider
from AGI.services.memory_service import AGIMemoryService
from AGI.services.session_service import AGISessionService

logger = logging.getLogger(__name__)
DRAWING_UNAVAILABLE_MESSAGE = "绘画服务暂时不可用，请检查模型密钥或稍后重试。"


class AGIDrawingService:
    def __init__(self):
        self.session_service = AGISessionService()
        self.memory_service = AGIMemoryService()
        self.image_provider = DashScopeQwenImageProvider()
        self.storage_provider = MinIOImageStorageProvider()

    def create_drawing(self, user_id: str, req: DrawingRequest) -> dict:
        session = self.session_service.get_or_create(user_id, req.session_uuid)
        task = AGIDrawingTask(
            user_id=user_id,
            session_uuid=session.session_uuid,
            prompt=req.prompt,
            provider="dashscope",
            model_name=agi_settings.image_model,
            status="running",
            metadata_json=json.dumps({"size": req.size, "n": req.n}, ensure_ascii=False),
        )
        task.save()

        try:
            generated = self.image_provider.generate(prompt=req.prompt, size=req.size, n=req.n)
            outputs = []
            for image in generated:
                stored = self.storage_provider.store_remote_image(
                    image.url,
                    prefix=f"{user_id}/{session.session_uuid}",
                )
                output = AGIDrawingOutput(
                    task_uuid=task.task_uuid,
                    user_id=user_id,
                    session_uuid=session.session_uuid,
                    bucket_name=stored["bucket_name"],
                    object_name=stored["object_name"],
                    image_url=stored["image_url"],
                    width=image.width,
                    height=image.height,
                    prompt=image.revised_prompt or req.prompt,
                    metadata_json=json.dumps(image.raw or {}, ensure_ascii=False),
                )
                output.save()
                outputs.append(output.to_dict())

            revised_prompt = generated[0].revised_prompt if generated else None
            task.update(status="success", revised_prompt=revised_prompt, completed_at=datetime.utcnow())
            memory_content = self._memory_content(req.prompt, outputs)
            self.memory_service.create_memory(
                user_id=user_id,
                session_uuid=session.session_uuid,
                memory_type="drawing",
                title=req.prompt[:60],
                content=memory_content,
                source_id=task.task_uuid,
                source_type="drawing",
                metadata={"task_uuid": task.task_uuid, "outputs": outputs},
                importance=0.8,
            )
            return {
                "session_uuid": session.session_uuid,
                "task_uuid": task.task_uuid,
                "status": "success",
                "outputs": outputs,
            }
        except Exception as exc:
            logger.error("AGI drawing failed: %s", exc, exc_info=True)
            task.update(status="failed", error_msg="provider_error", completed_at=datetime.utcnow())
            raise RuntimeError(DRAWING_UNAVAILABLE_MESSAGE) from exc

    @staticmethod
    def _memory_content(prompt: str, outputs: list[dict]) -> str:
        object_names = [item.get("object_name") for item in outputs if item.get("object_name")]
        return f"绘画请求：{prompt}\n生成图片对象：{', '.join(object_names)}"

    def list_drawings(self, user_id: str, session_uuid: str = None, limit: int = 50):
        if session_uuid:
            return AGIDrawingTask.find_by(user_id=user_id, session_uuid=session_uuid, limit=limit, order_by="created_at", order="DESC")
        return AGIDrawingTask.find_by(user_id=user_id, limit=limit, order_by="created_at", order="DESC")
