from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Tuple

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
PDF_MAGIC = b"%PDF-"
DOCX_MAGIC = b"PK\x03\x04"

# Basic heuristic signatures for active-content / macro / embedded script rejection in uploads
SUSPICIOUS_PATTERNS = [
    b"/JavaScript",
    b"/JS ",
    b"/Launch",
    b"vbaProject.bin",
]


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "resume.pdf")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "resume.pdf"


def validate_and_scan_upload(filename: str, content: bytes, content_type: str | None = None) -> Tuple[str, str]:
    """
    Validates file extension, size, magic bytes, and performs deterministic active-content scanning.
    Returns (file_ext, sha256_checksum). Raises ValueError on violation.
    """
    settings = get_settings()
    max_bytes = settings.MAX_RESUME_UPLOAD_MB * 1024 * 1024

    if not content:
        raise ValueError("Uploaded file is empty.")
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_RESUME_UPLOAD_MB} MB.")

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Only PDF (.pdf) and DOCX (.docx) files are supported.")

    if ext == ".pdf" and not content.startswith(PDF_MAGIC):
        raise ValueError("File signature does not match a valid PDF document.")
    if ext == ".docx" and not content.startswith(DOCX_MAGIC):
        raise ValueError("File signature does not match a valid DOCX archive.")

    # Malware / active-script screening hook (production deployments can also attach ClamAV/ICAP)
    for pattern in SUSPICIOUS_PATTERNS:
        if pattern in content:
            raise ValueError("Uploaded file contains disallowed active scripts or macros and was rejected.")

    checksum = hashlib.sha256(content).hexdigest()
    return ext, checksum


class StorageService:
    """S3-compatible object storage with safe local filesystem fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._s3_client = None
        if self.settings.STORAGE_BACKEND == "s3":
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=self.settings.S3_ENDPOINT_URL,
                aws_access_key_id=self.settings.S3_ACCESS_KEY,
                aws_secret_access_key=self.settings.S3_SECRET_KEY,
                region_name=self.settings.S3_REGION,
            )

    def _ensure_bucket(self) -> None:
        if not self._s3_client:
            return
        bucket = self.settings.S3_BUCKET_NAME
        try:
            self._s3_client.head_bucket(Bucket=bucket)
        except ClientError:
            try:
                self._s3_client.create_bucket(Bucket=bucket)
            except Exception as exc:
                logger.warning("Failed to create S3 bucket, will fall back if needed", extra={"extra_data": {"error": str(exc)}})

    def put_bytes(self, object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        safe_key = object_key.lstrip("/")
        if self._s3_client and self.settings.STORAGE_BACKEND == "s3":
            try:
                self._ensure_bucket()
                self._s3_client.put_object(
                    Bucket=self.settings.S3_BUCKET_NAME,
                    Key=safe_key,
                    Body=data,
                    ContentType=content_type,
                )
                return f"s3://{self.settings.S3_BUCKET_NAME}/{safe_key}"
            except Exception as exc:
                logger.warning("S3 put_object failed; falling back to local storage", extra={"extra_data": {"error": str(exc)}})

        root = Path(self.settings.LOCAL_STORAGE_PATH)
        target = (root / safe_key).resolve()
        if not str(target).startswith(str(root.resolve())):
            raise ValueError("Invalid storage key path")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return f"local://{safe_key}"

    def get_bytes(self, storage_uri: str) -> bytes:
        if storage_uri.startswith("s3://") and self._s3_client:
            _, rest = storage_uri.split("s3://", 1)
            bucket, key = rest.split("/", 1)
            resp = self._s3_client.get_object(Bucket=bucket, Key=key)
            return resp["Body"].read()
        if storage_uri.startswith("local://"):
            key = storage_uri.removeprefix("local://")
            root = Path(self.settings.LOCAL_STORAGE_PATH)
            target = (root / key).resolve()
            if not str(target).startswith(str(root.resolve())):
                raise ValueError("Invalid storage URI")
            return target.read_bytes()
        raise FileNotFoundError(f"Unsupported storage URI: {storage_uri}")

    def delete(self, storage_uri: str) -> None:
        if storage_uri.startswith("s3://") and self._s3_client:
            _, rest = storage_uri.split("s3://", 1)
            bucket, key = rest.split("/", 1)
            try:
                self._s3_client.delete_object(Bucket=bucket, Key=key)
            except Exception:
                pass
            return
        if storage_uri.startswith("local://"):
            key = storage_uri.removeprefix("local://")
            root = Path(self.settings.LOCAL_STORAGE_PATH)
            target = (root / key).resolve()
            if str(target).startswith(str(root.resolve())) and target.exists():
                target.unlink()


storage_service = StorageService()
