import base64
import pytest

from media_pipeline import InfraiClient, InfraiError, UploadRequest, ingest_media, output_dimensions


@pytest.mark.parametrize("status,code", [(409, "STORAGE_BUCKET_EXISTS"), (403, "FORBIDDEN"), (409, "OTHER_CONFLICT"), (500, "STORAGE_BUCKET_EXISTS")])
def test_bucket_startup_only_accepts_existing_bucket(monkeypatch, status, code):
    client = InfraiClient(key="test")
    error = InfraiError({"code": code}, status)

    def call(method, path, body=None):
        assert (method, path, body) == ("POST", "/v1/storage/bucket/create", {"name": "creator-media"})
        raise error

    monkeypatch.setattr(client, "call", call)
    if status == 409 and code == "STORAGE_BUCKET_EXISTS":
        client.ensure_bucket("creator-media")
    else:
        with pytest.raises(InfraiError) as caught:
            client.ensure_bucket("creator-media")
        assert caught.value is error


def test_large_creator_image_is_bounded_for_delivery():
    assert output_dimensions(4000, 2000, 1600, 1200) == (1600, 800)


def test_small_image_keeps_original_dimensions():
    assert output_dimensions(800, 600, 1600, 1200) == (800, 600)


def test_resize_receives_source_bytes_as_a_base64_image_reference(monkeypatch):
    client = InfraiClient(key="test")
    calls = []

    def call(method, path, body=None):
        calls.append((method, path, body))
        if path == "/v1/image/resize":
            return {"url": "data:image/jpeg;base64," + base64.b64encode(b"thumbnail").decode("ascii")}
        if "/presign/" in path:
            return {"url": "https://example.test/thumbnail"}
        return {}

    monkeypatch.setattr(client, "call", call)
    request = UploadRequest("creator", "photo.png", "image/png", b"source image bytes")
    ingest_media(client, request, 4000, 2000)
    resize_body = next(body for _, path, body in calls if path == "/v1/image/resize")
    assert set(resize_body["image"]) == {"base64"}
    assert base64.b64decode(resize_body["image"]["base64"]) == request.data
    assert (resize_body["width"], resize_body["height"]) == (1600, 800)
    thumbnail_body = next(body for method, path, body in calls if method == "PUT" and "/thumb-" in path)
    assert base64.b64decode(thumbnail_body["data_base64"]) == b"thumbnail"
