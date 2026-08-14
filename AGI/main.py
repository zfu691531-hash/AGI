import logging
import queue
import threading
from contextlib import asynccontextmanager

from Sophie.settings.keychain import hydrate_provider_credentials

hydrate_provider_credentials()

import Base.Repository  # noqa: F401 - initialize Base auth database before auth router imports
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from AGI.api import router as agi_router
from AGI.config import agi_settings, get_agi_allowed_origins
from AGI.db import init_agi_tables, register_agi_connection
from AGI.models.vdb import AGIMemoryVector
from AGI.stores.redis_short_memory import RedisShortMemoryStore
from AGI.registry.runtime import load_current_nonfatal, registry_runtime
from AGI.registry.service import MySQLRegistryStore, RegistryService
from AGI.agents.runtime import agent_runtime
from AGI.agents.service import MySQLAgentStore
from AGI.services.task_automation import task_automation_worker
from Base.Api.authApi import register_auth_router
from Base.Config.logConfig import setup_logging
from Sophie.api import router as sophie_router
from Sophie.knowledge.worker import knowledge_worker

setup_logging()
logger = logging.getLogger(__name__)
SOPHIE_HOST = "127.0.0.1"


def restore_published_agents(store=None, runtime=None) -> int:
    store = store or MySQLAgentStore()
    runtime = runtime or agent_runtime
    restored = 0
    for version in store.published_versions():
        try:
            runtime.load(version)
            restored += 1
        except Exception as exc:
            logger.warning("Published Agent %s could not be restored: %s", version.agent_id, exc)
    return restored


def _check_milvus_collection(timeout_seconds: float) -> None:
    result_queue: queue.Queue[tuple[bool, str | None]] = queue.Queue(maxsize=1)

    def probe() -> None:
        try:
            AGIMemoryVector()
            result_queue.put_nowait((True, None))
        except Exception as exc:
            result_queue.put_nowait((False, str(exc)))

    thread = threading.Thread(target=probe, name="agi-milvus-startup-check", daemon=True)
    thread.start()
    thread.join(timeout=timeout_seconds)

    if thread.is_alive():
        logger.warning(
            "AGI Milvus startup check timed out after %.1fs; vector recall will degrade",
            timeout_seconds,
        )
        return

    ok, error = result_queue.get_nowait()
    if ok:
        logger.info("AGI Milvus collection is available")
    else:
        logger.warning("AGI Milvus collection unavailable; vector recall will degrade: %s", error)


@asynccontextmanager
async def lifespan(app: FastAPI):
    register_agi_connection()
    init_agi_tables()
    registry_service = RegistryService(MySQLRegistryStore(), registry_runtime)
    try:
        registry_service.ensure_initial_drafts()
        registry_service.ensure_builtin_capabilities(publish=True)
    except Exception as exc:
        logger.warning("Sophie Registry bootstrap unavailable; existing snapshot will be used: %s", exc)
    if not load_current_nonfatal(registry_runtime, MySQLRegistryStore()):
        logger.warning("Sophie Registry unavailable; using code-default runtime snapshot")
    try:
        restore_published_agents()
    except Exception as exc:
        logger.warning("Published Agents could not be restored; specialist Agents unavailable: %s", exc)

    redis_store = RedisShortMemoryStore()
    if redis_store.enabled:
        logger.info("AGI Redis short memory is available")
    else:
        logger.warning("AGI Redis short memory is unavailable; falling back to MySQL history")

    _check_milvus_collection(agi_settings.dependency_check_timeout_seconds)
    knowledge_worker.start()
    task_automation_worker.start()
    try:
        yield
    finally:
        task_automation_worker.stop()
        knowledge_worker.stop()


app = FastAPI(title="Sophie Desktop Assistant", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_agi_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_auth_router(app)
app.include_router(agi_router)
app.include_router(sophie_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app=app, host=SOPHIE_HOST, port=8020)
