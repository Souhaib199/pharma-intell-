"""Tenant-authorized document storage with local and S3-compatible adapters."""

import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

import boto3
from botocore.config import Config as BotoConfig

logger = logging.getLogger(__name__)

ALLOWED_DOCUMENT_TYPES = {
    "application/pdf": (b"%PDF-", ".pdf"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
}
_STORAGE_ID = re.compile(r"[0-9a-f]{32}")


class DocumentStorageError(Exception):
    """A document cannot be stored or retrieved safely."""


class DocumentStorageUnavailable(DocumentStorageError):
    """The configured production storage adapter is not ready."""


@dataclass(frozen=True, slots=True)
class StoredDocument:
    storage_id: str
    original_filename: str
    content_type: str
    size_bytes: int


class DocumentStorage(Protocol):
    configured: bool

    async def store(
        self, tenant_id: UUID, filename: str | None, content_type: str | None, data: bytes
    ) -> StoredDocument: ...

    async def read(self, tenant_id: UUID, storage_id: str, content_type: str) -> bytes: ...


class LocalDevelopmentStorage:
    configured = True

    def __init__(self, root: str | Path, max_bytes: int) -> None:
        self.root = Path(root).expanduser().resolve()
        self.max_bytes = max_bytes

    async def store(
        self, tenant_id: UUID, filename: str | None, content_type: str | None, data: bytes
    ) -> StoredDocument:
        normalized_name, normalized_type, extension = validate_document(
            filename, content_type, data, self.max_bytes
        )
        storage_id = uuid4().hex
        target_directory = self.root / str(tenant_id)
        target = target_directory / f"{storage_id}{extension}"
        await asyncio.to_thread(target_directory.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(target.write_bytes, data)
        return StoredDocument(storage_id, normalized_name, normalized_type, len(data))

    async def read(self, tenant_id: UUID, storage_id: str, content_type: str) -> bytes:
        target = self._path(tenant_id, storage_id, content_type)
        try:
            return await asyncio.to_thread(target.read_bytes)
        except FileNotFoundError as exc:
            raise DocumentStorageError("Document not found.") from exc

    async def path_for(self, tenant_id: UUID, storage_id: str, content_type: str) -> Path:
        target = self._path(tenant_id, storage_id, content_type)
        if not target.is_file():
            raise DocumentStorageError("Document not found.")
        return target

    def _path(self, tenant_id: UUID, storage_id: str, content_type: str) -> Path:
        if not _STORAGE_ID.fullmatch(storage_id) or content_type not in ALLOWED_DOCUMENT_TYPES:
            raise DocumentStorageError("Invalid document identifier.")
        extension = ALLOWED_DOCUMENT_TYPES[content_type][1]
        target = (self.root / str(tenant_id) / f"{storage_id}{extension}").resolve()
        if self.root not in target.parents:
            raise DocumentStorageError("Invalid document path.")
        return target


class S3CompatibleStorage:
    """Async facade over boto3 for S3, R2, and MinIO-compatible object stores."""

    configured = True

    def __init__(self, settings, client=None) -> None:
        self.bucket = settings.document_storage_s3_bucket
        self.max_bytes = settings.document_storage_max_bytes
        self.client = client or boto3.client(
            "s3",
            endpoint_url=settings.document_storage_s3_endpoint or None,
            region_name=settings.document_storage_s3_region or None,
            aws_access_key_id=settings.document_storage_s3_access_key,
            aws_secret_access_key=settings.document_storage_s3_secret_key,
            config=BotoConfig(connect_timeout=10, read_timeout=30, retries={"max_attempts": 2}),
        )

    async def store(
        self, tenant_id: UUID, filename: str | None, content_type: str | None, data: bytes
    ) -> StoredDocument:
        normalized_name, normalized_type, extension = validate_document(
            filename, content_type, data, self.max_bytes
        )
        storage_id = uuid4().hex
        key = self._key(tenant_id, storage_id, extension)
        try:
            await asyncio.to_thread(
                self.client.put_object,
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=normalized_type,
                Metadata={"original-filename": normalized_name},
            )
        except Exception as exc:
            # A refused upload (bad key, wrong bucket, wrong region) used to
            # escape as a crash, which the browser shows as "could not reach
            # the server". Name the store's own reason instead: it is what
            # tells whoever set the storage up which setting is wrong. It
            # carries no secret: the store never echoes the key back.
            reason = _storage_reason(exc)
            logger.warning("Document storage refused an upload: %s", reason, exc_info=True)
            raise DocumentStorageUnavailable(
                f"Document storage refused the file: {reason}"
            ) from exc
        return StoredDocument(storage_id, normalized_name, normalized_type, len(data))

    async def read(self, tenant_id: UUID, storage_id: str, content_type: str) -> bytes:
        if not _STORAGE_ID.fullmatch(storage_id) or content_type not in ALLOWED_DOCUMENT_TYPES:
            raise DocumentStorageError("Invalid document identifier.")
        key = self._key(tenant_id, storage_id, ALLOWED_DOCUMENT_TYPES[content_type][1])
        try:
            result = await asyncio.to_thread(self.client.get_object, Bucket=self.bucket, Key=key)
            return await asyncio.to_thread(result["Body"].read)
        except Exception as exc:
            if exc.__class__.__name__ in {"NoSuchKey", "ClientError"}:
                raise DocumentStorageError("Document not found.") from exc
            raise DocumentStorageUnavailable("Document storage is unavailable.") from exc

    async def delete(self, tenant_id: UUID, storage_id: str, content_type: str) -> None:
        if not _STORAGE_ID.fullmatch(storage_id) or content_type not in ALLOWED_DOCUMENT_TYPES:
            raise DocumentStorageError("Invalid document identifier.")
        await asyncio.to_thread(
            self.client.delete_object,
            Bucket=self.bucket,
            Key=self._key(tenant_id, storage_id, ALLOWED_DOCUMENT_TYPES[content_type][1]),
        )

    @staticmethod
    def _key(tenant_id: UUID, storage_id: str, extension: str) -> str:
        if not _STORAGE_ID.fullmatch(storage_id):
            raise DocumentStorageError("Invalid document identifier.")
        return f"tenants/{tenant_id}/documents/{storage_id}{extension}"


def _storage_reason(exc: Exception) -> str:
    error = getattr(exc, "response", None)
    if isinstance(error, dict):
        details = error.get("Error") or {}
        code = str(details.get("Code") or "").strip()
        message = str(details.get("Message") or "").strip()
        if code or message:
            return " ".join(part for part in (code, message) if part)[:300]
    return exc.__class__.__name__


class UnconfiguredDocumentStorage:
    configured = False

    async def store(self, *args, **kwargs) -> StoredDocument:
        raise DocumentStorageUnavailable("Production document storage is not configured.")

    async def read(self, *args, **kwargs) -> bytes:
        raise DocumentStorageUnavailable("Production document storage is not configured.")


def get_document_storage(settings) -> DocumentStorage:
    environment = settings.app_env.lower()
    if settings.document_storage_backend == "local" and environment not in {"production", "prod"}:
        return LocalDevelopmentStorage(
            settings.document_storage_path, settings.document_storage_max_bytes
        )
    if (
        settings.document_storage_backend == "s3"
        and settings.document_storage_s3_bucket
        and settings.document_storage_s3_access_key
        and settings.document_storage_s3_secret_key
    ):
        return S3CompatibleStorage(settings)
    return UnconfiguredDocumentStorage()


def validate_document(
    filename: str | None, content_type: str | None, data: bytes, max_bytes: int
) -> tuple[str, str, str]:
    if not content_type or content_type not in ALLOWED_DOCUMENT_TYPES:
        raise DocumentStorageError("Only PDF, PNG, and JPEG documents are accepted.")
    if not data or len(data) > max_bytes:
        raise DocumentStorageError("The document is empty or exceeds the configured size limit.")
    signature, extension = ALLOWED_DOCUMENT_TYPES[content_type]
    if not data.startswith(signature):
        raise DocumentStorageError("The document content does not match its declared type.")
    raw_name = Path(filename or "document").name
    safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_name).strip(" .")[:255]
    return safe_name or f"document{extension}", content_type, extension
