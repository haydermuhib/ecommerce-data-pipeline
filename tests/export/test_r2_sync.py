"""Tests for Cloudflare R2 Parquet synchronization client."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.export.r2_sync import sync_parquet_files, upload_marts_to_r2


def test_sync_parquet_files_uploads_only_parquet_files(tmp_path):
    """Test that sync_parquet_files preserves subdirectories and ignores non-parquet files."""
    (tmp_path / "analyst").mkdir()
    (tmp_path / "admin").mkdir()
    (tmp_path / "analyst" / "fct_orders.parquet").write_bytes(b"parquet_data_1")
    (tmp_path / "admin" / "dim_customers.parquet").write_bytes(b"parquet_data_2")
    (tmp_path / "ignored.txt").write_bytes(b"text_data")

    mock_s3 = MagicMock()
    uploaded = sync_parquet_files(
        local_dir=str(tmp_path),
        bucket_name="test-bucket",
        s3_client=mock_s3,
    )

    assert uploaded == ["admin/dim_customers.parquet", "analyst/fct_orders.parquet"]
    assert mock_s3.upload_file.call_count == 2


def test_sync_parquet_files_sets_content_type_cache_control_and_nested_key(tmp_path):
    """Test that parquet files preserve tier directory under marts/ prefix with no-cache header."""
    (tmp_path / "shared").mkdir()
    target_file = tmp_path / "shared" / "mart_cohort_retention.parquet"
    target_file.write_bytes(b"parquet_data")

    mock_s3 = MagicMock()
    uploaded = sync_parquet_files(
        local_dir=str(tmp_path),
        bucket_name="analytics-bucket",
        s3_client=mock_s3,
    )

    assert uploaded == ["shared/mart_cohort_retention.parquet"]
    mock_s3.upload_file.assert_called_once_with(
        str(target_file),
        "analytics-bucket",
        "marts/shared/mart_cohort_retention.parquet",
        ExtraArgs={
            "ContentType": "application/vnd.apache.parquet",
            "CacheControl": "no-cache",
        },
    )


def test_sync_parquet_files_empty_directory(tmp_path):
    """Test that an empty directory or directory with no parquet files results in no uploads."""
    (tmp_path / "notes.md").write_text("not parquet")

    mock_s3 = MagicMock()
    uploaded = sync_parquet_files(
        local_dir=str(tmp_path),
        bucket_name="test-bucket",
        s3_client=mock_s3,
    )

    assert uploaded == []
    assert mock_s3.upload_file.call_count == 0


def test_upload_marts_to_r2_with_explicit_credentials(tmp_path):
    """Test upload_marts_to_r2 initializes boto3 client with proper R2 endpoint and credentials."""
    (tmp_path / "fct_orders.parquet").write_bytes(b"data")

    with patch("boto3.client") as mock_boto_client:
        mock_s3 = MagicMock()
        mock_boto_client.return_value = mock_s3

        result = upload_marts_to_r2(
            local_dir=str(tmp_path),
            bucket_name="test-bucket",
            account_id="acc_12345",
            access_key="key_abc",
            secret_key="secret_xyz",
        )

        mock_boto_client.assert_called_once_with(
            "s3",
            endpoint_url="https://acc_12345.r2.cloudflarestorage.com",
            aws_access_key_id="key_abc",
            aws_secret_access_key="secret_xyz",
            region_name="auto",
        )
        assert result == ["fct_orders.parquet"]
        assert mock_s3.upload_file.call_count == 1


def test_upload_marts_to_r2_with_env_vars(tmp_path, monkeypatch):
    """Test upload_marts_to_r2 resolves missing parameters from environment variables."""
    (tmp_path / "dim_customers.parquet").write_bytes(b"data")

    monkeypatch.setenv("CLOUDFLARE_R2_BUCKET", "env-bucket")
    monkeypatch.setenv("CLOUDFLARE_R2_ACCOUNT_ID", "env-account")
    monkeypatch.setenv("CLOUDFLARE_R2_ACCESS_KEY_ID", "env-key")
    monkeypatch.setenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY", "env-secret")

    with patch("boto3.client") as mock_boto_client:
        mock_s3 = MagicMock()
        mock_boto_client.return_value = mock_s3

        result = upload_marts_to_r2(local_dir=str(tmp_path))

        mock_boto_client.assert_called_once_with(
            "s3",
            endpoint_url="https://env-account.r2.cloudflarestorage.com",
            aws_access_key_id="env-key",
            aws_secret_access_key="env-secret",
            region_name="auto",
        )
        assert result == ["dim_customers.parquet"]


def test_upload_marts_to_r2_missing_credentials_raises_value_error(monkeypatch):
    """Test upload_marts_to_r2 raises ValueError when required credentials are missing."""
    monkeypatch.delenv("CLOUDFLARE_R2_BUCKET", raising=False)
    monkeypatch.delenv("CLOUDFLARE_R2_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_R2_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY", raising=False)

    with pytest.raises(ValueError, match="Missing Cloudflare R2 credentials."):
        upload_marts_to_r2(
            bucket_name=None,
            account_id=None,
            access_key=None,
            secret_key=None,
        )
