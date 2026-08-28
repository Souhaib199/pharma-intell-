"""Tenant-scoped document storage with a local-only development adapter."""

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

ALLOWED_DOCUMENT_TYPES = {
    "application/pdf": (b"%PDF-", ".pdf"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
}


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
    @property
    def configured(self) -> bool: ...

    async def store(
        self, tenant_id: UUID, filename: str | None, content_type: str | None, data: bytes
    ) -> StoredDocument: ...

    async def path_for(self, tenant_id: UUID, storage_id: str, content_type: str) -> Path: ...


class LocalDevelopmentStorage:
    configured = True

    def __init__(self, root: str, max_bytes: int) -> None:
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

    async def path_for(self, tenant_id: UUID, storage_id: str, content_type: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}", storage_id):
            raise DocumentStorageError("Invalid document identifier.")
        extension = ALLOWED_DOCUMENT_TYPES[content_type][1]
        target = (self.root / str(tenant_id) / f"{storage_id}{extension}").resolve()
        if self.root not in target.parents:
            raise DocumentStorageError("Invalid document path.")
        if not target.is_file():
            raise DocumentStorageError("Document not found.")
        return target


class S3CompatibleStorage:
    """Reserved adapter boundary; an SDK is added with the deployment storage decision."""

    configured = False

    async def store(
        self, tenant_id: UUID, filename: str | None, content_type: str | None, data: bytes
    ) -> StoredDocument:
        raise DocumentStorageUnavailable("Production document storage is not configured.")

    async def path_for(self, tenant_id: UUID, storage_id: str, content_type: str) -> Path:
        raise DocumentStorageUnavailable("Production document storage is not configured.")


class UnconfiguredDocumentStorage(S3CompatibleStorage):
    pass


def get_document_storage(settings) -> DocumentStorage:
    if settings.document_storage_backend == "local" and settings.app_env.lower() not in {
        "production",
        "prod",
    }:
        return LocalDevelopmentStorage(
            settings.document_storage_path, settings.document_storage_max_bytes
        )
    if (
        settings.document_storage_backend == "s3"
        and settings.document_storage_s3_bucket
        and settings.document_storage_s3_access_key
        and settings.document_storage_s3_secret_key
    ):
        return S3CompatibleStorage()
    return UnconfiguredDocumentStorage()


def validate_document(
    filename: str | None, content_type: str | None, data: bytes, max_bytes: int
) -> tuple[str, str, str]:
    if not content_type or content_type not in ALLOWED_DOCUMENT_TYPES:
        raise DocumentStorageError("Only PDF, PNG, and JPEG documents are accepted.")
    if len(data) > max_bytes:
        raise DocumentStorageError("The document exceeds the configured size limit.")
    signature, extension = ALLOWED_DOCUMENT_TYPES[content_type]
    if not data.startswith(signature):
        raise DocumentStorageError("The document content does not match its declared type.")
    raw_name = Path(filename or "document").name
    safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_name).strip(" .")[:255]
    return safe_name or f"document{extension}", content_type, extension
