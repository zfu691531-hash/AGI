import logging
import threading
from datetime import datetime, timedelta, timezone

from AGI.models.db.knowledge import AGIKnowledgeDocument, AGIKnowledgeIngestionJob
from Sophie.knowledge.processor import KnowledgeProcessor

logger = logging.getLogger(__name__)


class KnowledgeWorker:
    def __init__(self, processor: KnowledgeProcessor | None = None, poll_seconds: float = 1.0):
        # Keep provider construction lazy: importing the API must not require a
        # cloud embedding key when Sophie is running in local/offline mode.
        self.processor = processor
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="sophie-knowledge-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def run_pending_once(self) -> bool:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        db = AGIKnowledgeIngestionJob.get_db_connection()
        table = AGIKnowledgeIngestionJob.get_table_name_with_db()
        # A crashed worker leaves a finite lease. Once expired, the same durable
        # job is eligible for recovery without creating duplicate index versions.
        db.execute(
            f"UPDATE {table} SET status='queued', lease_until=NULL "
            "WHERE status IN ('claimed','running') AND lease_until IS NOT NULL AND lease_until <= %s",
            (now,), commit=True,
        )
        rows = db.execute(
            f"SELECT * FROM {table} WHERE status='queued' "
            "AND (next_retry_at IS NULL OR next_retry_at <= %s) ORDER BY created_at ASC LIMIT 1",
            (now,),
        )
        if not rows:
            return False
        job = AGIKnowledgeIngestionJob(**rows[0])
        # A conditional update is the claim boundary. Another worker that wins first
        # changes the row away from queued before processing begins.
        lease_until = now + timedelta(minutes=10)
        updated = db.execute(
            f"UPDATE {table} SET status='claimed', lease_until=%s "
            "WHERE id=%s AND status='queued' AND (next_retry_at IS NULL OR next_retry_at <= %s)",
            (lease_until, job.id, now), commit=True,
        )
        if updated != 1:
            return True
        job.status = "claimed"
        if self.processor is None:
            self.processor = KnowledgeProcessor()
        succeeded = self.processor.process(job.document_id, job.target_index_version)
        if not succeeded:
            current = AGIKnowledgeIngestionJob.find_one_by(job_id=job.job_id)
            document = AGIKnowledgeDocument.find_one_by(document_id=job.document_id)
            if current and current.attempt < current.max_attempts and current.error_code not in {"ocr_required", "empty_document_text", "empty_document_chunks", "embedding_dimension_mismatch", "document_not_active"}:
                retry_at = now + timedelta(seconds=min(60, 2 ** current.attempt))
                current.update(status="queued", next_retry_at=retry_at, lease_until=None, finished_at=None)
                if document and document.lifecycle_status != "deleted":
                    document.update(ingestion_status="queued", ingestion_stage="uploaded", error_message="临时错误，Sophie 正在自动重试。")
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if self.run_pending_once():
                    continue
            except Exception as exc:
                logger.warning("Knowledge worker iteration failed: %s", exc, exc_info=True)
            self._stop.wait(self.poll_seconds)


knowledge_worker = KnowledgeWorker()
