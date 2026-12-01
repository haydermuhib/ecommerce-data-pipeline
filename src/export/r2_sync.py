"""Cloudflare R2 storage synchronization client for analytical parquet marts."""

import os
from typing import Any
import boto3


def sync_parquet_files(
    local_dir: str,
    bucket_name: str,
    s3_client: Any,
    prefix: str = "marts",
) -> list[str]:
    """Upload analytical parquet files from local directory to an S3-compatible bucket.

    Preserves subdirectory tiers (shared/, analyst/, admin/) beneath the target
    prefix and attaches CacheControl=no-cache alongside Apache Parquet MIME type.
    """
    uploaded_files: list[str] = []
    if not os.path.exists(local_dir):
        return uploaded_files

    extra_args = {
        "ContentType": "application/vnd.apache.parquet",
        "CacheControl": "no-cache",
    }

    for root, _, files in os.walk(local_dir):
        for file in sorted(files):
            if file.endswith(".parquet"):
                local_path = os.path.join(root, file)
                rel_path = os.path.relpath(local_path, local_dir).replace(os.sep, "/")
                s3_key = f"{prefix}/{rel_path}" if prefix else rel_path
                s3_client.upload_file(
                    local_path,
                    bucket_name,
                    s3_key,
                    ExtraArgs=extra_args,
                )
                uploaded_files.append(rel_path)

    return sorted(uploaded_files)


def upload_marts_to_r2(
    local_dir: str = "data/marts",
    bucket_name: str | None = None,
    account_id: str | None = None,
    access_key: str | None = None,
    secret_key: str | None = None,
    s3_client: Any | None = None,
) -> list[str]:
    """Synchronize analytical data marts to Cloudflare R2 bucket.

    Resolves credentials from explicit arguments or environment variables:
    - CLOUDFLARE_R2_BUCKET
    - CLOUDFLARE_R2_ACCOUNT_ID
    - CLOUDFLARE_R2_ACCESS_KEY_ID
    - CLOUDFLARE_R2_SECRET_ACCESS_KEY
    """
    bucket = bucket_name or os.getenv("CLOUDFLARE_R2_BUCKET")
    acc_id = account_id or os.getenv("CLOUDFLARE_R2_ACCOUNT_ID")
    acc_key = access_key or os.getenv("CLOUDFLARE_R2_ACCESS_KEY_ID")
    sec_key = secret_key or os.getenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY")

    if not all([bucket, acc_id, acc_key, sec_key]):
        raise ValueError("Missing Cloudflare R2 credentials.")

    if s3_client is None:
        s3_client = boto3.client(
            "s3",
            endpoint_url=f"https://{acc_id}.r2.cloudflarestorage.com",
            aws_access_key_id=acc_key,
            aws_secret_access_key=sec_key,
            region_name="auto",
        )

    return sync_parquet_files(local_dir, str(bucket), s3_client)
