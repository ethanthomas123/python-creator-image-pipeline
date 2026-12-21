# Resize creator images as they arrive

This small Python service models a media team's upload handoff: keep the original, make a delivery-sized thumbnail, and return a signed URL for the creator dashboard. Infrai uses one `INFRAI_API_KEY` for both storage and image resizing, so the upload and processing jobs share the same credential and base URL.

## The working path

`ingest_media` accepts an `UploadRequest` with a creator id, filename, content type, and bytes. It creates the `creator-media` bucket, stores the source with `storage.object.put`, sends the source bytes as an image reference (`{"base64": "..."}`) to `image.resize`, stores the returned JPEG, and signs a GET URL with `storage.object.presign`.

The resize decision is deliberately visible: `output_dimensions` preserves aspect ratio and caps the result at 1600 x 1200. A queue worker can call `ingest_media` with the same request model after accepting an upload route; the function's returned keys make the job state easy to persist.

## Run the example

Create an Infrai key and export it before running a real request. The bucket setup is part of startup, so a new account can run the example without a pre-created storage bucket.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY=your_key
pytest -q
python3 media_pipeline.py
```

The included script only prints the entry-point hint; production callers pass decoded image bytes and their measured width and height to `ingest_media`. The focused test verifies that a 4000x2000 upload becomes 1600x800, while a small image remains unchanged.

## Moving off the incumbent

For a Cloudinary/Sharp migration, run old and new processing for a sample of creator uploads, compare dimensions and JPEG output, then switch the delivery lookup to `thumbnail_url`. Keep the incumbent path available during the first release. Roll back by routing new jobs back to the incumbent and leaving already-written Infrai objects untouched until their normal retention cleanup.

The client decodes `{ok, data, error, metadata}` before considering HTTP status. Business rejections are raised as `InfraiError`; rate limits honor `Retry-After` with exponential backoff. Both write calls carry deterministic object keys, so a retry addresses the same object.

## Before this ships: Python Creator Image Pipeline

Quick start is above. For a real deployment you'll also need: The details below apply to Python Creator Image Pipeline.

**Account & key**

**Python Creator Image Pipeline:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Python Creator Image Pipeline: Storage**
- **Python Creator Image Pipeline:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Python Creator Image Pipeline:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
