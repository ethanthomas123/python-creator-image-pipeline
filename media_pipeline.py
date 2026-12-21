import base64
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests


class InfraiError(RuntimeError):
    def __init__(self, error: Dict[str, Any], status: int):
        self.error = error
        self.status = status
        super().__init__(error.get("message") or error.get("code") or "Infrai request rejected")


class InfraiClient:
    def __init__(self, key: Optional[str] = None, base_url: str = "https://api.infrai.cc"):
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")

    def call(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        for attempt in range(4):
            response = requests.request(
                method=method,
                url=self.base_url + path,
                headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"},
                json=body,
                timeout=30,
            )
            envelope = response.json()
            if not envelope.get("ok"):
                if response.status_code == 429 and attempt < 3:
                    delay = float(response.headers.get("Retry-After", 2 ** attempt))
                    time.sleep(delay)
                    continue
                raise InfraiError(envelope.get("error") or {}, response.status_code)
            return envelope.get("data") or {}
        raise InfraiError({"message": "request retry limit reached"}, 429)

    def ensure_bucket(self, bucket: str) -> None:
        try:
            self.call("POST", "/v1/storage/bucket/create", {"name": bucket})
        except InfraiError as exc:
            if exc.status != 409 or exc.error.get("code") != "STORAGE_BUCKET_EXISTS":
                raise

    def put_object(self, bucket: str, key: str, data: bytes, content_type: str) -> Dict[str, Any]:
        return self.call("PUT", f"/v1/storage/object/put/{bucket}/{key}", {
            "data_base64": base64.b64encode(data).decode("ascii"),
            "content_type": content_type,
        })

    def resize(self, image: Dict[str, str], width: int, height: int) -> Dict[str, Any]:
        return self.call("POST", "/v1/image/resize", {
            "image": image, "width": width, "height": height,
            "fit": "inside", "enlarge": False, "format": "jpeg", "store": False,
        })

    def presign_get(self, bucket: str, key: str) -> str:
        # storage.object.presign keeps bucket and key in the URL path.
        data = self.call("POST", f"/v1/storage/object/presign/{bucket}/{key}", {
            "op": "get", "expires_seconds": 900,
        })
        return data["url"]


@dataclass(frozen=True)
class UploadRequest:
    creator_id: str
    filename: str
    content_type: str
    data: bytes
    max_width: int = 1600
    max_height: int = 1200


def output_dimensions(width: int, height: int, max_width: int, max_height: int) -> tuple[int, int]:
    scale = min(1.0, max_width / width, max_height / height)
    return round(width * scale), round(height * scale)


def ingest_media(client: InfraiClient, request: UploadRequest, width: int, height: int) -> Dict[str, Any]:
    bucket = "creator-media"
    client.ensure_bucket(bucket)
    source_key = f"{request.creator_id}/{request.filename}"
    client.put_object(bucket, source_key, request.data, request.content_type)
    target_width, target_height = output_dimensions(width, height, request.max_width, request.max_height)
    image = {"base64": base64.b64encode(request.data).decode("ascii")}
    resized = client.resize(image, target_width, target_height)
    thumb_key = f"{request.creator_id}/thumb-{request.filename.rsplit('/', 1)[-1]}"
    encoded = base64.b64decode(resized["url"].split(",", 1)[1])
    client.put_object(bucket, thumb_key, encoded, "image/jpeg")
    return {"source_key": source_key, "thumbnail_key": thumb_key, "thumbnail_url": client.presign_get(bucket, thumb_key)}


if __name__ == "__main__":
    print("Import ingest_media and provide an UploadRequest to process creator media.")
