"""Tests for S3 poster upload validation and retrieval (ST-30)."""

from __future__ import annotations

import boto3
import pytest
from botocore.stub import Stubber
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from catalog.storage import S3PosterStorage


@pytest.mark.django_db
def test_poster_upload_validation_and_retrieval(
    api_client: APIClient,
    admin_headers: dict[str, str],
) -> None:
    ev = api_client.post("/events", {"title": "Concert"}, format="json", **admin_headers).json()
    api_client.post(f"/events/{ev['id']}/publish", **admin_headers)

    # Reject invalid MIME type
    bad_file = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
    resp = api_client.post(
        f"/events/{ev['id']}/poster",
        {"file": bad_file},
        format="multipart",
        **admin_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "INVALID_FILE_TYPE"

    # Reject oversized file
    big_file = SimpleUploadedFile("huge.png", b"x" * (6 * 1024 * 1024), content_type="image/png")
    resp = api_client.post(
        f"/events/{ev['id']}/poster",
        {"file": big_file},
        format="multipart",
        **admin_headers,
    )
    assert resp.status_code == 413
    assert resp.json()["error_code"] == "FILE_TOO_LARGE"

    # Valid PNG upload
    png_bytes = b"\x89PNG\r\n\x1a\nfake-png-bytes"
    good_file = SimpleUploadedFile("poster.png", png_bytes, content_type="image/png")
    upload_resp = api_client.post(
        f"/events/{ev['id']}/poster",
        {"file": good_file},
        format="multipart",
        **admin_headers,
    )
    assert upload_resp.status_code == 200
    poster_key = upload_resp.json()["poster_key"]
    assert poster_key.startswith(f"posters/{ev['id']}/")

    # Retrieve poster
    get_resp = api_client.get(f"/events/{ev['id']}/poster")
    assert get_resp.status_code == 200
    assert get_resp.content == png_bytes
    assert get_resp["X-Poster-Key"] == poster_key


def test_s3_poster_storage_boto3_stub() -> None:
    s3 = boto3.client(
        "s3", region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b"
    )
    stubber = Stubber(s3)
    stubber.add_response("head_bucket", {}, {"Bucket": "test-bucket"})
    stubber.add_response(
        "put_object",
        {"ETag": '"abc"'},
        {
            "Bucket": "test-bucket",
            "Key": "posters/1/a.png",
            "Body": b"img",
            "ContentType": "image/png",
            "ACL": "private",
        },
    )
    with stubber:
        storage = S3PosterStorage(s3_client=s3, bucket="test-bucket")
        key = storage.put_poster("posters/1/a.png", b"img", "image/png")
        assert key == "posters/1/a.png"
