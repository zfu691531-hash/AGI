import logging
from typing import Optional

from AGI.config import agi_settings
from Base.Config.setting import settings
from Base.Repository.base.baseDBModel import BaseDBModel
from Base.Repository.base.connectionManager import ConnectionManager
from Base.Repository.connections.mysqlConnection import MySQLConnection

logger = logging.getLogger(__name__)


def register_agi_connection(force: bool = False):
    """Register the AGI MySQL connection under the `agi` key."""
    if not force:
        try:
            existing = ConnectionManager.get("agi")
            if existing:
                return existing
        except Exception:
            pass

    db_connection = MySQLConnection(
        host=settings.mysql.host,
        user=settings.mysql.user,
        password=settings.mysql.password,
        database=agi_settings.db_name,
        port=settings.mysql.port,
        charset=settings.mysql.charset or "utf8mb4",
        mincached=2,
        maxcached=10,
        maxconnections=20,
        blocking=False,
    )
    ConnectionManager.register(key="agi", db_connection=db_connection)
    logger.info(
        "AGI database connection registered - host=%s port=%s database=%s user=%s",
        settings.mysql.host,
        settings.mysql.port,
        agi_settings.db_name,
        settings.mysql.user,
    )
    return db_connection


class AGIBaseDBModel(BaseDBModel):
    """Base class for AGI MySQL models.

    This intentionally does not inherit BaseModuleDBModel, because AGI owns a
    separate database configured by AGI_DB_NAME.
    """

    _db_connection = None

    @classmethod
    def get_db_connection(cls):
        if cls._db_connection is None:
            try:
                cls._db_connection = ConnectionManager.get("agi")
            except Exception:
                cls._db_connection = register_agi_connection()
        return cls._db_connection

    def get_connection(self):
        return self.__class__.get_db_connection()


def init_agi_tables() -> None:
    """Create AGI tables if they do not exist."""
    from AGI.models.db.agent import AGIAgentProfile, AGIAgentTestRun, AGIAgentVersion
    from AGI.models.db.dataset import AGIDataset, AGIDatasetJob, AGIDatasetSample
    from AGI.models.db.drawing import AGIDrawingOutput, AGIDrawingTask
    from AGI.models.db.document import AGIDocument, AGIDocumentChunk
    from AGI.models.db.memory import AGIMemoryItem
    from AGI.models.db.message import AGIMessage
    from AGI.models.db.productivity import AGINote, AGITask
    from AGI.models.db.registry import AGIRegistryComponent, AGIRegistrySnapshot, AGIRegistryTestRun, AGIRegistryVersion
    from AGI.models.db.session import AGISession
    from AGI.models.db.skill import AGISkillRun
    from AGI.models.db.sophie_settings import AGISophieSettings
    from AGI.models.db.knowledge import (
        AGIAgentKnowledgeBinding,
        AGIKnowledgeBase,
        AGIKnowledgeChunk,
        AGIKnowledgeDocument,
        AGIKnowledgeDocumentRevision,
        AGIKnowledgeIndexVersion,
        AGIKnowledgeIngestionJob,
    )
    from AGI.models.db.cognitive_memory import (
        AGICognitiveMemory, AGIMemoryDreamRun, AGIMemoryGrantRow, AGIMemoryOutbox,
        AGIMemoryProposalRow, AGIMemoryRevision, AGIMemorySessionScope,
        AGIMemoryNeuralState, AGIMemorySynapse, AGIMemoryNeuralEvent,
        AGIMemoryForgetReceipt,
    )

    for model in (
        AGISession,
        AGIMessage,
        AGIMemoryItem,
        AGIDrawingTask,
        AGIDrawingOutput,
        AGISkillRun,
        AGIDocument,
        AGIDocumentChunk,
        AGINote,
        AGITask,
        AGIDataset,
        AGIDatasetSample,
        AGIDatasetJob,
        AGIRegistryComponent,
        AGIRegistryVersion,
        AGIRegistrySnapshot,
        AGIRegistryTestRun,
        AGIAgentProfile,
        AGIAgentVersion,
        AGIAgentTestRun,
        AGIKnowledgeBase,
        AGIKnowledgeDocument,
        AGIKnowledgeDocumentRevision,
        AGIKnowledgeIndexVersion,
        AGIKnowledgeChunk,
        AGIKnowledgeIngestionJob,
        AGIAgentKnowledgeBinding,
        AGISophieSettings,
        AGICognitiveMemory,
        AGIMemoryRevision,
        AGIMemoryProposalRow,
        AGIMemoryGrantRow,
        AGIMemoryOutbox,
        AGIMemorySessionScope,
        AGIMemoryDreamRun,
        AGIMemoryNeuralState,
        AGIMemorySynapse,
        AGIMemoryNeuralEvent,
        AGIMemoryForgetReceipt,
    ):
        ok = model.create_table()
        if not ok:
            logger.warning("AGI table initialization may have failed: %s", model.get_table_name())

    if not AGIDataset.ensure_schema_compatibility():
        logger.warning("AGI dataset schema compatibility migration may have failed")
    if not AGITask.ensure_schema_compatibility():
        logger.warning("AGI task automation schema compatibility migration may have failed")
