from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import tos

from backend.core.config import Settings


def build_object_key(job_id: str, local_file_path: Path) -> str:
    return f"{job_id}/{local_file_path.name}"


@dataclass(slots=True)
class TOSUploadResult:
    object_key: str
    object_url: str


@dataclass(slots=True)
class TOSUploader:
    settings: Settings
    _client: tos.TosClientV2 = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._client = tos.TosClientV2(
            ak=self.settings.tos_access_key,
            sk=self.settings.tos_secret_key,
            endpoint=self.settings.tos_endpoint,
            region=self.settings.tos_region,
        )

    def upload_to_tos(self, job_id: str, local_file_path: Path) -> TOSUploadResult:
        self._ensure_configuration()
        object_key = build_object_key(job_id, local_file_path)
        self._client.put_object_from_file(self.settings.tos_bucket, object_key, str(local_file_path))

        if self.settings.tos_public_base_url:
            return TOSUploadResult(
                object_key=object_key,
                object_url=f"{self.settings.tos_public_base_url.rstrip('/')}/{object_key}",
            )

        return TOSUploadResult(
            object_key=object_key,
            object_url=self._client.generate_presigned_url(
                Method="GET",
                Bucket=self.settings.tos_bucket,
                Key=object_key,
                ExpiresIn=3600,
            ),
        )

    def delete_object(self, object_key: str) -> None:
        self._ensure_configuration()
        self._client.delete_object(self.settings.tos_bucket, object_key)

    def _ensure_configuration(self) -> None:
        required = {
            "TOS_ACCESS_KEY": self.settings.tos_access_key,
            "TOS_SECRET_KEY": self.settings.tos_secret_key,
            "TOS_ENDPOINT": self.settings.tos_endpoint,
            "TOS_REGION": self.settings.tos_region,
            "TOS_BUCKET": self.settings.tos_bucket,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise RuntimeError(f"Missing TOS configuration: {', '.join(missing)}")
