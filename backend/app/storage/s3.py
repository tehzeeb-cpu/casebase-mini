"""Reusable AWS S3 client setup, lifecycle helpers, and storage operations."""

import logging
from typing import BinaryIO

import boto3
from boto3.exceptions import S3UploadFailedError
from botocore.client import BaseClient
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Request

from app.core.config import Settings

logger = logging.getLogger(__name__)


class S3UploadError(Exception):
    """Raised when uploading a file object to Amazon S3 fails."""


class S3DownloadError(Exception):
    """Raised when downloading an object from Amazon S3 fails."""


def build_document_s3_key(document_id: str) -> str:
    """Build the S3 object key for an uploaded original PDF document."""
    return f"documents/{document_id}/original.pdf"


def create_s3_client(settings: Settings) -> BaseClient:
    """Create a Boto3 S3 client from application settings.

    Uses ``settings.AWS_PROFILE`` when configured for local development;
    otherwise relies on Boto3's default credential chain (such as an ECS task
    role in production).
    """
    if settings.AWS_PROFILE:
        logger.info("Creating S3 client using configured AWS profile.")
        session = boto3.Session(
            profile_name=settings.AWS_PROFILE,
            region_name=settings.AWS_REGION,
        )
    else:
        logger.info("Creating S3 client using default AWS credential chain.")
        session = boto3.Session(region_name=settings.AWS_REGION)

    return session.client("s3", region_name=settings.AWS_REGION)


def close_s3_client(client: BaseClient | None) -> None:
    """Close the S3 client's underlying endpoint connections if initialized."""
    if client is None:
        return
    logger.info("Closing S3 client.")
    client.close()


def get_s3_client(request: Request) -> BaseClient:
    """FastAPI dependency returning the active S3 client from app state."""
    client: BaseClient | None = getattr(request.app.state, "s3_client", None)
    if client is None:
        raise RuntimeError("S3 client is not initialized.")
    return client


def upload_file_to_s3(
    s3_client: BaseClient,
    file_obj: BinaryIO,
    bucket_name: str,
    object_key: str,
    content_type: str = "application/pdf",
) -> None:
    """Upload a binary file object to S3 using the provided Boto3 client."""
    if not bucket_name:
        raise ValueError("S3 bucket name is not configured.")

    file_obj.seek(0)
    try:
        s3_client.upload_fileobj(
            file_obj,
            bucket_name,
            object_key,
            ExtraArgs={"ContentType": content_type},
        )
    except (BotoCoreError, ClientError, S3UploadFailedError) as exc:
        logger.exception("Failed to upload object '%s' to S3.", object_key)
        raise S3UploadError("Failed to upload file to S3.") from exc


def download_file_from_s3(
    s3_client: BaseClient,
    bucket_name: str,
    object_key: str,
) -> bytes:
    """Download an object from S3 and return its bytes."""
    if not bucket_name:
        raise ValueError("S3 bucket name is not configured.")

    body = None
    try:
        response = s3_client.get_object(Bucket=bucket_name, Key=object_key)
        body = response["Body"]
        return body.read()
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to download object '%s' from S3.", object_key)
        raise S3DownloadError("Failed to download file from S3.") from exc
    finally:
        if body is not None:
            body.close()
