import mimetypes
import tempfile
import uuid
from pathlib import Path

import requests

from AGI.config import agi_settings
from Base.Client.minioClient import MinioClient


class MinIOImageStorageProvider:
    def __init__(self, bucket_name: str = None):
        self.bucket_name = bucket_name or agi_settings.minio_bucket
        self.client = MinioClient()

    def store_remote_image(self, image_url: str, prefix: str = "generated") -> dict:
        suffix = self._guess_suffix(image_url)
        object_name = f"{prefix}/{uuid.uuid4().hex}{suffix}"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            response = requests.get(image_url, timeout=120)
            response.raise_for_status()
            tmp.write(response.content)
            tmp.flush()
            content_type = response.headers.get("content-type") or mimetypes.guess_type(object_name)[0] or "image/png"
            stored_name = self.client.upload_file(
                bucket_name=self.bucket_name,
                object_name=object_name,
                file_path=tmp.name,
                content_type=content_type,
            )
        if not stored_name:
            raise RuntimeError("MinIO upload failed")
        return {
            "bucket_name": self.bucket_name,
            "object_name": stored_name,
            "image_url": self.client.get_presigned_url(self.bucket_name, stored_name, expiry_hours=24),
        }

    @staticmethod
    def _guess_suffix(url: str) -> str:
        suffix = Path(url.split("?", 1)[0]).suffix.lower()
        if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
            return suffix
        return ".png"

